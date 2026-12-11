"""The voice writes and ``asr.transcribe`` as release 1.14.0 sent them, through
``request()``. The tests of the moved calls compare the wire against these.

Copied from release 1.14.0 (``src/fishaudio/resources/voices.py`` and
``asr.py``, ``src/fishaudio/core/client_wrapper.py`` and ``models.py``):
each call with its public signature, so an unknown keyword or a
FutureWarning turned into an error behaves as it did, and the helpers that
build and encode a request or check its answer, so that a change to the
current ones shows as a difference. What is imported is what both sides
share by design: ``request()`` and the options and warnings it was given in
that release, unchanged by the move.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any, Optional, Union
from urllib.parse import quote

from fishaudio.core import OMIT
from fishaudio.core.models import _endpoint, _operation
from fishaudio.core.request_options import as_request_options
from fishaudio.exceptions import APIError
from fishaudio.types import ASRResponse, Voice
from fishaudio.types.shared import (
    DEPRECATED_ASR_MODELS,
    _set_response_headers,
    warn_if_deprecated_model,
    warn_if_no_asr_model,
)

if TYPE_CHECKING:
    import builtins

    import httpx

    from fishaudio.core import RequestOptions, RequestOptionsLike


# --- src/fishaudio/core/client_wrapper.py ---


def _fill_path(path: str, params: Mapping[str, Union[str, int]]) -> str:
    for name, value in params.items():
        text = str(value) if isinstance(value, (str, int)) else ""
        if text.strip() in ("", ".", ".."):
            raise ValueError(f"{name} must be an id, not {value!r}")
        path = path.replace(f"{{{name}}}", quote(text, safe=""))
    return path


# --- src/fishaudio/core/models.py ---


def _unexpected(response: httpx.Response, problem: str) -> APIError:
    return APIError(
        response.status_code,
        f"{_endpoint(response)} answered {response.status_code} with {problem}.",
        response.text,
        response.headers,
    )


def json_object(response: httpx.Response) -> dict[str, Any]:
    try:
        data: Optional[Any] = response.json()
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        raise _unexpected(response, "a body that is not a JSON object")
    return data


def no_content(response: httpx.Response) -> None:
    if response.content.strip():
        try:
            response.json()
        except (ValueError, RecursionError):
            raise _unexpected(response, "a body that is not JSON") from None


# --- src/fishaudio/resources/voices.py ---


def _filter_none(d: dict) -> dict:
    return {k: v for k, v in d.items() if v is not None and v is not OMIT}


_VOICE_PATH = "/model/{voice_id}"


def _voice_path(voice_id: str) -> str:
    return _fill_path(_VOICE_PATH, {"voice_id": voice_id})


# --- src/fishaudio/resources/asr.py ---


def _requested_model(
    model: Optional[str],
    options: Optional[RequestOptions],
) -> Optional[str]:
    if model is not None:
        return model
    if options is None:
        return None
    for name, value in options.additional_headers.items():
        if name.lower() == "model":
            return value
    return None


def _asr_field(name: str, value: Any) -> Any:
    if isinstance(value, (bytes, bytearray)):
        return bytes(value)
    if callable(getattr(value, "read", None)):
        content = value.read()
        if not isinstance(content, (bytes, bytearray)):
            raise TypeError("a file must be opened in binary mode ('rb')")
        return bytes(content)
    return value


def _sent_model(
    model: Optional[str],
    options: Optional[RequestOptions],
    client_headers: httpx.Headers,
) -> Optional[str]:
    requested = _requested_model(model, options)
    if requested is not None:
        return requested
    return client_headers.get("model")


def _transcribe_options(
    *,
    tag_audio_events: Optional[bool],
    diarize: Any,
    num_speakers: Optional[int],
    min_speakers: Optional[int],
    max_speakers: Optional[int],
    text_format: Any,
    verbatim: Optional[bool],
    keyterms: Optional[Sequence[str]],
) -> dict[str, Any]:
    if keyterms is not None and (
        isinstance(keyterms, (str, bytes, Mapping))
        or not isinstance(keyterms, Sequence)
    ):
        raise TypeError(
            "keyterms takes a list of terms, for example ['Fish Audio'], "
            f"not {type(keyterms).__name__}"
        )
    options: dict[str, Any] = {
        "tag_audio_events": tag_audio_events,
        "diarize": diarize,
        "num_speakers": num_speakers,
        "min_speakers": min_speakers,
        "max_speakers": max_speakers,
        "text_format": text_format,
        "verbatim": verbatim,
        "keyterms": list(keyterms) if keyterms is not None else None,
    }
    return {name: value for name, value in options.items() if value is not None}


# --- the calls, sync and async, as one body each ---


def _create_args(
    title: str,
    voices: builtins.list[bytes],
    description: Optional[str],
    texts: Optional[builtins.list[str]],
    tags: Optional[builtins.list[str]],
    cover_image: Optional[bytes],
    visibility: str,
    train_mode: str,
    enhance_audio_quality: bool,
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
    title: Optional[str],
    description: Optional[str],
    cover_image: Optional[bytes],
    visibility: Optional[str],
    tags: Optional[builtins.list[str]],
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
    wrapper: Any, request_options: Optional[RequestOptionsLike], args: dict
) -> tuple[Any, dict, dict]:
    model = args["model"]
    options = as_request_options(request_options)
    requested = _requested_model(model, options)
    warn_if_deprecated_model(requested, DEPRECATED_ASR_MODELS)
    warn_if_no_asr_model(_sent_model(model, options, wrapper.client.headers))
    language = args["language"]
    payload = {
        "audio": args["audio"],
        "ignore_timestamps": not args["include_timestamps"],
        **({"language": language} if language is not OMIT else {}),
        **_transcribe_options(
            tag_audio_events=args["tag_audio_events"],
            diarize=args["diarize"],
            num_speakers=args["num_speakers"],
            min_speakers=args["min_speakers"],
            max_speakers=args["max_speakers"],
            text_format=args["text_format"],
            verbatim=args["verbatim"],
            keyterms=args["keyterms"],
        ),
    }
    headers = {
        "Content-Type": "application/msgpack",
        **({"model": model} if model is not None else {}),
    }
    return options, headers, payload


def create(
    wrapper: Any,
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
    request_options: Optional[RequestOptionsLike] = None,
) -> Voice:
    data, files = _create_args(
        title,
        voices,
        description,
        texts,
        tags,
        cover_image,
        visibility,
        train_mode,
        enhance_audio_quality,
    )
    response = wrapper.request(
        "POST", "/model", data=data, files=files, request_options=request_options
    )
    return Voice.model_validate(json_object(response))


def update(
    wrapper: Any,
    voice_id: str,
    *,
    title: Optional[str] = OMIT,
    description: Optional[str] = OMIT,
    cover_image: Optional[bytes] = OMIT,
    visibility: Optional[str] = OMIT,
    tags: Optional[builtins.list[str]] = OMIT,
    request_options: Optional[RequestOptionsLike] = None,
) -> None:
    data, files = _update_args(title, description, cover_image, visibility, tags)
    with _operation(_VOICE_PATH):
        response = wrapper.request(
            "PATCH",
            _voice_path(voice_id),
            data=data,
            files=files if files else None,
            request_options=request_options,
        )
    no_content(response)


def delete(
    wrapper: Any,
    voice_id: str,
    *,
    request_options: Optional[RequestOptionsLike] = None,
) -> None:
    with _operation(_VOICE_PATH):
        response = wrapper.request(
            "DELETE", _voice_path(voice_id), request_options=request_options
        )
    no_content(response)


def transcribe(
    wrapper: Any,
    *,
    audio: bytes,
    language: Optional[str] = OMIT,
    include_timestamps: bool = True,
    tag_audio_events: Optional[bool] = None,
    diarize: Any = None,
    num_speakers: Optional[int] = None,
    min_speakers: Optional[int] = None,
    max_speakers: Optional[int] = None,
    text_format: Any = None,
    verbatim: Optional[bool] = None,
    keyterms: Optional[Sequence[str]] = None,
    model: Optional[str] = None,
    request_options: Optional[RequestOptionsLike] = None,
) -> ASRResponse:
    args = dict(locals())
    options, headers, payload = _transcribe_args(wrapper, request_options, args)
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


async def acreate(
    wrapper: Any,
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
    request_options: Optional[RequestOptionsLike] = None,
) -> Voice:
    data, files = _create_args(
        title,
        voices,
        description,
        texts,
        tags,
        cover_image,
        visibility,
        train_mode,
        enhance_audio_quality,
    )
    response = await wrapper.request(
        "POST", "/model", data=data, files=files, request_options=request_options
    )
    return Voice.model_validate(json_object(response))


async def aupdate(
    wrapper: Any,
    voice_id: str,
    *,
    title: Optional[str] = OMIT,
    description: Optional[str] = OMIT,
    cover_image: Optional[bytes] = OMIT,
    visibility: Optional[str] = OMIT,
    tags: Optional[builtins.list[str]] = OMIT,
    request_options: Optional[RequestOptionsLike] = None,
) -> None:
    data, files = _update_args(title, description, cover_image, visibility, tags)
    with _operation(_VOICE_PATH):
        response = await wrapper.request(
            "PATCH",
            _voice_path(voice_id),
            data=data,
            files=files if files else None,
            request_options=request_options,
        )
    no_content(response)


async def adelete(
    wrapper: Any,
    voice_id: str,
    *,
    request_options: Optional[RequestOptionsLike] = None,
) -> None:
    with _operation(_VOICE_PATH):
        response = await wrapper.request(
            "DELETE", _voice_path(voice_id), request_options=request_options
        )
    no_content(response)


async def atranscribe(
    wrapper: Any,
    *,
    audio: bytes,
    language: Optional[str] = OMIT,
    include_timestamps: bool = True,
    tag_audio_events: Optional[bool] = None,
    diarize: Any = None,
    num_speakers: Optional[int] = None,
    min_speakers: Optional[int] = None,
    max_speakers: Optional[int] = None,
    text_format: Any = None,
    verbatim: Optional[bool] = None,
    keyterms: Optional[Sequence[str]] = None,
    model: Optional[str] = None,
    request_options: Optional[RequestOptionsLike] = None,
) -> ASRResponse:
    args = dict(locals())
    options, headers, payload = _transcribe_args(wrapper, request_options, args)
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
