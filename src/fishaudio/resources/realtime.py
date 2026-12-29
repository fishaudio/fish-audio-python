"""Real-time text-to-speech sessions over WebSocket (``tts.stream_websocket``).

How a session ends is decided in one place: ``record()``. Whatever sees the
end first (the server's ``finish`` or ``error``, the connection breaking, the
text source failing, the caller stopping) records it there, at the moment it
sees it, and that first outcome is what the caller gets. Anything that goes
wrong afterwards, while closing, is logged and never raised.

One thing is not an end by itself: a write that fails. Audio may have arrived
that the caller has not read yet, and the reader may know the reason, so the
write is only noted (``_write_failed``). The receiver then reads what is there,
hands out the audio, and records the error.
"""

from __future__ import annotations

import asyncio
import collections
import contextlib
import inspect
import logging
import queue
import re
import threading
import warnings
from collections.abc import (
    AsyncGenerator,
    AsyncIterable,
    AsyncIterator,
    Generator,
    Iterable,
    Iterator,
)
from contextlib import AbstractAsyncContextManager, AbstractContextManager
from typing import TYPE_CHECKING, Any, Callable, Optional, Union

import ormsgpack
from httpx_ws import (
    AsyncWebSocketSession,
    HTTPXWSException,
    WebSocketDisconnect,
    WebSocketInvalidTypeReceived,
    WebSocketNetworkError,
    WebSocketSession,
)
from pydantic import ValidationError
from pydantic_core import InitErrorDetails, PydanticCustomError

from fishaudio.core._ws_utils import is_poll_timeout
from fishaudio.core.client_wrapper import _handshake_response, _session_error
from fishaudio.core.websocket_options import disconnect_message
from fishaudio.exceptions import (
    FishAudioError,
    WebSocketConnectionError,
    WebSocketError,
    _also_catchable_as,
)
from fishaudio.types import CloseEvent, FlushEvent, TextEvent

if TYPE_CHECKING:
    import httpx

logger = logging.getLogger(__name__)

TextItem = Union[str, TextEvent, FlushEvent]

# How long closing waits for the sender to stop, which includes the text
# source's own cleanup when the stream ends early (same value as realtime ASR).
_SENDER_STOP_SECONDS = 1.0
# How long closing waits for the close frame to be written. A write does not
# finish while the server is not reading (same value as realtime ASR).
_CLOSE_FRAME_SECONDS = 0.5
# How long the caller waits, once the stream has ended, for the closing above.
_CALLER_WAIT_SECONDS = _SENDER_STOP_SECONDS + _CLOSE_FRAME_SECONDS
# How often the sync stream wakes up to check whether the text source failed.
_POLL_SECONDS = 0.25

_CLOSE_MESSAGE = ormsgpack.packb(CloseEvent().model_dump())
_FLUSH_MESSAGE = ormsgpack.packb(FlushEvent().model_dump())

# Automatic flush. The server keeps the last sentence it has received until
# more text, a flush or the end of the stream arrives, so a reply that pauses
# after a sentence (a voice agent that says "One moment." and calls a tool)
# would be silent for the whole pause. When the text sent since the last flush
# ends a sentence and the text source then gives nothing for this long, the
# SDK sends one flush. Not after a period that follows a digit ("3." may be
# the start of "3.5"); an abbreviation such as "Dr." before a pause does count
# as the end of a sentence. The rule is the same in the
# three SDKs: docs/dev/realtime/tts-text-buffering.md.
AUTO_FLUSH_DEFAULT = True
_AUTO_FLUSH_SECONDS = 0.3
_SENTENCE_END = re.compile(
    r"(?:[!?\u2026\u3002\uff01\uff1f]|(?<!\d)[.\uff0e])"
    r"[\"'\u201d\u2019)\]}\u300d\u300f\u300b]*\Z"
)
_SPACE = " \t\r\n"
_FINISHED = object()  # what _decode returns for the server's finish
_RUNNING_SESSION = object()  # a sync session's outcome until it has one


def _should_stop(data: dict[str, Any]) -> bool:
    """
    Check if WebSocket event signals stream should stop.

    Args:
        data: Unpacked WebSocket message data

    Returns:
        True if stream should stop, False otherwise
    """
    return data.get("event") == "finish" and data.get("reason") == "stop"


def _process_audio_event(data: dict[str, Any]) -> Optional[bytes]:
    """
    Process a WebSocket audio event.

    Args:
        data: Unpacked WebSocket message data

    Returns:
        Audio bytes if audio event, None for unknown events

    Raises:
        WebSocketError: If the server reports an error, either as an error
            event or as a finish event with any reason but "stop", or if the
            message lacks a field its event must have. Skipping that one would
            shorten the recording without an error, or wait for ever for a
            finish that has already come.
    """
    event = data.get("event") if isinstance(data, dict) else None
    if not isinstance(event, str) or not event:
        raise WebSocketError("The server sent a message without an event name")
    if event == "audio":
        audio = data.get("audio")
        if not isinstance(audio, bytes):
            raise WebSocketError("The server sent an audio event without audio")
        return audio
    if event == "error":
        # The server sends this when it rejects the start event (for example an
        # invalid language tag) and then sends nothing more, so waiting for a
        # finish event would block forever.
        raise WebSocketError(f"WebSocket stream failed: {data.get('error')}")
    if event == "finish" and data.get("reason") != "stop":
        if data.get("reason") == "error":
            raise WebSocketError("WebSocket stream ended with error")
        raise WebSocketError(
            f"WebSocket stream ended with an unknown reason: {data.get('reason')!r}"
        )
    return None  # An event this version does not know: the API may add some


def _decode(message: bytes) -> Any:
    """Audio bytes, _FINISHED, or None for events to skip. Raises the server's error."""
    data = ormsgpack.unpackb(message)
    audio = _process_audio_event(data)
    return _FINISHED if _should_stop(data) else audio


def _encode(item: TextItem) -> bytes:
    """Pack one item of the text source; raises for an item that cannot be sent."""
    if isinstance(item, (TextEvent, FlushEvent)):
        event = item
    else:
        try:
            event = TextEvent(text=item)
        except ValidationError as e:
            if [detail["type"] for detail in e.errors()] != ["string_type"]:
                raise  # bytes that are not UTF-8: pydantic says why
            raise _not_text(item) from None
    return ormsgpack.packb(event.model_dump())


def _not_text(item: Any) -> ValidationError:
    """pydantic's error for an item that is not text, with a message that says
    what to change: usually an LLM's chunk without text, passed on as None."""
    if item is None:
        error = PydanticCustomError(
            "string_type",
            "text_stream yielded None, but each item must be a str. LLM streams"
            " send None in chunks that carry no text: skip those before you"
            " yield, for example `if text: yield text`.",
        )
    else:
        error = PydanticCustomError(
            "string_type",
            "text_stream yielded {item_type}, but each item must be a str.",
            {"item_type": type(item).__name__},
        )
    detail = InitErrorDetails(type=error, loc=("text",), input=item)
    return ValidationError.from_exception_data("TextEvent", [detail])


def _refuse_finished(iterator: Any) -> None:
    """Raise for a generator that has already run to its end or been closed.

    It would end at once, and the server answers a stream without text with a
    normal finish: no audio and no error. The usual cause is a second call
    with the generator of a call that ended early, which closed it.

    A finished generator has no frame, on every Python version; one that has
    not started has, so a source that is merely empty passes.
    """
    if (inspect.isgenerator(iterator) and iterator.gi_frame is None) or (
        inspect.isasyncgen(iterator) and iterator.ag_frame is None
    ):
        raise RuntimeError(
            "text_stream is a generator that has already finished, so it has no"
            " text left to speak. A call closes its generator when it ends, also"
            " when it ends early: create a new generator for each call."
        )


class _AutoFlush:
    """Whether a pause now needs a flush: the text sent since the last flush ends a sentence."""

    def __init__(self) -> None:
        self._tail = ""

    def sent(self, item: TextItem) -> bool:
        """Note an item that was sent; True when a pause after it should flush."""
        if isinstance(item, FlushEvent):
            self._tail = ""
            return False
        text = item.text if isinstance(item, TextEvent) else item
        # Trailing spaces and line breaks are left out of the check ("3.   "
        # still ends in "3."), but one is kept so that text arriving later sees
        # the same separator however the source split it.
        text = self._tail + text
        stripped = text.rstrip(_SPACE)
        end = stripped[-32:]
        self._tail = end + " " if len(stripped) < len(text) else end
        return _SENTENCE_END.search(end) is not None

    def flushed(self) -> None:
        self._tail = ""


def _receive_failure(error: Exception) -> Exception:
    """The exception the caller gets when reading from the socket fails."""
    if isinstance(error, WebSocketDisconnect):
        # The connection closed before the server's finish event. A 1009 says
        # which side refused a message too large for it.
        failure = WebSocketError(disconnect_message(error.code, error.reason))
    elif isinstance(error, WebSocketInvalidTypeReceived):
        return error  # a text frame where audio was expected: as before
    else:
        return _connection_lost(error)
    failure.__cause__ = error
    return failure


def _start_failure(error: BaseException) -> Optional[WebSocketError]:
    """The SDK's error for a text source that fails to give its iterator, or
    None: the caller then gets its own exception, as for a failed pull.

    Two cannot be raised from the stream as they are: a CancelledError (it
    would look as if the caller's own task had been cancelled) and
    StopIteration / StopAsyncIteration (Python turns them into RuntimeError
    inside a generator).
    """
    if isinstance(error, asyncio.CancelledError):
        failure = WebSocketError("text_stream was cancelled")
    elif isinstance(error, (StopIteration, StopAsyncIteration)):
        failure = WebSocketError(
            f"text_stream raised {type(error).__name__} when asked for its iterator"
        )
    else:
        return None
    failure.__cause__ = error
    return failure


def _special(obj: Any, name: str) -> Any:
    """``obj.<name>`` as ``async for`` finds it: on the type, bound as a descriptor.

    So an instance attribute of that name is ignored, and a staticmethod or a
    property that returns the method works, as with ``async for`` itself.
    """
    for cls in type(obj).__mro__:
        if name in vars(cls):
            attribute = vars(cls)[name]
            bind = getattr(type(attribute), "__get__", None)
            return attribute if bind is None else bind(attribute, obj, type(obj))
    raise TypeError(
        f"'async for' requires an object with {name} method, got {type(obj).__name__}"
    )


def _has_special(obj: Any, name: str) -> bool:
    """Whether ``obj``'s type defines ``name``, as the ``for`` statements look it up."""
    return any(name in vars(cls) for cls in type(obj).__mro__)


def _is_one_item(text_stream: Any) -> bool:
    """A str is one text, not its characters; an event is one event, not its fields."""
    return isinstance(text_stream, (str, TextEvent, FlushEvent))


def sync_text_source(text_stream: Any) -> Iterable[TextItem]:
    """The text source of a sync stream, checked before connecting.

    Raises:
        TypeError: ``text_stream`` cannot be iterated with ``for``
    """
    if _is_one_item(text_stream):
        return (text_stream,)
    if _has_special(text_stream, "__iter__") or _has_special(
        text_stream, "__getitem__"
    ):
        return text_stream
    hint = (
        " It is an async iterable: use AsyncFishAudio for it."
        if _has_special(text_stream, "__aiter__")
        else ""
    )
    raise TypeError(
        "text_stream must be a str or an iterable of text, such as a list or a "
        f"generator; got {type(text_stream).__name__}.{hint}"
    )


async def _one_item(item: TextItem) -> AsyncIterator[TextItem]:
    yield item


def async_text_source(text_stream: Any) -> AsyncIterable[TextItem]:
    """The text source of an async stream, checked before connecting.

    A sync iterable is refused rather than read on the event loop, where a
    generator that waits for its next text would block every other task.

    Raises:
        TypeError: ``text_stream`` cannot be iterated with ``async for``
    """
    if _is_one_item(text_stream):
        return _one_item(text_stream)
    if _has_special(text_stream, "__aiter__"):
        return text_stream
    hint = (
        " It is a sync iterable: use FishAudio for it, or yield its items from an"
        " async generator."
        if _has_special(text_stream, "__iter__")
        else ""
    )
    raise TypeError(
        "text_stream must be a str or an async iterable of text, such as an async "
        f"generator; got {type(text_stream).__name__}.{hint}"
    )


def _connection_lost(error: BaseException) -> WebSocketConnectionError:
    """The exception the caller gets when the connection is gone.

    1.9.0 let httpx-ws's ``WebSocketNetworkError`` reach the caller. For that
    cause the error is also a ``WebSocketNetworkError`` (``_also_catchable_as``),
    so an ``except`` written for 1.9.0 still catches it.
    """
    failure = WebSocketConnectionError("WebSocket connection lost")
    network = _network_error(error)
    if network is not None:
        # COMPAT(1.9): `except WebSocketNetworkError` written for <= 1.9.x.
        failure = _also_catchable_as(failure, network)
    failure.__cause__ = error
    return failure


def _after_finish(
    session: Union[SyncTTSSession, AsyncTTSSession],
) -> Optional[Exception]:
    """How the server's finish ends the call: normally, unless a write had failed.
    Then the server did not get all the text, and the audio is not all of it."""
    if session._lost is None:
        return None
    return session._own_if_built(_connection_lost(session._lost))


def _source_failed(
    session: Union[SyncTTSSession, AsyncTTSSession], error: BaseException
) -> None:
    """The caller's text source raised: that ends the call, unless a write (an
    automatic flush) failed while the source was being read. Then the receiver
    ends it, after the audio that had arrived."""
    if session._lost is None:
        session.record(error)
    else:
        logger.debug("After a write had failed", exc_info=_exc_info(error))


def _network_error(error: BaseException) -> Optional[WebSocketNetworkError]:
    """``error`` if it is a ``WebSocketNetworkError``, or the first one inside
    an exception group: httpx-ws's background tasks (a keepalive ping whose
    write failed) leave the connection block as a group."""
    if isinstance(error, WebSocketNetworkError):
        return error
    for inner in getattr(error, "exceptions", ()):
        if isinstance(inner, BaseException):
            found = _network_error(inner)
            if found is not None:
                return found
    return None


def _rebuild_also_network_error(args: tuple[Any, ...]) -> WebSocketConnectionError:
    """COMPAT(1.9): unpickle an error pickled by 1.9.1, whose lost connection was a
    ``WebSocketError`` and a ``WebSocketNetworkError`` rebuilt by this name.
    It loads as what 1.10 raises for that: a ``WebSocketConnectionError``
    that is also a ``WebSocketNetworkError``."""
    return _also_catchable_as(WebSocketConnectionError(*args), WebSocketNetworkError())


# Asynchronous

# Tasks the SDK starts are held here until they end, so that one that outlives
# the wait for it (a text source whose cleanup takes longer, a close frame the
# server does not read) is neither destroyed while pending nor leaves an
# exception nobody retrieves.
_RUNNING: set[asyncio.Future[Any]] = set()


def _exc_info(error: BaseException) -> tuple[Any, BaseException, Any]:
    # As a tuple: logging drops an exception object that is falsy.
    return type(error), error, error.__traceback__


def _retrieve_exception(task: asyncio.Future[Any]) -> None:
    if not task.cancelled():
        error = task.exception()
        if error is not None:
            logger.debug("Background task failed", exc_info=_exc_info(error))


def _keep(task: asyncio.Future[Any]) -> None:
    _RUNNING.add(task)
    task.add_done_callback(_RUNNING.discard)
    task.add_done_callback(_retrieve_exception)


class AsyncTTSSession:
    """One text-to-speech session: connect, send the text, receive the audio.

    httpx-ws keeps an anyio task group open while the connection is open, and a
    task group must be left by the task that entered it. An async generator
    cannot promise that (Python finalizes an abandoned one from another task),
    so the connection lives in ``run()``, one task the SDK owns. The caller's
    generator only reads the audio and the outcome.
    """

    def __init__(
        self,
        connect: Callable[[], AbstractAsyncContextManager[AsyncWebSocketSession]],
        start: bytes,
        text_stream: AsyncIterable[TextItem],
        auto_flush: bool = AUTO_FLUSH_DEFAULT,
    ) -> None:
        self._connect = connect
        self._start = start
        self._text_stream = text_stream
        self._auto_flush = _AutoFlush() if auto_flush else None
        # A flush the SDK sends after a pause is written by a task of its own
        # while the sender waits for text: writes take turns.
        self._write_lock = asyncio.Lock()
        self._flush_timer: Optional[asyncio.TimerHandle] = None
        self._flush_task: Optional[asyncio.Future[None]] = None
        self._pause = 0  # counts the items pulled; a flush is for one pause only
        # At most one chunk waits here, as before. The receiver waits for room
        # *before* it reads, so a chunk it has read is never held anywhere else
        # and cannot be lost when the stream ends.
        self._audio: collections.deque[bytes] = collections.deque()
        self._room = asyncio.Event()
        self._wake = asyncio.Event()
        self._outcome: asyncio.Future[Optional[BaseException]] = (
            asyncio.get_running_loop().create_future()
        )
        self._owner: Optional[asyncio.Future[None]] = None
        self._receiver: Optional[asyncio.Task[None]] = None
        self._sender: Optional[asyncio.Task[None]] = None
        self._connected = False
        self._tasks_stopped = False
        self._stopping_sender = False  # set before the SDK cancels the sender
        self._stop_requested = False  # the caller closed the stream (stop())
        self._sender_closing = False  # the sender is closing the text source
        self._handshake: Optional[httpx.Response] = None  # once accepted
        self._lost: Optional[Exception] = None  # the read or write that failed
        self._reading = False  # the receiver waits for a message
        self._grace: Optional[asyncio.TimerHandle] = None  # see _expect_arrived

    def _own(self, error: FishAudioError) -> Exception:
        """An error the SDK built for this session: with its trace id. Every one
        passes here, and no exception of the caller's does, so the legacy
        package overrides this to raise its own class."""
        return _session_error(error, self._handshake)

    def _own_if_built(self, error: Exception) -> Exception:
        """``_own`` for the SDK's errors; another (httpx-ws's) as it is."""
        return self._own(error) if isinstance(error, FishAudioError) else error

    def _closes_generator(self) -> bool:
        """Whether the sender closes the caller's native generator when it
        stops. The legacy package leaves it open after a lost connection."""
        return True

    @property
    def _over(self) -> bool:
        """Nothing more is pulled or sent: the call has ended, or a write failed
        and the receiver is about to end it."""
        return self._outcome.done() or self._lost is not None

    def record(self, error: Optional[BaseException]) -> None:
        """Record how the session ends: None for a normal end. The first one wins.

        ``error`` is recorded as it is: the SDK's own errors are given the
        trace id where they are built (``_own``), and an exception of the
        caller's text source is never written to.
        """
        if self._outcome.done():
            if error is not None and not isinstance(error, asyncio.CancelledError):
                logger.debug("After the stream had ended", exc_info=_exc_info(error))
            return
        self._outcome.set_result(error)
        self._wake.set()

    def stop(self) -> None:
        """The caller closed the stream: end now; nothing more is handed out."""
        self._stop_requested = True
        self.record(None)
        self._wake.set()

    async def next_audio(self) -> Optional[bytes]:
        """The next audio chunk; None at the end; raises the recorded error."""
        while True:
            if self._stop_requested:  # the caller's stop wins
                return None
            # Audio read before the outcome is handed out first.
            if self._audio:
                chunk = self._audio.popleft()
                self._room.set()
                return chunk
            if self._outcome.done():
                error = self._outcome.result()
                if error is None:
                    return None
                raise error
            self._wake.clear()
            await self._wake.wait()

    def start(self) -> None:
        """Start the task that owns the connection.

        The task copies the caller's context, so a tracing span reaches the
        handshake as before.
        """
        self._owner = asyncio.ensure_future(self.run())
        _keep(self._owner)

    async def aclose(self) -> None:
        """Stop, if nothing else has ended the session, and wait for the close (bounded).

        Whatever is still closing after the wait goes on in the background.
        """
        self.record(None)
        if self._owner is None:
            return
        if not self._connected:
            # Still connecting (or not started): the handshake is abandoned
            # instead of finishing after the caller has gone. The owner is
            # inside the connect here, so the cancel lands there.
            self._owner.cancel()
        await asyncio.wait({self._owner}, timeout=_CALLER_WAIT_SECONDS)

    async def run(self) -> None:
        """Owns the connection, from connect to close."""
        try:
            async with self._connect() as ws:
                self._connected = True
                self._handshake = _handshake_response(ws)
                try:
                    if not self._outcome.done():  # the caller may have left already
                        self._receiver = self._spawn(self._receive(ws))
                        self._sender = self._spawn(self._send(ws))
                        await asyncio.wait({self._outcome})
                finally:
                    await self._close(ws)
        except BaseException as e:
            if self._connected:
                # Anything that leaves the connection block, a failure of
                # httpx-ws's own background task included, means the
                # connection is gone.
                self.record(self._own(_connection_lost(e)))
            else:
                self.record(e)  # refused or failed to connect: as before
            if isinstance(e, asyncio.CancelledError):
                raise
        finally:
            self._stop_tasks()
            if not self._outcome.done():
                self.record(
                    self._own(WebSocketError("WebSocket session ended unexpectedly"))
                )

    def _spawn(self, work: Any) -> asyncio.Task[None]:
        task = asyncio.create_task(work)
        _keep(task)
        task.add_done_callback(self._worker_ended)
        return task

    def _worker_ended(self, task: asyncio.Future[None]) -> None:
        # Each worker records what it sees; this catches one that ends for a
        # reason nobody recorded, so the caller is never left waiting.
        if task.cancelled():
            if task is self._sender and self._stopping_sender:
                return  # the SDK stopped it
            if task is self._receiver and self._tasks_stopped:
                return  # the SDK stopped it
            # Not the SDK's cancel, and one _send() could not record: the text
            # source cancelled the task it runs in during its own cleanup.
            if task is self._sender:
                self.record(self._own(WebSocketError("text_stream was cancelled")))
            else:
                self.record(
                    self._own(WebSocketError("WebSocket session ended unexpectedly"))
                )
            return
        if task is self._sender and task.exception() is None:
            return  # the sender is done after the stop message: normal
        if not self._outcome.done():
            error = self._own(WebSocketError("WebSocket session ended unexpectedly"))
            error.__cause__ = task.exception()
            self.record(error)

    def _stop_tasks(self) -> None:
        """Cancel the receiver and a pending pull, once. Does not wait."""
        if self._tasks_stopped:
            return
        self._tasks_stopped = True
        self._cancel_flush()
        self._cancel_grace()
        if self._flush_task is not None:
            self._flush_task.cancel()  # a flush waiting for its write
        if self._receiver is not None:
            self._receiver.cancel()
        if self._sender is not None and not self._sender_closing:
            # A pending pull or write is interrupted. A text source that is
            # already closing itself is left to finish, and is never
            # cancelled a second time.
            self._stopping_sender = True
            self._sender.cancel()

    async def _close(self, ws: AsyncWebSocketSession) -> None:
        self._stop_tasks()
        if self._sender is not None:
            await asyncio.wait({self._sender}, timeout=_SENDER_STOP_SECONDS)
        # Bounded: the close frame is a write and does not finish while the
        # server is not reading. close() marks the connection as closing before
        # it writes, so httpx-ws's own close when the block is left only shuts
        # the stream instead of trying the frame again.
        closing = asyncio.ensure_future(ws.close())
        _keep(closing)
        await asyncio.wait({closing}, timeout=_CLOSE_FRAME_SECONDS)

    async def _receive(self, ws: AsyncWebSocketSession) -> None:
        while not self._outcome.done():
            while self._audio:  # room first, then read
                self._room.clear()
                await self._room.wait()
            try:
                self._reading = True
                self._expect_arrived()
                message = await ws.receive_bytes()
            except Exception as e:  # noqa: BLE001 - recorded as the outcome
                self._lost = e
                self.record(self._own_if_built(_receive_failure(e)))
                return
            finally:
                self._reading = False
                self._cancel_grace()
            # From here to the end of the loop nothing awaits: what was read
            # is recorded or queued before anything else can run.
            try:
                audio = _decode(message)
            except WebSocketError as e:  # the server's error event
                self.record(self._own(e))
                return
            except Exception as e:  # noqa: BLE001 - undecodable data: as it is
                self.record(e)
                return
            if audio is _FINISHED:
                self.record(_after_finish(self))
                return
            if audio is not None and not self._outcome.done():
                self._audio.append(audio)
                self._wake.set()

    def _write_failed(self, error: Exception) -> None:
        """Note it: the receiver ends the call (see the top of this file)."""
        if self._outcome.done():
            self.record(self._own(_connection_lost(error)))  # logged
        elif self._lost is None:
            self._lost = error
            self._expect_arrived()

    def _expect_arrived(self) -> None:
        """After a failed write only what has already arrived can be read. A read
        that then waits gets nothing more: end it after a moment, in which
        httpx-ws can still give its reason. A timer, because a read that times
        out by itself can lose a message (AnyIO)."""
        if self._lost is not None and self._reading and self._grace is None:
            self._grace = asyncio.get_running_loop().call_later(
                _POLL_SECONDS,
                lambda error: self.record(self._own(_connection_lost(error))),
                self._lost,
            )

    def _cancel_grace(self) -> None:
        if self._grace is not None:
            self._grace.cancel()
            self._grace = None

    async def _send(self, ws: AsyncWebSocketSession) -> None:
        iterator: Optional[AsyncIterator[TextItem]] = None
        try:
            if not await self._write(ws, self._start):
                return
            if self._outcome.done():  # rejected meanwhile: leave the source alone
                return
            try:
                iterator = _special(self._text_stream, "__aiter__")()
                _refuse_finished(iterator)
            except Exception as e:  # noqa: BLE001 - the text source's own error
                failure = _start_failure(e)
                self.record(e if failure is None else self._own(failure))
                return
            while not self._over:  # no new pull once the stream has ended
                try:
                    item = await _special(iterator, "__anext__")()
                except StopAsyncIteration:
                    self._cancel_flush()
                    await self._write(ws, _CLOSE_MESSAGE)
                    return
                except Exception as e:  # noqa: BLE001 - the text source's own error
                    _source_failed(self, e)
                    return
                finally:
                    self._cancel_flush()
                if self._over:  # pulled while the stream ended: dropped
                    return
                try:
                    message = _encode(item)
                except Exception as e:  # noqa: BLE001 - recorded as the outcome
                    self.record(e)
                    return
                if not await self._write(ws, message):
                    return
                if self._auto_flush is not None and self._auto_flush.sent(item):
                    self._flush_timer = asyncio.get_running_loop().call_later(
                        _AUTO_FLUSH_SECONDS, self._flush_after_pause, ws, self._pause
                    )
        except asyncio.CancelledError as e:
            if self._stopping_sender:
                raise  # the SDK stopped it
            # The text source cancelled something it awaited, or the task it
            # runs in (then the cancel can land in a write). Recorded now, not
            # after the source's cleanup below: CancelledError raised to the
            # caller would look as if the caller's own task had been cancelled.
            error = self._own(WebSocketError("text_stream was cancelled"))
            error.__cause__ = e
            self.record(error)
        finally:
            self._cancel_flush()
            self._sender_closing = True
            # Closed here, by the task that pulled from it.
            # Only a native async generator: another iterable stays the caller's.
            if inspect.isasyncgen(iterator) and self._closes_generator():
                try:
                    await iterator.aclose()
                except Exception:
                    logger.debug("Closing the text stream failed", exc_info=True)

    def _cancel_flush(self) -> None:
        """A new item, the end of the text or of the stream: no flush for the last pause."""
        self._pause += 1
        if self._flush_timer is not None:
            self._flush_timer.cancel()
            self._flush_timer = None

    def _flush_after_pause(self, ws: AsyncWebSocketSession, pause: int) -> None:
        self._flush_timer = None
        self._flush_task = asyncio.ensure_future(self._flush(ws, pause))
        _keep(self._flush_task)

    async def _flush(self, ws: AsyncWebSocketSession, pause: int) -> None:
        async with self._write_lock:
            # Checked once it is this write's turn: text pulled meanwhile
            # means the pause is over, and the flush would split it.
            if pause != self._pause or self._outcome.done() or self._auto_flush is None:
                return
            self._auto_flush.flushed()  # once per pause
            await self._write_now(ws, _FLUSH_MESSAGE)

    async def _write(self, ws: AsyncWebSocketSession, data: bytes) -> bool:
        async with self._write_lock:
            # Checked again once it is this write's turn: the stream may have
            # ended while an automatic flush held the lock.
            if self._over:
                return False
            return await self._write_now(ws, data)

    async def _write_now(self, ws: AsyncWebSocketSession, data: bytes) -> bool:
        try:
            await ws.send_bytes(data)
        except Exception as e:  # noqa: BLE001 - recorded by the receiver
            self._write_failed(e)
            return False
        return True


# Synchronous


class SyncTTSSession:
    """The sync stream: the caller's thread reads, an executor thread sends.

    A sync generator is closed in the thread that closes it, so the connection
    can stay in the caller's generator. The receive loop polls so that a text
    source that fails while the server is silent is noticed.

    Order between the two threads: the outcome is whichever is recorded first.
    Audio the caller's thread has read is always handed out before it.
    """

    def __init__(
        self,
        start: bytes,
        text_stream: Iterable[TextItem],
        auto_flush: bool = AUTO_FLUSH_DEFAULT,
    ) -> None:
        self._start = start
        self._text_stream = text_stream
        # Reentrant: close() from a signal handler on the reading thread can
        # come while record() holds it.
        self._lock = threading.RLock()
        self._auto_flush = _AutoFlush() if auto_flush else None
        # A flush the SDK sends after a pause is written from a timer thread
        # while the sender thread waits for text: writes take turns.
        self._write_lock = threading.Lock()
        # Guards the two fields below. The sender takes only this one, so it
        # never waits for a blocked flush write to note a new item or a failure.
        self._flush_lock = threading.Lock()
        self._flush_timer: Optional[threading.Timer] = None
        self._pause = 0  # counts the items pulled; a flush is for one pause only
        # One value, so the reader can never see the end without its error.
        self._outcome: Any = _RUNNING_SESSION
        self._handshake: Optional[httpx.Response] = None  # once accepted
        self._stop_requested = False  # the caller closed the stream (stop())
        self._lost: Optional[Exception] = None  # the read or write that failed

    def connected(self, ws: WebSocketSession) -> None:
        """Called once the handshake is accepted, before anything is sent."""
        self._handshake = _handshake_response(ws)

    def _own(self, error: FishAudioError) -> Exception:
        """An error the SDK built for this session (see ``AsyncTTSSession._own``)."""
        return _session_error(error, self._handshake)

    def _own_if_built(self, error: Exception) -> Exception:
        """``_own`` for the SDK's errors; another (httpx-ws's) as it is."""
        return self._own(error) if isinstance(error, FishAudioError) else error

    def _closes_generator(self) -> bool:
        """Whether the sender closes the caller's native generator when it
        stops. The legacy package leaves it open after a lost connection."""
        return True

    @property
    def _ended(self) -> bool:
        return self._outcome is not _RUNNING_SESSION

    @property
    def _over(self) -> bool:
        """Nothing more is pulled or sent: the call has ended, or a write failed
        and the receiver is about to end it."""
        return self._ended or self._lost is not None

    def record(self, error: Optional[BaseException]) -> None:
        """Record how the session ends: None for a normal end. The first one wins.

        ``error`` is recorded as it is (see ``AsyncTTSSession.record``).
        """
        with self._lock:
            if self._outcome is _RUNNING_SESSION:
                self._outcome = error
                return
        if error is not None:
            logger.debug("After the stream had ended", exc_info=_exc_info(error))

    def stop(self) -> None:
        """The caller closed the stream, possibly from another thread.

        The reading loop ends at its next check (within ``_POLL_SECONDS``)
        without an error, and hands out nothing more.
        """
        self._stop_requested = True
        self.record(None)

    def receive(self, ws: WebSocketSession) -> Iterator[bytes]:
        while not self._ended:
            lost = self._lost  # before the read: it then gets its full time
            try:
                message = ws.receive_bytes(timeout=_POLL_SECONDS)
            except (queue.Empty, TimeoutError) as e:  # httpx-ws < 0.10 / 0.10
                if not is_poll_timeout(e):
                    raise  # the caller's own, from a signal handler
                if lost is None:
                    continue
                # A write failed, and all that had arrived has been read.
                self.record(self._own(_connection_lost(lost)))
                break
            except HTTPXWSException as e:  # any other: the caller's own, as above
                self._lost = e
                self.record(self._own_if_built(_receive_failure(e)))
                break
            try:
                audio = _decode(message)
            except WebSocketError as e:  # the server's error event
                self.record(self._own(e))
                break
            except Exception as e:  # noqa: BLE001 - undecodable data: as it is
                self.record(e)
                break
            if audio is _FINISHED:
                self.record(_after_finish(self))
                break
            if audio is not None:
                if self._stop_requested:
                    return  # the caller's stop wins
                yield audio  # read, so handed out even if the stream ended meanwhile
        if isinstance(self._outcome, BaseException) and not self._stop_requested:
            raise self._outcome

    def send(self, ws: WebSocketSession) -> None:
        """The sender thread."""
        iterator: Optional[Iterator[TextItem]] = None
        try:
            if not self._write(ws, self._start):
                return
            if self._ended:  # rejected meanwhile: leave the source alone
                return
            try:
                iterator = iter(self._text_stream)
                _refuse_finished(iterator)
            except BaseException as e:  # noqa: BLE001 - the text source's own error
                failure = _start_failure(e)
                self.record(e if failure is None else self._own(failure))
                return
            while not self._over:  # no new pull once the stream has ended
                try:
                    item = next(iterator)
                except StopIteration:
                    self._cancel_flush()
                    self._write(ws, _CLOSE_MESSAGE)
                    return
                finally:
                    self._cancel_flush()
                if self._over:  # pulled while the stream ended: dropped
                    return
                try:
                    message = _encode(item)
                except Exception as e:  # noqa: BLE001 - recorded as the outcome
                    self.record(e)
                    return
                if not self._write(ws, message):
                    return
                if self._auto_flush is not None and self._auto_flush.sent(item):
                    timer = threading.Timer(
                        _AUTO_FLUSH_SECONDS,
                        self._flush_after_pause,
                        (ws, self._pause),
                    )
                    timer.daemon = True
                    self._flush_timer = timer
                    timer.start()
        except BaseException as e:  # noqa: BLE001 - the text source's own error
            _source_failed(self, e)  # next() raised: the caller gets this object
        finally:
            self._cancel_flush()
            # Closed here: a generator cannot be closed from another thread
            # while it is running.
            # Only a native generator: another iterable stays the caller's.
            if inspect.isgenerator(iterator) and self._closes_generator():
                try:
                    iterator.close()
                except Exception:
                    logger.debug("Closing the text stream failed", exc_info=True)

    def _cancel_flush(self) -> None:
        """A new item, the end of the text or of the stream: no flush for the last pause."""
        with self._flush_lock:
            self._pause += 1
            timer, self._flush_timer = self._flush_timer, None
        if timer is not None:
            timer.cancel()

    def _flush_after_pause(self, ws: WebSocketSession, pause: int) -> None:
        """The timer thread."""
        with self._write_lock:
            with self._flush_lock:
                if pause != self._pause or self._ended or self._auto_flush is None:
                    return
                self._auto_flush.flushed()  # once per pause
            self._write_now(ws, _FLUSH_MESSAGE)

    def _write(self, ws: WebSocketSession, data: bytes) -> bool:
        with self._write_lock:
            # Checked again once it is this write's turn: the stream may have
            # ended while an automatic flush held the lock.
            if self._over:
                return False
            return self._write_now(ws, data)

    def _write_now(self, ws: WebSocketSession, data: bytes) -> bool:
        try:
            ws.send_bytes(data)
        except Exception as e:  # noqa: BLE001 - recorded by receive()
            self._write_failed(e)
            return False
        return True

    def _write_failed(self, error: Exception) -> None:
        """Note it: receive() ends the call (see the top of this file)."""
        with self._lock:
            if self._ended:
                self.record(self._own(_connection_lost(error)))  # logged
            elif self._lost is None:
                self._lost = error


class StopRequest:
    """``close()`` of a stream, passed to the session it runs.

    Set from any thread or task. A session made after the request ends at
    once; one made before is stopped by the request.
    """

    def __init__(self) -> None:
        self.requested = False
        self._session: Optional[Union[SyncTTSSession, AsyncTTSSession]] = None

    def attach(self, session: Union[SyncTTSSession, AsyncTTSSession]) -> None:
        self._session = session
        if self.requested:  # read after the write above: never both missed
            session.stop()

    def detach(self) -> None:
        """The session is over: a stream kept afterwards keeps nothing of it."""
        self._session = None

    def request(self) -> None:
        self.requested = True
        session = self._session  # read after the write above
        if session is not None:
            session.stop()


class TTSAudioStream(Generator[bytes, None, None]):
    """The audio of a realtime TTS session (sync), as returned by ``stream_websocket``.

    A generator, with one addition: ``close()`` can be called from any thread.
    """

    def __init__(self, run: Callable[[StopRequest], Generator[bytes, None, None]]):
        self._stop = StopRequest()
        # The generator must not reference this object: it is closed, and the
        # connection with it, as soon as the stream is garbage collected.
        self._audio = run(self._stop)
        # Held while a read runs, so close() from another thread never runs
        # the generator at the same time. Reentrant: a hook on the reading
        # thread that closes and reads again gets the end, not a deadlock.
        self._lock = threading.RLock()

    def _read(self, step: Callable[[], bytes]) -> bytes:
        if not self._lock.acquire(blocking=False):
            if not self._stop.requested:
                # Another thread is reading: refuse, as for any generator.
                raise ValueError("generator already executing")
            self._lock.acquire()  # close() is ending the session: wait for it
        try:
            if self._stop.requested:
                self._close_audio()
                raise StopIteration
            chunk = step()
        except Exception:
            if not self._stop.requested:
                raise
            chunk = None  # stopped by the caller: whatever ended it is no error
        finally:
            self._lock.release()
        if self._stop.requested:
            # close() came while this read ran and left the session to this
            # thread: close it here, and hand out nothing more.
            self.close()
            raise StopIteration
        assert chunk is not None
        return chunk

    def __next__(self) -> bytes:
        return self._read(lambda: next(self._audio))

    def send(self, value: None) -> bytes:
        return self._read(lambda: self._audio.send(value))

    def throw(self, *args: Any) -> bytes:  # type: ignore[override]
        if not self._lock.acquire(blocking=False):
            raise ValueError("generator already executing")
        try:
            return self._audio.throw(*args)
        finally:
            self._lock.release()
            if self._stop.requested:
                # close() came while this ran and left the session to this
                # thread (as for a read): close it, whatever throw() did.
                self.close()

    def _close_audio(self) -> None:
        try:
            self._audio.close()
        except ValueError:
            # Running: close() from inside a read on the same thread (a hook);
            # that read sees the request at its next check. Otherwise it is the
            # caller's own, from a signal handler.
            if inspect.getgeneratorstate(self._audio) != inspect.GEN_RUNNING:
                raise

    def close(self) -> None:
        """Stop the session and close the connection. Safe to call more than once,
        and from any thread.

        Called while another thread is waiting for audio, it returns at once;
        that loop stops waiting within a quarter second (or once a handshake in
        progress finishes), ends without an error and closes the connection
        itself. Audio that arrives after the call is not handed out.
        """
        self._stop.request()
        if not self._lock.acquire(blocking=False):
            return  # a read is running: it sees the request and closes
        try:
            self._close_audio()
        finally:
            self._lock.release()


class AsyncTTSAudioStream(AsyncGenerator[bytes, None]):
    """The audio of a realtime TTS session (async), as returned by ``stream_websocket``.

    An async generator, with one addition: ``aclose()`` can be awaited from
    another task, also while a read is waiting.
    """

    def __init__(self, run: Callable[[StopRequest], AsyncGenerator[bytes, None]]):
        self._stop = StopRequest()
        self._audio = run(self._stop)
        self._reading = False
        # Made on first use, in the running loop: set when a read ends, and
        # when the session's generator has been closed.
        self._read_done: Optional[asyncio.Event] = None
        self._closed: Optional[asyncio.Event] = None
        self._closing = False

    def _closed_event(self) -> asyncio.Event:
        if self._closed is None:
            self._closed = asyncio.Event()
        return self._closed

    def _enter(self, method: str) -> asyncio.Event:
        """Mark a call into the session's generator; aclose() waits for it."""
        if self._reading:
            # Another task is in it: refuse, as for any async generator.
            raise RuntimeError(f"{method}(): asynchronous generator is already running")
        self._reading = True
        if self._read_done is None:
            self._read_done = asyncio.Event()
        self._read_done.clear()
        return self._read_done

    def _leave(self, done: asyncio.Event) -> None:
        self._reading = False
        done.set()

    async def _read(self, step: Callable[[], Any]) -> bytes:
        if self._stop.requested:
            await self.aclose()  # waits for a read still ending, then closes
            raise StopAsyncIteration
        done = self._enter("anext")
        try:
            chunk = await step()
        except Exception:
            if not self._stop.requested:
                raise
            chunk = None  # stopped by the caller: whatever ended it is no error
        finally:
            self._leave(done)
        if self._stop.requested:
            # aclose() came while this read waited: close here, hand out
            # nothing more.
            await self._close_audio()
            raise StopAsyncIteration
        assert chunk is not None
        return chunk

    def __anext__(self) -> Any:
        return self._read(self._audio.__anext__)

    def asend(self, value: None) -> Any:
        return self._read(lambda: self._audio.asend(value))

    async def athrow(self, *args: Any) -> Any:  # type: ignore[override]
        done = self._enter("athrow")
        try:
            return await self._audio.athrow(*args)
        finally:
            self._leave(done)

    async def _close_audio(self) -> None:
        """Close the session's generator once; later callers wait for that close."""
        closed = self._closed_event()
        if self._closing:
            await closed.wait()
            return
        self._closing = True
        try:
            await self._audio.aclose()
        finally:
            closed.set()

    async def aclose(self) -> None:
        """Stop the session and close the connection. Safe to call more than once.

        Awaited from another task while a read is waiting, it ends that read
        without an error. It returns once the session has stopped and its
        connection has closed, or, when the server is not reading, after the
        same bounded wait (about 1.5 s) as leaving the loop: the close then
        finishes in the background.
        """
        self._stop.request()
        # A waiting read wakes, ends without an error and closes; this call
        # then finds the close done, or waits for it.
        while self._reading and self._read_done is not None:
            await self._read_done.wait()
        await self._close_audio()


@contextlib.contextmanager
def closing_after_outcome(
    connection: AbstractContextManager[WebSocketSession],
) -> Generator[WebSocketSession, None, None]:
    """Enter a sync connection; an error while leaving it never replaces the outcome.

    By the time the connection is left the stream has ended one way or
    another, so a failure while closing is logged instead.
    """
    ws = connection.__enter__()
    try:
        yield ws
    except BaseException as e:
        try:
            suppressed = connection.__exit__(type(e), e, e.__traceback__)
        except Exception:
            logger.debug("Closing the connection failed", exc_info=True)
            suppressed = False
        if not suppressed:
            raise  # the outcome, unchanged
    else:
        try:
            connection.__exit__(None, None, None)
        except Exception:
            logger.debug("Closing the connection failed", exc_info=True)


# Deprecated: public on 1.9.0, no longer used by the SDK. As on main, which
# names the message size limit on a 1009 close.


def _deprecated(name: str) -> None:
    warnings.warn(
        f"fishaudio.resources.realtime.{name} is deprecated and will be removed "
        "in a future major release; use tts.stream_websocket()",
        DeprecationWarning,
        stacklevel=3,
    )


def iter_websocket_audio(ws: Any) -> Iterator[bytes]:
    """
    Process WebSocket audio messages (sync). Deprecated.

    Receives messages from WebSocket, yields audio chunks, handles errors.
    Unknown events are ignored and iteration continues.

    Args:
        ws: WebSocket connection from httpx_ws.connect_ws

    Yields:
        Audio bytes

    Raises:
        WebSocketError: On disconnect or error finish event; a message larger
            than ``WebSocketOptions.max_message_size_bytes`` gives one that
            names that option
    """
    _deprecated("iter_websocket_audio")
    return _iter_websocket_audio(ws)


def _iter_websocket_audio(ws: Any) -> Iterator[bytes]:
    while True:
        try:
            audio = _decode(ws.receive_bytes())
            if audio is _FINISHED:
                break
            if audio is not None:
                yield audio

        except WebSocketDisconnect as e:
            raise WebSocketError(disconnect_message(e.code, e.reason)) from e


def aiter_websocket_audio(ws: Any) -> AsyncIterator[bytes]:
    """
    Process WebSocket audio messages (async). Deprecated.

    Receives messages from WebSocket, yields audio chunks, handles errors.
    Unknown events are ignored and iteration continues.

    Args:
        ws: WebSocket connection from httpx_ws.aconnect_ws

    Yields:
        Audio bytes

    Raises:
        WebSocketError: On disconnect or error finish event; a message larger
            than ``WebSocketOptions.max_message_size_bytes`` gives one that
            names that option
    """
    _deprecated("aiter_websocket_audio")
    return _aiter_websocket_audio(ws)


async def _aiter_websocket_audio(ws: Any) -> AsyncIterator[bytes]:
    while True:
        try:
            audio = _decode(await ws.receive_bytes())
            if audio is _FINISHED:
                break
            if audio is not None:
                yield audio

        except WebSocketDisconnect as e:
            raise WebSocketError(disconnect_message(e.code, e.reason)) from e
