"""Shared types used across the SDK."""

import sys
import warnings
from collections.abc import Mapping
from types import FrameType
from typing import Generic, Literal, Optional, TypeVar

import httpx
from pydantic import BaseModel

# Type variable for generic pagination
T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    """One page of a list, such as ``voices.list()``.

    The paging fields after ``items`` are None when the response does not
    include them.

    Attributes:
        total: The number of items in this result, only when
            ``total_is_exact`` is True (a title search of the public library
            sorted by ``"score"`` keeps at most its 200 best matches, and
            counts those). Otherwise it is a paging hint, not a count: when you
            browse the public voice library, or search it sorted by
            ``"task_count"``, it stops at about 1,000 (for example 1020 with
            ``page_size=30``), however many voices match.
        items: The items of this page
        has_more: Whether you can request the next page. False on the last
            page you can reach, even when more items match (see
            ``window_limited``). Use it, not ``total``, to stop paging: go on
            only while it is True. None when the response does not say.
        total_is_exact: True when ``total`` is the exact number of items in
            this result.
        window_limited: True when items of this result lie past the window
            that paging can reach (see ``max_offset``), or when this page
            starts at or past ``max_offset``. To reach them, narrow the query,
            for example with ``title``.
        max_offset: A page must start before this zero-based item offset; a
            page that starts at or past it has no items. None when the list
            sets no such limit.
        accessible_upper_bound: The most items you can reach by paging with
            this page size. None when the list sets no such limit.
    """

    total: int
    items: list[T]
    has_more: Optional[bool] = None
    total_is_exact: Optional[bool] = None
    window_limited: Optional[bool] = None
    max_offset: Optional[int] = None
    accessible_upper_bound: Optional[int] = None


# Response headers of a result model are kept as a plain instance attribute,
# not as a pydantic field: they are not part of the response body, so they
# stay out of model_dump(), equality and the model's schema.
def _set_response_headers(model: BaseModel, headers: httpx.Headers) -> None:
    object.__setattr__(model, "_response_headers", headers)


def _get_response_headers(model: BaseModel) -> httpx.Headers:
    return model.__dict__.get("_response_headers", httpx.Headers())


# Model types. "s3-pro-free" is the free tier of S3 Pro (fair-use limits).
# It replaces "s2.1-pro-free": send "s3-pro-free" instead.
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


def warn_if_no_asr_model(model: Optional[str]) -> None:
    """Emit a FutureWarning when a transcription is sent without a model.

    ``model`` is the value the request sends; None or an empty string means
    none, and the API then runs the request on its default model. Attributed to
    the line that called the SDK method, as warn_if_deprecated_model is, so
    Python's warning filters decide how often it is shown: by default once
    per such line; under an "error" filter it raises on every call, before
    the request is sent.
    """
    if model:
        return
    warnings.warn(
        _NO_ASR_MODEL_MESSAGE, FutureWarning, stacklevel=_stacklevel_outside_package()
    )


# Audio format types
AudioFormat = Literal["wav", "pcm", "mp3", "opus"]

# Visibility types
Visibility = Literal["public", "unlist", "private"]

# Training mode types
TrainMode = Literal["fast", "full"]

# Model state types
ModelState = Literal["created", "training", "trained", "failed"]

# Latency modes. "low" gives earlier first audio on s3-pro. On s3-pro-free it
# is accepted without error and runs at balanced latency; s2.1-pro showed no
# speed-up either.
LatencyMode = Literal["low", "normal", "balanced"]
