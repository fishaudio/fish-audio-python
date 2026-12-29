"""Internal helpers for synchronous httpx-ws sessions."""

from __future__ import annotations

import _thread
import contextlib
import logging
import queue
import socket
import sys
import threading
import time
from typing import Any, Callable, Optional

import wsproto.events
from httpx_ws import WebSocketSession

logger = logging.getLogger(__name__)

# How long a close frame may take to be written before the socket is shut down
# without it.
_CLOSE_FRAME_SECONDS = 0.5
# How long to wait for httpx-ws's reader thread once the socket is shut down.
_READER_EXIT_SECONDS = 0.5
# How long the caller waits for one cleanup step (run_cleanup). More than any
# takes, so it only ends a wait for a thread that never ran, as can be at
# interpreter exit.
_CLEANUP_SECONDS = 3.0
_TERMINATION = (KeyboardInterrupt, SystemExit)


def is_poll_timeout(error: BaseException) -> bool:
    """Whether a sync httpx-ws ``receive`` ended because its ``timeout`` ran out.

    httpx-ws raises ``queue.Empty`` then, and from 0.10 a ``TimeoutError`` caused
    by one. Any other ``TimeoutError`` is the caller's own, raised by a signal
    handler while the SDK waited, and must reach the caller.
    """
    return isinstance(error, queue.Empty) or isinstance(error.__cause__, queue.Empty)


def _send_close_frame(ws: Any) -> None:
    with contextlib.suppress(Exception):
        ws.send(wsproto.events.CloseConnection(1000))


def _socket(ws: Any) -> Any:
    stream = getattr(ws, "stream", None)
    if stream is None:
        response = getattr(ws, "response", None)
        stream = response.extensions.get("network_stream") if response else None
    return stream.get_extra_info("socket") if stream is not None else None


def interrupt_writes(ws: Any) -> None:
    """Make a socket write that is blocked in another thread fail now.

    A write blocks for as long as the peer does not read, and httpx-ws holds its
    write lock meanwhile, so nothing else can be sent either, not even the close
    frame. Shutting the socket down is the only way to end that from outside.
    """
    try:
        sock = _socket(ws)
        if sock is not None:
            with contextlib.suppress(OSError):
                sock.shutdown(socket.SHUT_RDWR)
    except Exception:
        logger.debug("interrupt_writes failed", exc_info=True)


def _lift_bound(ws: Any) -> None:
    """Free the threads of httpx-ws that wait for room in its full event queue.

    Its reader thread puts each event it parses into a bounded queue, and its
    keepalive thread puts its errors there. Once nobody reads it any more they
    would wait for ever, and httpx-ws's ``__exit__`` below 0.10 joins both
    without a timeout. A putter that is already waiting re-checks
    ``qsize >= maxsize``, so the new bound must be large rather than 0 ("no
    bound").
    """
    events = getattr(ws, "_events", None)
    if isinstance(events, queue.Queue):
        with events.mutex:
            events.maxsize = sys.maxsize
            events.not_full.notify_all()


class SyncSession(WebSocketSession):
    """The session every sync client opens (httpx-ws's ``session_class``).

    The clients end the reader thread with ``drain_reader`` before they leave the
    session. A signal handler that raises just before that call skips it, and
    leaving the session could then wait for ever: for a reader that waits for
    room in the event queue, or for a close frame the peer does not read.
    """

    drained = False  # set by drain_reader, once it has begun

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        try:
            if not self.drained:
                drain_reader(self)
        finally:
            _lift_bound(self)  # if the drain gave up
            super().__exit__(exc_type, exc, tb)


def run_cleanup(cleanup: Callable[[], None]) -> None:
    """Run ``cleanup`` to its end, whatever a signal handler raises meanwhile.

    Python runs signal handlers on the main thread, between any two steps of it.
    So the cleanup runs on a thread of its own, and this one only waits: whatever
    is raised here meanwhile is the caller's (a deadline, Ctrl-C, ``sys.exit()``),
    not a failure to clean up. It is raised once the cleanup is done. The first
    one counts, but Ctrl-C and ``sys.exit()`` count before any other: a deadline
    that runs out as well must not replace them. The wait ends after
    ``_CLEANUP_SECONDS`` in any case.
    """
    ending = sys.exc_info()[1]
    while isinstance(ending, GeneratorExit):  # what made the caller close
        ending = ending.__context__
    finished = False
    once = threading.Lock()
    waiting = threading.Lock()  # released when the work is done
    raised: Optional[BaseException] = None

    def work() -> None:
        nonlocal finished
        with once:
            if not finished:
                try:
                    cleanup()
                finally:
                    finished = True
                    waiting.release()

    def launch() -> None:
        try:
            threading.Thread(
                target=work, name="fishaudio-ws-cleanup", daemon=True
            ).start()
        except Exception:  # noqa: BLE001 - no thread to be had
            work()

    # A signal can land between any two lines here, so a round that was cut short
    # is repeated, and only single C calls do what must not be left half done:
    # Thread.start(), Thread.join() and Event.wait() are Python code, which an
    # exception from outside can leave in a wrong state.
    launched = False
    failed_launches = 0
    # At interpreter exit a new thread may never run: do not wait for it.
    give_up = time.monotonic() + (0 if sys.is_finalizing() else _CLEANUP_SECONDS)
    waiting.acquire()
    while not finished:
        try:
            if not launched:
                _thread.start_new_thread(launch, ())
                launched = True
            if not waiting.acquire(timeout=max(give_up - time.monotonic(), 0)):
                logger.debug("Cleaning up took too long; going on without it")
                break
        except BaseException as e:
            # From the call itself (no frame below this one): no thread now.
            no_thread = (
                isinstance(e, RuntimeError)
                and e.__traceback__ is not None
                and e.__traceback__.tb_next is None
            )
            if not no_thread and (
                raised is None
                or (
                    isinstance(e, _TERMINATION) and not isinstance(raised, _TERMINATION)
                )
            ):
                raised = e
            if launched:
                if time.monotonic() >= give_up:  # the wait raises every time
                    break
            else:
                failed_launches += 1
                if failed_launches == 3:  # no thread to be had
                    # That is a RuntimeError; any other is the caller's own.
                    raised = None if isinstance(raised, RuntimeError) else raised
                    logger.debug("Cleaning up without a thread", exc_info=True)
                    work()
    if raised is not None:
        if isinstance(raised, _TERMINATION) or not isinstance(ending, _TERMINATION):
            raise raised
        logger.debug("Raised while the session was closing", exc_info=raised)


def drain_reader(ws: Any) -> None:
    """End httpx-ws's reader thread before the session's own ``close()`` (see
    ``_drain``), also when a signal handler raises meanwhile."""

    def drain() -> None:
        # Once per session. One that outlasts run_cleanup's limit is still at
        # work when the session is left, and one whose thread starts that late
        # finds that leaving the session has done it.
        if getattr(ws, "drained", None) is True:
            return
        ws.drained = True
        try:
            _drain(ws)
        except BaseException:  # cut short: it ran here, for lack of a thread
            ws.drained = False
            raise

    run_cleanup(drain)


def _drain(ws: Any) -> None:
    """Send the close frame, shut the socket down, and wait for httpx-ws's reader
    thread to exit before the session's own ``close()`` frees the fd.

    Why this is needed (Linux only in practice):

    httpx-ws's sync ``WebSocketSession`` reads on a background thread and closes the
    socket from the calling thread. A read that has *not started yet* is harmless:
    CPython's ``SSLSocket._real_close`` sets ``_sslobj = None`` before closing the
    fd, so a later read falls through to ``socket.recv`` on fd ``-1`` and fails with
    ``EBADF``. The problem is the read that is *already in flight*. On Linux,
    ``close()`` does not interrupt a thread blocked in ``recv()``. OpenSSL (with
    read_ahead off) fetches a TLS record header and body with separate ``read(fd)``
    calls on the fd number cached in its BIO, so when the server's close-frame reply
    arrives the second ``read()`` can land on a brand-new connection that has since
    reused the same fd number, and that new session fails with
    ``[SSL: WRONG_VERSION_NUMBER]`` or a similar TLS error. macOS wakes the blocked
    reader with ``EBADF`` on ``close()``, so it is unaffected.

    The fix is to end the in-flight read *before* the fd is freed: send the close
    frame (so the server still sees a clean 1000 close rather than 1006; a peer
    that has stopped reading does not get one, see below), then
    ``shutdown(SHUT_RDWR)`` the socket, which wakes the blocked reader with EOF, and
    join the reader thread. The later ``close()`` sees ``LOCAL_CLOSING`` and skips
    sending a second frame.

    Residual risk: if httpx-ws has already closed the socket on one of its own error
    paths (keepalive ping timeout, or a sender ``WriteError`` triggering ``close()``),
    the fd is already freed, ``shutdown()`` fails with ``EBADF``, and the in-flight
    read can still race. That can only be fixed inside httpx-ws's ``close()``.
    """
    try:
        sock = _socket(ws)

        # Moves the wsproto state to LOCAL_CLOSING; later close() calls skip the frame.
        # The frame is a socket write, and httpx-ws writes without a timeout: it
        # does not finish while the peer is not reading and the send buffer is
        # full. So it is sent from a helper thread and given a deadline. The
        # shutdown below makes a write that is still blocked fail.
        closer = threading.Thread(
            target=_send_close_frame,
            args=(ws,),
            name="fishaudio-ws-close-frame",
            daemon=True,
        )
        try:
            closer.start()
            closer.join(timeout=_CLOSE_FRAME_SECONDS)
        except RuntimeError:  # no more threads: close without the frame
            logger.debug("Close frame was not sent", exc_info=True)

        if sock is not None:
            with contextlib.suppress(OSError):
                sock.shutdown(socket.SHUT_RDWR)
        if closer.ident is not None:
            closer.join(timeout=_CLOSE_FRAME_SECONDS)

        events = getattr(ws, "_events", None)
        thread = getattr(ws, "_background_receive_task", None)
        # Nobody reads the events any more. With room in the queue the reader
        # parses what it already has, meets the shutdown, and exits.
        _lift_bound(ws)
        if thread is not None:
            thread.join(timeout=_READER_EXIT_SECONDS)
        if isinstance(events, queue.Queue):
            with contextlib.suppress(queue.Empty):
                while True:  # nothing will read them; free them now
                    events.get_nowait()
    except Exception:
        logger.debug("drain_reader failed; falling back to plain close", exc_info=True)
