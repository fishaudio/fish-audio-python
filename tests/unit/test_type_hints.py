"""Annotations on the public stream classes resolve at runtime."""

import typing
from collections.abc import AsyncGenerator, Generator
from pathlib import Path

import pytest
from typing_extensions import Self

import fishaudio
from fishaudio.core.iterators import (
    AsyncAudioStream,
    AsyncTTSTimestampStream,
    AudioStream,
    TTSTimestampStream,
)
from fishaudio.resources.asr_realtime import ASRRealtimeStream, AsyncASRRealtimeStream
from fishaudio.resources.duplex import AsyncDuplexStream, DuplexStream
from fishaudio.resources.tts import AsyncTTSClient, TTSClient

STREAM_CLASSES = [
    AudioStream,
    AsyncAudioStream,
    TTSTimestampStream,
    AsyncTTSTimestampStream,
    ASRRealtimeStream,
    AsyncASRRealtimeStream,
    DuplexStream,
    AsyncDuplexStream,
]


def _methods(cls):
    for name, member in vars(cls).items():
        if isinstance(member, property):
            yield f"{cls.__name__}.{name}", member.fget
        elif callable(member):
            yield f"{cls.__name__}.{name}", member


STREAM_METHODS = [m for cls in STREAM_CLASSES for m in _methods(cls)]


@pytest.mark.parametrize(
    "method",
    [method for _, method in STREAM_METHODS],
    ids=[name for name, _ in STREAM_METHODS],
)
def test_stream_method_annotations_resolve(method):
    typing.get_type_hints(method)


@pytest.mark.parametrize(
    "method",
    [
        AudioStream.__enter__,
        AsyncAudioStream.__aenter__,
        ASRRealtimeStream.__enter__,
        AsyncASRRealtimeStream.__aenter__,
        TTSTimestampStream.__enter__,
        AsyncTTSTimestampStream.__aenter__,
    ],
    ids=lambda method: method.__qualname__,
)
def test_enter_methods_resolve_to_self(method):
    assert typing.get_type_hints(method) == {"return": Self}


def test_package_is_marked_as_typed():
    """PEP 561: without py.typed, mypy reports the installed package as untyped."""
    assert (Path(fishaudio.__file__).parent / "py.typed").is_file()


@pytest.mark.parametrize(
    ("method", "expected"),
    [
        (TTSClient.stream_websocket, Generator[bytes, None, None]),
        (AsyncTTSClient.stream_websocket, AsyncGenerator[bytes, None]),
    ],
    ids=["sync", "async"],
)
def test_stream_websocket_returns_a_closable_generator(method, expected):
    """The documented contextlib.closing / aclosing pattern type-checks only
    if the declared return type has close() / aclose()."""
    assert typing.get_type_hints(method)["return"] == expected


@pytest.mark.parametrize(
    "name",
    [
        "iter_websocket_audio",
        "aiter_websocket_audio",
        "sync_text_source",
        "async_text_source",
        "closing_after_outcome",
    ],
)
def test_realtime_function_annotations_resolve(name):
    # The deprecated helpers are re-exported from fishaudio.resources.tts for
    # 1.9.0 code; their annotations must resolve where they are imported.
    from fishaudio.resources import realtime, tts

    typing.get_type_hints(getattr(realtime, name))
    if hasattr(tts, name):
        typing.get_type_hints(getattr(tts, name))
