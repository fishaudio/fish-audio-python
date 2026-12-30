"""The largest message a realtime connection accepts from the server.

The API sends audio messages far larger than httpx-ws's own default limit
(64 KiB, enforced since httpx-ws 0.10): up to 512 KiB of PCM with
latency="balanced", and a whole segment, several MB, with latency="normal".
These tests run the SDK's real transport against a scripted server.
"""

from __future__ import annotations

import asyncio
import contextlib
import importlib.metadata
import inspect
import threading
import time
from typing import Any

import pytest
from httpx_ws import AsyncWebSocketSession, WebSocketSession

from fishaudio import AsyncFishAudio, FishAudio, WebSocketOptions
from fishaudio.core.websocket_options import (
    DEFAULT_MAX_MESSAGE_SIZE_BYTES,
    httpx_ws_kwargs,
)
from fishaudio.exceptions import ASRRealtimeError, WebSocketError
from fishaudio.resources.realtime import _AUDIO_QUEUE_SIZE

from .realtime_server import (
    SESSION_STARTED,
    WS_PATHS,
    ClientGone,
    Connection,
    RealtimeServer,
    _WriteFailed,
    open_stream,
)

# Larger than httpx-ws's default of 64 KiB, as the API's audio messages are.
BIG = 600 * 1024


def _httpx_ws_enforces_limit() -> bool:
    major, minor = (
        int(p) for p in importlib.metadata.version("httpx-ws").split(".")[:2]
    )
    return (major, minor) >= (0, 10)


enforcing = pytest.mark.skipif(
    not _httpx_ws_enforces_limit(),
    reason="httpx-ws < 0.10 does not enforce max_message_size_bytes",
)


def _script(path: str, size: int):
    def tts(conn: Connection) -> None:
        # After the client's last write, so no write races the close.
        while conn.recv().get("event") != "stop":
            pass
        conn.send({"event": "audio", "audio": b"\x01" * size})
        conn.send({"event": "finish", "reason": "stop"})

    def asr(conn: Connection) -> None:
        conn.recv()
        conn.send(SESSION_STARTED)
        # A message type the SDK does not know is skipped, whatever its size.
        conn.send({"type": "future_event", "seq": 1, "data": b"\x01" * size})
        conn.send(
            {"type": "session_done", "seq": 2, "stats": {"audio_ms": 0, "turns": 0}}
        )
        conn.close(1000)

    return asr if path.endswith("asr") else tts


def _run(path: str, size: int, ws_options: Any = None) -> tuple[list[Any], Any]:
    """Consume one stream on ``path`` from a server that sends one message of
    ``size`` bytes. Returns what the stream yielded and the server's connection."""
    server = RealtimeServer(_script(path, size))
    items: list[Any] = []
    try:
        if path.startswith("async"):

            async def drain() -> None:
                client = AsyncFishAudio(api_key="test-key", base_url=server.url)
                try:
                    async for item in open_stream(client, path, ws_options):
                        items.append(item)
                finally:
                    await client.close()

            asyncio.run(drain())
        else:
            with FishAudio(api_key="test-key", base_url=server.url) as client:
                items.extend(open_stream(client, path, ws_options))
    finally:
        server.close()
    return items, server


def test_default_limit_is_the_sdks_own():
    """Every connection gets the SDK's limit, also when other options are set."""
    assert DEFAULT_MAX_MESSAGE_SIZE_BYTES == 64 * 1024 * 1024
    assert httpx_ws_kwargs(None) == {
        "max_message_size_bytes": DEFAULT_MAX_MESSAGE_SIZE_BYTES
    }
    assert httpx_ws_kwargs(WebSocketOptions(queue_size=2)) == {
        "max_message_size_bytes": DEFAULT_MAX_MESSAGE_SIZE_BYTES,
        "queue_size": 2,
    }


def test_a_limit_set_by_the_caller_wins():
    options = WebSocketOptions(max_message_size_bytes=1234)
    assert httpx_ws_kwargs(options)["max_message_size_bytes"] == 1234


@pytest.mark.parametrize("path", WS_PATHS)
def test_a_message_larger_than_64_kib_is_received(path: str) -> None:
    """Fails on 1.9.0 with httpx-ws 0.10: the connection is closed with 1009."""
    items, server = _run(path, BIG)
    server.stop()
    if path.endswith("tts"):
        assert b"".join(items) == b"\x01" * BIG
    else:
        assert [event.type for event in items] == ["session_started", "session_done"]


@enforcing
@pytest.mark.parametrize("path", ["tts", "async tts"])
def test_tts_message_over_the_limit_names_the_option(path: str) -> None:
    options = WebSocketOptions(max_message_size_bytes=100_000)
    with pytest.raises(WebSocketError) as info:
        _run(path, 200_000, options)
    message = str(info.value)
    assert "larger than the WebSocket message size limit" in message
    assert "max_message_size_bytes" in message
    assert info.value.__cause__ is not None
    assert getattr(info.value.__cause__, "code", None) == 1009


@enforcing
@pytest.mark.parametrize("path", ["asr", "async asr"])
def test_asr_message_over_the_limit_names_the_option(path: str) -> None:
    options = WebSocketOptions(max_message_size_bytes=100_000)
    with pytest.raises(ASRRealtimeError) as info:
        _run(path, 200_000, options)
    assert info.value.close_code == 1009
    assert "max_message_size_bytes" in str(info.value)
    # httpx-ws's disconnect is kept, as on the TTS side.
    assert getattr(info.value.__cause__, "code", None) == 1009


def _server_refuses_what_was_sent(path: str):
    """The server closes with 1009 itself: something the client sent was too big."""

    def script(conn: Connection) -> None:
        conn.recv()
        if path.endswith("asr"):
            conn.send(SESSION_STARTED)
        conn.close(1009, "audio chunk over 64 KiB")

    return script


@pytest.mark.parametrize("path", WS_PATHS)
def test_a_1009_from_the_server_is_not_called_a_receive_limit(path: str) -> None:
    """Close code 1009 alone does not say which side refused a message: here
    the server did, so the receive limit is not the thing to change."""
    server = RealtimeServer(_server_refuses_what_was_sent(path))
    error_class = ASRRealtimeError if path.endswith("asr") else WebSocketError
    try:
        with pytest.raises(error_class) as info:
            if path.startswith("async"):

                async def drain() -> None:
                    client = AsyncFishAudio(api_key="test-key", base_url=server.url)
                    try:
                        async for _ in open_stream(client, path):
                            pass
                    finally:
                        await client.close()

                asyncio.run(drain())
            else:
                with FishAudio(api_key="test-key", base_url=server.url) as client:
                    for _ in open_stream(client, path):
                        pass
    finally:
        server.close()
    message = str(info.value)
    assert "max_message_size_bytes" not in message
    assert "sent" in message
    assert "audio chunk over 64 KiB" in message
    assert getattr(info.value.__cause__, "code", None) == 1009


def _big_audio_at_once(conn: Connection) -> None:
    conn.send({"event": "audio", "audio": b"\x01" * 200_000})
    conn.send({"event": "finish", "reason": "stop"})


@enforcing
def test_sync_tts_source_still_sending_after_the_close() -> None:
    """The text source keeps yielding after httpx-ws closed the connection:
    the write that follows is refused, and the caller still learns why."""

    def text() -> object:
        yield "Hello"
        time.sleep(0.3)
        yield "more text"

    server = RealtimeServer(_big_audio_at_once)
    options = WebSocketOptions(max_message_size_bytes=100_000)
    try:
        with (
            FishAudio(api_key="test-key", base_url=server.url) as client,
            pytest.raises(WebSocketError) as info,
        ):
            for _ in client.tts.stream_websocket(text(), ws_options=options):
                pass
    finally:
        server.close()
    assert "max_message_size_bytes" in str(info.value)


@enforcing
def test_async_tts_source_still_sending_after_the_close() -> None:
    async def text() -> object:
        yield "Hello"
        await asyncio.sleep(0.3)
        yield "more text"

    async def run() -> BaseException:
        client = AsyncFishAudio(api_key="test-key", base_url=server.url)
        options = WebSocketOptions(max_message_size_bytes=100_000)
        try:
            async for _ in client.tts.stream_websocket(text(), ws_options=options):
                pass
        except WebSocketError as e:
            return e
        finally:
            await client.close()
        raise AssertionError("no error")

    server = RealtimeServer(_big_audio_at_once)
    try:
        error = asyncio.run(run())
    finally:
        server.close()
    assert "max_message_size_bytes" in str(error)


def _legacy():
    try:
        import fish_audio_sdk
    except TypeError:  # legacy schemas use `X | None`, which fails on 3.9
        pytest.skip("fish_audio_sdk does not import on this Python version")
    return fish_audio_sdk


def _legacy_script(conn: Connection) -> None:
    while conn.recv().get("event") != "stop":
        pass
    conn.send({"event": "audio", "audio": b"\x01" * BIG})
    conn.send({"event": "finish", "reason": "stop"})


def test_legacy_session_receives_a_large_message():
    sdk = _legacy()
    server = RealtimeServer(_legacy_script)
    try:
        with sdk.WebSocketSession("k", base_url=server.url) as session:
            audio = b"".join(session.tts(sdk.TTSRequest(text=""), iter(["Hello"])))
        server.stop()
    finally:
        server.close()
    assert len(audio) == BIG


def test_async_legacy_session_receives_a_large_message():
    sdk = _legacy()
    server = RealtimeServer(_legacy_script)

    async def text():
        yield "Hello"

    async def run() -> bytes:
        async with sdk.AsyncWebSocketSession("k", base_url=server.url) as session:
            return b"".join(
                [c async for c in session.tts(sdk.TTSRequest(text=""), text())]
            )

    try:
        audio = asyncio.run(run())
        server.stop()
    finally:
        server.close()
    assert len(audio) == BIG


def _server_error_then_1009(conn: Connection) -> None:
    conn.recv()
    conn.send(SESSION_STARTED)
    conn.send(
        {
            "type": "error",
            "seq": 1,
            "code": 413,
            "error_type": "invalid_request",
            "message": "audio chunk too large",
            "request_id": "req_413",
            "recoverable": True,
        }
    )
    # The same reason text httpx-ws uses when it enforces the limit itself.
    conn.close(1009, "Message too big")


@pytest.mark.parametrize("path", ["asr", "async asr"])
def test_an_earlier_asr_server_error_wins_over_a_1009_close(path: str) -> None:
    """The server's own report keeps its code, type and request id."""
    server = RealtimeServer(_server_error_then_1009)
    try:
        with pytest.raises(ASRRealtimeError) as info:
            if path.startswith("async"):

                async def drain() -> None:
                    client = AsyncFishAudio(api_key="test-key", base_url=server.url)
                    try:
                        async for _ in open_stream(client, path):
                            pass
                    finally:
                        await client.close()

                asyncio.run(drain())
            else:
                with FishAudio(api_key="test-key", base_url=server.url) as client:
                    for _ in open_stream(client, path):
                        pass
    finally:
        server.close()
    error = info.value
    assert error.code == 413
    assert error.error_type == "invalid_request"
    assert error.request_id == "req_413"
    assert error.close_code == 1009
    assert "audio chunk too large" in str(error)
    assert "max_message_size_bytes" not in str(error)
    assert getattr(error.__cause__, "code", None) == 1009


class _TooBigThenClosed:
    """Sends ``chunks``, then a message over the limit; ``closed`` is set once
    the client's close frame (httpx-ws closing over that message) has
    arrived, so a write the client starts after that is refused by wsproto."""

    def __init__(self, chunks: list[bytes]) -> None:
        self.chunks = chunks
        self.closed = threading.Event()

    def __call__(self, conn: Connection) -> None:
        conn.recv()  # start
        conn.recv()  # the first text
        for chunk in self.chunks:
            conn.send({"event": "audio", "audio": chunk})
        try:
            # The client closes over this message while it is still being
            # sent, if the socket buffers cannot hold all of it: the write
            # then fails, after the client's close frame was sent.
            with contextlib.suppress(_WriteFailed, ClientGone, OSError):
                conn.send({"event": "audio", "audio": b"\x01" * 200_000})
                conn.wait_gone()
        finally:
            self.closed.set()


def _record_writes(session: type, into: list[str]) -> Any:
    """Wrap ``session.send_bytes`` to record how each write ended."""
    send_bytes = session.send_bytes

    if inspect.iscoroutinefunction(send_bytes):

        async def tracking(self: Any, data: bytes) -> None:
            try:
                await send_bytes(self, data)
            except BaseException as e:
                into.append(type(e).__name__)
                raise
            into.append("ok")

        return tracking

    def tracking_sync(self: Any, data: bytes) -> None:
        try:
            send_bytes(self, data)
        except BaseException as e:
            into.append(type(e).__name__)
            raise
        into.append("ok")

    return tracking_sync


@enforcing
def test_sync_slow_caller_still_learns_the_limit() -> None:
    """httpx-ws closes the connection over the large message while the caller
    is busy with the chunk before it, and the source's next write, made only
    after that close, is refused because the connection is closing. The
    caller gets the chunk, then why it closed, not "connection lost"."""
    script = _TooBigThenClosed([b"\x01"])

    def text() -> object:
        yield "Hello"
        assert script.closed.wait(5), "the client never closed"
        yield "more text"

    server = RealtimeServer(script)
    options = WebSocketOptions(max_message_size_bytes=100_000)
    chunks: list[bytes] = []
    writes: list[str] = []
    try:
        with (
            pytest.MonkeyPatch.context() as mp,
            FishAudio(api_key="test-key", base_url=server.url) as client,
            pytest.raises(WebSocketError) as info,
        ):
            mp.setattr(
                WebSocketSession,
                "send_bytes",
                _record_writes(WebSocketSession, writes),
            )
            for chunk in client.tts.stream_websocket(text(), ws_options=options):
                chunks.append(chunk)
                time.sleep(0.6)  # a slow caller, e.g. playing the audio
    finally:
        server.close()
    assert chunks == [b"\x01"]
    assert "max_message_size_bytes" in str(info.value)
    assert getattr(info.value.__cause__, "code", None) == 1009
    assert writes[-1] == "LocalProtocolError"  # the refused write


@enforcing
def test_async_slow_caller_still_learns_the_limit() -> None:
    """As above, async. The SDK reads ahead of the caller until its queue is
    full, so the chunks after the first fill it: the close is not read yet
    when the source's next write is refused."""
    sent = [b"\x01"] + [b"\x02"] * _AUDIO_QUEUE_SIZE
    script = _TooBigThenClosed(sent)
    chunks: list[bytes] = []
    writes: list[str] = []

    async def text() -> object:
        yield "Hello"
        assert await asyncio.to_thread(script.closed.wait, 5), "never closed"
        yield "more text"

    async def run() -> BaseException:
        client = AsyncFishAudio(api_key="test-key", base_url=server.url)
        options = WebSocketOptions(max_message_size_bytes=100_000)
        try:
            async for chunk in client.tts.stream_websocket(text(), ws_options=options):
                chunks.append(chunk)
                if len(chunks) == 1:
                    await asyncio.sleep(0.6)
        except WebSocketError as e:
            return e
        finally:
            await client.close()
        raise AssertionError("no error")

    server = RealtimeServer(script)
    try:
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(
                AsyncWebSocketSession,
                "send_bytes",
                _record_writes(AsyncWebSocketSession, writes),
            )
            error = asyncio.run(run())
    finally:
        server.close()
    assert chunks == sent
    assert "max_message_size_bytes" in str(error)
    assert getattr(error.__cause__, "code", None) == 1009
    assert writes[-1] == "LocalProtocolError"  # the refused write
