"""Duplex API Converse sessions over WebSocket (``/v1/duplex/converse``).

The protocol is described at https://docs.fish.audio/features/duplex-api; the
rules every SDK follows are in
https://github.com/fishaudio/fish-audio-python/blob/main/docs/dev/realtime/duplex-converse.md.
The connection, the bounded close and the stream classes are the realtime
speech-to-text client's.
"""

from __future__ import annotations

import asyncio
import logging
import math
import queue
import threading
import time
from collections.abc import (
    AsyncIterable,
    Coroutine,
    Generator,
    Iterable,
    Iterator,
    Sequence,
)
from contextlib import (  # noqa: TC003 - runtime, for typing.get_type_hints
    AbstractAsyncContextManager,
    AbstractContextManager,
)
from typing import Any, Callable, Optional, Union

import httpx  # noqa: TC002 - runtime, for typing.get_type_hints
import ormsgpack
import pydantic
import wsproto.events
from httpx_ws import (
    AsyncWebSocketSession,
    HTTPXWSException,
    WebSocketDisconnect,
    WebSocketSession,
    aconnect_ws,
    connect_ws,
)
from pydantic import BaseModel, ConfigDict
from wsproto.connection import ConnectionState
from wsproto.utilities import LocalProtocolError

from fishaudio.core import (  # noqa: TC001 - runtime, for typing.get_type_hints
    AsyncClientWrapper,
    ClientWrapper,
    WebSocketOptions,
)
from fishaudio.core._ws_utils import drain_reader
from fishaudio.core.client_wrapper import (
    _handshake_headers,
    _handshake_response,
    _MappedConnect,
    _session_error,
)
from fishaudio.core.websocket_options import httpx_ws_kwargs
from fishaudio.exceptions import DuplexError, WebSocketConnectionError
from fishaudio.resources.asr_realtime import (
    _CLOSE_WRITE_SECONDS,
    _DRAIN_SECONDS,
    _EVENT_QUEUE_SIZE,
    _POLL_SECONDS,
    _SENDER_CLEANUP_SECONDS,
    _astop_audio_stream,
    _AsyncLink,
    _AsyncSessionStream,
    _End,
    _failure,
    _in_turn,
    _Link,
    _retrieve_exception,
    _stop_audio_stream,
    _SyncSessionStream,
    _to_the_end,
)
from fishaudio.resources.realtime import _connection_lost, _keep
from fishaudio.types.duplex import (
    DuplexAgentSpeechEvent,
    DuplexAudioConfig,
    DuplexAudioEvent,
    DuplexBackchannel,
    DuplexErrorEvent,
    DuplexEvent,
    DuplexLanguage,
    DuplexOwnSpeech,
    DuplexPlayback,
    DuplexReplyDoneEvent,
    DuplexReplyInterruptedEvent,
    DuplexReplyProgressEvent,
    DuplexReplyStartedEvent,
    DuplexSessionEndingEvent,
    DuplexSessionStartedEvent,
    DuplexTurnBackchannelEvent,
    DuplexTurnCommittedEvent,
    DuplexTurnDroppedEvent,
    DuplexTurnEagerEvent,
    DuplexTurnInterimEvent,
    DuplexTurnResumedEvent,
    DuplexTurns,
    DuplexTurnSpeechEndedEvent,
    DuplexTurnSpeechStartedEvent,
    DuplexUnknownEvent,
    DuplexVoice,
)

logger = logging.getLogger(__name__)

DUPLEX_PATH = "/v1/duplex/converse"

_NOT_OPEN = "the duplex session is not open"
# How long the SDK waits for session.started after sending session.start.
_STARTED_TIMEOUT_SECONDS = 30.0
# How long the SDK waits for the server's close once the audio source has
# ended (the close frame's write included), and after a fatal error event.
# The same in the three SDKs. After a failed write it waits as long as close().
_SOURCE_END_WAIT_SECONDS = 5.0
_FATAL_WAIT_SECONDS = 5.0
_WRITE_FAILED_WAIT_SECONDS = 1.0
# Silence fill: how often it looks, and how far behind real time the audio
# sent may fall before it sends silence.
_FILL_TICK_SECONDS = 0.02
_FILL_LAG_MS = 200
# The limits when session.started leaves them out.
_DEFAULT_MAX_TEXT_BYTES = 4096
_DEFAULT_MAX_MESSAGE_BYTES = 131072
# Events the sync session may hold for a consumer that reads slowly (httpx-ws
# holds them; the async session has its own queue of the same size).
_SYNC_QUEUE_SIZE = _EVENT_QUEUE_SIZE

_EVENT_TYPES: dict[str, type[BaseModel]] = {
    "session.started": DuplexSessionStartedEvent,
    "audio": DuplexAudioEvent,
    "turn.eager": DuplexTurnEagerEvent,
    "turn.resumed": DuplexTurnResumedEvent,
    "turn.committed": DuplexTurnCommittedEvent,
    "turn.dropped": DuplexTurnDroppedEvent,
    "turn.backchannel": DuplexTurnBackchannelEvent,
    "turn.interim": DuplexTurnInterimEvent,
    "turn.speech_started": DuplexTurnSpeechStartedEvent,
    "turn.speech_ended": DuplexTurnSpeechEndedEvent,
    "reply.started": DuplexReplyStartedEvent,
    "reply.progress": DuplexReplyProgressEvent,
    "reply.interrupted": DuplexReplyInterruptedEvent,
    "reply.done": DuplexReplyDoneEvent,
    "agent.speech": DuplexAgentSpeechEvent,
    "session.ending": DuplexSessionEndingEvent,
    "error": DuplexErrorEvent,
}

_PAUSE = ormsgpack.packb({"type": "listen.pause"})
_RESUME = ormsgpack.packb({"type": "listen.resume"})


class _SessionStart(BaseModel):
    """The fields of ``session.start``, checked before connecting."""

    model_config = ConfigDict(extra="forbid")

    audio: DuplexAudioConfig
    voice: Optional[DuplexVoice] = None
    language: Optional[DuplexLanguage] = None
    keyterms: Optional[list[str]] = None
    turns: Optional[DuplexTurns] = None
    own_speech: Optional[DuplexOwnSpeech] = None
    backchannel: Optional[DuplexBackchannel] = None
    playback: Optional[DuplexPlayback] = None
    session_ending: Optional[bool] = None


def _keyterms_list(keyterms: Sequence[str]) -> list[str]:
    # A single string would otherwise become one term per character.
    if isinstance(keyterms, (str, bytes)) or not isinstance(keyterms, Sequence):
        raise TypeError("keyterms takes a sequence of strings, e.g. ['Fish Audio']")
    return list(keyterms)


def _encode_keyterms(keyterms: Sequence[str]) -> bytes:
    return ormsgpack.packb(
        {"type": "session.keyterms", "keyterms": _keyterms_list(keyterms)}
    )


def _encode_session_start(settings: _SessionStart) -> bytes:
    """Only the fields the caller gave; a nested object with nothing to send
    is left out, so the server applies its own default."""
    message: dict[str, Any] = {"type": "session.start"}
    for name, value in settings.model_dump(exclude_none=True).items():
        if value != {}:
            message[name] = value
    return ormsgpack.packb(message)


class _Wire:
    """What the sync and async sessions share: decoding, the limits, the
    ``for`` rule, the close outcome and the silence fill's clock. No I/O."""

    def __init__(self, settings: _SessionStart) -> None:
        self.handshake: Optional[httpx.Response] = None
        self.session_id: Optional[str] = None
        self.max_text_bytes = _DEFAULT_MAX_TEXT_BYTES
        self.max_message_bytes = _DEFAULT_MAX_MESSAGE_BYTES
        self._encoding: str = settings.audio.encoding
        self._sample_rate: int = settings.audio.sample_rate
        # reply_ids whose first frame was handed to the connection, with
        # the ``for`` that frame carried.
        self._replies: dict[str, Optional[str]] = {}
        self.started = False
        self.fatal: Optional[DuplexErrorEvent] = None
        # Silence fill: on once session.started arrives, off for good once
        # the source has ended, and off while listening is paused.
        self.filling = False
        self.paused = False
        self._baseline = 0.0
        self._sent_bytes = 0

    def error(self, message: str, **fields: Any) -> DuplexError:
        return _session_error(
            DuplexError(message, session_id=self.session_id, **fields), self.handshake
        )

    def not_open(self) -> DuplexError:
        return self.error(_NOT_OPEN)

    # Server messages

    def on_message(self, data: bytes) -> Optional[DuplexEvent]:
        """The event in a server frame, or None when it is skipped or fatal."""
        try:
            message = ormsgpack.unpackb(data)
        except (ormsgpack.MsgpackDecodeError, ValueError):
            return None
        if not isinstance(message, dict) or not isinstance(message.get("type"), str):
            return None
        event_type = _EVENT_TYPES.get(message["type"])
        if event_type is None:
            return DuplexUnknownEvent(wire_type=message["type"], raw=message)
        try:
            event: Any = event_type.model_validate(message)
        except pydantic.ValidationError as e:
            raise self.error(
                f"the server sent a {message['type']} event that does not decode: {e}"
            ) from e
        if not isinstance(event, DuplexErrorEvent) or event.recoverable:
            return event
        self.fatal = event
        return None

    def on_started(self, event: DuplexSessionStartedEvent, now: float) -> None:
        self.started = True
        self.session_id = event.session_id
        if event.limits.max_text_bytes is not None:
            self.max_text_bytes = event.limits.max_text_bytes
        if event.limits.max_message_bytes is not None:
            self.max_message_bytes = event.limits.max_message_bytes
        if event.audio.encoding in ("pcm_s16le", "mulaw"):
            self._encoding = event.audio.encoding
        if event.audio.sample_rate:
            self._sample_rate = event.audio.sample_rate
        self.filling = True
        self._rebase(now)

    def fatal_error(self, close_code: Optional[int]) -> DuplexError:
        fatal = self.fatal
        assert fatal is not None
        return self.error(
            fatal.message,
            code=fatal.code,
            recoverable=fatal.recoverable,
            close_code=close_code,
        )

    def close_error(self, code: int, reason: Optional[str]) -> Optional[DuplexError]:
        """The outcome of the server's close: None for a normal end. Only a
        fatal error event is a cause; a recoverable one never is."""
        if self.fatal is not None:
            return self.fatal_error(code)
        if code == 1000 and self.started:
            return None
        if code == 1000:
            return self.error(
                reason or "the server closed the connection before session.started",
                close_code=code,
            )
        return self.error(
            reason or f"the connection closed unexpectedly (code {code})",
            close_code=code,
        )

    # Client messages

    def reply_frame(
        self,
        reply_id: str,
        text: str,
        for_: Optional[str],
        flush: bool,
        last: bool,
    ) -> bytes:
        size = len(text.encode("utf-8"))
        if size > self.max_text_bytes:
            raise self.error(
                f"reply text of {size} bytes is over the session's limit of "
                f"{self.max_text_bytes} bytes (max_text_bytes); nothing was sent"
            )
        message: dict[str, Any] = {
            "type": "reply.text",
            "reply_id": reply_id,
            "text": text,
        }
        if reply_id not in self._replies:
            if for_ is not None:
                message["for"] = for_
        elif for_ is not None and for_ != self._replies[reply_id]:
            first = self._replies[reply_id]
            raise self.error(
                f"reply {reply_id!r} began with for={first!r}; a later frame "
                f"cannot change it to {for_!r}; nothing was sent"
            )
        if flush:
            message["flush"] = True
        if last:
            message["last"] = True
        return ormsgpack.packb(message)

    def reply_sent(self, reply_id: str, for_: Optional[str]) -> None:
        self._replies.setdefault(reply_id, for_)

    def audio_frame(self, chunk: bytes) -> bytes:
        frame = ormsgpack.packb({"type": "audio", "data": chunk})
        if len(frame) > self.max_message_bytes:
            raise self.error(
                f"an audio chunk of {len(chunk)} bytes makes a message of "
                f"{len(frame)} bytes, over the session's limit of "
                f"{self.max_message_bytes} bytes (max_message_bytes)"
            )
        return frame

    # Silence fill

    def _bytes_per_ms(self) -> float:
        per_sample = 2 if self._encoding == "pcm_s16le" else 1
        return self._sample_rate * per_sample / 1000

    def _rebase(self, now: float) -> None:
        self._baseline = now
        self._sent_bytes = 0

    def audio_sent(self, size: int) -> None:
        self._sent_bytes += size

    def resumed(self, now: float) -> None:
        """A new baseline only on a change from paused to listening."""
        if self.paused:
            self.paused = False
            self._rebase(now)

    def silence(self, now: float) -> Optional[bytes]:
        """The silence to send now, if the audio sent has fallen behind."""
        if not self.filling or self.paused:
            return None
        lag = (now - self._baseline) * 1000 - self._sent_bytes / self._bytes_per_ms()
        if lag <= _FILL_LAG_MS:
            return None
        ms = min(100, max(20, 20 * math.floor((lag - _FILL_LAG_MS) / 20)))
        size = round(ms * self._bytes_per_ms())
        return (b"\x00" if self._encoding == "pcm_s16le" else b"\xff") * size


def _lost(wire: _Wire, error: BaseException) -> BaseException:
    """The error for a connection that broke: a fatal error event received
    before still says more."""
    if wire.fatal is not None:
        return wire.fatal_error(None)
    return _session_error(
        WebSocketConnectionError("WebSocket connection lost"), wire.handshake
    )


class _ClosingConnection:
    """httpx-ws's wsproto connection, once the SDK's close frame is out and it
    still reads the server's last events. wsproto refuses to send a ping or
    a pong in that state, and httpx-ws's reader or keepalive would end the
    connection on the error: neither is sent instead."""

    def __init__(self, connection: Any) -> None:
        self._connection = connection

    def __getattr__(self, name: str) -> Any:
        return getattr(self._connection, name)

    def send(self, event: Any) -> bytes:
        if (
            isinstance(event, (wsproto.events.Ping, wsproto.events.Pong))
            and self._connection.state is not ConnectionState.OPEN
        ):
            return b""
        return self._connection.send(event)


def _write_failed(link: Any, error: BaseException) -> None:
    """A write failed: stop sending. The reader waits a bounded time for the
    server's close, which decides how the session ended; without one, the
    connection is reported lost."""
    if link.write_error is None:
        link.write_error = error
    link.ending = True


def _ended_without_close(wire: _Wire, link: Any) -> Optional[BaseException]:
    """How a session ends when the server's close did not come in time."""
    if wire.fatal is not None:
        return wire.fatal_error(None)
    if link.write_error is not None:
        return _lost(wire, link.write_error)
    return None  # the source ended and the server did not answer the close


def _start_close_wait(link: Any) -> None:
    """The source has ended. The reader's wait for the server's close starts
    before the send lock is taken, so a write blocked by a server that
    stopped reading, or a close frame it never takes, still ends in time."""
    if link._ws is not None and not link.ending and link.close_sent_at is None:
        link.close_sent_at = time.monotonic()


def _close_frame(ws: Any) -> Any:
    """Send the close frame and go on reading until the server's close."""
    ws.connection = _ClosingConnection(ws.connection)
    return ws.send(wsproto.events.CloseConnection(1000))


# Synchronous


class _DuplexLink(_Link):
    """The open connection, shared by the reader, the audio sender thread, the
    silence fill thread and the caller's senders. Every frame is written under
    the lock, so frames go out whole and in call order."""

    def __init__(self, wire: _Wire) -> None:
        super().__init__()
        self.wire = wire
        # Set when no more frames may be sent: the close frame is out, or a
        # fatal error or a failed source is ending the session.
        self.ending = False
        self.close_sent_at: Optional[float] = None
        self.write_error: Optional[BaseException] = None
        self.stopped = threading.Event()

    def close(self) -> None:
        self.stopped.set()
        super().close()

    def _write(self, frame: bytes) -> None:
        """Write one frame; the lock is held."""
        if self._ws is None or self.ending or self.stop_requested:
            raise self.wire.not_open()
        try:
            self._ws.send_bytes(frame)
        except (HTTPXWSException, LocalProtocolError) as e:
            _write_failed(self, e)
            raise self.wire.not_open() from e

    def reply_text(
        self, reply_id: str, text: str, for_: Optional[str], flush: bool, last: bool
    ) -> None:
        with self._lock:
            if self._ws is None or self.ending or self.stop_requested:
                raise self.wire.not_open()
            self._write(self.wire.reply_frame(reply_id, text, for_, flush, last))
            self.wire.reply_sent(reply_id, for_)

    def send(self, data: bytes) -> None:
        with self._lock:
            self._write(data)

    def pause(self) -> None:
        with self._lock:
            self._write(_PAUSE)
            self.wire.paused = True

    def resume(self) -> None:
        with self._lock:
            self._write(_RESUME)
            self.wire.resumed(time.monotonic())

    def send_audio(self, chunk: bytes) -> bool:
        """False when the session no longer takes audio."""
        frame = self.wire.audio_frame(chunk)
        with self._lock:
            try:
                self._write(frame)
            except DuplexError:
                return False
            self.wire.audio_sent(len(chunk))
        return True

    def fill(self) -> None:
        with self._lock:
            silence = self.wire.silence(time.monotonic())
            if silence is None:
                return
            try:
                self._write(self.wire.audio_frame(silence))
            except DuplexError:
                return
            self.wire.audio_sent(len(silence))

    def end_source(self) -> None:
        """The source has ended: close with 1000; the reader waits for the
        server's close."""
        _start_close_wait(self)
        with self._lock:
            self.wire.filling = False
            if self._ws is None or self.ending:
                return
            self.ending = True
            try:
                _close_frame(self._ws)
            except Exception:  # the reader sees how the connection ended
                logger.debug("Close frame was not sent", exc_info=True)


def _send_audio(
    link: _DuplexLink, audio_stream: Iterable[bytes], failure: list[BaseException]
) -> None:
    try:
        for chunk in audio_stream:
            if link.closed or link.ending:  # the session is over
                return
            if chunk and not link.send_audio(bytes(chunk)):
                return
        link.end_source()
    except BaseException as e:  # noqa: BLE001 - re-raised to the consumer
        link.ending = True
        if not link.closed:  # otherwise the consumer left: nobody to tell
            failure.append(e)
    finally:
        _stop_audio_stream(audio_stream)


def _fill_silence(link: _DuplexLink) -> None:
    while not link.stopped.wait(_FILL_TICK_SECONDS):
        if link.ending:
            return
        link.fill()


def _iter_session(
    link: _DuplexLink,
    connect: Callable[[], AbstractContextManager[WebSocketSession]],
    start: bytes,
    audio_stream: Iterable[bytes],
    silence_fill: bool,
) -> Generator[DuplexEvent, None, None]:
    try:
        yield from _run_session_sync(link, connect, start, audio_stream, silence_fill)
    except Exception:
        if link.stop_requested:
            # The caller stopped the session (close(), possibly from another
            # thread): whatever ended it meanwhile is no error.
            return
        raise


def _run_session_sync(
    link: _DuplexLink,
    connect: Callable[[], AbstractContextManager[WebSocketSession]],
    start: bytes,
    audio_stream: Iterable[bytes],
    silence_fill: bool,
) -> Generator[DuplexEvent, None, None]:
    wire = link.wire
    failure: list[BaseException] = []
    filler: Optional[threading.Thread] = None
    started = False
    try:
        with connect() as ws:
            link.handshake = wire.handshake = _handshake_response(ws)
            try:
                if link.stop_requested:  # close() during the handshake
                    return
                try:
                    ws.send_bytes(start)
                except LocalProtocolError:
                    pass  # the server is already closing: its close decides
                except HTTPXWSException as e:
                    raise _lost(wire, e) from e
                started_by = time.monotonic() + _STARTED_TIMEOUT_SECONDS
                drain_until: Optional[float] = None
                close_by: Optional[float] = None
                late_reads = 0
                while True:
                    if link.stop_requested:  # close() from another thread
                        return
                    now = time.monotonic()
                    if failure and drain_until is None:
                        # One deadline for the whole drain: events that keep
                        # arriving must not postpone the audio stream's error.
                        drain_until = now + _DRAIN_SECONDS
                    if drain_until is not None and now >= drain_until:
                        raise failure[0]
                    if not started and wire.fatal is None and now >= started_by:
                        raise wire.error(
                            f"session.started did not arrive within "
                            f"{_STARTED_TIMEOUT_SECONDS:g} s of session.start"
                        )
                    if close_by is None and link.close_sent_at is not None:
                        close_by = link.close_sent_at + _SOURCE_END_WAIT_SECONDS
                    if close_by is None and link.write_error is not None:
                        close_by = now + _WRITE_FAILED_WAIT_SECONDS
                    # Past the wait for the server's close, what has already
                    # arrived is still delivered (a slow consumer must not lose
                    # it), up to one buffer's worth, then the session ends.
                    late = close_by is not None and now >= close_by
                    if late and late_reads >= _SYNC_QUEUE_SIZE:
                        error = _ended_without_close(wire, link)
                        if error is not None:
                            raise error
                        return
                    deadlines = [d for d in (drain_until, close_by) if d is not None]
                    if not started and wire.fatal is None:
                        deadlines.append(started_by)
                    timeout = min([_POLL_SECONDS, *(d - now for d in deadlines)])
                    try:
                        message = ws.receive(timeout=max(timeout, 0.001))
                    except (queue.Empty, TimeoutError):  # httpx-ws < 0.8 / >= 0.8
                        if late:
                            late_reads = _SYNC_QUEUE_SIZE  # nothing more has arrived
                        continue
                    except WebSocketDisconnect as e:
                        if failure and e.code == 1000:
                            # A failed audio stream says more than a normal close.
                            raise failure[0] from None
                        error = wire.close_error(e.code, e.reason)
                        if error is None:
                            return
                        raise error from e
                    except HTTPXWSException as e:
                        raise _lost(wire, e) from e
                    if late:
                        late_reads += 1
                    if not isinstance(message, wsproto.events.BytesMessage):
                        continue  # a text frame
                    event = wire.on_message(bytes(message.data))
                    if event is None:
                        if wire.fatal is not None:
                            # Stop sending, and wait for the server's close
                            # (already waited for when the source has ended).
                            link.ending = True
                            if close_by is None:
                                close_by = time.monotonic() + _FATAL_WAIT_SECONDS
                        continue
                    if link.stop_requested:
                        return
                    if isinstance(event, DuplexSessionStartedEvent) and not started:
                        started = True
                        with link._lock:
                            wire.on_started(event, time.monotonic())
                        link.open(ws)
                        threading.Thread(
                            target=_send_audio,
                            args=(link, audio_stream, failure),
                            name="fishaudio-duplex-sender",
                            daemon=True,
                        ).start()
                        if silence_fill:
                            filler = threading.Thread(
                                target=_fill_silence,
                                args=(link,),
                                name="fishaudio-duplex-fill",
                                daemon=True,
                            )
                            filler.start()
                    yield event
            finally:
                link.close()
                if filler is not None:
                    filler.join(_CLOSE_WRITE_SECONDS)
                # Stop httpx-ws's reader thread before the socket is closed so it
                # cannot read from a reused fd belonging to the next connection.
                drain_reader(ws)

    finally:
        if not started:  # the sender never took the source: stop it here
            _stop_audio_stream(audio_stream)


class DuplexStream(_SyncSessionStream[DuplexEvent]):
    """A Duplex API Converse session (sync).

    Iterate it for the server's events; the first is ``session.started``. The
    connection opens on the first iteration. The SDK reads your audio source
    on a background thread from ``session.started`` on, and fills gaps in it
    with silence unless you turned that off. When the source ends, the session
    closes normally and the loop ends after the server's last events.

    ``close()`` ends the session at once, from any thread, and so does
    leaving a ``with`` block; a bare ``break`` does not, so use ``with``.
    Read the events from one thread at a time, and do not wait on slow work
    (an LLM call, a tool) in the loop: server audio never stops, and a late
    read delays ``reply.interrupted``. Run that work on another thread. The
    senders can be called from any thread once ``session.started`` has
    arrived; before it and after the end they raise ``DuplexError``.

    The SDK cannot interrupt an audio source that is blocked waiting for audio:
    make it end, or yield regularly, so the thread can exit.
    """

    def __init__(
        self,
        connect: Callable[[], AbstractContextManager[WebSocketSession]],
        settings: _SessionStart,
        audio_stream: Iterable[bytes],
        *,
        silence_fill: bool = True,
    ):
        link = _DuplexLink(_Wire(settings))
        super().__init__(
            link,
            _iter_session(
                link,
                connect,
                _encode_session_start(settings),
                audio_stream,
                silence_fill,
            ),
        )
        self._duplex = link

    def __iter__(self) -> Iterator[DuplexEvent]:
        return self

    def __next__(self) -> DuplexEvent:
        return super().__next__()

    def reply_text(
        self,
        reply_id: str,
        text: str,
        *,
        for_: Optional[str] = None,
        flush: bool = False,
        last: bool = False,
    ) -> None:
        """Send reply text for the agent to speak.

        Args:
            reply_id: Your ID for the reply, 1 to 64 characters. A new one
                preempts the reply being spoken
            text: The next piece of the reply; may be "" with ``flush`` or ``last``
            for_: The ``eager_id`` or ``turn_id`` this reply answers. Sent on
                the reply's first frame only, so passing the same value every
                time is safe; a different value on a later frame raises
            flush: Speak the text so far without ending the reply
            last: This is the end of the reply

        Raises:
            DuplexError: If the text is over the session's ``max_text_bytes``
                or ``for_`` differs from the reply's first frame (nothing is
                sent; the session goes on), or the session is not open
        """
        self._duplex.reply_text(reply_id, text, for_, flush, last)

    def cancel_reply(self, reply_id: str) -> None:
        """Cancel a reply that is being spoken or held."""
        self._duplex.send(
            ormsgpack.packb({"type": "reply.cancel", "reply_id": reply_id})
        )

    def set_keyterms(self, keyterms: Sequence[str]) -> None:
        """Send a new list of the caller's transcription hints, which replaces
        the whole list. Pass an empty list to clear them. The server sends no
        acknowledgement: an update it refuses (invalid or too frequent) comes
        back later among the events, as a recoverable ``error`` event with the
        code ``invalid_message``, not as an exception of this call, and the
        previous list stays. With ``turns.transcription`` off the server
        ignores the terms."""
        self._duplex.send(_encode_keyterms(keyterms))

    def pause_listening(self) -> None:
        """Stop listening to the caller (hold, keypad entry). The silence fill
        stops; audio your source yields is still sent, so gate the source if it
        must not transmit. The server's idle limit is 300 s while paused."""
        self._duplex.pause()

    def resume_listening(self) -> None:
        """Listen to the caller again."""
        self._duplex.resume()


# Asynchronous


class _AsyncDuplexLink(_AsyncLink):
    """The open connection, shared by the session task, the audio sender
    task, the silence fill task and the caller's senders."""

    def __init__(self, wire: _Wire) -> None:
        super().__init__()
        self.wire = wire
        self.ending = False
        self.close_sent_at: Optional[float] = None
        self.write_error: Optional[BaseException] = None

    async def _write(self, frame: bytes) -> None:
        """Write one frame; the lock is held."""
        if self._ws is None or self.ending:
            raise self.wire.not_open()
        try:
            await self._ws.send_bytes(frame)
        except (HTTPXWSException, LocalProtocolError) as e:
            _write_failed(self, e)
            raise self.wire.not_open() from e

    def _locked(self) -> asyncio.Lock:
        if self._lock is None or self._ws is None or self.ending:
            raise self.wire.not_open()
        return self._lock

    async def reply_text(
        self, reply_id: str, text: str, for_: Optional[str], flush: bool, last: bool
    ) -> None:
        async def step() -> None:
            if self._ws is None or self.ending:
                raise self.wire.not_open()
            await self._write(self.wire.reply_frame(reply_id, text, for_, flush, last))
            self.wire.reply_sent(reply_id, for_)

        await _in_turn(self._locked(), step)

    async def send(self, data: bytes) -> None:
        await _in_turn(self._locked(), lambda: self._write(data))

    async def pause(self) -> None:
        async def step() -> None:
            await self._write(_PAUSE)
            self.wire.paused = True

        await _in_turn(self._locked(), step)

    async def resume(self) -> None:
        async def step() -> None:
            await self._write(_RESUME)
            self.wire.resumed(time.monotonic())

        await _in_turn(self._locked(), step)

    async def send_audio(self, chunk: bytes) -> bool:
        frame = self.wire.audio_frame(chunk)

        async def step() -> None:
            await self._write(frame)
            self.wire.audio_sent(len(chunk))

        try:
            await _in_turn(self._locked(), step)
        except DuplexError:
            return False
        return True

    async def fill(self) -> None:
        async def step() -> None:
            silence = self.wire.silence(time.monotonic())
            if silence is None:
                return
            await self._write(self.wire.audio_frame(silence))
            self.wire.audio_sent(len(silence))

        try:
            await _in_turn(self._locked(), step)
        except DuplexError:
            return

    async def end_source(self) -> None:
        self.wire.filling = False
        _start_close_wait(self)
        try:
            lock = self._locked()
        except DuplexError:
            return
        async with lock:
            if self._ws is None or self.ending:
                return
            self.ending = True
            try:
                await _close_frame(self._ws)
            except Exception:  # the session task sees how the connection ended
                logger.debug("Close frame was not sent", exc_info=True)


async def _asend_audio(
    link: _AsyncDuplexLink, audio_stream: AsyncIterable[bytes]
) -> None:
    try:
        async for chunk in audio_stream:
            if link.ending:  # the session is over
                return
            if not chunk:
                # A source that yields empty chunks without waiting must not
                # keep the loop from reading, filling and cancelling.
                await asyncio.sleep(0)
            elif not await link.send_audio(bytes(chunk)):
                return
        await link.end_source()
    except BaseException:
        link.ending = True  # a failed source ends the session: no more fill
        raise
    finally:
        await _astop_audio_stream(audio_stream)


async def _afill_silence(link: _AsyncDuplexLink) -> None:
    while not link.ending:
        await asyncio.sleep(_FILL_TICK_SECONDS)
        await link.fill()


async def _astop_source(audio_stream: AsyncIterable[bytes]) -> None:
    """Close a source no sender took, for at most ``_SENDER_CLEANUP_SECONDS``.

    A cancel does not cut its cleanup short, and is raised after it: the end of
    ``asyncio.run()`` can cancel the session more than once."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:  # the loop is closed, and the session is collected
        await _astop_audio_stream(audio_stream)
        return
    stop = asyncio.ensure_future(_astop_audio_stream(audio_stream))
    _keep(stop)
    stop.add_done_callback(_retrieve_exception)
    stop_by = time.monotonic() + _SENDER_CLEANUP_SECONDS
    cancelled: Optional[asyncio.CancelledError] = None
    while not stop.done() and (left := stop_by - time.monotonic()) > 0:
        try:
            await asyncio.wait({stop}, timeout=left)
        except asyncio.CancelledError as e:
            cancelled = e
    if cancelled is not None:
        if stop.cancel():  # out of time, and the loop may end with the session
            await asyncio.wait({stop}, timeout=_POLL_SECONDS)
        raise cancelled
    if stop.done():
        stop.result()


async def _run_session(
    link: _AsyncDuplexLink,
    events: asyncio.Queue[Union[DuplexEvent, _End]],
    connect: Callable[[], AbstractAsyncContextManager[AsyncWebSocketSession]],
    start: bytes,
    audio_stream: AsyncIterable[bytes],
    silence_fill: bool,
) -> None:
    """Run one session from connect to close, inside a single task (see the
    realtime speech-to-text client's ``_run_session`` for why)."""
    wire = link.wire
    tasks: list[asyncio.Task[None]] = []
    sender: Optional[asyncio.Task[None]] = None
    error: Optional[BaseException] = None
    started = False
    try:
        link.connecting = True
        async with connect() as ws:
            link.connecting = False
            link.handshake = wire.handshake = _handshake_response(ws)
            try:
                link.check_stop()
                try:
                    await _to_the_end(ws.send_bytes(start))
                except LocalProtocolError:
                    pass  # the server is already closing: its close decides
                except HTTPXWSException as e:
                    raise _lost(wire, e) from e
                started_by = time.monotonic() + _STARTED_TIMEOUT_SECONDS
                drain_until: Optional[float] = None
                close_by: Optional[float] = None
                late_reads = 0
                while True:
                    link.check_stop()
                    now = time.monotonic()
                    failure = _failure(sender, link.handshake)
                    if failure is not None and drain_until is None:
                        drain_until = now + _DRAIN_SECONDS
                    if (
                        failure is not None
                        and drain_until is not None
                        and now >= drain_until
                    ):
                        raise failure
                    if not started and wire.fatal is None and now >= started_by:
                        raise wire.error(
                            f"session.started did not arrive within "
                            f"{_STARTED_TIMEOUT_SECONDS:g} s of session.start"
                        )
                    if close_by is None and link.close_sent_at is not None:
                        close_by = link.close_sent_at + _SOURCE_END_WAIT_SECONDS
                    if close_by is None and link.write_error is not None:
                        close_by = now + _WRITE_FAILED_WAIT_SECONDS
                    # As in the sync client: what has arrived is delivered.
                    late = close_by is not None and now >= close_by
                    if late and late_reads >= _EVENT_QUEUE_SIZE:
                        late_error = _ended_without_close(wire, link)
                        if late_error is not None:
                            raise late_error
                        break
                    deadlines = [d for d in (drain_until, close_by) if d is not None]
                    if not started and wire.fatal is None:
                        deadlines.append(started_by)
                    timeout = min([_POLL_SECONDS, *(d - now for d in deadlines)])
                    try:
                        message = await ws.receive(timeout=max(timeout, 0.001))
                    except TimeoutError:
                        if late:
                            late_reads = _EVENT_QUEUE_SIZE  # nothing more arrived
                        continue
                    except WebSocketDisconnect as e:
                        failure = _failure(sender, link.handshake)
                        if failure is not None and e.code == 1000:
                            # A failed audio stream says more than a normal close.
                            raise failure from None
                        close_error = wire.close_error(e.code, e.reason)
                        if close_error is None:
                            break
                        raise close_error from e
                    except HTTPXWSException as e:
                        raise _lost(wire, e) from e
                    if late:
                        late_reads += 1
                    if not isinstance(message, wsproto.events.BytesMessage):
                        continue  # a text frame
                    event = wire.on_message(bytes(message.data))
                    if event is None:
                        if wire.fatal is not None:
                            link.ending = True
                            if close_by is None:
                                close_by = time.monotonic() + _FATAL_WAIT_SECONDS
                        continue
                    if isinstance(event, DuplexSessionStartedEvent) and not started:
                        started = True
                        wire.on_started(event, time.monotonic())
                        link.open(ws)
                        sender = asyncio.create_task(_asend_audio(link, audio_stream))
                        tasks.append(sender)
                        if silence_fill:
                            tasks.append(asyncio.create_task(_afill_silence(link)))
                    await events.put(event)  # waits while the consumer is behind
            except Exception as e:  # noqa: BLE001 - re-raised to the consumer
                # Leave the connection block without an exception: newer httpx-ws
                # wraps one that crosses it in an ExceptionGroup.
                error = e
            finally:
                link.ending = True
                link.close()
                cancelled: Optional[asyncio.CancelledError] = None
                for task in tasks:
                    task.cancel()
                if tasks:
                    # Bounded: an audio stream whose cleanup never finishes must
                    # not keep the connection open and the consumer waiting.
                    try:
                        await asyncio.wait(set(tasks), timeout=_SENDER_CLEANUP_SECONDS)
                    except asyncio.CancelledError as e:
                        cancelled = e
                    for task in tasks:
                        task.add_done_callback(_retrieve_exception)
                # The close frame is a write like any other: bound it.
                try:
                    await asyncio.wait_for(ws.close(), _CLOSE_WRITE_SECONDS)
                except asyncio.CancelledError as e:
                    cancelled = cancelled or e
                except Exception:
                    logger.debug("Close frame was not sent", exc_info=True)
                if cancelled is not None:
                    raise cancelled
    except Exception as e:  # noqa: BLE001 - re-raised to the consumer
        if error is None and link.handshake is not None:
            # httpx-ws's own background task failed: the connection is gone.
            error = (
                wire.fatal_error(None)
                if wire.fatal is not None
                else _session_error(_connection_lost(e), link.handshake)
            )
        error = error or e
    finally:
        link.connecting = False
        if sender is None:  # the sender never took the source: stop it here
            await _astop_source(audio_stream)
    await events.put(_End(error))


class AsyncDuplexStream(_AsyncSessionStream[DuplexEvent]):
    """A Duplex API Converse session (async).

    Iterate it with ``async for``; the first event is ``session.started``. The
    connection opens on the first iteration. The SDK reads your audio source
    in a task from ``session.started`` on, and fills gaps in it with silence
    unless you turned that off. When the source ends, the session closes
    normally and the loop ends after the server's last events.

    Cancelling a call that sends, or a timeout around it, does not take back a
    message it has begun to send. A call still waiting for its turn sends nothing.

    ``aclose()`` ends the session at once, and so does leaving an
    ``async with`` block (a bare ``break`` does not, so use ``async with``),
    and cancelling the task that reads: the ``CancelledError`` is raised
    there. Read from one task at a time. Up to 256 events wait for a slow
    reader; beyond that the SDK stops reading from the server. Server audio
    never stops, so do not await slow work (an LLM call, a tool) in the
    loop: start it with ``asyncio.create_task`` and keep reading.
    """

    _UNFINISHED = "the duplex session stopped unexpectedly"

    def __init__(
        self,
        connect: Callable[[], AbstractAsyncContextManager[AsyncWebSocketSession]],
        settings: _SessionStart,
        audio_stream: AsyncIterable[bytes],
        *,
        silence_fill: bool = True,
    ):
        super().__init__(_AsyncDuplexLink(_Wire(settings)))
        self._connect = connect
        self._start = _encode_session_start(settings)
        self._audio_stream = audio_stream
        self._silence_fill = silence_fill

    def _session(
        self, events: asyncio.Queue[Union[DuplexEvent, _End]]
    ) -> Coroutine[Any, Any, None]:
        return _run_session(
            self._link,
            events,
            self._connect,
            self._start,
            self._audio_stream,
            self._silence_fill,
        )

    def __aiter__(self) -> AsyncDuplexStream:
        return self

    async def __anext__(self) -> DuplexEvent:
        if self._reading:
            # As the sync stream, and a generator, refuse a second reader.
            raise ValueError(
                "Another read of this stream is already waiting for an event"
            )
        try:
            return await super().__anext__()
        except asyncio.CancelledError:
            # The reading task was cancelled: the session ends with it.
            await self.aclose()
            raise

    async def reply_text(
        self,
        reply_id: str,
        text: str,
        *,
        for_: Optional[str] = None,
        flush: bool = False,
        last: bool = False,
    ) -> None:
        """Send reply text for the agent to speak. See ``DuplexStream.reply_text``.

        Raises:
            DuplexError: If the text is over the session's ``max_text_bytes``
                or ``for_`` differs from the reply's first frame (nothing is
                sent; the session goes on), or the session is not open
        """
        await self._link.reply_text(reply_id, text, for_, flush, last)

    async def cancel_reply(self, reply_id: str) -> None:
        """Cancel a reply that is being spoken or held."""
        await self._link.send(
            ormsgpack.packb({"type": "reply.cancel", "reply_id": reply_id})
        )

    async def set_keyterms(self, keyterms: Sequence[str]) -> None:
        """Send a new list of the caller's transcription hints, which replaces
        the whole list. Pass an empty list to clear them. The server sends no
        acknowledgement: an update it refuses (invalid or too frequent) comes
        back later among the events, as a recoverable ``error`` event with the
        code ``invalid_message``, not as an exception of this call, and the
        previous list stays. With ``turns.transcription`` off the server
        ignores the terms."""
        await self._link.send(_encode_keyterms(keyterms))

    async def pause_listening(self) -> None:
        """Stop listening to the caller (hold, keypad entry). The silence fill
        stops; audio your source yields is still sent, so gate the source if it
        must not transmit. The server's idle limit is 300 s while paused."""
        await self._link.pause()

    async def resume_listening(self) -> None:
        """Listen to the caller again."""
        await self._link.resume()


# The resource clients


def _settings(
    audio: DuplexAudioConfig,
    voice: Optional[DuplexVoice],
    language: Optional[DuplexLanguage],
    keyterms: Optional[Sequence[str]],
    turns: Optional[DuplexTurns],
    own_speech: Optional[DuplexOwnSpeech],
    backchannel: Optional[DuplexBackchannel],
    playback: Optional[DuplexPlayback],
    session_ending: Optional[bool],
) -> _SessionStart:
    terms = _keyterms_list(keyterms) if keyterms is not None else None
    return _SessionStart(
        audio=audio,
        voice=voice,
        language=language,
        keyterms=terms or None,
        turns=turns,
        own_speech=own_speech,
        backchannel=backchannel,
        playback=playback,
        session_ending=session_ending,
    )


def _ws_kwargs(ws_options: Optional[WebSocketOptions], *, sync: bool) -> dict[str, Any]:
    kwargs = httpx_ws_kwargs(ws_options)
    if sync:
        # The sync session reads in the caller's thread, so httpx-ws's queue
        # is the buffer for a slow consumer.
        kwargs.setdefault("queue_size", _SYNC_QUEUE_SIZE)
    return kwargs


_CONVERSE_DOC = """
        Open a Duplex API Converse session: the caller's audio in, turn events
        and the agent's speech out, with your own LLM writing the replies.

        Every ``session.start`` field is an argument; one you leave as None is
        not sent, so the server applies its default. ``session.start`` goes
        out first, and your audio only after ``session.started``.

        Args:
            audio_stream: The caller's audio in the encoding and rate of
                ``audio``, as you receive it, ideally 20 to 100 ms per chunk.
                Each chunk is sent as one message; empty chunks are skipped.
                When it ends, the session closes normally
            audio: Encoding and sample rate of the caller's audio (required),
                the agent's output rate, and noise cancellation
            voice: The agent's voice. Server default: its default voice
            language: The language the agent speaks. Server default: "en"
            keyterms: Words or phrases to help transcribe the caller. An empty
                sequence is omitted. Use ``set_keyterms`` to replace them mid-call
            turns: Which turn events to send; ``DuplexTurns(eager=True)`` is
                recommended
            own_speech: "natural" (breaths, backchannels) or "quiet"
            backchannel: How readily the agent backchannels
            playback: Your playback delay, for an accurate ``heard_text``
            session_ending: Send ``session.ending`` before the time limit
            silence_fill: While your source falls more than 200 ms behind
                real time, send silence so the server's clock (it closes a
                session after 30 s without audio) keeps running. Default:
                True; it stops while listening is paused. It only fills gaps:
                late audio is still sent after the silence, and a source that
                runs ahead is not slowed. Pace the source in real time, or
                turn the fill off for a bursty or faster-than-real-time source
            ws_options: WebSocket connection options

        Raises:
            TypeError, pydantic.ValidationError: At the call, for a missing
                or invalid setting
            DuplexError: When the session ends with an error (see ``code``
                and ``close_code``), or a sender cannot send
            APIError: If the connection is refused, as the class for its
                status (401 AuthenticationError, 402 PaymentRequiredError,
                403 PermissionError, 429 RateLimitError with ``retry_after``)
            APIConnectionError: If the connection cannot be opened
            WebSocketConnectionError: If the connection is lost
"""


class DuplexClient:
    """Duplex API Converse (sync)."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def converse(
        self,
        audio_stream: Iterable[bytes],
        *,
        audio: DuplexAudioConfig,
        voice: Optional[DuplexVoice] = None,
        language: Optional[DuplexLanguage] = None,
        keyterms: Optional[Sequence[str]] = None,
        turns: Optional[DuplexTurns] = None,
        own_speech: Optional[DuplexOwnSpeech] = None,
        backchannel: Optional[DuplexBackchannel] = None,
        playback: Optional[DuplexPlayback] = None,
        session_ending: Optional[bool] = None,
        silence_fill: bool = True,
        ws_options: Optional[WebSocketOptions] = None,
    ) -> DuplexStream:
        settings = _settings(
            audio,
            voice,
            language,
            keyterms,
            turns,
            own_speech,
            backchannel,
            playback,
            session_ending,
        )
        headers = _handshake_headers(self._client, None, ws_options)
        ws_kwargs = _ws_kwargs(ws_options, sync=True)
        url, client = self._client.url(DUPLEX_PATH), self._client.client
        return DuplexStream(
            lambda: _MappedConnect(
                connect_ws(url, client=client, headers=headers, **ws_kwargs),
                upgrade_error_base=False,
            ),
            settings,
            audio_stream,
            silence_fill=silence_fill,
        )

    converse.__doc__ = _CONVERSE_DOC


class AsyncDuplexClient:
    """Duplex API Converse (async)."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    def converse(
        self,
        audio_stream: AsyncIterable[bytes],
        *,
        audio: DuplexAudioConfig,
        voice: Optional[DuplexVoice] = None,
        language: Optional[DuplexLanguage] = None,
        keyterms: Optional[Sequence[str]] = None,
        turns: Optional[DuplexTurns] = None,
        own_speech: Optional[DuplexOwnSpeech] = None,
        backchannel: Optional[DuplexBackchannel] = None,
        playback: Optional[DuplexPlayback] = None,
        session_ending: Optional[bool] = None,
        silence_fill: bool = True,
        ws_options: Optional[WebSocketOptions] = None,
    ) -> AsyncDuplexStream:
        settings = _settings(
            audio,
            voice,
            language,
            keyterms,
            turns,
            own_speech,
            backchannel,
            playback,
            session_ending,
        )
        headers = _handshake_headers(self._client, None, ws_options)
        ws_kwargs = _ws_kwargs(ws_options, sync=False)
        url, client = self._client.url(DUPLEX_PATH), self._client.client
        return AsyncDuplexStream(
            lambda: _MappedConnect(
                aconnect_ws(url, client=client, headers=headers, **ws_kwargs),
                upgrade_error_base=False,
            ),
            settings,
            audio_stream,
            silence_fill=silence_fill,
        )

    converse.__doc__ = _CONVERSE_DOC
