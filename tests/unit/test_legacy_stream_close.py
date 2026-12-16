"""``Session.tts`` of the legacy ``fish_audio_sdk`` streams the body. An error
status raises ``HttpCodeErr``, and the streamed response is closed first, not
left holding its connection."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

import httpx
import pytest

if sys.version_info < (3, 10):
    pytest.skip(
        "fish_audio_sdk schemas use int | None and do not import on Python 3.9",
        allow_module_level=True,
    )

from fish_audio_sdk import Session, TTSRequest
from fish_audio_sdk.exceptions import HttpCodeErr

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator


class _SyncBody(httpx.SyncByteStream):
    def __init__(self) -> None:
        self.closed = False

    def __iter__(self) -> Iterator[bytes]:
        yield b"{}"

    def close(self) -> None:
        self.closed = True


class _AsyncBody(httpx.AsyncByteStream):
    def __init__(self) -> None:
        self.closed = False

    async def __aiter__(self) -> AsyncIterator[bytes]:
        yield b"{}"

    async def aclose(self) -> None:
        self.closed = True


def _session(transport: httpx.MockTransport, *, use_async: bool) -> Session:
    session = Session("k", base_url="https://x")
    headers = session._sync_client.headers
    if use_async:
        session._async_client = httpx.AsyncClient(
            transport=transport, base_url="https://x", headers=headers
        )
    else:
        session._sync_client = httpx.Client(
            transport=transport, base_url="https://x", headers=headers
        )
    return session


@pytest.mark.parametrize("status", [402, 500])
def test_sync_tts_closes_the_stream_on_an_error_status(status: int) -> None:
    body = _SyncBody()
    transport = httpx.MockTransport(lambda request: httpx.Response(status, stream=body))
    session = _session(transport, use_async=False)
    with pytest.raises(HttpCodeErr) as raised:
        list(session.tts(TTSRequest(text="hi")))
    assert raised.value.status == status
    assert body.closed is True


@pytest.mark.parametrize("status", [402, 500])
async def test_async_tts_closes_the_stream_on_an_error_status(status: int) -> None:
    body = _AsyncBody()
    transport = httpx.MockTransport(lambda request: httpx.Response(status, stream=body))
    session = _session(transport, use_async=True)
    with pytest.raises(HttpCodeErr) as raised:
        async for _ in session.tts.awaitable(TTSRequest(text="hi")):
            pass
    assert raised.value.status == status
    assert body.closed is True


class _SyncChunks(_SyncBody):
    def __iter__(self) -> Iterator[bytes]:
        yield b"a"
        yield b"b"


class _AsyncChunks(_AsyncBody):
    async def __aiter__(self) -> AsyncIterator[bytes]:
        yield b"a"
        yield b"b"


def test_sync_tts_closes_the_stream_when_the_caller_stops_early() -> None:
    body = _SyncChunks()
    transport = httpx.MockTransport(lambda request: httpx.Response(200, stream=body))
    session = _session(transport, use_async=False)
    chunks = session.tts(TTSRequest(text="hi"))
    for _ in chunks:
        break
    chunks.close()
    assert body.closed is True


async def test_async_tts_closes_the_stream_when_the_caller_stops_early() -> None:
    body = _AsyncChunks()
    transport = httpx.MockTransport(lambda request: httpx.Response(200, stream=body))
    session = _session(transport, use_async=True)
    chunks = session.tts.awaitable(TTSRequest(text="hi"))
    async for _ in chunks:
        break
    await chunks.aclose()
    assert body.closed is True
