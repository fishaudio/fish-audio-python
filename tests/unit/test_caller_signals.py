"""What the caller's own signal handler raises ends a sync realtime session.

A deadline (``TimeoutError``), Ctrl-C, ``sys.exit()`` in a SIGTERM handler, or an
error of the caller's own: Python raises it wherever the main thread is, which
is often inside the SDK. The caller must get that very object, whether the
session was waiting for the server or closing, and closing must not hang.
"""

from __future__ import annotations

import contextlib
import signal
import sys
import threading
import time
from typing import TYPE_CHECKING, Any, Optional

import pytest
from httpx_ws import WebSocketSession

from fishaudio import DuplexAudioConfig, FishAudio, WebSocketOptions
from fishaudio.core import _ws_utils
from fishaudio.exceptions import WebSocketError
from fishaudio.resources import asr_realtime, tts

from .realtime_server import SESSION_STARTED, Connection, RealtimeServer
from .test_duplex import SESSION_STARTED as DUPLEX_SESSION_STARTED

if TYPE_CHECKING:
    from collections.abc import Iterator

pytestmark = pytest.mark.skipif(
    not hasattr(signal, "setitimer"), reason="needs POSIX signals"
)

# When a session that misses the signal is cut off, so that the test ends.
RESCUE_SECONDS = 3

PATHS = ["tts", "asr", "duplex"]
STARTED = {"tts": None, "asr": SESSION_STARTED, "duplex": DUPLEX_SESSION_STARTED}
EVENT = {
    "tts": {"event": "audio", "audio": b"\x00" * 100},
    "asr": SESSION_STARTED,
    "duplex": DUPLEX_SESSION_STARTED,
}
QUEUE_SIZE = 4


def _open(client: FishAudio, path: str, waiting: Iterator[Any]) -> Any:
    options = WebSocketOptions(queue_size=QUEUE_SIZE)
    if path == "tts":
        return client.tts.stream_websocket(waiting, ws_options=options)
    if path == "asr":
        return client.asr.stream_websocket(waiting, ws_options=options)
    return client.duplex.converse(
        waiting,
        audio=DuplexAudioConfig(encoding="pcm_s16le", sample_rate=24000),
        ws_options=options,
    )


@contextlib.contextmanager
def _handler_raises(error: BaseException) -> Iterator[None]:
    def on_alarm(signum: int, frame: Any) -> None:
        raise error

    before = signal.signal(signal.SIGALRM, on_alarm)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)


@pytest.mark.parametrize("error_type", [TimeoutError, RuntimeError, KeyboardInterrupt])
@pytest.mark.parametrize("path", PATHS)
def test_while_waiting_for_the_server(
    path: str, error_type: type[BaseException]
) -> None:
    error = error_type("the caller's own")
    release = threading.Event()

    def waiting() -> Iterator[Any]:
        release.wait(2 * RESCUE_SECONDS)
        yield from ()

    def script(conn: Connection) -> None:
        conn.recv()
        if STARTED[path] is not None:
            conn.send(STARTED[path])
        # From here on the server is silent and the caller waits for an event.
        signal.setitimer(signal.ITIMER_REAL, 0.4)
        conn.wait_gone()

    server = RealtimeServer(script)
    rescue = threading.Timer(RESCUE_SECONDS, lambda: server.connection.drop())  # type: ignore[union-attr]
    try:
        rescue.start()
        with (
            _handler_raises(error),
            FishAudio(api_key="test-key", base_url=server.url) as client,
            pytest.raises(error_type) as raised,
        ):
            for _ in _open(client, path, waiting()):
                pass
        assert raised.value is error
    finally:
        rescue.cancel()
        release.set()
        server.close()
    # Ended by the client, with a close frame.
    assert server.stop().close_code == 1000


@contextlib.contextmanager
def _open_with_full_queue(
    path: str,
    monkeypatch: pytest.MonkeyPatch,
    during_close_frame: Any,
    rest: tuple[Any, ...] = (),
) -> Iterator[Any]:
    """A stream whose caller has read one event, while httpx-ws's reader thread
    waits for room in its queue. ``during_close_frame`` runs before the close
    frame is written, on the thread that writes it. ``rest`` is what the source
    still yields after that."""
    release = threading.Event()
    sessions: list[Any] = []
    send_close_frame = _ws_utils._send_close_frame

    def slow_close_frame(ws: Any) -> None:
        during_close_frame()
        send_close_frame(ws)

    def waiting() -> Iterator[Any]:
        release.wait(3 * RESCUE_SECONDS)
        yield from rest

    def script(conn: Connection) -> None:
        conn.recv()
        if STARTED[path] is not None:
            conn.send(STARTED[path])
        for _ in range(10 * QUEUE_SIZE):
            conn.send(EVENT[path])
        conn.wait_gone()

    def free_the_reader() -> None:
        # A close that skipped its cleanup waits for a reader that waits for
        # room: make room, so that the test fails instead of hanging.
        for ws in sessions:
            with ws._events.mutex:
                ws._events.maxsize = sys.maxsize
                ws._events.not_full.notify_all()

    enter = WebSocketSession.__enter__

    def noting_enter(ws: Any) -> Any:
        sessions.append(ws)
        return enter(ws)

    monkeypatch.setattr(WebSocketSession, "__enter__", noting_enter)
    monkeypatch.setattr(_ws_utils, "_send_close_frame", slow_close_frame)
    server = RealtimeServer(script)
    rescue = threading.Timer(RESCUE_SECONDS, free_the_reader)
    client = FishAudio(api_key="test-key", base_url=server.url)
    try:
        stream = _open(client, path, waiting())
        next(stream)
        events = sessions[0]._events
        deadline = time.monotonic() + 2
        while not events.full() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert events.full()
        rescue.start()
        yield stream
        # The reader thread is gone, and so is the connection.
        assert not sessions[0]._background_receive_task.is_alive()
        assert server.finished.wait(RESCUE_SECONDS)
    finally:
        rescue.cancel()
        release.set()
        client.close()
        server.close()


# ValueError: also what Python raises for a generator that is already running.
@pytest.mark.parametrize(
    "error_type", [TimeoutError, RuntimeError, ValueError, SystemExit]
)
@pytest.mark.parametrize("path", PATHS)
def test_while_closing(
    path: str, error_type: type[BaseException], monkeypatch: pytest.MonkeyPatch
) -> None:
    error = error_type("the caller's own")

    def signal_now() -> None:
        signal.setitimer(signal.ITIMER_REAL, 0.05)
        time.sleep(0.2)

    with (
        _handler_raises(error),
        _open_with_full_queue(path, monkeypatch, signal_now) as stream,
    ):
        started = time.monotonic()
        raised: Optional[BaseException] = None
        try:
            stream.close()
        except BaseException as e:  # noqa: BLE001 - checked below
            raised = e
        assert time.monotonic() - started < RESCUE_SECONDS - 0.5, "close() hung"
        assert raised is error


@pytest.mark.parametrize("path", ["asr", "duplex"])
def test_while_closing_waits_for_a_write(
    path: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The first wait of a close: another thread's write that does not finish."""
    error = RuntimeError("the caller's own")
    with (
        _handler_raises(error),
        _open_with_full_queue(path, monkeypatch, lambda: None) as stream,
        stream._link._lock,  # as a write holds it
    ):
        signal.setitimer(signal.ITIMER_REAL, 0.1)
        started = time.monotonic()
        raised: Optional[BaseException] = None
        try:
            stream.close()
        except BaseException as e:  # noqa: BLE001 - checked below
            raised = e
        assert time.monotonic() - started < RESCUE_SECONDS - 0.5, "close() hung"
        assert raised is error


@pytest.mark.parametrize("path", PATHS)
def test_before_the_cleanup_has_started(
    path: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The handler raises before the reader thread is told to end: closing the
    connection then waits for a reader that must not wait for room."""
    error = RuntimeError("the caller's own")

    def interrupted(ws: Any) -> None:
        raise error

    with _open_with_full_queue(path, monkeypatch, lambda: None) as stream:
        monkeypatch.setattr(tts, "drain_reader", interrupted)
        monkeypatch.setattr(asr_realtime, "drain_reader", interrupted)
        started = time.monotonic()
        with pytest.raises(RuntimeError) as raised:
            stream.close()
        assert time.monotonic() - started < RESCUE_SECONDS - 0.5, "close() hung"
        assert raised.value is error


@pytest.mark.parametrize("path", ["asr", "duplex"])
def test_just_before_the_cleanup_the_threads_still_end(
    path: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The handler raises before the session's own cleanup is even called."""

    def interrupted(link: Any, ws: Any) -> None:
        raise RuntimeError("the caller's own")

    before = set(threading.enumerate())
    audio = (b"\x00" * 100,)
    with _open_with_full_queue(path, monkeypatch, lambda: None, audio) as stream:
        monkeypatch.setattr(type(stream._link), "end", interrupted)
        with contextlib.suppress(RuntimeError):
            stream.close()
    deadline = time.monotonic() + RESCUE_SECONDS
    while left := [
        t
        for t in threading.enumerate()
        if t not in before and t.name.startswith("fishaudio-")
    ]:
        assert time.monotonic() < deadline, left
        time.sleep(0.01)


@pytest.mark.parametrize("path", PATHS)
def test_a_deadline_while_closing_does_not_replace_ctrl_c(
    path: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ctrl-C in the caller's own loop body closes the stream on its way out."""
    fired = threading.Event()

    def signal_now() -> None:
        signal.setitimer(signal.ITIMER_REAL, 0.05)
        time.sleep(0.2)
        fired.set()

    with (
        _handler_raises(TimeoutError("a deadline")),
        _open_with_full_queue(path, monkeypatch, signal_now) as stream,
    ):
        with pytest.raises(KeyboardInterrupt), contextlib.closing(stream):
            raise KeyboardInterrupt
        assert fired.wait(1)


@pytest.mark.parametrize("path", ["asr", "duplex"])
def test_a_deadline_while_a_write_is_blocked_does_not_replace_ctrl_c(
    path: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    with (
        _handler_raises(TimeoutError("a deadline")),
        _open_with_full_queue(path, monkeypatch, lambda: None) as stream,
        stream._link._lock,  # as a write holds it
    ):
        signal.setitimer(signal.ITIMER_REAL, 0.1)
        with pytest.raises(KeyboardInterrupt), contextlib.closing(stream):
            raise KeyboardInterrupt


@pytest.mark.parametrize("path", ["asr", "duplex"])
@pytest.mark.parametrize("last", [[b""], []], ids=["yields", "returns"])
def test_nothing_is_read_or_sent_once_the_session_closes(
    path: str, last: list[bytes], monkeypatch: pytest.MonkeyPatch
) -> None:
    """No signal here: the cleanup runs on a thread of its own, and the source
    may wake up, or the caller send, before that thread has started."""
    wake = threading.Event()
    read_again = threading.Event()
    refused: list[Exception] = []
    run_cleanup = asr_realtime.run_cleanup

    def late_cleanup(cleanup: Any) -> None:
        wake.set()
        read_again.wait(0.2)
        try:
            stream.finalize() if path == "asr" else stream.reply_text("r", "Hi")
        except WebSocketError as e:
            refused.append(e)
        run_cleanup(cleanup)

    def source() -> Iterator[bytes]:
        wake.wait(RESCUE_SECONDS)
        for chunk in last:
            yield chunk
            read_again.set()

    def script(conn: Connection) -> None:
        conn.recv()
        conn.send(STARTED[path])
        conn.wait_gone()

    monkeypatch.setattr(asr_realtime, "run_cleanup", late_cleanup)
    server = RealtimeServer(script)
    try:
        with FishAudio(api_key="test-key", base_url=server.url) as client:
            stream = _open(client, path, source())
            next(stream)
            stream.close()
        connection = server.stop()
    finally:
        wake.set()
        server.close()
    assert not read_again.is_set()
    assert len(refused) == 1
    assert len(connection.received) == 1  # the start message
    assert connection.close_code == 1000
