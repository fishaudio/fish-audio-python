"""TTS (Text-to-Speech) namespace client."""

import asyncio
import base64
import binascii
import contextlib
import functools
import inspect
import json
import logging
import threading
from collections.abc import AsyncIterable, Iterable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Callable, Optional, TypeVar, Union, cast

import ormsgpack
from httpx_ws import AsyncWebSocketSession, WebSocketSession, aconnect_ws, connect_ws

from fishaudio.core import (
    AsyncClientWrapper,
    ClientWrapper,
    RequestOptions,
    WebSocketOptions,
)
from fishaudio.core._sse import ServerSentEvent, SSEDecoder
from fishaudio.core._ws_utils import drain_reader
from fishaudio.core.client_wrapper import _handshake_headers
from fishaudio.core.iterators import (
    AsyncAudioStream,
    AsyncTTSTimestampStream,
    AudioStream,
    TTSTimestampStream,
)
from fishaudio.exceptions import FishAudioError, WebSocketError
from fishaudio.types import (
    AudioFormat,
    CloseEvent,
    FlushEvent,
    LatencyMode,
    Model,
    Prosody,
    ReferenceAudio,
    StartEvent,
    TextEvent,
    TTSConfig,
    TTSRequest,
    TTSTimestampEvent,
    TTSTimestampResult,
)
from fishaudio.types.shared import warn_if_deprecated_model

from .asr_realtime import (
    _CLOSE_WRITE_SECONDS,
    _POLL_SECONDS,
    _SENDER_CLEANUP_SECONDS,
    _retrieve_exception,
)
from .realtime import aiter_websocket_audio, iter_websocket_audio

_F = TypeVar("_F", bound=Callable[..., Any])


def _warns_when_called(stream_function: _F) -> _F:
    """Check the model when the method is called, not when its stream is used.

    The body of a generator function runs only when its stream is first
    iterated, so a check inside it would warn at the consumer's line, or never.
    """
    signature = inspect.signature(stream_function)

    @functools.wraps(stream_function)
    def call(*args: Any, **kwargs: Any) -> Any:
        bound = signature.bind(*args, **kwargs)
        bound.apply_defaults()
        warn_if_deprecated_model(bound.arguments["model"])
        return stream_function(*args, **kwargs)

    return cast("_F", call)


def _config_to_tts_request(config: TTSConfig, text: str) -> TTSRequest:
    """Convert TTSConfig to TTSRequest with text."""
    return TTSRequest(
        text=text,
        chunk_length=config.chunk_length,
        format=config.format,
        sample_rate=config.sample_rate,
        mp3_bitrate=config.mp3_bitrate,
        opus_bitrate=config.opus_bitrate,
        references=config.references,
        reference_id=config.reference_id,
        normalize=config.normalize,
        language=config.language,
        latency=config.latency,
        prosody=config.prosody,
        top_p=config.top_p,
        temperature=config.temperature,
        max_new_tokens=config.max_new_tokens,
        repetition_penalty=config.repetition_penalty,
        min_chunk_length=config.min_chunk_length,
        condition_on_previous_chunks=config.condition_on_previous_chunks,
        early_stop_threshold=config.early_stop_threshold,
    )


logger = logging.getLogger(__name__)


class _End:
    """Queue marker: the stream is over, normally or with an error."""

    def __init__(self, error: Optional[BaseException] = None) -> None:
        self.error = error


# Queue marker: text_stream failed; the generator raises that at once.
_WAKE = object()


def _close_text_stream(text_stream: object) -> None:
    """Close a generator text_stream. Other iterables are left alone.

    Runs as cleanup, on the sender's own worker thread: whatever the close
    raises is logged, never raised. It is not how the stream ended, and
    raised in a worker thread it would reach no one.
    """
    if inspect.isgenerator(text_stream):
        try:
            text_stream.close()
        except BaseException:
            logger.debug("Closing text_stream failed", exc_info=True)


def _from_text_stream(error: BaseException) -> BaseException:
    """The error to raise to the caller for one from the async text_stream.

    A cancellation of text_stream is reported as WebSocketError: raised as it
    is, it would look like a cancellation of the caller's own task.
    """
    if isinstance(error, asyncio.CancelledError):
        reported = WebSocketError("text_stream was cancelled before the stream ended")
        reported.__cause__ = error
        return reported
    return error


async def _aclose_text_stream(text_stream: object) -> None:
    """Close an async-generator text_stream. Other iterables are left alone.

    Runs as cleanup, in the SDK's own sender task: what the close raises,
    a cancellation included, is logged, never raised. It is not how the
    stream ended. KeyboardInterrupt and SystemExit still propagate.
    """
    if inspect.isasyncgen(text_stream):
        try:
            await text_stream.aclose()
        except (KeyboardInterrupt, SystemExit):
            raise
        except BaseException:
            logger.debug("Closing text_stream failed", exc_info=True)


def _normalize_to_event(
    item: Union[str, TextEvent, FlushEvent],
) -> Union[TextEvent, FlushEvent]:
    """Normalize string input to TextEvent, pass through event types unchanged."""
    if isinstance(item, (TextEvent, FlushEvent)):
        return item
    return TextEvent(text=item)


_TIMESTAMP_PATH = "/v1/tts/stream/with-timestamp"
_TIMESTAMP_HEADERS = {
    "Content-Type": "application/msgpack",
    "Accept": "text/event-stream",
}


def _build_tts_payload(
    text: str,
    config: TTSConfig,
    *,
    reference_id: Optional[str],
    references: Optional[list[ReferenceAudio]],
    format: Optional[AudioFormat],
    latency: Optional[LatencyMode],
    speed: Optional[float],
    language: Optional[str],
) -> bytes:
    """Build the MessagePack request body; direct parameters override config."""
    request = _config_to_tts_request(config, text)
    if reference_id is not None:
        request.reference_id = reference_id
    if references is not None:
        request.references = references
    if format is not None:
        request.format = format
    if latency is not None:
        request.latency = latency
    if speed is not None:
        request.prosody = Prosody.from_speed_override(speed, base=config.prosody)
    if language is not None:
        request.language = language
    return ormsgpack.packb(request.model_dump(exclude_none=True))


def _parse_timestamp_event(sse: ServerSentEvent) -> Optional[TTSTimestampEvent]:
    """Turn one SSE event into a TTSTimestampEvent; None for events to skip."""
    if sse.event == "error":
        raise FishAudioError(f"Text-to-speech stream failed: {sse.data}")
    if sse.event != "message":
        return None
    try:
        payload = json.loads(sse.data)
        if not isinstance(payload, dict):
            raise TypeError("event payload is not a JSON object")
        payload["audio"] = base64.b64decode(payload.pop("audio_base64"), validate=True)
        return TTSTimestampEvent.model_validate(payload)
    except (ValueError, KeyError, TypeError, binascii.Error) as exc:
        raise FishAudioError(
            f"Unexpected event in text-to-speech stream: {sse.data[:200]}"
        ) from exc


class TTSClient:
    """Synchronous TTS operations."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def stream(
        self,
        *,
        text: str,
        reference_id: Optional[str] = None,
        references: Optional[list[ReferenceAudio]] = None,
        format: Optional[AudioFormat] = None,
        latency: Optional[LatencyMode] = None,
        speed: Optional[float] = None,
        language: Optional[str] = None,
        config: TTSConfig = TTSConfig(),  # noqa: B008 - never mutated
        model: Union[Model, str] = "s2.1-pro",
        request_options: Optional[RequestOptions] = None,
    ) -> AudioStream:
        """
        Stream text-to-speech audio chunks.

        Args:
            text: Text to synthesize
            reference_id: Voice reference ID (overrides config.reference_id if provided)
            references: Reference audio samples (overrides config.references if provided)
            format: Audio format - "mp3", "wav", "pcm", or "opus" (overrides config.format if provided)
            latency: Latency mode - "normal" or "balanced" (overrides config.latency if provided)
            speed: Speech speed multiplier, e.g. 1.5 for 1.5x speed (overrides config.prosody.speed if provided)
            language: BCP-47 tag of the text, e.g. "es-MX", for text normalization (overrides config.language if provided)
            config: TTS configuration (audio settings, voice, model parameters)
            model: TTS model to use. Deprecated models ("s1", which will be
                retired on December 31, 2026, and "speech-1.5"/"speech-1.6")
                emit a FutureWarning.
            request_options: Request-level overrides

        Returns:
            AudioStream object that can be iterated for audio chunks

        Example:
            ```python
            from fishaudio import FishAudio

            client = FishAudio(api_key="...")

            # Stream and process chunks
            for chunk in client.tts.stream(text="Hello world"):
                process_audio_chunk(chunk)

            # Or collect all at once
            audio = client.tts.stream(text="Hello world").collect()
            ```
        """
        warn_if_deprecated_model(model)

        # Build request payload from config
        request = _config_to_tts_request(config, text)

        # Apply direct parameters (always override config when provided)
        if reference_id is not None:
            request.reference_id = reference_id

        if references is not None:
            request.references = references

        if format is not None:
            request.format = format

        if latency is not None:
            request.latency = latency

        if speed is not None:
            request.prosody = Prosody.from_speed_override(speed, base=config.prosody)

        if language is not None:
            request.language = language

        payload = request.model_dump(exclude_none=True)

        # Send the request and return once headers arrive; the body is read
        # lazily so chunks reach the caller as the server produces them.
        response = self._client.request(
            "POST",
            "/v1/tts",
            headers={"Content-Type": "application/msgpack", "model": model},
            content=ormsgpack.packb(payload),
            request_options=request_options,
            stream=True,
        )

        # Create generator and wrap with AudioStream
        def _stream():
            try:
                for chunk in response.iter_bytes():
                    if chunk:
                        yield chunk
            finally:
                response.close()

        return AudioStream(_stream(), on_close=response.close, headers=response.headers)

    def convert(
        self,
        *,
        text: str,
        reference_id: Optional[str] = None,
        references: Optional[list[ReferenceAudio]] = None,
        format: Optional[AudioFormat] = None,
        latency: Optional[LatencyMode] = None,
        speed: Optional[float] = None,
        language: Optional[str] = None,
        config: TTSConfig = TTSConfig(),  # noqa: B008 - never mutated
        model: Union[Model, str] = "s2.1-pro",
        request_options: Optional[RequestOptions] = None,
    ) -> bytes:
        """
        Convert text to speech and return complete audio as bytes.

        This is a convenience method that streams all audio chunks and combines them.
        For chunk-by-chunk processing, use stream() instead.

        Args:
            text: Text to synthesize
            reference_id: Voice reference ID (overrides config.reference_id if provided)
            references: Reference audio samples (overrides config.references if provided)
            format: Audio format - "mp3", "wav", "pcm", or "opus" (overrides config.format if provided)
            latency: Latency mode - "normal" or "balanced" (overrides config.latency if provided)
            speed: Speech speed multiplier, e.g. 1.5 for 1.5x speed (overrides config.prosody.speed if provided)
            language: BCP-47 tag of the text, e.g. "es-MX", for text normalization (overrides config.language if provided)
            config: TTS configuration (audio settings, voice, model parameters)
            model: TTS model to use. Deprecated models ("s1", which will be
                retired on December 31, 2026, and "speech-1.5"/"speech-1.6")
                emit a FutureWarning.
            request_options: Request-level overrides

        Returns:
            Complete audio as bytes

        Example:
            ```python
            from fishaudio import FishAudio
            from fishaudio.utils import play, save

            client = FishAudio(api_key="...")

            # Get complete audio
            audio = client.tts.convert(text="Hello world")

            # Play it
            play(audio)

            # Or save it
            save(audio, "output.mp3")
            ```
        """
        return self.stream(
            text=text,
            reference_id=reference_id,
            references=references,
            format=format,
            latency=latency,
            speed=speed,
            language=language,
            config=config,
            model=model,
            request_options=request_options,
        ).collect()

    def stream_with_timestamps(
        self,
        *,
        text: str,
        reference_id: Optional[str] = None,
        references: Optional[list[ReferenceAudio]] = None,
        format: Optional[AudioFormat] = None,
        latency: Optional[LatencyMode] = None,
        speed: Optional[float] = None,
        language: Optional[str] = None,
        config: TTSConfig = TTSConfig(),  # noqa: B008 - never mutated
        model: Union[Model, str] = "s2.1-pro",
        request_options: Optional[RequestOptions] = None,
    ) -> TTSTimestampStream:
        """
        Stream text-to-speech audio together with word-level timestamps.

        Each event carries the next audio bytes and the newest timing snapshot.
        The returned stream keeps the timings up to date in `stream.segments`.

        Args:
            text: Text to synthesize
            reference_id: Voice reference ID (overrides config.reference_id if provided)
            references: Reference audio samples (overrides config.references if provided)
            format: Audio format - "mp3", "wav", "pcm", or "opus" (overrides config.format if provided).
                "opus" is the best fit for playing audio while it streams; "wav" and "pcm"
                are uncompressed, which keeps sample positions exact.
            latency: Latency mode - "normal" or "balanced" (overrides config.latency if provided)
            speed: Speech speed multiplier, e.g. 1.5 for 1.5x speed (overrides config.prosody.speed if provided)
            language: BCP-47 tag of the text, e.g. "es-MX", for text normalization (overrides config.language if provided)
            config: TTS configuration (audio settings, voice, model parameters)
            model: TTS model to use. Deprecated models ("s1", which will be
                retired on December 31, 2026, and "speech-1.5"/"speech-1.6")
                emit a FutureWarning.
            request_options: Request-level overrides

        Returns:
            TTSTimestampStream that yields TTSTimestampEvent objects

        Example:
            ```python
            from fishaudio import FishAudio

            client = FishAudio(api_key="...")

            with client.tts.stream_with_timestamps(text="Hello world") as stream:
                for event in stream:
                    player.write(event.audio)
                    show_captions(stream.segments)  # timings received so far

            # Or collect the audio and final timings at once
            result = client.tts.stream_with_timestamps(text="Hello world").collect()
            ```
        """
        warn_if_deprecated_model(model)

        content = _build_tts_payload(
            text,
            config,
            reference_id=reference_id,
            references=references,
            format=format,
            latency=latency,
            speed=speed,
            language=language,
        )

        # Return once headers arrive; events are read lazily as they are produced.
        response = self._client.request(
            "POST",
            _TIMESTAMP_PATH,
            headers={**_TIMESTAMP_HEADERS, "model": model},
            content=content,
            request_options=request_options,
            stream=True,
        )

        def _events():
            decoder = SSEDecoder()
            try:
                for chunk in response.iter_bytes():
                    for sse in decoder.feed(chunk):
                        event = _parse_timestamp_event(sse)
                        if event is not None:
                            yield event
            finally:
                response.close()

        return TTSTimestampStream(
            _events(), on_close=response.close, headers=response.headers
        )

    def convert_with_timestamps(
        self,
        *,
        text: str,
        reference_id: Optional[str] = None,
        references: Optional[list[ReferenceAudio]] = None,
        format: Optional[AudioFormat] = None,
        latency: Optional[LatencyMode] = None,
        speed: Optional[float] = None,
        language: Optional[str] = None,
        config: TTSConfig = TTSConfig(),  # noqa: B008 - never mutated
        model: Union[Model, str] = "s2.1-pro",
        request_options: Optional[RequestOptions] = None,
    ) -> TTSTimestampResult:
        """
        Convert text to speech and return the audio with word-level timestamps.

        This is a convenience method that reads the whole stream. To use audio
        and timings while they arrive, use stream_with_timestamps() instead.

        Args:
            text: Text to synthesize
            reference_id: Voice reference ID (overrides config.reference_id if provided)
            references: Reference audio samples (overrides config.references if provided)
            format: Audio format - "mp3", "wav", "pcm", or "opus" (overrides config.format if provided).
                "opus" is the best fit for playing audio while it streams; "wav" and "pcm"
                are uncompressed, which keeps sample positions exact.
            latency: Latency mode - "normal" or "balanced" (overrides config.latency if provided)
            speed: Speech speed multiplier, e.g. 1.5 for 1.5x speed (overrides config.prosody.speed if provided)
            language: BCP-47 tag of the text, e.g. "es-MX", for text normalization (overrides config.language if provided)
            config: TTS configuration (audio settings, voice, model parameters)
            model: TTS model to use. Deprecated models ("s1", which will be
                retired on December 31, 2026, and "speech-1.5"/"speech-1.6")
                emit a FutureWarning.
            request_options: Request-level overrides

        Returns:
            TTSTimestampResult with the complete audio, the timing of each word
            in seconds from the start of the audio, and the audio duration.
            When the API has no timings for the text (for example text without
            words), `segments` is empty and `duration` is None.

        Example:
            ```python
            from fishaudio import FishAudio
            from fishaudio.utils import save

            client = FishAudio(api_key="...")

            result = client.tts.convert_with_timestamps(text="Hello world")
            save(result.audio, "output.mp3")

            for segment in result.segments:
                print(f"{segment.start:.2f}-{segment.end:.2f} {segment.text}")
            ```
        """
        return self.stream_with_timestamps(
            text=text,
            reference_id=reference_id,
            references=references,
            format=format,
            latency=latency,
            speed=speed,
            language=language,
            config=config,
            model=model,
            request_options=request_options,
        ).collect()

    @_warns_when_called
    def stream_websocket(
        self,
        text_stream: Iterable[Union[str, TextEvent, FlushEvent]],
        *,
        reference_id: Optional[str] = None,
        references: Optional[list[ReferenceAudio]] = None,
        format: Optional[AudioFormat] = None,
        latency: Optional[LatencyMode] = None,
        speed: Optional[float] = None,
        language: Optional[str] = None,
        config: TTSConfig = TTSConfig(),  # noqa: B008 - never mutated
        model: Union[Model, str] = "s2.1-pro",
        max_workers: int = 10,
        ws_options: Optional[WebSocketOptions] = None,
    ) -> Iterator[bytes]:
        """
        Stream text and receive audio in real-time via WebSocket.

        Perfect for conversational AI, live captioning, and streaming applications.

        Args:
            text_stream: Iterator of text chunks to stream. If it raises,
                the stream ends and raises that same exception. If the stream
                ends first (the server finishes, an error, or you close it),
                the SDK stops reading it: a read already waiting completes in
                the worker thread and its text is not sent. When the stream
                ends, however it ends, the SDK closes a generator text_stream
                it has started reading (`close()`) on the worker thread that
                read it, once its last read has returned, so its `finally`
                blocks run there; the stream does not wait for that. One it
                never read (the connection failed first) and other iterables
                are not closed.
                Like a read that never returns, cleanup that never finishes
                keeps the worker thread, and with it the interpreter's exit.
            reference_id: Voice reference ID (overrides config.reference_id if provided)
            references: Reference audio samples (overrides config.references if provided)
            format: Audio format - "mp3", "wav", "pcm", or "opus" (overrides config.format if provided)
            latency: Latency mode - "normal" or "balanced" (overrides config.latency if provided)
            speed: Speech speed multiplier, e.g. 1.5 for 1.5x speed (overrides config.prosody.speed if provided)
            language: BCP-47 tag of the text, e.g. "es-MX", for text normalization (overrides config.language if provided)
            config: TTS configuration (audio settings, voice, model parameters)
            model: TTS model to use. Deprecated models ("s1", which will be
                retired on December 31, 2026, and "speech-1.5"/"speech-1.6")
                emit a FutureWarning.
            max_workers: ThreadPoolExecutor workers for concurrent sender
            ws_options: WebSocket connection options for configuring timeouts, message size limits, etc.
                Useful for long-running generations that may exceed default timeout values.
                See WebSocketOptions class for available parameters.

        Returns:
            Iterator of audio bytes. To stop reading early, close it (for
            example with `contextlib.closing`): a plain `break` leaves the
            connection open and the text sender running until it is closed.

        Example:
            ```python
            from fishaudio import FishAudio, TTSConfig, ReferenceAudio, WebSocketOptions

            client = FishAudio(api_key="...")

            def text_generator():
                yield "Hello, "
                yield "this is "
                yield "streaming text!"

            # Simple usage with defaults
            with open("output.mp3", "wb") as f:
                for audio_chunk in client.tts.stream_websocket(text_generator()):
                    f.write(audio_chunk)

            # With format and speed parameters
            with open("output.wav", "wb") as f:
                for audio_chunk in client.tts.stream_websocket(
                    text_generator(),
                    format="wav",
                    speed=1.3
                ):
                    f.write(audio_chunk)

            # With reference_id parameter
            with open("output.mp3", "wb") as f:
                for audio_chunk in client.tts.stream_websocket(text_generator(), reference_id="your_model_id"):
                    f.write(audio_chunk)

            # With references parameter
            with open("output.mp3", "wb") as f:
                for audio_chunk in client.tts.stream_websocket(
                    text_generator(),
                    references=[ReferenceAudio(audio=audio_bytes, text="sample")]
                ):
                    f.write(audio_chunk)

            # With WebSocket options for long-running generations
            # Useful if you're generating very long responses that may take >20 seconds
            ws_options = WebSocketOptions(keepalive_ping_timeout_seconds=60.0)
            with open("output.mp3", "wb") as f:
                for audio_chunk in client.tts.stream_websocket(
                    text_generator(),
                    ws_options=ws_options
                ):
                    f.write(audio_chunk)

            # Parameters override config values
            config = TTSConfig(format="mp3", latency="balanced")
            with open("output.wav", "wb") as f:
                for audio_chunk in client.tts.stream_websocket(
                    text_generator(),
                    format="wav",  # Parameter wins
                    config=config
                ):
                    f.write(audio_chunk)
            ```
        """
        # Build TTSRequest from config
        tts_request = _config_to_tts_request(config, text="")

        # Apply direct parameters (always override config when provided)
        if reference_id is not None:
            tts_request.reference_id = reference_id

        if references is not None:
            tts_request.references = references

        if format is not None:
            tts_request.format = format

        if latency is not None:
            tts_request.latency = latency

        if speed is not None:
            tts_request.prosody = Prosody.from_speed_override(
                speed, base=config.prosody
            )

        if language is not None:
            tts_request.language = language

        # Encoded before connecting: a request that cannot be encoded raises
        # here instead of leaving the server waiting for it.
        start_message = ormsgpack.packb(StartEvent(request=tts_request).model_dump())

        # Prepare WebSocket connection kwargs
        ws_kwargs = ws_options.to_httpx_ws_kwargs() if ws_options else {}
        headers = _handshake_headers(self._client, model, ws_options)

        executor = ThreadPoolExecutor(max_workers=max_workers)
        sender_future: Optional[Future[None]] = None

        try:
            ws: WebSocketSession
            with connect_ws(
                "/v1/tts/live",
                client=self._client.client,
                headers=headers,
                **ws_kwargs,
            ) as ws:
                stopped = threading.Event()
                # Why text_stream failed, set by the sender; the receive loop
                # raises it instead of waiting for audio that will not come.
                failure: list[BaseException] = []
                # Any other error of the sender (a send). The receive loop
                # raises it once the server has nothing more to say.
                sender_error: list[BaseException] = []
                read_from = [False]  # whether the SDK has read text_stream

                def sender():
                    try:
                        ws.send_bytes(start_message)
                        # Check before each read as well as after it: once the
                        # stream is over, text_stream is not read again.
                        # Errors of text_stream itself, and of turning its
                        # items into messages (bad data from the caller), end
                        # the stream: BaseException too, so that one such as
                        # CancelledError is not taken for success.
                        try:
                            items = iter(text_stream)
                        except BaseException as e:  # noqa: BLE001 - re-raised to the consumer
                            failure.append(e)
                            return
                        while not stopped.is_set():
                            # From the first read on, closing it is the SDK's.
                            read_from[0] = True
                            try:
                                item = next(items)
                            except StopIteration:
                                # text_stream can end after the stream has.
                                if not stopped.is_set():
                                    ws.send_bytes(
                                        ormsgpack.packb(CloseEvent().model_dump())
                                    )
                                return
                            except BaseException as e:  # noqa: BLE001 - re-raised to the consumer
                                if not stopped.is_set():
                                    failure.append(e)
                                return
                            if stopped.is_set():
                                return
                            try:
                                # Normalize strings to TextEvent
                                event = _normalize_to_event(item)
                                message = ormsgpack.packb(event.model_dump())
                            except BaseException as e:  # noqa: BLE001 - re-raised to the consumer
                                failure.append(e)
                                return
                            ws.send_bytes(message)
                    except BaseException as e:  # noqa: BLE001 - re-raised to the consumer
                        # A send error. Recorded before the cleanup below,
                        # which can take a while, so the receive loop sees it
                        # at once.
                        if not stopped.is_set():
                            sender_error.append(e)
                    finally:
                        # By this thread, which ran it: a generator cannot be
                        # closed from another thread while it is running, and
                        # what it holds may belong to the thread that made it.
                        # One the SDK never read from is left to the caller.
                        if read_from[0]:
                            _close_text_stream(text_stream)

                sender_future = executor.submit(sender)

                try:
                    # Process incoming audio messages
                    yield from iter_websocket_audio(
                        ws,
                        failure=lambda: failure[0] if failure else None,
                        poll_seconds=_POLL_SECONDS,
                        send_failed=lambda: sender_error[0] if sender_error else None,
                    )

                    # The server finished. It can do that while text_stream is
                    # still waiting for input: do not wait for it then. A
                    # failed text_stream still fails the stream; a failed send
                    # does not, once the server has finished.
                    stopped.set()
                    if failure:
                        raise failure[0]
                finally:
                    # Runs when the stream ends: it finished, it raised (an error
                    # event, a disconnect, a failed text_stream), or the caller
                    # closed it. A plain `break` does not close it. The sender
                    # then stops before its next read or send, and closes
                    # text_stream. A thread cannot be interrupted while
                    # text_stream itself blocks: it returns once text_stream
                    # yields or ends, without sending anything more. The stream
                    # does not wait for that.
                    stopped.set()
                    # Stop httpx-ws's reader thread before the socket is closed so it
                    # cannot read from a reused fd belonging to the next connection.
                    drain_reader(ws)
        finally:
            # A sender that never ran has not read text_stream: it stays the
            # caller's, untouched.
            if sender_future is not None:
                sender_future.cancel()
            executor.shutdown(wait=False)


class AsyncTTSClient:
    """Asynchronous TTS operations."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    async def stream(
        self,
        *,
        text: str,
        reference_id: Optional[str] = None,
        references: Optional[list[ReferenceAudio]] = None,
        format: Optional[AudioFormat] = None,
        latency: Optional[LatencyMode] = None,
        speed: Optional[float] = None,
        language: Optional[str] = None,
        config: TTSConfig = TTSConfig(),  # noqa: B008 - never mutated
        model: Union[Model, str] = "s2.1-pro",
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncAudioStream:
        """
        Stream text-to-speech audio chunks (async).

        Args:
            text: Text to synthesize
            reference_id: Voice reference ID (overrides config.reference_id if provided)
            references: Reference audio samples (overrides config.references if provided)
            format: Audio format - "mp3", "wav", "pcm", or "opus" (overrides config.format if provided)
            latency: Latency mode - "normal" or "balanced" (overrides config.latency if provided)
            speed: Speech speed multiplier, e.g. 1.5 for 1.5x speed (overrides config.prosody.speed if provided)
            language: BCP-47 tag of the text, e.g. "es-MX", for text normalization (overrides config.language if provided)
            config: TTS configuration (audio settings, voice, model parameters)
            model: TTS model to use. Deprecated models ("s1", which will be
                retired on December 31, 2026, and "speech-1.5"/"speech-1.6")
                emit a FutureWarning.
            request_options: Request-level overrides

        Returns:
            AsyncAudioStream object that can be iterated for audio chunks

        Example:
            ```python
            from fishaudio import AsyncFishAudio

            client = AsyncFishAudio(api_key="...")

            # Stream and process chunks
            async for chunk in await client.tts.stream(text="Hello world"):
                await process_audio_chunk(chunk)

            # Or collect all at once
            stream = await client.tts.stream(text="Hello world")
            audio = await stream.collect()
            ```
        """
        warn_if_deprecated_model(model)

        # Build request payload from config
        request = _config_to_tts_request(config, text)

        # Apply direct parameters (always override config when provided)
        if reference_id is not None:
            request.reference_id = reference_id

        if references is not None:
            request.references = references

        if format is not None:
            request.format = format

        if latency is not None:
            request.latency = latency

        if speed is not None:
            request.prosody = Prosody.from_speed_override(speed, base=config.prosody)

        if language is not None:
            request.language = language

        payload = request.model_dump(exclude_none=True)

        # Send the request and return once headers arrive; the body is read
        # lazily so chunks reach the caller as the server produces them.
        response = await self._client.request(
            "POST",
            "/v1/tts",
            headers={"Content-Type": "application/msgpack", "model": model},
            content=ormsgpack.packb(payload),
            request_options=request_options,
            stream=True,
        )

        # Create async generator and wrap with AsyncAudioStream
        async def _stream():
            try:
                async for chunk in response.aiter_bytes():
                    if chunk:
                        yield chunk
            finally:
                await response.aclose()

        return AsyncAudioStream(
            _stream(), on_close=response.aclose, headers=response.headers
        )

    async def convert(
        self,
        *,
        text: str,
        reference_id: Optional[str] = None,
        references: Optional[list[ReferenceAudio]] = None,
        format: Optional[AudioFormat] = None,
        latency: Optional[LatencyMode] = None,
        speed: Optional[float] = None,
        language: Optional[str] = None,
        config: TTSConfig = TTSConfig(),  # noqa: B008 - never mutated
        model: Union[Model, str] = "s2.1-pro",
        request_options: Optional[RequestOptions] = None,
    ) -> bytes:
        """
        Convert text to speech and return complete audio as bytes (async).

        This is a convenience method that streams all audio chunks and combines them.
        For chunk-by-chunk processing, use stream() instead.

        Args:
            text: Text to synthesize
            reference_id: Voice reference ID (overrides config.reference_id if provided)
            references: Reference audio samples (overrides config.references if provided)
            format: Audio format - "mp3", "wav", "pcm", or "opus" (overrides config.format if provided)
            latency: Latency mode - "normal" or "balanced" (overrides config.latency if provided)
            speed: Speech speed multiplier, e.g. 1.5 for 1.5x speed (overrides config.prosody.speed if provided)
            language: BCP-47 tag of the text, e.g. "es-MX", for text normalization (overrides config.language if provided)
            config: TTS configuration (audio settings, voice, model parameters)
            model: TTS model to use. Deprecated models ("s1", which will be
                retired on December 31, 2026, and "speech-1.5"/"speech-1.6")
                emit a FutureWarning.
            request_options: Request-level overrides

        Returns:
            Complete audio as bytes

        Example:
            ```python
            from fishaudio import AsyncFishAudio
            from fishaudio.utils import play, save

            client = AsyncFishAudio(api_key="...")

            # Get complete audio
            audio = await client.tts.convert(text="Hello world")

            # Play it
            play(audio)

            # Or save it
            save(audio, "output.mp3")
            ```
        """
        stream = await self.stream(
            text=text,
            reference_id=reference_id,
            references=references,
            format=format,
            latency=latency,
            speed=speed,
            language=language,
            config=config,
            model=model,
            request_options=request_options,
        )
        return await stream.collect()

    async def stream_with_timestamps(
        self,
        *,
        text: str,
        reference_id: Optional[str] = None,
        references: Optional[list[ReferenceAudio]] = None,
        format: Optional[AudioFormat] = None,
        latency: Optional[LatencyMode] = None,
        speed: Optional[float] = None,
        language: Optional[str] = None,
        config: TTSConfig = TTSConfig(),  # noqa: B008 - never mutated
        model: Union[Model, str] = "s2.1-pro",
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncTTSTimestampStream:
        """
        Stream text-to-speech audio together with word-level timestamps (async).

        Each event carries the next audio bytes and the newest timing snapshot.
        The returned stream keeps the timings up to date in `stream.segments`.

        Args:
            text: Text to synthesize
            reference_id: Voice reference ID (overrides config.reference_id if provided)
            references: Reference audio samples (overrides config.references if provided)
            format: Audio format - "mp3", "wav", "pcm", or "opus" (overrides config.format if provided).
                "opus" is the best fit for playing audio while it streams; "wav" and "pcm"
                are uncompressed, which keeps sample positions exact.
            latency: Latency mode - "normal" or "balanced" (overrides config.latency if provided)
            speed: Speech speed multiplier, e.g. 1.5 for 1.5x speed (overrides config.prosody.speed if provided)
            language: BCP-47 tag of the text, e.g. "es-MX", for text normalization (overrides config.language if provided)
            config: TTS configuration (audio settings, voice, model parameters)
            model: TTS model to use. Deprecated models ("s1", which will be
                retired on December 31, 2026, and "speech-1.5"/"speech-1.6")
                emit a FutureWarning.
            request_options: Request-level overrides

        Returns:
            AsyncTTSTimestampStream that yields TTSTimestampEvent objects

        Example:
            ```python
            from fishaudio import AsyncFishAudio

            client = AsyncFishAudio(api_key="...")

            async with await client.tts.stream_with_timestamps(text="Hello world") as stream:
                async for event in stream:
                    await player.write(event.audio)
                    show_captions(stream.segments)  # timings received so far

            # Or collect the audio and final timings at once
            stream = await client.tts.stream_with_timestamps(text="Hello world")
            result = await stream.collect()
            ```
        """
        warn_if_deprecated_model(model)

        content = _build_tts_payload(
            text,
            config,
            reference_id=reference_id,
            references=references,
            format=format,
            latency=latency,
            speed=speed,
            language=language,
        )

        # Return once headers arrive; events are read lazily as they are produced.
        response = await self._client.request(
            "POST",
            _TIMESTAMP_PATH,
            headers={**_TIMESTAMP_HEADERS, "model": model},
            content=content,
            request_options=request_options,
            stream=True,
        )

        async def _events():
            decoder = SSEDecoder()
            try:
                async for chunk in response.aiter_bytes():
                    for sse in decoder.feed(chunk):
                        event = _parse_timestamp_event(sse)
                        if event is not None:
                            yield event
            finally:
                await response.aclose()

        return AsyncTTSTimestampStream(
            _events(), on_close=response.aclose, headers=response.headers
        )

    async def convert_with_timestamps(
        self,
        *,
        text: str,
        reference_id: Optional[str] = None,
        references: Optional[list[ReferenceAudio]] = None,
        format: Optional[AudioFormat] = None,
        latency: Optional[LatencyMode] = None,
        speed: Optional[float] = None,
        language: Optional[str] = None,
        config: TTSConfig = TTSConfig(),  # noqa: B008 - never mutated
        model: Union[Model, str] = "s2.1-pro",
        request_options: Optional[RequestOptions] = None,
    ) -> TTSTimestampResult:
        """
        Convert text to speech and return the audio with word-level timestamps (async).

        This is a convenience method that reads the whole stream. To use audio
        and timings while they arrive, use stream_with_timestamps() instead.

        Args:
            text: Text to synthesize
            reference_id: Voice reference ID (overrides config.reference_id if provided)
            references: Reference audio samples (overrides config.references if provided)
            format: Audio format - "mp3", "wav", "pcm", or "opus" (overrides config.format if provided).
                "opus" is the best fit for playing audio while it streams; "wav" and "pcm"
                are uncompressed, which keeps sample positions exact.
            latency: Latency mode - "normal" or "balanced" (overrides config.latency if provided)
            speed: Speech speed multiplier, e.g. 1.5 for 1.5x speed (overrides config.prosody.speed if provided)
            language: BCP-47 tag of the text, e.g. "es-MX", for text normalization (overrides config.language if provided)
            config: TTS configuration (audio settings, voice, model parameters)
            model: TTS model to use. Deprecated models ("s1", which will be
                retired on December 31, 2026, and "speech-1.5"/"speech-1.6")
                emit a FutureWarning.
            request_options: Request-level overrides

        Returns:
            TTSTimestampResult with the complete audio, the timing of each word
            in seconds from the start of the audio, and the audio duration.
            When the API has no timings for the text (for example text without
            words), `segments` is empty and `duration` is None.

        Example:
            ```python
            from fishaudio import AsyncFishAudio
            from fishaudio.utils import save

            client = AsyncFishAudio(api_key="...")

            result = await client.tts.convert_with_timestamps(text="Hello world")
            save(result.audio, "output.mp3")

            for segment in result.segments:
                print(f"{segment.start:.2f}-{segment.end:.2f} {segment.text}")
            ```
        """
        stream = await self.stream_with_timestamps(
            text=text,
            reference_id=reference_id,
            references=references,
            format=format,
            latency=latency,
            speed=speed,
            language=language,
            config=config,
            model=model,
            request_options=request_options,
        )
        return await stream.collect()

    @_warns_when_called
    async def stream_websocket(
        self,
        text_stream: AsyncIterable[Union[str, TextEvent, FlushEvent]],
        *,
        reference_id: Optional[str] = None,
        references: Optional[list[ReferenceAudio]] = None,
        format: Optional[AudioFormat] = None,
        latency: Optional[LatencyMode] = None,
        speed: Optional[float] = None,
        language: Optional[str] = None,
        config: TTSConfig = TTSConfig(),  # noqa: B008 - never mutated
        model: Union[Model, str] = "s2.1-pro",
        ws_options: Optional[WebSocketOptions] = None,
    ):
        """
        Stream text and receive audio in real-time via WebSocket (async).

        Perfect for conversational AI, live captioning, and streaming applications.

        Args:
            text_stream: Async iterator of text chunks to stream. If it
                raises, the stream ends and raises that same exception; if it
                is cancelled, the stream raises WebSocketError instead, so the
                cancellation is not mistaken for one of your task. If the
                stream ends first (the server finishes, an error, or you close
                it), the SDK stops reading it and cancels the task sending it;
                nothing more is sent. When the stream ends, however it ends,
                the SDK closes an async-generator text_stream it has started
                reading (`aclose()`), so its `finally` blocks run; it waits
                for that at most one second. One it never read (the connection
                failed first) and other async iterables are not closed.
            reference_id: Voice reference ID (overrides config.reference_id if provided)
            references: Reference audio samples (overrides config.references if provided)
            format: Audio format - "mp3", "wav", "pcm", or "opus" (overrides config.format if provided)
            latency: Latency mode - "normal" or "balanced" (overrides config.latency if provided)
            speed: Speech speed multiplier, e.g. 1.5 for 1.5x speed (overrides config.prosody.speed if provided)
            language: BCP-47 tag of the text, e.g. "es-MX", for text normalization (overrides config.language if provided)
            config: TTS configuration (audio settings, voice, model parameters)
            model: TTS model to use. Deprecated models ("s1", which will be
                retired on December 31, 2026, and "speech-1.5"/"speech-1.6")
                emit a FutureWarning.
            ws_options: WebSocket connection options for configuring timeouts, message size limits, etc.
                Useful for long-running generations that may exceed default timeout values.
                See WebSocketOptions class for available parameters.

        Returns:
            Async iterator of audio bytes. To stop reading early, close it with
            `await stream.aclose()` (or `contextlib.aclosing` on Python 3.10+):
            a plain `break` leaves the connection open and the text sender
            running until it is closed.

        Example:
            ```python
            from fishaudio import AsyncFishAudio, TTSConfig, ReferenceAudio, WebSocketOptions

            client = AsyncFishAudio(api_key="...")

            async def text_generator():
                yield "Hello, "
                yield "this is "
                yield "async streaming!"

            # Simple usage with defaults
            async with aiofiles.open("output.mp3", "wb") as f:
                async for audio_chunk in client.tts.stream_websocket(text_generator()):
                    await f.write(audio_chunk)

            # With format and speed parameters
            async with aiofiles.open("output.wav", "wb") as f:
                async for audio_chunk in client.tts.stream_websocket(
                    text_generator(),
                    format="wav",
                    speed=1.3
                ):
                    await f.write(audio_chunk)

            # With reference_id parameter
            async with aiofiles.open("output.mp3", "wb") as f:
                async for audio_chunk in client.tts.stream_websocket(text_generator(), reference_id="your_model_id"):
                    await f.write(audio_chunk)

            # With references parameter
            async with aiofiles.open("output.mp3", "wb") as f:
                async for audio_chunk in client.tts.stream_websocket(
                    text_generator(),
                    references=[ReferenceAudio(audio=audio_bytes, text="sample")]
                ):
                    await f.write(audio_chunk)

            # With WebSocket options for long-running generations
            # Useful if you're generating very long responses that may take >20 seconds
            ws_options = WebSocketOptions(keepalive_ping_timeout_seconds=60.0)
            async with aiofiles.open("output.mp3", "wb") as f:
                async for audio_chunk in client.tts.stream_websocket(
                    text_generator(),
                    ws_options=ws_options
                ):
                    await f.write(audio_chunk)

            # Parameters override config values
            config = TTSConfig(format="mp3", latency="balanced")
            async with aiofiles.open("output.wav", "wb") as f:
                async for audio_chunk in client.tts.stream_websocket(
                    text_generator(),
                    format="wav",  # Parameter wins
                    config=config
                ):
                    await f.write(audio_chunk)
            ```
        """
        # Build TTSRequest from config
        tts_request = _config_to_tts_request(config, text="")

        # Apply direct parameters (always override config when provided)
        if reference_id is not None:
            tts_request.reference_id = reference_id

        if references is not None:
            tts_request.references = references

        if format is not None:
            tts_request.format = format

        if latency is not None:
            tts_request.latency = latency

        if speed is not None:
            tts_request.prosody = Prosody.from_speed_override(
                speed, base=config.prosody
            )

        if language is not None:
            tts_request.language = language

        # Encoded before connecting: a request that cannot be encoded raises
        # here instead of leaving the server waiting for it.
        start_message = ormsgpack.packb(StartEvent(request=tts_request).model_dump())

        # Prepare WebSocket connection kwargs
        ws_kwargs = ws_options.to_httpx_ws_kwargs() if ws_options else {}
        headers = _handshake_headers(self._client, model, ws_options)

        connect = functools.partial(
            aconnect_ws,
            "/v1/tts/live",
            client=self._client.client,
            headers=headers,
            **ws_kwargs,
        )
        # Set when the stream ends. Cancelling the sender is not enough on
        # its own: a text_stream may catch the cancellation and yield again.
        stopped = asyncio.Event()
        # Why text_stream failed; raised to the caller in place of audio that
        # will not come, and over anything already queued.
        failure: list[BaseException] = []
        # Audio chunks, then _End, handed from the session task to this
        # generator one at a time; _WAKE when text_stream fails.
        chunks: asyncio.Queue[Any] = asyncio.Queue()
        session = asyncio.create_task(
            _run_tts_session(
                connect, start_message, text_stream, chunks, failure, stopped
            )
        )
        try:
            while True:
                item = await _next_chunk(chunks, session)
                chunks.task_done()
                if failure:
                    raise failure[0]
                if isinstance(item, _End):
                    if item.error is not None:
                        raise item.error
                    break
                yield item
        finally:
            # Runs when the stream ends: it finished, it raised, or the
            # caller closed it (aclose(), or the generator was finalized). A
            # plain `break` does not close it. The connection lives in the
            # session task, so this generator holds nothing that must be
            # closed by the task that opened it; cancelling the session
            # closes it. The wait is bounded like the session's own cleanup.
            stopped.set()
            if not session.done():
                session.cancel()
                await asyncio.wait(
                    {session}, timeout=_SENDER_CLEANUP_SECONDS + _CLOSE_WRITE_SECONDS
                )
            session.add_done_callback(_retrieve_exception)


async def _next_chunk(
    chunks: "asyncio.Queue[Any]", session: "asyncio.Task[None]"
) -> Any:
    """The next item the session task queued.

    The session queues _End last whenever it ends by itself. One ended by a
    BaseException that is not an Exception (a handshake whose request hook
    was cancelled, for example) queues nothing, so waiting on the queue alone
    would wait forever: wait for the queue and the session together, as
    asr_realtime.py does, and raise what ended the session.
    """
    getter = asyncio.ensure_future(chunks.get())
    try:
        await asyncio.wait({getter, session}, return_when=asyncio.FIRST_COMPLETED)
    finally:
        if not getter.done():
            getter.cancel()
    if getter.done() and not getter.cancelled():
        return getter.result()
    with contextlib.suppress(asyncio.QueueEmpty):
        return chunks.get_nowait()
    if session.cancelled():
        raise asyncio.CancelledError()
    error = session.exception()
    assert error is not None  # a session that returns has queued _End
    raise error


async def _run_tts_session(
    connect: Callable[[], Any],
    start_message: bytes,
    text_stream: Any,
    chunks: "asyncio.Queue[Any]",
    failure: list[BaseException],
    stopped: asyncio.Event,
) -> None:
    """Run one async TTS stream from connect to close, inside a single task.

    httpx-ws keeps an anyio task group open for the lifetime of the
    connection. It must be exited by the task that entered it, and newer
    httpx-ws wraps an exception that crosses it in an ExceptionGroup. An async
    generator can promise neither (it may be finalized from another task), so
    the connection lives here, errors are caught inside the connection block,
    and the outcome is handed to the generator as _End(error). Same structure
    as the realtime speech-to-text session.
    """
    error: Optional[BaseException] = None
    try:
        ws: AsyncWebSocketSession
        async with connect() as ws:
            # Any other error of the sender (a send). The receive loop
            # raises it once the server has nothing more to say.
            sender_error: list[BaseException] = []
            # Set once the sender is closing text_stream.
            sender_closing = asyncio.Event()

            def text_stream_failed(e: BaseException) -> None:
                if not stopped.is_set() and not failure:
                    failure.append(_from_text_stream(e))
                    chunks.put_nowait(_WAKE)  # the caller raises it at once

            async def sender() -> None:
                read_from = False  # whether the SDK has read text_stream
                try:
                    await ws.send_bytes(start_message)
                    if not hasattr(type(text_stream), "__aiter__"):
                        text_stream_failed(
                            TypeError(
                                "text_stream must be an async iterable, got "
                                f"{type(text_stream).__name__}"
                            )
                        )
                        return
                    try:
                        items = text_stream.__aiter__()
                    except BaseException as e:  # noqa: BLE001 - re-raised to the consumer
                        text_stream_failed(e)
                        return
                    # Checked before each read as well as after it: once the
                    # stream is over, text_stream is not read again.
                    while not stopped.is_set():
                        # From the first read on, closing it is the SDK's.
                        read_from = True
                        try:
                            item = await items.__anext__()
                            if stopped.is_set():
                                return
                            # Normalize strings to TextEvent; an item that
                            # cannot be encoded is bad data from the caller,
                            # like one that is not text.
                            event = _normalize_to_event(item)
                            message = ormsgpack.packb(event.model_dump())
                        except StopAsyncIteration:
                            break
                        except asyncio.CancelledError as e:
                            # The cleanup below cancels the sender only after
                            # setting stopped: one before that came from
                            # text_stream, and is reported with the original
                            # as its cause.
                            if stopped.is_set():
                                raise
                            text_stream_failed(e)
                            return
                        except BaseException as e:  # noqa: BLE001 - re-raised to the consumer
                            # BaseException too (GeneratorExit, ...): an
                            # interrupted text_stream is not a success.
                            text_stream_failed(e)
                            return
                        await ws.send_bytes(message)
                    if not stopped.is_set():
                        await ws.send_bytes(ormsgpack.packb(CloseEvent().model_dump()))
                except Exception as e:  # noqa: BLE001 - re-raised to the consumer
                    # A send error. Recorded before the cleanup below, which
                    # can take a while, so the receive loop sees it at once.
                    if not stopped.is_set():
                        sender_error.append(e)
                finally:
                    # Inside the bounded wait below when the stream ends
                    # first, so a cleanup that does not finish cannot hold the
                    # connection open. The cleanup below does not cancel a
                    # sender that has got here: that would cut text_stream's
                    # own cleanup short. One the SDK never read from is left
                    # to the caller: its context and cleanup are the caller's.
                    sender_closing.set()
                    if read_from:
                        await _aclose_text_stream(text_stream)

            def sender_done(task: asyncio.Task[None]) -> None:
                # Only the cleanup below cancels the sender, after setting
                # stopped: a cancellation before that is not ours.
                if task.cancelled():
                    text_stream_failed(asyncio.CancelledError())

            sender_task = asyncio.create_task(sender())
            sender_task.add_done_callback(sender_done)
            try:
                async for audio_chunk in aiter_websocket_audio(
                    ws,
                    send_failed=lambda: sender_error[0] if sender_error else None,
                    poll_seconds=_POLL_SECONDS,
                ):
                    await chunks.put(audio_chunk)
                    await chunks.join()  # until it has been taken
                # The server finished. It can do that while text_stream is
                # still waiting for input: do not wait for it then (it is
                # cancelled below). A failed send does not fail the stream
                # once the server has finished; a failed text_stream does,
                # and the generator raises it.
                stopped.set()
                if not failure and sender_task.done() and sender_task.cancelled():
                    # Checked here, not only in sender_done: that callback may
                    # not have run yet.
                    error = _from_text_stream(asyncio.CancelledError())
            except Exception as e:  # noqa: BLE001 - re-raised to the consumer
                # Leave the connection block without an exception: newer
                # httpx-ws wraps one that crosses it in an ExceptionGroup.
                error = e
            finally:
                stopped.set()
                if not sender_task.done():
                    if not sender_closing.is_set():
                        sender_task.cancel()
                    # Bounded: a text_stream whose cleanup never finishes
                    # must not keep the connection open.
                    await asyncio.wait({sender_task}, timeout=_SENDER_CLEANUP_SECONDS)
                sender_task.add_done_callback(_retrieve_exception)
                # The close frame is a write like any other: bound it, and
                # leaving the block closes the transport without it.
                try:
                    await asyncio.wait_for(ws.close(), _CLOSE_WRITE_SECONDS)
                except Exception:  # includes the timeout
                    logger.debug("Close frame was not sent", exc_info=True)
    except Exception as e:  # noqa: BLE001 - re-raised to the consumer
        error = error or e  # keep the stream's own error over one from closing
    await chunks.put(_End(error))
