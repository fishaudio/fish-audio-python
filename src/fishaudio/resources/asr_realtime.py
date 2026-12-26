"""Realtime speech-to-text sessions over WebSocket."""

from __future__ import annotations

import asyncio
import contextlib
import functools
import inspect
import logging
import queue
import threading
import time
import warnings
import weakref
from collections.abc import (  # noqa: TC003 - runtime, for typing.get_type_hints
    AsyncIterable,
    Coroutine,
    Generator,
    Iterable,
    Iterator,
)
from contextlib import AbstractAsyncContextManager, AbstractContextManager
from typing import (
    Any,
    Callable,
    Generic,
    NoReturn,
    Optional,
    TypeVar,
    Union,
)

import httpx
import ormsgpack
from httpx_ws import (
    AsyncWebSocketSession,
    HTTPXWSException,
    WebSocketDisconnect,
    WebSocketInvalidTypeReceived,
    WebSocketNetworkError,
    WebSocketSession,
)
from typing_extensions import Self  # noqa: TC002 - runtime, for typing.get_type_hints
from wsproto.utilities import LocalProtocolError

from fishaudio.core._ws_utils import drain_reader, interrupt_writes
from fishaudio.core.client_wrapper import _handshake_response, _session_error
from fishaudio.core.websocket_options import MESSAGE_TOO_BIG, disconnect_message
from fishaudio.exceptions import (
    ASRRealtimeError,
    WebSocketConnectionError,
    WebSocketError,
)
from fishaudio.resources.realtime import (
    AsyncTTSAudioStream,
    TTSAudioStream,
    _connection_lost,
    _keep,
)
from fishaudio.types.asr_realtime import (
    ASRAgentSpeakingEvent,
    ASRCommittedEvent,
    ASRConfiguredEvent,
    ASRConfigureEvent,
    ASRContext,
    ASRContextAddEvent,
    ASRContextItem,
    ASRDraftEvent,
    ASREagerEndOfTurnEvent,
    ASREotProbEvent,
    ASRErrorEvent,
    ASRFinalizeEvent,
    ASRKeepaliveEvent,
    ASRProgressEvent,
    ASRRealtimeConfig,
    ASRRealtimeControl,
    ASRRealtimeEvent,
    ASRResults,
    ASRSessionDoneEvent,
    ASRSessionStartedEvent,
    ASRSpeechStartEvent,
    ASRTurnDetection,
    ASRTurnResumedEvent,
    ASRUserBackchannelEvent,
    ASRUserTurnTakenEvent,
    ASRVadEvent,
)
from fishaudio.types.shared import _stacklevel_outside_package

logger = logging.getLogger(__name__)

REALTIME_PATH = "/v1/asr/realtime"

# Events the async session may hold for a consumer that reads slowly. When it is
# full the session stops reading from the socket, so the server sees backpressure
# instead of the SDK buffering without limit.
_EVENT_QUEUE_SIZE = 256

# How often a blocked receive wakes up to check that the audio sender is alive.
_POLL_SECONDS = 0.25
# Once the sender has failed, only messages that already arrived are read.
_DRAIN_SECONDS = 0.05
# How long the async session waits for the cancelled audio sender, and with it
# the audio stream's own cleanup, before it closes the connection anyway.
_SENDER_CLEANUP_SECONDS = 1.0
# How long closing waits for a write to the socket. A write does not finish while
# the server is not reading; after this the connection is cut instead.
_CLOSE_WRITE_SECONDS = 0.5

_EVENT_TYPES: dict[str, type[ASRRealtimeEvent]] = {
    "session_started": ASRSessionStartedEvent,
    "speech_start": ASRSpeechStartEvent,
    "user_turn_taken": ASRUserTurnTakenEvent,
    "draft": ASRDraftEvent,
    "eager_end_of_turn": ASREagerEndOfTurnEvent,
    "turn_resumed": ASRTurnResumedEvent,
    "user_backchannel": ASRUserBackchannelEvent,
    "committed": ASRCommittedEvent,
    "vad": ASRVadEvent,
    "eot_prob": ASREotProbEvent,
    "configured": ASRConfiguredEvent,
    "progress": ASRProgressEvent,
    "error": ASRErrorEvent,
    "session_done": ASRSessionDoneEvent,
}

_AUDIO_DONE = ormsgpack.packb({"type": "audio_done"})

# The event type of a realtime session, for the stream classes shared with
# the Duplex client.
_EventT = TypeVar("_EventT")
_T = TypeVar("_T")


def encode_config(config: ASRRealtimeConfig) -> bytes:
    """Pack the ``config`` message that opens a session."""
    return ormsgpack.packb(
        {
            "type": "config",
            "audio": {
                "format": "pcm_s16le",
                "sample_rate": config.sample_rate,
                "channels": 1,
            },
            **config.model_dump(exclude_none=True, exclude={"sample_rate"}),
        }
    )


def encode_message(item: Union[bytes, ASRRealtimeControl]) -> bytes:
    """Pack an audio chunk or a control message for the wire."""
    if isinstance(item, (bytes, bytearray, memoryview)):
        # MessagePack bin: the server drops audio sent as a string or an array.
        return ormsgpack.packb({"type": "audio", "data": bytes(item)})
    return ormsgpack.packb(item.model_dump(exclude_none=True))


def decode_event(message: bytes) -> Optional[ASRRealtimeEvent]:
    """Parse a server message. Returns None for message types this SDK does not know."""
    data = ormsgpack.unpackb(message)
    event_type = _EVENT_TYPES.get(data.get("type")) if isinstance(data, dict) else None
    return event_type.model_validate(data) if event_type else None


def _headers_of(response: Optional[httpx.Response]) -> httpx.Headers:
    return httpx.Headers(response.headers if response is not None else None)


def _receive_failure(
    error: HTTPXWSException, handshake: Optional[httpx.Response]
) -> WebSocketError:
    """The SDK's error when reading the next message fails (not a close)."""
    if isinstance(error, WebSocketInvalidTypeReceived):
        # The connection is not lost: the server sent a text frame.
        failure = WebSocketError(
            "WebSocket stream failed: the server sent a text message where an "
            "event was expected"
        )
    else:
        failure = WebSocketConnectionError("WebSocket connection lost")
    return _session_error(failure, handshake)


class _Protocol:
    """Turns server messages and closes into events or exceptions (sync and async)."""

    def __init__(self) -> None:
        self._last_error: Optional[ASRErrorEvent] = None
        # The accepted handshake: its trace id goes on the errors built here.
        self.handshake: Optional[httpx.Response] = None

    def on_message(self, message: bytes) -> Optional[ASRRealtimeEvent]:
        event = decode_event(message)
        if event is None:
            return None
        if not isinstance(event, ASRErrorEvent):
            self._last_error = None
            return event
        if not event.recoverable:
            raise _session_error(
                ASRRealtimeError(
                    event.message,
                    error_type=event.error_type,
                    code=event.code,
                    request_id=event.request_id,
                ),
                self.handshake,
            )
        # server_restarting is recoverable but is followed by close 1012.
        self._last_error = event
        return event

    def on_close(self, disconnect: WebSocketDisconnect) -> NoReturn:
        """Raise for a close the session reads before session_done. The normal end
        is session_done (read loops stop there), so any close before it, even
        1000, means the transcript may be incomplete."""
        code, reason = disconnect.code, disconnect.reason
        if code == 1000:
            raise _session_error(
                ASRRealtimeError(
                    "WebSocket closed before session_done (code 1000"
                    + (f": {reason})" if reason else ")")
                    + ": the transcript may be incomplete",
                    close_code=code,
                ),
                self.handshake,
            ) from disconnect
        error = self._last_error
        if code == MESSAGE_TOO_BIG and error is None:
            # A server error event, if one came, says more than the close
            # reason; without one, say which side refused a message.
            raise _session_error(
                ASRRealtimeError(disconnect_message(code, reason), close_code=code),
                self.handshake,
            ) from disconnect
        raise _session_error(
            ASRRealtimeError(
                (error.message if error else reason) or "WebSocket closed unexpectedly",
                error_type=error.error_type if error else None,
                code=error.code if error else None,
                request_id=error.request_id if error else None,
                close_code=code,
            ),
            self.handshake,
        ) from disconnect


def _configure_event(
    turn_detection: Optional[ASRTurnDetection],
    results: Optional[ASRResults],
    terms: Optional[list[str]],
    language_hints: Optional[list[str]],
) -> ASRConfigureEvent:
    return ASRConfigureEvent(
        turn_detection=turn_detection,
        results=results,
        context=ASRContext(terms=terms) if terms is not None else None,
        language_hints=language_hints,
    )


_NOT_OPEN = "Realtime session is not open"
_CLOSING = "Failed to send: WebSocket is closing"


# Synchronous


class _Link:
    """The open connection, shared by the audio sender thread and control methods."""

    def __init__(self) -> None:
        self._ws: Optional[WebSocketSession] = None
        self._lock = threading.Lock()
        self.closed = False
        # Set by close() from any thread; the read loop stops at its next check.
        self.stop_requested = False
        self.handshake: Optional[httpx.Response] = None  # once connected

    @property
    def headers(self) -> httpx.Headers:
        """The handshake response's headers (empty before it)."""
        return _headers_of(self.handshake)

    def open(self, ws: WebSocketSession) -> None:
        with self._lock:
            self._ws = ws

    def close(self) -> None:
        """End the link. Does not wait for a write that is blocked."""
        self.closed = True  # the sender stops at its next chunk
        ws = self._ws
        if not self._lock.acquire(timeout=_CLOSE_WRITE_SECONDS):
            # A send holds the lock across a socket write that is not finishing.
            # Cut the connection so that it fails; nothing else can be sent
            # before it does, the close frame included.
            interrupt_writes(ws)
            if not self._lock.acquire(timeout=_CLOSE_WRITE_SECONDS):
                self._ws = None
                return
        self._ws = None
        self._lock.release()

    def send(self, data: bytes) -> None:
        with self._lock:
            if self._ws is None:
                raise _session_error(WebSocketError(_NOT_OPEN), self.handshake)
            try:
                self._ws.send_bytes(data)
            except HTTPXWSException as e:
                raise _session_error(
                    WebSocketConnectionError("Failed to send: WebSocket closed"),
                    self.handshake,
                ) from e


def _write(link: _Link, message: bytes) -> bool:
    """Send; False when the connection is already closing. The refused write
    only stops the sender: the close decides the outcome, as on TTS."""
    try:
        link.send(message)
    except LocalProtocolError:
        return False
    return True


async def _awrite(link: _AsyncLink, message: bytes) -> bool:
    """``_write`` for the async client."""
    try:
        await link.send(message)
    except LocalProtocolError:
        return False
    return True


def _send_audio(
    link: _Link,
    audio_stream: Iterable[Union[bytes, ASRRealtimeControl]],
    failure: list[BaseException],
) -> None:
    try:
        for item in audio_stream:
            if link.closed:  # the session is over: stop at the next chunk
                return
            if item and not _write(link, encode_message(item)):
                return
        _write(link, _AUDIO_DONE)
    except BaseException as e:  # noqa: BLE001 - re-raised to the consumer
        if not link.closed:  # otherwise the consumer left: nobody to tell
            failure.append(e)
    finally:
        # Closed here, by the thread that runs it: a generator cannot be closed
        # from another thread while it is executing.
        _stop_audio_stream(audio_stream)


def _stop_audio_stream(audio_stream: Iterable[object]) -> None:
    """Tell an audio stream the session no longer reads it: a native
    generator, or a TTS audio stream (the SDK's own); another iterable stays
    the caller's."""
    if inspect.isgenerator(audio_stream) or isinstance(audio_stream, TTSAudioStream):
        try:
            audio_stream.close()
        except Exception:
            logger.debug("Closing the audio stream failed", exc_info=True)


# An earlier name of transcribe-stream-1 that the API still takes.
_STREAM_1_LEGACY_NAME = "transcribe-1-pro-realtime"


def _warn_if_other_model(asked: Optional[str], started: ASRSessionStartedEvent) -> None:
    """Emit a UserWarning when another model than ``asked`` serves the session.

    The API does not refuse a model name it does not know: it serves the
    session with transcribe-stream-1 and bills it as such, so a misspelled
    name would otherwise go unnoticed. The legacy name of transcribe-stream-1
    is served by it on purpose. ``asked`` is None when the stream was built
    without a model; nothing is compared then.
    """
    served = (started.config or {}).get("model")
    if asked is None or not isinstance(served, str) or served == asked:
        return
    if asked == _STREAM_1_LEGACY_NAME and served == "transcribe-stream-1":
        return
    warnings.warn(
        f"The realtime speech-to-text session was asked for model {asked!r} "
        f"and is served by {served!r}: the API serves a model name it does "
        "not know with transcribe-stream-1. Check the spelling of the model "
        "argument.",
        UserWarning,
        stacklevel=_stacklevel_outside_package(),
    )


def _iter_session(
    link: _Link,
    connect: Callable[[], AbstractContextManager[WebSocketSession]],
    config: bytes,
    audio_stream: Iterable[Union[bytes, ASRRealtimeControl]],
    model: Optional[str] = None,
) -> Generator[ASRRealtimeEvent, None, None]:
    try:
        yield from _run_session_sync(link, connect, config, audio_stream, model)
    except Exception:
        if link.stop_requested:
            # The caller stopped the session (close(), possibly from another
            # thread): whatever ended it meanwhile is no error.
            return
        raise


def _run_session_sync(
    link: _Link,
    connect: Callable[[], AbstractContextManager[WebSocketSession]],
    config: bytes,
    audio_stream: Iterable[Union[bytes, ASRRealtimeControl]],
    model: Optional[str] = None,
) -> Generator[ASRRealtimeEvent, None, None]:
    protocol = _Protocol()
    failure: list[BaseException] = []
    sender: Optional[threading.Thread] = None
    done: Optional[ASRSessionDoneEvent] = None
    drain_until: Optional[float] = None
    with connect() as ws:
        link.handshake = protocol.handshake = _handshake_response(ws)
        try:
            try:
                ws.send_bytes(config)
            except LocalProtocolError:
                pass  # the server is already closing: its close decides
            except HTTPXWSException as e:
                raise _session_error(
                    WebSocketConnectionError("WebSocket connection lost"),
                    link.handshake,
                ) from e
            while done is None:
                if link.stop_requested:  # close() from another thread
                    return
                if failure and drain_until is None:
                    # One deadline for the whole drain: events that keep
                    # arriving must not postpone the audio stream's error.
                    drain_until = time.monotonic() + _DRAIN_SECONDS
                if drain_until is not None and time.monotonic() >= drain_until:
                    raise failure[0]
                try:
                    message = ws.receive_bytes(
                        timeout=_POLL_SECONDS
                        if drain_until is None
                        else max(drain_until - time.monotonic(), 0.001)
                    )
                except (queue.Empty, TimeoutError):  # httpx-ws < 0.8 / >= 0.8
                    continue
                except WebSocketDisconnect as e:
                    if failure and e.code == 1000:
                        # A failed audio stream says more than a normal close.
                        raise failure[0] from None
                    protocol.on_close(e)
                except HTTPXWSException as e:
                    raise _receive_failure(e, link.handshake) from e

                event = protocol.on_message(message)
                if event is None:
                    continue
                if isinstance(event, ASRSessionDoneEvent):
                    done = event
                    continue
                if link.stop_requested:
                    return
                if isinstance(event, ASRSessionStartedEvent) and sender is None:
                    _warn_if_other_model(model, event)
                    link.open(ws)
                    sender = threading.Thread(
                        target=_send_audio,
                        args=(link, audio_stream, failure),
                        name="fishaudio-asr-realtime-sender",
                        daemon=True,
                    )
                    sender.start()
                yield event
        finally:
            link.close()
            # Stop httpx-ws's reader thread before the socket is closed so it
            # cannot read from a reused fd belonging to the next connection.
            drain_reader(ws)
    # The connection is closed before the last event is handed out, so a
    # caller that stops at session_done does not leave it open.
    if done is not None and not link.stop_requested:
        yield done


class _SyncSessionStream(Generic[_EventT]):
    """The caller's side of a sync realtime session: iteration, and a close()
    that works from any thread. ``events`` runs the session; it must not
    reference this object, so that the session ends when the stream is
    garbage collected."""

    def __init__(self, link: _Link, events: Generator[_EventT, None, None]) -> None:
        self._link = link
        # Held while the session runs on a reader's thread, so close() from
        # another thread never runs the generator at the same time.
        self._lock = threading.RLock()
        self._events = events

    @property
    def headers(self) -> httpx.Headers:
        """Headers of the handshake response, for example ``x-fish-trace-id``.

        Empty until the connection opens on the first iteration; still
        readable after the session has ended or failed.
        """
        return self._link.headers

    def __iter__(self) -> Iterator[_EventT]:
        return self

    def __next__(self) -> _EventT:
        if not self._lock.acquire(blocking=False):
            if not self._link.stop_requested:
                # Another thread is reading: refuse, as for any generator.
                raise ValueError("generator already executing")
            self._lock.acquire()  # close() is ending the session: wait for it
        try:
            event = next(self._events)
        finally:
            self._lock.release()
        if self._link.stop_requested:
            # close() came while this read ran, so it left the session to this
            # thread: close it here, and deliver nothing more. close() sets the
            # request before it tries the lock, so it is never missed.
            self.close()
            raise StopIteration
        return event

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def close(self) -> None:
        """Close the connection. Safe to call more than once, and from any thread.

        Called while another thread is waiting for an event, it returns at once;
        that loop ends without an error at its next check (within a quarter
        second, or once a handshake or write in progress finishes) and closes
        the connection itself.
        """
        self._link.stop_requested = True
        if not self._lock.acquire(blocking=False):
            return  # a read is running: it sees the request and closes
        try:
            self._events.close()
        except ValueError:
            # close() called from inside a read on the same thread (a hook):
            # that read sees the request at its next check.
            pass
        finally:
            self._lock.release()


class ASRRealtimeStream(_SyncSessionStream[ASRRealtimeEvent]):
    """A realtime speech-to-text session (sync).

    Iterate it for the server's events. The connection opens on the first
    iteration and closes when the session ends, when an error is raised, or when
    you leave the loop early. Use it as a context manager (or call ``close()``)
    if you keep a reference to it after leaving the loop.

    The audio stream is read on a background thread. When the session ends
    before the audio does, that thread stops as soon as the audio stream yields
    its next chunk, and closes the stream if it is a generator. The SDK cannot
    interrupt an audio stream that is blocked waiting for audio (for example a
    microphone read with no timeout): make your audio source end, or yield
    regularly, so the thread can exit.

    Closing does not wait for a server that has stopped reading: a write that
    is still pending after half a second is interrupted by cutting the
    connection, without a close frame.

    Read the events from one thread at a time. ``close()`` can be called from
    any thread, for example a timer that enforces a deadline: a loop running
    in another thread then ends without an error, within a quarter second
    (or once a handshake or write in progress finishes), and the events that
    arrived after the call are not delivered. Once ``close()`` has been
    called, the loop ends without an error, whatever ends the session.

    The control methods send a message at the current position in the audio
    stream; they can be called from any thread once ``session_started`` has
    been received.
    """

    def __init__(
        self,
        connect: Callable[[], AbstractContextManager[WebSocketSession]],
        config: ASRRealtimeConfig,
        audio_stream: Iterable[Union[bytes, ASRRealtimeControl]],
        *,
        model: Optional[str] = None,
    ):
        link = _Link()
        super().__init__(
            link,
            _iter_session(link, connect, encode_config(config), audio_stream, model),
        )

    def __iter__(self) -> Iterator[ASRRealtimeEvent]:
        return self

    def __next__(self) -> ASRRealtimeEvent:
        return super().__next__()

    def send(self, message: ASRRealtimeControl) -> None:
        """Send a control message.

        Raises:
            WebSocketError: If the session is not open (not started yet, or closed)
        """
        try:
            self._link.send(encode_message(message))
        except LocalProtocolError as e:  # the connection is already closing
            raise _session_error(WebSocketError(_CLOSING), self._link.handshake) from e

    def finalize(self) -> None:
        """Commit the current turn now (push-to-talk: the button was released)."""
        self.send(ASRFinalizeEvent())

    def agent_speaking(self, speaking: bool) -> None:
        """Tell the server that your voice agent started or stopped speaking."""
        self.send(ASRAgentSpeakingEvent(speaking=speaking))

    def add_context(
        self, items: list[ASRContextItem], *, reset_history: bool = False
    ) -> None:
        """Add conversation context, typically each line your agent speaks."""
        self.send(ASRContextAddEvent(items=items, reset_history=reset_history))

    def configure(
        self,
        *,
        turn_detection: Optional[ASRTurnDetection] = None,
        results: Optional[ASRResults] = None,
        terms: Optional[list[str]] = None,
        language_hints: Optional[list[str]] = None,
    ) -> None:
        """Change settings during the session. The server answers with a configured event.

        ``language_hints`` (``transcribe-stream-2`` only) sets the language you
        expect from now on, such as ``["en"]``; ``[]`` clears it. It applies to
        turns that open after the configured event, whose config shows the hint
        in effect ("ja-JP" comes back as "ja"). An invalid hint gets ok False,
        and the previous hint stays.

        ``results.verbatim`` is set when the session starts: changing it here has
        no effect on the output and may be rejected.
        """
        self.send(_configure_event(turn_detection, results, terms, language_hints))

    def keepalive(self) -> None:
        """Keep an idle session open. Rarely needed: WebSocket pings count as activity."""
        self.send(ASRKeepaliveEvent())


# Asynchronous


async def _to_the_end(step: Union[Coroutine[Any, Any, _T], asyncio.Task[_T]]) -> _T:
    """Await ``step``, but cancelling the wait does not cancel the step.

    For writes. AnyIO encrypts a TLS record first and writes it after yielding
    to the event loop. A cancel in between loses the record, the peer can
    decrypt nothing after it, and the session is over (AnyIO 4.16 reports the
    stream broken instead). A task's ``cancel()`` ignores AnyIO's shielded
    scopes, so the step runs in a task of its own. Closing the connection ends
    a write the server does not read.
    """
    task = asyncio.ensure_future(step)
    _keep(task)
    await asyncio.wait({task})
    return task.result()


async def _in_turn(
    lock: asyncio.Lock, step: Callable[[], Coroutine[Any, Any, _T]]
) -> _T:
    """Run ``step`` with the lock held, in the order of the calls. A call that
    is cancelled before or while it waits for its turn does nothing; once its
    turn has begun, the step runs to the end and only then is the lock released."""
    # A cancel or a timeout that is already due lands here. Taking a free lock
    # does not give way to the event loop, so it would come after the send.
    await asyncio.sleep(0)
    await lock.acquire()
    task = asyncio.ensure_future(step())
    # Not in the task: one cancelled before its first step (asyncio.run() ends
    # by cancelling every task) runs none of its code, and would keep the lock.
    task.add_done_callback(lambda _: lock.release())
    return await _to_the_end(task)


def _current_task() -> asyncio.Task[Any]:
    task = asyncio.current_task()
    assert task is not None
    return task


class _AsyncLink:
    """The open connection, shared by the audio sender task and control methods."""

    def __init__(self) -> None:
        self._ws: Optional[AsyncWebSocketSession] = None
        self._lock: Optional[asyncio.Lock] = None  # made in the session's loop
        self._sender: Optional[asyncio.Task[None]] = None  # while the link is open
        self.handshake: Optional[httpx.Response] = None  # once connected
        self.state = "connecting"  # then "connected", then "closing"
        # The task that has taken the audio source: it alone closes it. Set in that
        # task's first step, as one cancelled before it never runs. A weak
        # reference: a failed task holds its error, and that the caller's frames.
        self.source_owner: Optional[weakref.ref[asyncio.Task[Any]]] = None
        self.stop_requested = False

    @property
    def headers(self) -> httpx.Headers:
        """The handshake response's headers (empty before it)."""
        return _headers_of(self.handshake)

    def open(self, ws: AsyncWebSocketSession, sender: asyncio.Task[None]) -> None:
        self._lock = asyncio.Lock()
        self._ws = ws
        self._sender = sender

    def close(self) -> None:
        """No more messages, and the sender is told, in one step and once. If it
        found the link closed first, it would begin to clean up the source, and
        its cancel would cut that short."""
        self._ws = None
        sender, self._sender = self._sender, None
        if sender is not None:
            # RuntimeError: the event loop is already closed
            with contextlib.suppress(RuntimeError):
                sender.cancel()

    def stop(self) -> None:
        """The session is to end: no message is begun from here on."""
        self.stop_requested = True
        self.close()

    def take_source(self) -> None:
        self.source_owner = weakref.ref(_current_task())

    async def start(self, ws: AsyncWebSocketSession, data: bytes) -> None:
        """Send the session's first message, which comes before ``open()``."""

        async def write() -> None:
            if self.stop_requested:  # its cancel was lost, or is on its way
                raise WebSocketNetworkError()
            await ws.send_bytes(data)

        await _to_the_end(write())

    async def send(self, data: bytes) -> None:
        ws, lock = self._ws, self._lock
        if ws is None or lock is None:
            raise _session_error(WebSocketError(_NOT_OPEN), self.handshake)

        async def write() -> None:
            if self._ws is None:  # the session ended before this call's turn
                raise WebSocketNetworkError()
            await ws.send_bytes(data)

        try:
            await _in_turn(lock, write)
        except HTTPXWSException as e:
            raise _session_error(
                WebSocketConnectionError("Failed to send: WebSocket closed"),
                self.handshake,
            ) from e


async def _asend_audio(
    link: _AsyncLink, audio_stream: AsyncIterable[Union[bytes, ASRRealtimeControl]]
) -> None:
    link.take_source()
    collected = False
    try:
        async for item in audio_stream:
            if item and not await _awrite(link, encode_message(item)):
                return
        await _awrite(link, _AUDIO_DONE)
    except GeneratorExit:
        collected = True  # its loop is closed: nothing can be awaited
        raise
    finally:
        # A cancelled task leaves an async generator suspended at its yield;
        # close it now rather than whenever the event loop finalizes it.
        if not collected:
            await _astop_audio_stream(audio_stream)


async def _astop_audio_stream(audio_stream: AsyncIterable[object]) -> None:
    """``_stop_audio_stream`` for an async audio stream."""
    if inspect.isasyncgen(audio_stream) or isinstance(
        audio_stream, AsyncTTSAudioStream
    ):  # a native async generator, or a TTS audio stream (the SDK's own)
        try:
            await audio_stream.aclose()
        except Exception:
            logger.debug("Closing the audio stream failed", exc_info=True)


def _retrieve_exception(task: asyncio.Task[Any]) -> None:
    if not task.cancelled():
        task.exception()  # mark it as retrieved: nobody else will look


def _failure(
    task: Optional[asyncio.Task[None]], handshake: Optional[httpx.Response]
) -> Optional[BaseException]:
    """Why the audio sender stopped early, if it did: the audio stream's own
    exception as it was raised, or the SDK's error for a cancel."""
    if task is None or not task.done():
        return None
    if task.cancelled():
        # Not our doing (cleanup cancels it only after the receive loop has ended):
        # the audio stream awaited something that was cancelled.
        return _session_error(
            WebSocketError("Audio stream was cancelled before the session ended"),
            handshake,
        )
    return task.exception()


async def _run_session(
    link: _AsyncLink,
    events: asyncio.Queue[ASRRealtimeEvent],
    connect: Callable[[], AbstractAsyncContextManager[AsyncWebSocketSession]],
    config: bytes,
    audio_stream: AsyncIterable[Union[bytes, ASRRealtimeControl]],
) -> Optional[BaseException]:
    """Run one session from connect to close, inside a single task, and return
    the error that ended it.

    httpx-ws keeps an anyio task group open for the lifetime of the connection,
    and a task group must be exited by the task that entered it. An async
    generator cannot promise that: when the consumer leaves ``async for`` early,
    asyncio finalizes the generator from a different task. So the connection
    lives in this task, and ``_supervise`` tells it when to stop.
    """
    protocol = _Protocol()
    sender: Optional[asyncio.Task[None]] = None
    error: Optional[BaseException] = None
    collected = False
    try:
        async with connect() as ws:
            link.state = "connected"
            link.handshake = protocol.handshake = _handshake_response(ws)
            try:
                try:
                    await link.start(ws, config)
                except LocalProtocolError:
                    pass  # the server is already closing: its close decides
                except HTTPXWSException as e:
                    raise _session_error(
                        WebSocketConnectionError("WebSocket connection lost"),
                        link.handshake,
                    ) from e
                drain_until: Optional[float] = None
                while not link.stop_requested:
                    failure = _failure(sender, link.handshake)
                    if failure and drain_until is None:
                        # One deadline for the whole drain: events that keep
                        # arriving must not postpone the audio stream's error.
                        drain_until = time.monotonic() + _DRAIN_SECONDS
                    if (
                        failure is not None
                        and drain_until is not None
                        and time.monotonic() >= drain_until
                    ):
                        raise failure
                    try:
                        message = await ws.receive_bytes(
                            timeout=_POLL_SECONDS
                            if drain_until is None
                            else max(drain_until - time.monotonic(), 0.001)
                        )
                    except TimeoutError:
                        continue
                    except WebSocketDisconnect as e:
                        failure = _failure(sender, link.handshake)
                        if failure is not None and e.code == 1000:
                            # A failed audio stream says more than a normal close.
                            raise failure from None
                        protocol.on_close(e)
                    except HTTPXWSException as e:
                        raise _receive_failure(e, link.handshake) from e
                    if link.stop_requested:  # the message came with the cancel
                        break

                    event = protocol.on_message(message)
                    if event is None:
                        continue
                    if isinstance(event, ASRSessionStartedEvent) and sender is None:
                        sender = asyncio.create_task(_asend_audio(link, audio_stream))
                        link.open(ws, sender)
                    await events.put(event)  # waits while the consumer is behind
                    if isinstance(event, ASRSessionDoneEvent):
                        break
            except Exception as e:  # noqa: BLE001 - re-raised to the consumer
                # Leave the connection block without an exception: newer httpx-ws
                # wraps one that crosses it in an ExceptionGroup.
                error = e
            except GeneratorExit:
                collected = True  # its loop is closed: nothing can be awaited
                raise
            finally:
                link.state = "closing"
                link.close()
                if not collected:
                    # The end of asyncio.run() can cancel this task during the cleanup
                    # below. The bounded close must still run: without it, leaving the
                    # block closes the connection with no time limit.
                    cancelled: Optional[asyncio.CancelledError] = None
                    if sender is not None:
                        # Bounded: an audio stream whose cleanup never finishes must
                        # not keep the connection open and the consumer waiting.
                        try:
                            await asyncio.wait(
                                {sender}, timeout=_SENDER_CLEANUP_SECONDS
                            )
                        except asyncio.CancelledError as e:
                            cancelled = e
                        sender.add_done_callback(_retrieve_exception)
                    # The close frame is a write like any other: it does not finish
                    # while the server is not reading, or while a control message
                    # sent from another task is stuck in the same way. Bound it here;
                    # leaving the block then closes the transport without the frame.
                    try:
                        await asyncio.wait_for(ws.close(), _CLOSE_WRITE_SECONDS)
                    except asyncio.CancelledError as e:
                        cancelled = cancelled or e
                    except Exception:  # includes the timeout
                        logger.debug("Close frame was not sent", exc_info=True)
                    if cancelled is not None:
                        raise cancelled  # the original: AnyIO tells its own cancels by it
    except Exception as e:  # noqa: BLE001 - re-raised to the consumer
        if error is None and link.handshake is not None:
            # Left the open connection: httpx-ws's own background task failed
            # (a keepalive ping whose write failed is an ExceptionGroup). The
            # connection is gone, as on realtime text to speech.
            error = _session_error(_connection_lost(e), link.handshake)
        error = error or e  # keep the session's own error over one from closing
    return error


async def _settle(
    link: _AsyncLink, task: asyncio.Task[Any], seconds: Optional[float] = None
) -> None:
    """Wait for ``task`` for ``seconds``, or without a limit until it ends or the
    session is to stop. A cancel is not raised: it becomes ``stop_requested``."""
    until = None if seconds is None else time.monotonic() + seconds
    while not task.done():
        left = None if until is None else until - time.monotonic()
        if left is not None and left <= 0:
            return
        try:
            await asyncio.wait({task}, timeout=left)
        except asyncio.CancelledError:
            # The state only. This may be the end of asyncio.run(), where the sender
            # has a cancel of its own: the connection task closes the link.
            link.stop_requested = True
            if until is None:
                return


async def _supervise(
    link: _AsyncLink,
    session: Callable[[], Coroutine[Any, Any, Optional[BaseException]]],
    source: Optional[AsyncIterable[object]],
) -> Optional[BaseException]:
    """Run the session in a task of its own and return the error that ended it.
    ``source`` is closed here if the session ends before a sender takes it.

    A stop is a state, not an exception: ``link.stop_requested``, set at once by
    ``aclose()``, and in ``_settle`` for a cancel from anywhere else. A cancel only
    wakes a task up. It lands in whichever ``await`` is running: AnyIO (seen with
    4.4 and 4.11) can take it for its own while it connects, and a cleanup that
    began after it never gets it. So only this task passes a stop on to the
    connection, and it reads the state from then on.
    """
    connection = asyncio.ensure_future(session())
    connection.add_done_callback(_retrieve_exception)
    await _settle(link, connection)
    told = False
    while not connection.done():
        # While it connects a cancel can be lost, so repeat it. Later one is enough:
        # the receive loop reads the state as well, and when it is closing already,
        # a cancel only ends its waits, which have time limits of their own.
        if link.state == "connecting" or not told:
            connection.cancel()
            told = True
        await _settle(link, connection, _POLL_SECONDS)

    async def close_source(source: AsyncIterable[object]) -> None:
        link.take_source()
        await _astop_audio_stream(source)

    # Again if it was cancelled before its first step: the source is still ours.
    while source is not None and link.source_owner is None:
        cleanup = asyncio.ensure_future(close_source(source))
        cleanup.add_done_callback(_retrieve_exception)
        await _settle(link, cleanup, _SENDER_CLEANUP_SECONDS)
        # Out of time. Nobody asked to stop: let it finish by itself. Read the
        # state only now, so that it does not matter when the stop came.
        if link.stop_requested and cleanup.cancel():
            await _settle(link, cleanup, _POLL_SECONDS)

    if link.stop_requested or connection.cancelled():
        raise asyncio.CancelledError
    # Only a BaseException is raised by the session. Return it too: a SystemExit
    # has left the event loop once already.
    error = connection.exception()
    return error if error is not None else connection.result()


class _Events(asyncio.Queue[_EventT]):
    """The events of a session, and the signal its one reader waits for: a new
    event, or the end. The reader takes an event only when it hands it out, so a
    cancelled read has nothing to give back."""

    def __init__(self, maxsize: int) -> None:
        super().__init__(maxsize)
        self.changed = asyncio.Event()

    def put_nowait(self, item: _EventT) -> None:  # put() ends here too
        super().put_nowait(item)
        self.changed.set()


class _AsyncSessionStream(Generic[_EventT]):
    """The caller's side of an async realtime session: iteration from one task,
    and aclose(). ``_session`` returns what runs the session: it puts the events
    in the queue and returns the error that ended it, or None. It must not
    reference this object, so that the task is cancelled, and the connection
    closed, when the stream is garbage collected."""

    # The error when the session task ended without saying how.
    _UNFINISHED = "Realtime session stopped before session_done"
    # An audio source to close even if the session ends before it is read.
    _source: Optional[AsyncIterable[object]] = None

    def __init__(self, link: Any) -> None:
        self._link = link
        # From the first read until the end is known here. Then let go: the queue
        # holds events nobody will read, and the task the error, with its frames.
        self._events: Optional[_Events[_EventT]] = None
        self._task: Optional[asyncio.Task[Optional[BaseException]]] = None
        self._reading = False
        self._finished = False
        self._closed_by_caller = False

    def _session(
        self, events: asyncio.Queue[_EventT]
    ) -> Callable[[], Coroutine[Any, Any, Optional[BaseException]]]:
        raise NotImplementedError

    async def _on_event(self, event: _EventT) -> None:
        """Called with each event before it is handed out, in the reader's task."""

    @property
    def headers(self) -> httpx.Headers:
        """Headers of the handshake response, for example ``x-fish-trace-id``.

        Empty until the connection opens on the first iteration; still
        readable after the session has ended or failed.
        """
        return self._link.headers

    def __aiter__(self) -> Self:
        return self

    async def __anext__(self) -> _EventT:
        if self._finished:
            raise StopAsyncIteration
        if self._events is None:
            events = self._events = _Events[_EventT](_EVENT_QUEUE_SIZE)
            self._task = asyncio.create_task(
                _supervise(self._link, self._session(events), self._source)
            )
            self._task.add_done_callback(lambda _: events.changed.set())
        if self._reading:
            # Events have one order and one reader. Two reads waiting together
            # would be handed the same event, so refuse the second, as Python
            # does for a generator that is already running.
            raise RuntimeError(
                "Another read of this stream is already waiting for an event"
            )
        self._reading = True
        try:
            item = await self._next_item()
        finally:
            self._reading = False
        if self._closed_by_caller:
            # aclose() while waiting: the caller's stop wins over whatever the
            # session did meanwhile, as in the sync stream.
            self._finished = True
            raise StopAsyncIteration
        if item is None:
            self._finished = True
            task, self._task, self._events = self._task, None, None
            assert task is not None
            if task.cancelled():
                # Never a quiet end, which would mean success.
                raise _session_error(
                    WebSocketError(self._UNFINISHED), self._link.handshake
                )
            error = task.result()
            if isinstance(error, StopAsyncIteration):
                # From the audio stream: it must not end the loop as if the
                # session had completed.
                raise RuntimeError("Audio stream raised StopAsyncIteration") from error
            if error is not None:
                raise error
            raise StopAsyncIteration
        await self._on_event(item)
        return item

    async def _next_item(self) -> Optional[_EventT]:
        """The next event, or None once the session's task is done and the queue is
        empty, or the caller has closed the stream. The task's result says how the
        session ended. Waits only while more can come: what is left of an ended
        session can be read from another event loop, and with no time left."""
        events, task = self._events, self._task
        assert events is not None and task is not None
        while events.empty():
            if task.done() or self._closed_by_caller:
                return None
            events.changed.clear()
            await events.changed.wait()
        return events.get_nowait()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        """Close the connection. Safe to call more than once."""
        self._finished = True
        self._closed_by_caller = True
        self._link.stop()
        events, self._events = self._events, None
        task = self._task
        # One that has ended may be of another event loop, which cannot be awaited.
        if task is not None and not task.done():
            task.cancel()
            if events is not None:
                events.changed.set()  # a waiting read ends now
            owner = self._link.source_owner
            if owner is not None and owner() is asyncio.current_task():
                return  # called by the audio source: the end waits for it
            await asyncio.wait({task})
        self._task = None

    def __del__(self) -> None:
        task = getattr(self, "_task", None)
        if task is not None and not task.done():
            self._link.stop()
            # RuntimeError: the event loop is already closed
            with contextlib.suppress(RuntimeError):
                task.cancel()


class AsyncASRRealtimeStream(_AsyncSessionStream[ASRRealtimeEvent]):
    """A realtime speech-to-text session (async).

    Iterate it with ``async for`` for the server's events. The connection opens
    on the first iteration and closes when the session ends, when an error is
    raised, or when you leave the loop early. Use it as an async context manager
    (or call ``aclose()``) if you keep a reference to it after leaving the loop.

    Closing cancels the task that reads the audio stream and closes the stream
    if it is an async generator. Up to 256 events are buffered for a consumer
    that reads slowly; beyond that the session stops reading from the server
    until the consumer catches up.

    Cancelling a call that sends, or a timeout around it, does not take back a
    message it has begun to send. A call still waiting for its turn sends nothing.

    Read the events from one task at a time: a read started while another is
    waiting raises ``RuntimeError``. A read that was cancelled (for example by
    ``asyncio.wait_for``) loses nothing; just read again.

    The control methods send a message at the current position in the audio
    stream; they can be awaited once ``session_started`` has been received.

    Keep reading: when you stop, the SDK buffers a few hundred events and then
    stops reading from the connection, which also stops it answering keepalive
    pings. A consumer that stays stalled past the keepalive timeout (20 s by
    default, see ``ws_options``) while events keep arriving loses the connection.
    """

    def __init__(
        self,
        connect: Callable[[], AbstractAsyncContextManager[AsyncWebSocketSession]],
        config: ASRRealtimeConfig,
        audio_stream: AsyncIterable[Union[bytes, ASRRealtimeControl]],
        *,
        model: Optional[str] = None,
    ):
        super().__init__(_AsyncLink())
        self._model = model
        self._model_checked = False
        self._connect = connect
        self._config = encode_config(config)
        self._audio_stream = audio_stream

    def _session(
        self, events: asyncio.Queue[ASRRealtimeEvent]
    ) -> Callable[[], Coroutine[Any, Any, Optional[BaseException]]]:
        return functools.partial(
            _run_session,
            self._link,
            events,
            self._connect,
            self._config,
            self._audio_stream,
        )

    def __aiter__(self) -> AsyncASRRealtimeStream:
        return self

    async def __anext__(self) -> ASRRealtimeEvent:
        return await super().__anext__()

    async def _on_event(self, event: ASRRealtimeEvent) -> None:
        if isinstance(event, ASRSessionStartedEvent) and not self._model_checked:
            # Here, not in the session task, so the warning points at the
            # caller's loop.
            self._model_checked = True
            try:
                _warn_if_other_model(self._model, event)
            except BaseException:
                # Warnings turned into errors: the read fails, so the session
                # must not go on sending audio behind it.
                await self.aclose()
                raise

    async def send(self, message: ASRRealtimeControl) -> None:
        """Send a control message.

        Raises:
            WebSocketError: If the session is not open (not started yet, or closed)
        """
        try:
            await self._link.send(encode_message(message))
        except LocalProtocolError as e:  # the connection is already closing
            raise _session_error(WebSocketError(_CLOSING), self._link.handshake) from e

    async def finalize(self) -> None:
        """Commit the current turn now (push-to-talk: the button was released)."""
        await self.send(ASRFinalizeEvent())

    async def agent_speaking(self, speaking: bool) -> None:
        """Tell the server that your voice agent started or stopped speaking."""
        await self.send(ASRAgentSpeakingEvent(speaking=speaking))

    async def add_context(
        self, items: list[ASRContextItem], *, reset_history: bool = False
    ) -> None:
        """Add conversation context, typically each line your agent speaks."""
        await self.send(ASRContextAddEvent(items=items, reset_history=reset_history))

    async def configure(
        self,
        *,
        turn_detection: Optional[ASRTurnDetection] = None,
        results: Optional[ASRResults] = None,
        terms: Optional[list[str]] = None,
        language_hints: Optional[list[str]] = None,
    ) -> None:
        """Change settings during the session. The server answers with a configured event.

        ``language_hints`` (``transcribe-stream-2`` only) sets the language you
        expect from now on, such as ``["en"]``; ``[]`` clears it. It applies to
        turns that open after the configured event, whose config shows the hint
        in effect ("ja-JP" comes back as "ja"). An invalid hint gets ok False,
        and the previous hint stays.

        ``results.verbatim`` is set when the session starts: changing it here has
        no effect on the output and may be rejected.
        """
        await self.send(
            _configure_event(turn_detection, results, terms, language_hints)
        )

    async def keepalive(self) -> None:
        """Keep an idle session open. Rarely needed: WebSocket pings count as activity."""
        await self.send(ASRKeepaliveEvent())
