"""The voice writes and ``asr.transcribe`` as release 1.14.0 sent them, through
``request()``, copied from ``src/fishaudio/resources`` at that release (the
FutureWarning checks of ``transcribe`` left out: they send nothing). The
tests of the moved calls compare the wire against these."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional

from fishaudio.core import OMIT, RequestOptionsLike
from fishaudio.core.client_wrapper import _fill_path
from fishaudio.core.models import _operation, json_object, no_content
from fishaudio.core.request_options import as_request_options
from fishaudio.resources.asr import _asr_field, _transcribe_options
from fishaudio.types import ASRResponse, Voice
from fishaudio.types.shared import _set_response_headers

if TYPE_CHECKING:
    import builtins

_VOICE_PATH = "/model/{voice_id}"


def _voice_path(voice_id: str) -> str:
    return _fill_path(_VOICE_PATH, {"voice_id": voice_id})


def _filter_none(d: dict) -> dict:
    return {k: v for k, v in d.items() if v is not None and v is not OMIT}


def _create_args(
    *,
    title: str,
    voices: builtins.list[bytes],
    description: Optional[str] = OMIT,
    texts: Optional[builtins.list[str]] = OMIT,
    tags: Optional[builtins.list[str]] = OMIT,
    cover_image: Optional[bytes] = OMIT,
    visibility: str = "private",
    train_mode: str = "fast",
    enhance_audio_quality: bool = True,
) -> tuple[dict, list]:
    data = _filter_none(
        {
            "title": title,
            "description": description,
            "visibility": visibility,
            "type": "tts",
            "train_mode": train_mode,
            "texts": texts or [],
            "tags": tags or [],
            "enhance_audio_quality": enhance_audio_quality,
        }
    )
    files = [("voices", voice) for voice in voices]
    if cover_image is not OMIT and cover_image is not None:
        files.append(("cover_image", cover_image))
    return data, files


def _update_args(
    *,
    title: Optional[str] = OMIT,
    description: Optional[str] = OMIT,
    cover_image: Optional[bytes] = OMIT,
    visibility: Optional[str] = OMIT,
    tags: Optional[builtins.list[str]] = OMIT,
) -> tuple[dict, list]:
    data = _filter_none(
        {
            "title": title,
            "description": description,
            "visibility": visibility,
            "tags": tags,
        }
    )
    files = []
    if cover_image is not OMIT and cover_image is not None:
        files.append(("cover_image", cover_image))
    return data, files


def _transcribe_args(
    request_options: Optional[RequestOptionsLike],
    *,
    audio: bytes,
    language: Optional[str] = OMIT,
    include_timestamps: bool = True,
    model: Optional[str] = None,
    **pro: Any,
) -> tuple[Any, dict, dict]:
    options = as_request_options(request_options)
    payload = {
        "audio": audio,
        "ignore_timestamps": not include_timestamps,
        **({"language": language} if language is not OMIT else {}),
        **_transcribe_options(
            **{
                name: pro.get(name)
                for name in (
                    "tag_audio_events",
                    "diarize",
                    "num_speakers",
                    "min_speakers",
                    "max_speakers",
                    "text_format",
                    "verbatim",
                    "keyterms",
                )
            }
        ),
    }
    headers = {
        "Content-Type": "application/msgpack",
        **({"model": model} if model is not None else {}),
    }
    return options, headers, payload


def create(wrapper: Any, request_options: Any = None, **kwargs: Any) -> Voice:
    data, files = _create_args(**kwargs)
    response = wrapper.request(
        "POST", "/model", data=data, files=files, request_options=request_options
    )
    return Voice.model_validate(json_object(response))


def update(
    wrapper: Any, voice_id: str, request_options: Any = None, **kwargs: Any
) -> None:
    data, files = _update_args(**kwargs)
    with _operation(_VOICE_PATH):
        response = wrapper.request(
            "PATCH",
            _voice_path(voice_id),
            data=data,
            files=files if files else None,
            request_options=request_options,
        )
    no_content(response)


def delete(wrapper: Any, voice_id: str, request_options: Any = None) -> None:
    with _operation(_VOICE_PATH):
        response = wrapper.request(
            "DELETE", _voice_path(voice_id), request_options=request_options
        )
    no_content(response)


def transcribe(wrapper: Any, request_options: Any = None, **kwargs: Any) -> ASRResponse:
    options, headers, payload = _transcribe_args(request_options, **kwargs)
    response = wrapper.request(
        "POST",
        "/v1/asr",
        headers=headers,
        msgpack=payload,
        msgpack_field=_asr_field,
        request_options=options,
    )
    result = ASRResponse.model_validate(json_object(response))
    _set_response_headers(result, response.headers)
    return result


async def acreate(wrapper: Any, request_options: Any = None, **kwargs: Any) -> Voice:
    data, files = _create_args(**kwargs)
    response = await wrapper.request(
        "POST", "/model", data=data, files=files, request_options=request_options
    )
    return Voice.model_validate(json_object(response))


async def aupdate(
    wrapper: Any, voice_id: str, request_options: Any = None, **kwargs: Any
) -> None:
    data, files = _update_args(**kwargs)
    with _operation(_VOICE_PATH):
        response = await wrapper.request(
            "PATCH",
            _voice_path(voice_id),
            data=data,
            files=files if files else None,
            request_options=request_options,
        )
    no_content(response)


async def adelete(wrapper: Any, voice_id: str, request_options: Any = None) -> None:
    with _operation(_VOICE_PATH):
        response = await wrapper.request(
            "DELETE", _voice_path(voice_id), request_options=request_options
        )
    no_content(response)


async def atranscribe(
    wrapper: Any, request_options: Any = None, **kwargs: Any
) -> ASRResponse:
    options, headers, payload = _transcribe_args(request_options, **kwargs)
    response = await wrapper.request(
        "POST",
        "/v1/asr",
        headers=headers,
        msgpack=payload,
        msgpack_field=_asr_field,
        request_options=options,
    )
    result = ASRResponse.model_validate(json_object(response))
    _set_response_headers(result, response.headers)
    return result
