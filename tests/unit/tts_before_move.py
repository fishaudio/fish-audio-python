"""``tts.stream``, ``tts.convert``, ``tts.stream_with_timestamps`` and
``tts.convert_with_timestamps`` as release 1.14.1 sent them, through
``request(stream=True)``. The tests of the moved calls compare the wire, the
streamed chunks, the events and the errors against these.

Copied from release 1.14.1 (``src/fishaudio/resources/tts.py``,
``src/fishaudio/core/_sse.py`` and ``client_wrapper.py``): each call with its
public signature, so an unknown keyword or a FutureWarning turned into an
error behaves as it did, and the helpers that build and encode a request and
read its body, so that a change to the current ones shows as a difference.
What is imported is what both sides share by design: ``request()``, the
public stream classes and request types, and the model warning, unchanged by
the move.
"""

from __future__ import annotations

import base64
import binascii
import json
from typing import TYPE_CHECKING, Any, NamedTuple, Optional

import httpx
from pydantic import BaseModel, TypeAdapter

from fishaudio.core.iterators import (
    AsyncAudioStream,
    AsyncTTSTimestampStream,
    AudioStream,
    TTSTimestampStream,
)
from fishaudio.exceptions import (
    APIConnectionError,
    APITimeoutError,
    FishAudioError,
    _also_catchable_as,
)
from fishaudio.types import (
    Prosody,
    ReferenceAudio,
    TTSConfig,
    TTSRequest,
    TTSTimestampEvent,
    TTSTimestampResult,
)
from fishaudio.types.shared import warn_if_deprecated_model

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator

    from fishaudio.core import RequestOptionsLike

# --- src/fishaudio/core/client_wrapper.py ---


def _describe(error: BaseException) -> str:
    return str(error) or type(error).__name__


def _transport_error(error: httpx.TransportError) -> APIConnectionError:
    mapped: APIConnectionError
    if isinstance(error, httpx.TimeoutException):
        mapped = APITimeoutError(f"Request timed out: {_describe(error)}")
    else:
        mapped = APIConnectionError(f"Connection failed: {_describe(error)}")
    return _also_catchable_as(mapped, error)


def _stamp_trace_id(error: BaseException, headers: httpx.Headers) -> None:
    if isinstance(error, FishAudioError) and error.trace_id is None:
        error.trace_id = headers.get("x-fish-trace-id")


def iter_body(response: httpx.Response) -> Iterator[bytes]:
    try:
        yield from response.iter_bytes()
    except httpx.TransportError as e:
        error = _transport_error(e)
        _stamp_trace_id(error, response.headers)
        raise error from e


async def aiter_body(response: httpx.Response) -> AsyncIterator[bytes]:
    try:
        async for chunk in response.aiter_bytes():
            yield chunk
    except httpx.TransportError as e:
        error = _transport_error(e)
        _stamp_trace_id(error, response.headers)
        raise error from e


# --- src/fishaudio/core/_sse.py ---


class ServerSentEvent(NamedTuple):
    event: str
    data: str


class SSEDecoder:
    def __init__(self) -> None:
        self._buffer = b""
        self._skip_lf = False
        self._event = ""
        self._data: list[str] = []

    def feed(self, chunk: bytes) -> list[ServerSentEvent]:
        if not chunk:
            return []
        if self._skip_lf and chunk.startswith(b"\n"):
            chunk = chunk[1:]
        self._skip_lf = chunk.endswith(b"\r")

        chunk = chunk.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        *lines, self._buffer = (self._buffer + chunk).split(b"\n")

        events = []
        for line in lines:
            if not line:
                if self._data:
                    events.append(
                        ServerSentEvent(self._event or "message", "\n".join(self._data))
                    )
                self._event = ""
                self._data = []
                continue
            if line.startswith(b":"):
                continue

            name, _, value = line.decode("utf-8", errors="replace").partition(":")
            value = value.removeprefix(" ")
            if name == "data":
                self._data.append(value)
            elif name == "event":
                self._event = value
        return events


# --- src/fishaudio/resources/tts.py ---


def _config_to_tts_request(config: TTSConfig, text: str) -> TTSRequest:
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
    format: Optional[str],
    latency: Optional[str],
    speed: Optional[float],
    language: Optional[str],
) -> dict[str, Any]:
    request = _config_to_tts_request(config, text)
    if reference_id is not None:
        request.reference_id = reference_id
    if references is not None:
        request.references = references
    if format is not None:
        request.format = format  # type: ignore[assignment]
    if latency is not None:
        request.latency = latency  # type: ignore[assignment]
    if speed is not None:
        request.prosody = Prosody.from_speed_override(speed, base=config.prosody)
    if language is not None:
        request.language = language
    return request.model_dump(exclude_none=True)


def _stream_payload(
    text: str,
    config: TTSConfig,
    reference_id: Optional[str],
    references: Optional[list[ReferenceAudio]],
    format: Optional[str],
    latency: Optional[str],
    speed: Optional[float],
    language: Optional[str],
) -> dict[str, Any]:
    """The payload as ``stream`` built it, inline in that method."""
    request = _config_to_tts_request(config, text)
    if reference_id is not None:
        request.reference_id = reference_id
    if references is not None:
        request.references = references
    if format is not None:
        request.format = format  # type: ignore[assignment]
    if latency is not None:
        request.latency = latency  # type: ignore[assignment]
    if speed is not None:
        request.prosody = Prosody.from_speed_override(speed, base=config.prosody)
    if language is not None:
        request.language = language
    return request.model_dump(exclude_none=True)


_REFERENCES = TypeAdapter(list[ReferenceAudio])


def _tts_field(name: str, value: Any) -> Any:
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
    if sse.event == "error":
        error = FishAudioError(f"Text-to-speech stream failed: {sse.data}")
        error.trace_id = (headers or {}).get("x-fish-trace-id")
        raise error
    if sse.event != "message":
        return None
    try:
        payload = json.loads(sse.data)
        if not isinstance(payload, dict):
            raise TypeError("event payload is not a JSON object")
        payload["audio"] = base64.b64decode(payload.pop("audio_base64"), validate=True)
        return TTSTimestampEvent.model_validate(payload)
    except (ValueError, KeyError, TypeError, binascii.Error) as exc:
        error = FishAudioError(
            f"Unexpected event in text-to-speech stream: {sse.data[:200]}"
        )
        error.trace_id = (headers or {}).get("x-fish-trace-id")
        raise error from exc


# --- the calls, sync and async ---


def stream(
    wrapper: Any,
    *,
    text: str,
    reference_id: Optional[str] = None,
    references: Optional[list[ReferenceAudio]] = None,
    format: Optional[str] = None,
    latency: Optional[str] = None,
    speed: Optional[float] = None,
    language: Optional[str] = None,
    config: TTSConfig = TTSConfig(),  # noqa: B008 - never mutated
    model: str = "s3-pro",
    request_options: Optional[RequestOptionsLike] = None,
) -> AudioStream:
    warn_if_deprecated_model(model)
    payload = _stream_payload(
        text, config, reference_id, references, format, latency, speed, language
    )
    response = wrapper.request(
        "POST",
        "/v1/tts",
        headers={"Content-Type": "application/msgpack", "model": model},
        msgpack=payload,
        msgpack_field=_tts_field,
        request_options=request_options,
        stream=True,
    )

    def _stream():
        try:
            for chunk in iter_body(response):
                if chunk:
                    yield chunk
        finally:
            response.close()

    return AudioStream(_stream(), on_close=response.close, headers=response.headers)


def convert(wrapper: Any, **kwargs: Any) -> bytes:
    return stream(wrapper, **kwargs).collect()


def stream_with_timestamps(
    wrapper: Any,
    *,
    text: str,
    reference_id: Optional[str] = None,
    references: Optional[list[ReferenceAudio]] = None,
    format: Optional[str] = None,
    latency: Optional[str] = None,
    speed: Optional[float] = None,
    language: Optional[str] = None,
    config: TTSConfig = TTSConfig(),  # noqa: B008 - never mutated
    model: str = "s3-pro",
    request_options: Optional[RequestOptionsLike] = None,
) -> TTSTimestampStream:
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
    response = wrapper.request(
        "POST",
        _TIMESTAMP_PATH,
        headers={**_TIMESTAMP_HEADERS, "model": model},
        msgpack=payload,
        msgpack_field=_tts_field,
        request_options=request_options,
        stream=True,
    )

    def _events():
        decoder = SSEDecoder()
        try:
            for chunk in iter_body(response):
                for sse in decoder.feed(chunk):
                    event = _parse_timestamp_event(sse, response.headers)
                    if event is not None:
                        yield event
        finally:
            response.close()

    return TTSTimestampStream(
        _events(), on_close=response.close, headers=response.headers
    )


def convert_with_timestamps(wrapper: Any, **kwargs: Any) -> TTSTimestampResult:
    return stream_with_timestamps(wrapper, **kwargs).collect()


async def astream(
    wrapper: Any,
    *,
    text: str,
    reference_id: Optional[str] = None,
    references: Optional[list[ReferenceAudio]] = None,
    format: Optional[str] = None,
    latency: Optional[str] = None,
    speed: Optional[float] = None,
    language: Optional[str] = None,
    config: TTSConfig = TTSConfig(),  # noqa: B008 - never mutated
    model: str = "s3-pro",
    request_options: Optional[RequestOptionsLike] = None,
) -> AsyncAudioStream:
    warn_if_deprecated_model(model)
    payload = _stream_payload(
        text, config, reference_id, references, format, latency, speed, language
    )
    response = await wrapper.request(
        "POST",
        "/v1/tts",
        headers={"Content-Type": "application/msgpack", "model": model},
        msgpack=payload,
        msgpack_field=_tts_field,
        request_options=request_options,
        stream=True,
    )

    async def _stream():
        try:
            async for chunk in aiter_body(response):
                if chunk:
                    yield chunk
        finally:
            await response.aclose()

    return AsyncAudioStream(
        _stream(), on_close=response.aclose, headers=response.headers
    )


async def aconvert(wrapper: Any, **kwargs: Any) -> bytes:
    return await (await astream(wrapper, **kwargs)).collect()


async def astream_with_timestamps(
    wrapper: Any,
    *,
    text: str,
    reference_id: Optional[str] = None,
    references: Optional[list[ReferenceAudio]] = None,
    format: Optional[str] = None,
    latency: Optional[str] = None,
    speed: Optional[float] = None,
    language: Optional[str] = None,
    config: TTSConfig = TTSConfig(),  # noqa: B008 - never mutated
    model: str = "s3-pro",
    request_options: Optional[RequestOptionsLike] = None,
) -> AsyncTTSTimestampStream:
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
    response = await wrapper.request(
        "POST",
        _TIMESTAMP_PATH,
        headers={**_TIMESTAMP_HEADERS, "model": model},
        msgpack=payload,
        msgpack_field=_tts_field,
        request_options=request_options,
        stream=True,
    )

    async def _events():
        decoder = SSEDecoder()
        try:
            async for chunk in aiter_body(response):
                for sse in decoder.feed(chunk):
                    event = _parse_timestamp_event(sse, response.headers)
                    if event is not None:
                        yield event
        finally:
            await response.aclose()

    return AsyncTTSTimestampStream(
        _events(), on_close=response.aclose, headers=response.headers
    )


async def aconvert_with_timestamps(wrapper: Any, **kwargs: Any) -> TTSTimestampResult:
    return await (await astream_with_timestamps(wrapper, **kwargs)).collect()
