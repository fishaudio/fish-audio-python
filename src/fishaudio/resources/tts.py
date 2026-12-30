"""TTS (Text-to-Speech) namespace client."""

import asyncio
import base64
import binascii
import contextlib
import functools
import inspect
import json
from collections.abc import AsyncGenerator, AsyncIterable, Generator, Iterable
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Optional, TypeVar, Union, cast

import httpx
import ormsgpack
from httpx_ws import WebSocketSession, aconnect_ws, connect_ws
from pydantic import BaseModel, TypeAdapter

from fishaudio.core import (
    AsyncClientWrapper,
    ClientWrapper,
    RequestOptionsLike,
    WebSocketOptions,
)
from fishaudio.core._sse import ServerSentEvent, SSEDecoder
from fishaudio.core._ws_utils import SyncSession, drain_reader
from fishaudio.core.client_wrapper import (
    _handshake_headers,
    _MappedConnect,
    aiter_body,
    iter_body,
)
from fishaudio.core.iterators import (
    AsyncAudioStream,
    AsyncTTSTimestampStream,
    AudioStream,
    TTSTimestampStream,
)
from fishaudio.core.models import _endpoint
from fishaudio.core.websocket_options import httpx_ws_kwargs, warn_if_queue_size_set
from fishaudio.exceptions import APIError, TTSStreamError, _trace_id
from fishaudio.types import (
    AudioFormat,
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

from .realtime import (
    _AUDIO_QUEUE_SIZE,
    AUTO_FLUSH_DEFAULT,
    AsyncTTSAudioStream,
    AsyncTTSSession,
    StopRequest,
    SyncTTSSession,
    TTSAudioStream,
    aiter_websocket_audio,  # noqa: F401 - deprecated; 1.9.0 code imports it from here
    async_text_source,
    closing_after_outcome,
    iter_websocket_audio,  # noqa: F401 - deprecated; 1.9.0 code imports it from here
    sync_text_source,
)

_F = TypeVar("_F", bound=Callable[..., Any])


def _checked_when_called(
    text_source: Callable[[Any], Any],
) -> Callable[[_F], _F]:
    """Check the model and the text source when the method is called.

    The body of a generator function runs only when its stream is first
    iterated, so a check inside it would warn or fail at the consumer's line,
    or never. ``text_source`` checks ``text_stream`` and returns what to read.
    """

    def decorate(stream_function: _F) -> _F:
        signature = inspect.signature(stream_function)

        @functools.wraps(stream_function)
        def call(*args: Any, **kwargs: Any) -> Any:
            bound = signature.bind(*args, **kwargs)
            bound.apply_defaults()
            warn_if_deprecated_model(bound.arguments["model"])
            bound.arguments["text_stream"] = text_source(bound.arguments["text_stream"])
            return stream_function(*bound.args, **bound.kwargs)

        return cast("_F", call)

    return decorate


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
        # getattr: a config pickled before language existed has no attribute.
        language=getattr(config, "language", None),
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


_TIMESTAMP_PATH = "/v1/tts/stream/with-timestamp"


def _send_tts(
    path: str,
    payload: dict[str, Any],
    model: Union[Model, str],
    request_options: Optional[RequestOptionsLike],
) -> dict[str, Any]:
    """The arguments of ``send()`` for a text-to-speech request: a MessagePack
    body, the model as a header, never sent again (the API may have started
    the synthesis), and the response returned at its headers, so audio
    reaches the caller as the server produces it."""
    headers: dict[str, str] = {"model": model}
    if path == _TIMESTAMP_PATH:
        headers = {"Accept": "text/event-stream", **headers}
    return {
        "msgpack": payload,
        "msgpack_field": _tts_field,
        "headers": headers,
        "retry": "never",
        "request_options": request_options,
        "stream": True,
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
) -> dict[str, Any]:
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
    return request.model_dump(exclude_none=True)


_REFERENCES = TypeAdapter(list[ReferenceAudio])


def _tts_field(name: str, value: Any) -> Any:
    """An additional body field of a TTS request, encoded as the request's own
    fields are: ``references`` as reference audio, so audio stays binary."""
    if name == "references":
        return [
            reference.model_dump(exclude_none=True)
            for reference in _REFERENCES.validate_python(value)
        ]
    if isinstance(value, BaseModel):
        return value.model_dump(exclude_none=True)
    return value


def _parse_timestamp_event(
    sse: ServerSentEvent, headers: Optional[httpx.Headers] = None
) -> Optional[TTSTimestampEvent]:
    """Turn one SSE event into a TTSTimestampEvent; None for events to skip.

    An error carries the trace id from ``headers``, the stream's response.
    """
    trace_id = _trace_id(headers)
    if sse.event == "error":
        raise TTSStreamError(
            "server_error",
            f"Text-to-speech stream failed: {sse.data}",
            trace_id=trace_id,
        )
    if sse.event != "message":
        return None
    try:
        payload = json.loads(sse.data)
        if not isinstance(payload, dict):
            raise TypeError("event payload is not a JSON object")
        payload["audio"] = base64.b64decode(payload.pop("audio_base64"), validate=True)
        return TTSTimestampEvent.model_validate(payload)
    except (ValueError, KeyError, TypeError, binascii.Error) as exc:
        raise TTSStreamError(
            "malformed_event",
            f"Unexpected event in text-to-speech stream: {sse.data[:200]}",
            trace_id=trace_id,
        ) from exc


def _check_stream_end(decoder: SSEDecoder, headers: httpx.Headers) -> None:
    """Raise if the body ended inside an event.

    The API sends no final event, so a body cut off cleanly (by a proxy or the
    server) would otherwise look like a complete stream with shorter audio.
    """
    if decoder.in_event:
        raise TTSStreamError(
            "incomplete",
            "Text-to-speech stream ended in the middle of an event; "
            "the audio is incomplete.",
            trace_id=_trace_id(headers),
        )


def _is_event_stream(response: httpx.Response) -> bool:
    content_type = response.headers.get("content-type", "")
    return content_type.split(";")[0].strip().lower() == "text/event-stream"


def _not_event_stream(response: httpx.Response) -> APIError:
    """The error for a 2xx that is not an event stream, such as a proxy's
    sign-in page. Built from the headers alone: the body is not read, so a
    body that never ends cannot hold the call."""
    content_type = response.headers.get("content-type", "")
    what = f"content type {content_type}" if content_type else "no content type"
    return APIError(
        response.status_code,
        f"{_endpoint(response)} answered {response.status_code} with {what}, "
        "not an event stream.",
        None,
        response.headers,
    )


def _refuse_non_event_stream(response: httpx.Response) -> None:
    if not _is_event_stream(response):
        # A failed close must not replace the error.
        with contextlib.suppress(Exception):
            response.close()
        raise _not_event_stream(response)


async def _arefuse_non_event_stream(response: httpx.Response) -> None:
    if not _is_event_stream(response):
        # A failed close must not replace the error.
        with contextlib.suppress(Exception):
            await response.aclose()
        raise _not_event_stream(response)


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
        model: Union[Model, str] = "s3-pro",
        request_options: Optional[RequestOptionsLike] = None,
    ) -> AudioStream:
        """
        Stream text-to-speech audio chunks.

        The SDK never sends it again itself, also not after a lost connection,
        408, 429 or 5xx, whatever ``request_options.max_retries`` says: the API
        may have processed it. An ``httpx_client`` of your own that follows
        redirects, runs an auth flow or has a transport that retries can still
        send it again below the SDK.

        Args:
            text: Text to synthesize
            reference_id: Voice reference ID (overrides config.reference_id if provided)
            references: Reference audio samples (overrides config.references if provided)
            format: Audio format - "mp3", "wav", "pcm", or "opus" (overrides config.format if provided)
            latency: Latency mode - "normal", "balanced" or "low" (overrides config.latency if provided)
            speed: Speech speed multiplier, e.g. 1.5 for 1.5x speed (overrides config.prosody.speed if provided)
            language: BCP-47 tag of the text, e.g. "es-MX", for text normalization (overrides config.language if provided)
            config: TTS configuration (audio settings, voice, model parameters)
            model: TTS model to use. Deprecated models ("s1", which will be
                retired on December 31, 2026, and "speech-1.5"/"speech-1.6")
                emit a FutureWarning.
            request_options: Request-level overrides

        Returns:
            AudioStream object that can be iterated for audio chunks

        Raises:
            APIError: The API answered with an error status, as the class for
                it (for example ``PaymentRequiredError`` for 402). Raised by
                this call, before the stream is returned.
            APIConnectionError: The connection failed or timed out
                (``APITimeoutError``) before the answer, raised by this call;
                or it broke or timed out between chunks, raised while you
                iterate the stream or call ``collect()``. When the request may
                have reached the API, the message ends with "The API may have
                generated the audio; sending it again is safe, but may bill it
                twice." Audio you read before a break is yours; ``collect()``
                raises and drops it.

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
        payload = _build_tts_payload(
            text,
            config,
            reference_id=reference_id,
            references=references,
            format=format,
            latency=latency,
            speed=speed,
            language=language,
        )
        response = self._client.send(
            "POST", "/v1/tts", **_send_tts("/v1/tts", payload, model, request_options)
        )
        return AudioStream(
            iter_body(response), on_close=response.close, headers=response.headers
        )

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
        model: Union[Model, str] = "s3-pro",
        request_options: Optional[RequestOptionsLike] = None,
    ) -> bytes:
        """
        Convert text to speech and return complete audio as bytes.

        This is a convenience method that streams all audio chunks and combines them.
        For chunk-by-chunk processing, use stream() instead.

        The SDK never sends it again itself, also not after a lost connection,
        408, 429 or 5xx, whatever ``request_options.max_retries`` says: the API
        may have processed it. An ``httpx_client`` of your own that follows
        redirects, runs an auth flow or has a transport that retries can still
        send it again below the SDK.

        Args:
            text: Text to synthesize
            reference_id: Voice reference ID (overrides config.reference_id if provided)
            references: Reference audio samples (overrides config.references if provided)
            format: Audio format - "mp3", "wav", "pcm", or "opus" (overrides config.format if provided)
            latency: Latency mode - "normal", "balanced" or "low" (overrides config.latency if provided)
            speed: Speech speed multiplier, e.g. 1.5 for 1.5x speed (overrides config.prosody.speed if provided)
            language: BCP-47 tag of the text, e.g. "es-MX", for text normalization (overrides config.language if provided)
            config: TTS configuration (audio settings, voice, model parameters)
            model: TTS model to use. Deprecated models ("s1", which will be
                retired on December 31, 2026, and "speech-1.5"/"speech-1.6")
                emit a FutureWarning.
            request_options: Request-level overrides

        Returns:
            Complete audio as bytes

        Raises:
            APIError: The API answered with an error status, as the class for
                it (for example ``PaymentRequiredError`` for 402).
            APIConnectionError: The connection failed, broke or timed out
                (``APITimeoutError``), before the answer or while the audio
                arrives. When the request may have reached the API, the
                message ends with "The API may have generated the audio;
                sending it again is safe, but may bill it twice."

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
        model: Union[Model, str] = "s3-pro",
        request_options: Optional[RequestOptionsLike] = None,
    ) -> TTSTimestampStream:
        """
        Stream text-to-speech audio together with word-level timestamps.

        Each event carries the next audio bytes and the newest timing snapshot.
        The returned stream keeps the timings up to date in `stream.segments`.

        The SDK never sends it again itself, also not after a lost connection,
        408, 429 or 5xx, whatever ``request_options.max_retries`` says: the API
        may have processed it. An ``httpx_client`` of your own that follows
        redirects, runs an auth flow or has a transport that retries can still
        send it again below the SDK.

        Args:
            text: Text to synthesize
            reference_id: Voice reference ID (overrides config.reference_id if provided)
            references: Reference audio samples (overrides config.references if provided)
            format: Audio format - "mp3", "wav", "pcm", or "opus" (overrides config.format if provided).
                "opus" is the best fit for playing audio while it streams; "wav" and "pcm"
                are uncompressed, which keeps sample positions exact.
            latency: Latency mode - "normal", "balanced" or "low" (overrides config.latency if provided)
            speed: Speech speed multiplier, e.g. 1.5 for 1.5x speed (overrides config.prosody.speed if provided)
            language: BCP-47 tag of the text, e.g. "es-MX", for text normalization (overrides config.language if provided)
            config: TTS configuration (audio settings, voice, model parameters)
            model: TTS model to use. Deprecated models ("s1", which will be
                retired on December 31, 2026, and "speech-1.5"/"speech-1.6")
                emit a FutureWarning.
            request_options: Request-level overrides

        Returns:
            TTSTimestampStream that yields TTSTimestampEvent objects

        Raises:
            APIError: The API answered with an error status, as the class for
                it (for example ``PaymentRequiredError`` for 402), or a 2xx
                that is not ``text/event-stream`` (``APIError`` itself; its
                body is not read). Raised by this call, before the stream
                is returned.
            APIConnectionError: The connection failed or timed out
                (``APITimeoutError``) before the answer, raised by this call;
                or it broke or timed out between chunks, raised while you
                iterate the stream or call ``collect()``. When the request may
                have reached the API, the message ends with "The API may have
                generated the audio; sending it again is safe, but may bill it
                twice." Audio you read before a break is yours; ``collect()``
                raises and drops it.
            TTSStreamError: The server reported an error inside the stream
                (``kind`` "server_error"), sent an event the SDK cannot read
                ("malformed_event"), or the stream ended in the middle of an
                event ("incomplete": the audio is incomplete); raised while you
                iterate the stream or call ``collect()``, after the audio that
                arrived before it, with the trace id. A cut between two
                complete events cannot be detected: the API sends no final
                event.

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

        payload = _build_tts_payload(
            text,
            config,
            reference_id=reference_id,
            references=references,
            format=format,
            latency=latency,
            speed=speed,
            language=language,
        )

        response = self._client.send(
            "POST",
            _TIMESTAMP_PATH,
            **_send_tts(_TIMESTAMP_PATH, payload, model, request_options),
        )
        _refuse_non_event_stream(response)

        def _events():
            decoder = SSEDecoder()
            with contextlib.closing(iter_body(response)) as chunks:
                for chunk in chunks:
                    for sse in decoder.feed(chunk):
                        event = _parse_timestamp_event(sse, response.headers)
                        if event is not None:
                            yield event
            _check_stream_end(decoder, response.headers)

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
        model: Union[Model, str] = "s3-pro",
        request_options: Optional[RequestOptionsLike] = None,
    ) -> TTSTimestampResult:
        """
        Convert text to speech and return the audio with word-level timestamps.

        This is a convenience method that reads the whole stream. To use audio
        and timings while they arrive, use stream_with_timestamps() instead.

        The SDK never sends it again itself, also not after a lost connection,
        408, 429 or 5xx, whatever ``request_options.max_retries`` says: the API
        may have processed it. An ``httpx_client`` of your own that follows
        redirects, runs an auth flow or has a transport that retries can still
        send it again below the SDK.

        Args:
            text: Text to synthesize
            reference_id: Voice reference ID (overrides config.reference_id if provided)
            references: Reference audio samples (overrides config.references if provided)
            format: Audio format - "mp3", "wav", "pcm", or "opus" (overrides config.format if provided).
                "opus" is the best fit for playing audio while it streams; "wav" and "pcm"
                are uncompressed, which keeps sample positions exact.
            latency: Latency mode - "normal", "balanced" or "low" (overrides config.latency if provided)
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
            When the API has no timings for the text (for example only a sound
            tag), `segments` is empty and `duration` is None.

        Raises:
            APIError: The API answered with an error status, as the class for
                it (for example ``PaymentRequiredError`` for 402), or a 2xx
                that is not ``text/event-stream`` (``APIError`` itself; its
                body is not read).
            APIConnectionError: The connection failed, broke or timed out
                (``APITimeoutError``), before the answer or while the audio
                arrives. When the request may have reached the API, the
                message ends with "The API may have generated the audio;
                sending it again is safe, but may bill it twice."
            TTSStreamError: The server reported an error inside the stream
                (``kind`` "server_error"), sent an event the SDK cannot read
                ("malformed_event"), or the stream ended in the middle of an
                event ("incomplete": the audio is incomplete), with the trace
                id. The audio received before it is dropped; to keep it, use
                stream_with_timestamps() and keep what it yielded.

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

    @_checked_when_called(sync_text_source)
    def stream_websocket(
        self,
        text_stream: Union[
            str, TextEvent, FlushEvent, Iterable[Union[str, TextEvent, FlushEvent]]
        ],
        *,
        reference_id: Optional[str] = None,
        references: Optional[list[ReferenceAudio]] = None,
        format: Optional[AudioFormat] = None,
        latency: Optional[LatencyMode] = None,
        speed: Optional[float] = None,
        language: Optional[str] = None,
        config: TTSConfig = TTSConfig(),  # noqa: B008 - never mutated
        model: Union[Model, str] = "s3-pro",
        max_workers: int = 10,
        ws_options: Optional[WebSocketOptions] = None,
        auto_flush: bool = AUTO_FLUSH_DEFAULT,
    ) -> Generator[bytes, None, None]:
        """
        Stream text and receive audio in real-time via WebSocket.

        Perfect for conversational AI, live captioning, and streaming applications.

        Args:
            text_stream: Text chunks to stream: a list, a generator or any other
                iterable of str, TextEvent and FlushEvent. A single str, TextEvent
                or FlushEvent is sent as one item (a str is not sent one
                character at a time).
            reference_id: Voice reference ID (overrides config.reference_id if provided)
            references: Reference audio samples (overrides config.references if provided)
            format: Audio format - "mp3", "wav", "pcm", or "opus" (overrides config.format if provided)
            latency: Latency mode - "normal", "balanced" or "low" (overrides config.latency if provided)
            speed: Speech speed multiplier, e.g. 1.5 for 1.5x speed (overrides config.prosody.speed if provided)
            language: BCP-47 tag of the text, e.g. "es-MX", for text normalization (overrides config.language if provided)
            config: TTS configuration (audio settings, voice, model parameters)
            model: TTS model to use. Deprecated models ("s1", which will be
                retired on December 31, 2026, and "speech-1.5"/"speech-1.6")
                emit a FutureWarning.
            max_workers: ThreadPoolExecutor workers for concurrent sender
            ws_options: WebSocket connection options for configuring timeouts, message size limits, etc.
                For example, a longer wait for the answer to a keepalive ping.
                See WebSocketOptions class for available parameters.
            auto_flush: When the text sent so far ends a sentence and text_stream
                then gives nothing for 300 ms, send one FlushEvent, so the
                server speaks that sentence during the pause instead of
                holding it until more text or the end of the stream. Not
                after a number followed by a period ("3.").
                Set False to decide every flush yourself with FlushEvent.

        Returns:
            Iterator of audio bytes. ``close()`` it from any thread, for
            example a timer: a loop waiting for audio in another thread
            then stops waiting within a quarter second, ends without an
            error and closes the connection.

        Raises:
            APIError: The server refused the connection, as the class for its
                status (for example ``AuthenticationError`` for 401). It is
                also an ``httpx_ws.WebSocketUpgradeError`` with ``.response``,
                as raised before 1.10; the original is the ``__cause__``.
            APIConnectionError: The connection could not be opened
                (``APITimeoutError`` if it timed out).
            WebSocketConnectionError: The connection was lost (the underlying
                error is the ``__cause__``). When that error is httpx-ws's
                ``WebSocketNetworkError``, this is also one, as in 1.9.1.
            WebSocketError: The server reported an error (its message is
                kept), or the connection closed before the server finished.
            TypeError: ``text_stream`` cannot be read; raised by this call,
                before any connection is opened.
            RuntimeError: ``text_stream`` is a generator that has already
                finished, for example one that an earlier call has closed;
                raised when the audio is read. Create a new one for each call.
            Exception: Whatever ``text_stream`` raises, as the same object,
                unchanged.

        To stop early (for example when the user interrupts), close the stream:
        ``stream.close()`` or ``with contextlib.closing(stream)``. On CPython, a
        ``break`` in a ``for`` loop written over the call closes it as well (other
        Python implementations close it only when it is garbage collected); a
        stream kept in a variable stays open until it is closed or the session
        ends on its own.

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
            with open("reference.wav", "rb") as f:
                audio_bytes = f.read()
            with open("output.mp3", "wb") as f:
                for audio_chunk in client.tts.stream_websocket(
                    text_generator(),
                    references=[ReferenceAudio(audio=audio_bytes, text="sample")]
                ):
                    f.write(audio_chunk)

            # With WebSocket options: wait up to 60 seconds for the answer to a
            # keepalive ping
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

        # A generator object cannot be closed from another thread while it
        # runs; TTSAudioStream can (its close() is a stop request).
        def run(stop: StopRequest) -> Generator[bytes, None, None]:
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

            # Prepare WebSocket connection kwargs
            ws_kwargs = httpx_ws_kwargs(ws_options)
            headers = _handshake_headers(self._client, model, ws_options)

            start = ormsgpack.packb(StartEvent(request=tts_request).model_dump())
            session = SyncTTSSession(
                start,
                cast("Iterable[Union[str, TextEvent, FlushEvent]]", text_stream),
                auto_flush,
            )
            stop.attach(session)
            try:  # from here on, a stream kept afterwards keeps nothing of it
                if stop.requested:
                    return  # closed during this first read: do not connect
                executor = ThreadPoolExecutor(max_workers=max_workers)

                try:
                    ws: WebSocketSession
                    with closing_after_outcome(
                        _MappedConnect(
                            connect_ws(
                                self._client.url("/v1/tts/live"),
                                client=self._client.client,
                                headers=headers,
                                session_class=SyncSession,
                                **ws_kwargs,
                            )
                        )
                    ) as ws:
                        session.connected(ws)
                        executor.submit(session.send, ws)
                        try:
                            yield from session.receive(ws)
                        finally:
                            # The caller stopped, if nothing else ended it.
                            session.record(None)
                            # Stop httpx-ws's reader thread before the socket is closed so it
                            # cannot read from a reused fd belonging to the next connection.
                            drain_reader(ws)
                finally:
                    executor.shutdown(wait=False)
            finally:
                stop.detach()

        return TTSAudioStream(run)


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
        model: Union[Model, str] = "s3-pro",
        request_options: Optional[RequestOptionsLike] = None,
    ) -> AsyncAudioStream:
        """
        Stream text-to-speech audio chunks (async).

        The SDK never sends it again itself, also not after a lost connection,
        408, 429 or 5xx, whatever ``request_options.max_retries`` says: the API
        may have processed it. An ``httpx_client`` of your own that follows
        redirects, runs an auth flow or has a transport that retries can still
        send it again below the SDK.

        Args:
            text: Text to synthesize
            reference_id: Voice reference ID (overrides config.reference_id if provided)
            references: Reference audio samples (overrides config.references if provided)
            format: Audio format - "mp3", "wav", "pcm", or "opus" (overrides config.format if provided)
            latency: Latency mode - "normal", "balanced" or "low" (overrides config.latency if provided)
            speed: Speech speed multiplier, e.g. 1.5 for 1.5x speed (overrides config.prosody.speed if provided)
            language: BCP-47 tag of the text, e.g. "es-MX", for text normalization (overrides config.language if provided)
            config: TTS configuration (audio settings, voice, model parameters)
            model: TTS model to use. Deprecated models ("s1", which will be
                retired on December 31, 2026, and "speech-1.5"/"speech-1.6")
                emit a FutureWarning.
            request_options: Request-level overrides

        Returns:
            AsyncAudioStream object that can be iterated for audio chunks

        Raises:
            APIError: The API answered with an error status, as the class for
                it (for example ``PaymentRequiredError`` for 402). Raised by
                this call, before the stream is returned.
            APIConnectionError: The connection failed or timed out
                (``APITimeoutError``) before the answer, raised by this call;
                or it broke or timed out between chunks, raised while you
                iterate the stream or call ``collect()``. When the request may
                have reached the API, the message ends with "The API may have
                generated the audio; sending it again is safe, but may bill it
                twice." Audio you read before a break is yours; ``collect()``
                raises and drops it.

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
        payload = _build_tts_payload(
            text,
            config,
            reference_id=reference_id,
            references=references,
            format=format,
            latency=latency,
            speed=speed,
            language=language,
        )
        response = await self._client.send(
            "POST", "/v1/tts", **_send_tts("/v1/tts", payload, model, request_options)
        )
        return AsyncAudioStream(
            aiter_body(response), on_close=response.aclose, headers=response.headers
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
        model: Union[Model, str] = "s3-pro",
        request_options: Optional[RequestOptionsLike] = None,
    ) -> bytes:
        """
        Convert text to speech and return complete audio as bytes (async).

        This is a convenience method that streams all audio chunks and combines them.
        For chunk-by-chunk processing, use stream() instead.

        The SDK never sends it again itself, also not after a lost connection,
        408, 429 or 5xx, whatever ``request_options.max_retries`` says: the API
        may have processed it. An ``httpx_client`` of your own that follows
        redirects, runs an auth flow or has a transport that retries can still
        send it again below the SDK.

        Args:
            text: Text to synthesize
            reference_id: Voice reference ID (overrides config.reference_id if provided)
            references: Reference audio samples (overrides config.references if provided)
            format: Audio format - "mp3", "wav", "pcm", or "opus" (overrides config.format if provided)
            latency: Latency mode - "normal", "balanced" or "low" (overrides config.latency if provided)
            speed: Speech speed multiplier, e.g. 1.5 for 1.5x speed (overrides config.prosody.speed if provided)
            language: BCP-47 tag of the text, e.g. "es-MX", for text normalization (overrides config.language if provided)
            config: TTS configuration (audio settings, voice, model parameters)
            model: TTS model to use. Deprecated models ("s1", which will be
                retired on December 31, 2026, and "speech-1.5"/"speech-1.6")
                emit a FutureWarning.
            request_options: Request-level overrides

        Returns:
            Complete audio as bytes

        Raises:
            APIError: The API answered with an error status, as the class for
                it (for example ``PaymentRequiredError`` for 402).
            APIConnectionError: The connection failed, broke or timed out
                (``APITimeoutError``), before the answer or while the audio
                arrives. When the request may have reached the API, the
                message ends with "The API may have generated the audio;
                sending it again is safe, but may bill it twice."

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
        model: Union[Model, str] = "s3-pro",
        request_options: Optional[RequestOptionsLike] = None,
    ) -> AsyncTTSTimestampStream:
        """
        Stream text-to-speech audio together with word-level timestamps (async).

        Each event carries the next audio bytes and the newest timing snapshot.
        The returned stream keeps the timings up to date in `stream.segments`.

        The SDK never sends it again itself, also not after a lost connection,
        408, 429 or 5xx, whatever ``request_options.max_retries`` says: the API
        may have processed it. An ``httpx_client`` of your own that follows
        redirects, runs an auth flow or has a transport that retries can still
        send it again below the SDK.

        Args:
            text: Text to synthesize
            reference_id: Voice reference ID (overrides config.reference_id if provided)
            references: Reference audio samples (overrides config.references if provided)
            format: Audio format - "mp3", "wav", "pcm", or "opus" (overrides config.format if provided).
                "opus" is the best fit for playing audio while it streams; "wav" and "pcm"
                are uncompressed, which keeps sample positions exact.
            latency: Latency mode - "normal", "balanced" or "low" (overrides config.latency if provided)
            speed: Speech speed multiplier, e.g. 1.5 for 1.5x speed (overrides config.prosody.speed if provided)
            language: BCP-47 tag of the text, e.g. "es-MX", for text normalization (overrides config.language if provided)
            config: TTS configuration (audio settings, voice, model parameters)
            model: TTS model to use. Deprecated models ("s1", which will be
                retired on December 31, 2026, and "speech-1.5"/"speech-1.6")
                emit a FutureWarning.
            request_options: Request-level overrides

        Returns:
            AsyncTTSTimestampStream that yields TTSTimestampEvent objects

        Raises:
            APIError: The API answered with an error status, as the class for
                it (for example ``PaymentRequiredError`` for 402), or a 2xx
                that is not ``text/event-stream`` (``APIError`` itself; its
                body is not read). Raised by this call, before the stream
                is returned.
            APIConnectionError: The connection failed or timed out
                (``APITimeoutError``) before the answer, raised by this call;
                or it broke or timed out between chunks, raised while you
                iterate the stream or call ``collect()``. When the request may
                have reached the API, the message ends with "The API may have
                generated the audio; sending it again is safe, but may bill it
                twice." Audio you read before a break is yours; ``collect()``
                raises and drops it.
            TTSStreamError: The server reported an error inside the stream
                (``kind`` "server_error"), sent an event the SDK cannot read
                ("malformed_event"), or the stream ended in the middle of an
                event ("incomplete": the audio is incomplete); raised while you
                iterate the stream or call ``collect()``, after the audio that
                arrived before it, with the trace id. A cut between two
                complete events cannot be detected: the API sends no final
                event.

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

        payload = _build_tts_payload(
            text,
            config,
            reference_id=reference_id,
            references=references,
            format=format,
            latency=latency,
            speed=speed,
            language=language,
        )

        response = await self._client.send(
            "POST",
            _TIMESTAMP_PATH,
            **_send_tts(_TIMESTAMP_PATH, payload, model, request_options),
        )
        await _arefuse_non_event_stream(response)

        async def _events():
            decoder = SSEDecoder()
            chunks = aiter_body(response)
            try:
                async for chunk in chunks:
                    for sse in decoder.feed(chunk):
                        event = _parse_timestamp_event(sse, response.headers)
                        if event is not None:
                            yield event
                _check_stream_end(decoder, response.headers)
            finally:
                await chunks.aclose()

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
        model: Union[Model, str] = "s3-pro",
        request_options: Optional[RequestOptionsLike] = None,
    ) -> TTSTimestampResult:
        """
        Convert text to speech and return the audio with word-level timestamps (async).

        This is a convenience method that reads the whole stream. To use audio
        and timings while they arrive, use stream_with_timestamps() instead.

        The SDK never sends it again itself, also not after a lost connection,
        408, 429 or 5xx, whatever ``request_options.max_retries`` says: the API
        may have processed it. An ``httpx_client`` of your own that follows
        redirects, runs an auth flow or has a transport that retries can still
        send it again below the SDK.

        Args:
            text: Text to synthesize
            reference_id: Voice reference ID (overrides config.reference_id if provided)
            references: Reference audio samples (overrides config.references if provided)
            format: Audio format - "mp3", "wav", "pcm", or "opus" (overrides config.format if provided).
                "opus" is the best fit for playing audio while it streams; "wav" and "pcm"
                are uncompressed, which keeps sample positions exact.
            latency: Latency mode - "normal", "balanced" or "low" (overrides config.latency if provided)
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
            When the API has no timings for the text (for example only a sound
            tag), `segments` is empty and `duration` is None.

        Raises:
            APIError: The API answered with an error status, as the class for
                it (for example ``PaymentRequiredError`` for 402), or a 2xx
                that is not ``text/event-stream`` (``APIError`` itself; its
                body is not read).
            APIConnectionError: The connection failed, broke or timed out
                (``APITimeoutError``), before the answer or while the audio
                arrives. When the request may have reached the API, the
                message ends with "The API may have generated the audio;
                sending it again is safe, but may bill it twice."
            TTSStreamError: The server reported an error inside the stream
                (``kind`` "server_error"), sent an event the SDK cannot read
                ("malformed_event"), or the stream ended in the middle of an
                event ("incomplete": the audio is incomplete), with the trace
                id. The audio received before it is dropped; to keep it, use
                stream_with_timestamps() and keep what it yielded.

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

    @_checked_when_called(async_text_source)
    def stream_websocket(
        self,
        text_stream: Union[
            str,
            TextEvent,
            FlushEvent,
            AsyncIterable[Union[str, TextEvent, FlushEvent]],
        ],
        *,
        reference_id: Optional[str] = None,
        references: Optional[list[ReferenceAudio]] = None,
        format: Optional[AudioFormat] = None,
        latency: Optional[LatencyMode] = None,
        speed: Optional[float] = None,
        language: Optional[str] = None,
        config: TTSConfig = TTSConfig(),  # noqa: B008 - never mutated
        model: Union[Model, str] = "s3-pro",
        ws_options: Optional[WebSocketOptions] = None,
        auto_flush: bool = AUTO_FLUSH_DEFAULT,
    ) -> AsyncGenerator[bytes, None]:
        """
        Stream text and receive audio in real-time via WebSocket (async).

        Perfect for conversational AI, live captioning, and streaming applications.

        Args:
            text_stream: Text chunks to stream: an async generator or any other
                async iterable of str, TextEvent and FlushEvent. A single str,
                TextEvent or FlushEvent is sent as one item. A sync iterable such as a list raises
                TypeError when the method is called: use FishAudio for it, or
                yield its items from an async generator.
            reference_id: Voice reference ID (overrides config.reference_id if provided)
            references: Reference audio samples (overrides config.references if provided)
            format: Audio format - "mp3", "wav", "pcm", or "opus" (overrides config.format if provided)
            latency: Latency mode - "normal", "balanced" or "low" (overrides config.latency if provided)
            speed: Speech speed multiplier, e.g. 1.5 for 1.5x speed (overrides config.prosody.speed if provided)
            language: BCP-47 tag of the text, e.g. "es-MX", for text normalization (overrides config.language if provided)
            config: TTS configuration (audio settings, voice, model parameters)
            model: TTS model to use. Deprecated models ("s1", which will be
                retired on December 31, 2026, and "speech-1.5"/"speech-1.6")
                emit a FutureWarning.
            ws_options: WebSocket connection options for configuring timeouts, message size limits, etc.
                For example, a longer wait for the answer to a keepalive ping.
                See WebSocketOptions class for available parameters.
            auto_flush: When the text sent so far ends a sentence and text_stream
                then gives nothing for 300 ms, send one FlushEvent, so the
                server speaks that sentence during the pause instead of
                holding it until more text or the end of the stream. Not
                after a number followed by a period ("3.").
                Set False to decide every flush yourself with FlushEvent.

        Returns:
            Async iterator of audio bytes. ``await aclose()`` it from another
            task to stop a loop that is waiting for audio: that loop ends
            without an error, and ``aclose()`` returns once the connection
            has closed, or after a bounded wait (about 1.5 s) when the server
            is not reading; the close then finishes in the background.

        Raises:
            APIError: The server refused the connection, as the class for its
                status (for example ``AuthenticationError`` for 401). It is
                also an ``httpx_ws.WebSocketUpgradeError`` with ``.response``,
                as raised before 1.10; the original is the ``__cause__``.
            APIConnectionError: The connection could not be opened
                (``APITimeoutError`` if it timed out).
            WebSocketConnectionError: The connection was lost (the underlying
                error is the ``__cause__``). When that error is httpx-ws's
                ``WebSocketNetworkError``, this is also one, as in 1.9.1.
            WebSocketError: The server reported an error (its message is
                kept), or the connection closed before the server finished.
            TypeError: ``text_stream`` cannot be read; raised by this call,
                before any connection is opened.
            RuntimeError: ``text_stream`` is a generator that has already
                finished, for example one that an earlier call has closed;
                raised when the audio is read. Create a new one for each call.
            Exception: Any ``Exception`` that ``text_stream`` raises, as the same
                object. A ``CancelledError`` from it becomes ``WebSocketError``.

        To stop early (for example when the user interrupts), close the stream:
        ``await stream.aclose()`` in a ``finally``, or
        ``async with contextlib.aclosing(stream)`` on Python 3.10+. Without it,
        a ``break`` leaves the closing to Python's garbage collection, and a
        stream kept in a variable stays open until it is closed or the session
        ends on its own.

        Example:
            ```python
            from fishaudio import AsyncFishAudio, TTSConfig, ReferenceAudio, WebSocketOptions

            client = AsyncFishAudio(api_key="...")

            async def text_generator():
                yield "Hello, "
                yield "this is "
                yield "async streaming!"

            # Simple usage with defaults
            with open("output.mp3", "wb") as f:
                async for audio_chunk in client.tts.stream_websocket(text_generator()):
                    f.write(audio_chunk)

            # With format and speed parameters
            with open("output.wav", "wb") as f:
                async for audio_chunk in client.tts.stream_websocket(
                    text_generator(),
                    format="wav",
                    speed=1.3
                ):
                    f.write(audio_chunk)

            # With reference_id parameter
            with open("output.mp3", "wb") as f:
                async for audio_chunk in client.tts.stream_websocket(text_generator(), reference_id="your_model_id"):
                    f.write(audio_chunk)

            # With references parameter
            with open("reference.wav", "rb") as f:
                audio_bytes = f.read()
            with open("output.mp3", "wb") as f:
                async for audio_chunk in client.tts.stream_websocket(
                    text_generator(),
                    references=[ReferenceAudio(audio=audio_bytes, text="sample")]
                ):
                    f.write(audio_chunk)

            # With WebSocket options: wait up to 60 seconds for the answer to a
            # keepalive ping
            ws_options = WebSocketOptions(keepalive_ping_timeout_seconds=60.0)
            with open("output.mp3", "wb") as f:
                async for audio_chunk in client.tts.stream_websocket(
                    text_generator(),
                    ws_options=ws_options
                ):
                    f.write(audio_chunk)

            # Parameters override config values
            config = TTSConfig(format="mp3", latency="balanced")
            with open("output.wav", "wb") as f:
                async for audio_chunk in client.tts.stream_websocket(
                    text_generator(),
                    format="wav",  # Parameter wins
                    config=config
                ):
                    f.write(audio_chunk)
            ```
        """

        warn_if_queue_size_set(ws_options)

        # An async generator cannot be closed from another task while a read
        # waits; AsyncTTSAudioStream can (its aclose() is a stop request).
        async def run(stop: StopRequest) -> AsyncGenerator[bytes, None]:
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

            # Prepare WebSocket connection kwargs
            ws_kwargs = httpx_ws_kwargs(ws_options)
            headers = _handshake_headers(self._client, model, ws_options)

            session = AsyncTTSSession(
                lambda: _MappedConnect(
                    aconnect_ws(
                        self._client.url("/v1/tts/live"),
                        client=self._client.client,
                        headers=headers,
                        **ws_kwargs,
                    )
                ),
                ormsgpack.packb(StartEvent(request=tts_request).model_dump()),
                # _checked_when_called made a str into an async iterable.
                cast("AsyncIterable[Union[str, TextEvent, FlushEvent]]", text_stream),
                auto_flush,
                _AUDIO_QUEUE_SIZE,
            )
            # Nothing above awaits, so no other task can have closed the
            # stream since this read began (aclose() before it ends the read
            # before this body runs): connect.
            stop.attach(session)
            session.start()
            try:
                while True:
                    # A chunk that already waits is returned without a pause. A
                    # caller who does not wait between chunks would then keep
                    # every other task, one that interrupts this stream
                    # included, from running until the last of them.
                    await asyncio.sleep(0)
                    audio_chunk = await session.next_audio()
                    if audio_chunk is None:
                        return
                    yield audio_chunk
            finally:
                try:
                    await session.aclose()
                finally:  # even when that close is cancelled
                    stop.detach()

        return AsyncTTSAudioStream(run)
