"""Shared types used across the SDK."""

import sys
import threading
import warnings
from collections.abc import Mapping
from types import FrameType
from typing import Generic, Literal, Optional, TypeVar

import httpx
from pydantic import BaseModel

# Type variable for generic pagination
T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    """Generic paginated response.

    Attributes:
        total: Total number of items across all pages
        items: List of items on the current page
    """

    total: int
    items: list[T]


# Response headers of a result model are kept as a plain instance attribute,
# not as a pydantic field: they are not part of the response body, so they
# stay out of model_dump(), equality and the model's schema.
def _set_response_headers(model: BaseModel, headers: httpx.Headers) -> None:
    object.__setattr__(model, "_response_headers", headers)


def _get_response_headers(model: BaseModel) -> httpx.Headers:
    return model.__dict__.get("_response_headers", httpx.Headers())


# Model types. "s3-pro-free" is the free tier of S3 Pro (fair-use limits).
# "s2.1-pro-free" is its earlier name: the API still accepts it and serves it
# with s3-pro-free.
Model = Literal[
    "s1", "s2-pro", "s2.1-pro", "s2.1-pro-free", "drama-3", "s3-pro", "s3-pro-free"
]

# Deprecated models, mapped to the warning shown when one is used.
_SPEECH_1_MESSAGE = "Model '{model}' is deprecated. Use 's3-pro' instead."
_S1_MESSAGE = (
    "Model 's1' is deprecated and will be retired on December 31, 2026. "
    "After that date, requests that specify 's1' are served by 's3-pro' "
    "and billed as 's3-pro'. Use 's3-pro' instead."
)
_TRANSCRIBE_1_MESSAGE = (
    "Model 'transcribe-1' is deprecated and will be retired on December 31, "
    "2026. After that date, requests that specify 'transcribe-1' are served "
    "by 'transcribe-2-pro' and billed as 'transcribe-2-pro'. "
    "Use 'transcribe-2-pro' instead."
)

DEPRECATED_TTS_MODELS: dict[str, str] = {
    "speech-1.5": _SPEECH_1_MESSAGE.format(model="speech-1.5"),
    "speech-1.6": _SPEECH_1_MESSAGE.format(model="speech-1.6"),
    "s1": _S1_MESSAGE,
}
# A transcription sent without a model runs on the API default: transcribe-1
# until 2026-12-31, transcribe-2-pro after.
# The same words in every Fish Audio SDK.
_NO_ASR_MODEL_MESSAGE = (
    "No speech-to-text model was specified, so this request runs on the API's "
    "default model. The default is 'transcribe-1' until it is retired on "
    "December 31, 2026. After that date, requests without a model are served "
    "by 'transcribe-2-pro' and billed as 'transcribe-2-pro', and transcripts "
    "can include speaker markers and audio-event tags. Specify a model to "
    "choose it yourself, for example 'transcribe-2-pro'."
)
DEPRECATED_ASR_MODELS: dict[str, str] = {
    "transcribe-1": _TRANSCRIBE_1_MESSAGE,
}
# All deprecated model IDs (TTS and ASR).
DEPRECATED_MODELS = frozenset(DEPRECATED_TTS_MODELS) | frozenset(DEPRECATED_ASR_MODELS)


def _in_package(frame: FrameType) -> bool:
    # By module name, not file path: a path such as "src//fishaudio" or a
    # symlink would not match a file path prefix.
    name = frame.f_globals.get("__name__")
    # exec() with other globals, or interpreter shutdown, can leave no str name.
    if not isinstance(name, str):
        return False
    return name == "fishaudio" or name.startswith("fishaudio.")


def _stacklevel_outside_package() -> int:
    """Return the stacklevel of the first frame outside the fishaudio package.

    Counted for a ``warnings.warn`` call made by the caller of this function,
    so the warning points at the user's code whichever SDK method was called.
    """
    getframe = getattr(sys, "_getframe", None)
    if getframe is None:  # Not CPython: the caller of the SDK method, usually.
        return 3
    level = 1
    frame: Optional[FrameType] = getframe(1)  # The function that calls warnings.warn.
    while frame is not None and _in_package(frame):
        frame = frame.f_back
        level += 1
    return level


def warn_if_deprecated_model(
    model: Optional[str], deprecated: Mapping[str, str] = DEPRECATED_TTS_MODELS
) -> None:
    """Emit a FutureWarning if ``model`` is a key of ``deprecated``.

    ``deprecated`` maps the deprecated models of one API to their messages:
    DEPRECATED_TTS_MODELS (the default) or DEPRECATED_ASR_MODELS.

    FutureWarning, unlike DeprecationWarning, is shown by default in any
    module, so applications that call the SDK see it. The warning is
    attributed to the line that called the SDK method (for an async method,
    the line that awaited it), so Python's warning filters decide how often it
    is shown: by default once per such line, so a loop does not repeat it. A
    coroutine scheduled with asyncio.create_task or gather runs from asyncio's
    own code, so its warning is attributed there and shown once in all.
    """
    if model is None:
        return
    message = deprecated.get(model)
    if message is None:
        return
    warnings.warn(message, FutureWarning, stacklevel=_stacklevel_outside_package())


_no_asr_model_warned = False
_no_asr_model_lock = threading.Lock()


def warn_if_no_asr_model(model: Optional[str]) -> None:
    """Emit a FutureWarning, once per process, when a transcription names no
    model: the API then runs it on its default, transcribe-1, which retires.

    Once per process, not once per calling line as warn_if_deprecated_model:
    the caller never wrote "transcribe-1", so one notice is enough. It is
    attributed to the line that called the SDK method, as that one is.
    """
    global _no_asr_model_warned
    if model:
        return
    with _no_asr_model_lock:
        if _no_asr_model_warned:
            return
        _no_asr_model_warned = True
    warnings.warn(
        _NO_ASR_MODEL_MESSAGE, FutureWarning, stacklevel=_stacklevel_outside_package()
    )


# Audio format types
AudioFormat = Literal["wav", "pcm", "mp3", "opus"]

# Visibility types
Visibility = Literal["public", "unlist", "private"]

# Training mode types
TrainMode = Literal["fast"]

# Model state types
ModelState = Literal["created", "training", "trained", "failed"]

# Latency modes. "low" gives earlier first audio on s3-pro. It is not available
# on s3-pro-free, which accepts it without a speed-up; s2.1-pro showed no
# speed-up either.
LatencyMode = Literal["low", "normal", "balanced"]
