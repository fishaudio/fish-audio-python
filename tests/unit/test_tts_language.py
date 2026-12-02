"""Tests for the text-to-speech `language` option and for how stream_websocket ends.

HTTP requests go through httpx.MockTransport and WebSocket sessions through a
local server (see realtime_server.py), so the assertions read the bytes the SDK
actually sends.
"""

import asyncio
import contextlib
import threading
import time

import httpx
import ormsgpack
import pytest

from fishaudio import AsyncFishAudio, FishAudio, TTSConfig
from fishaudio.exceptions import WebSocketError
from fishaudio.resources import tts as tts_module

from .realtime_server import RealtimeServer

BASE_URL = "https://api.test.fish.audio"
SSE_BODY = (
    b'event: message\ndata: {"audio_base64": "", "content": "", "alignment": null}\n\n'
)
METHODS = [
    "convert",
    "stream",
    "convert_with_timestamps",
    "stream_with_timestamps",
    "stream_websocket",
]
# (call kwargs, the "language" sent; None means not sent at all)
CASES = [
    pytest.param({}, None, id="unset"),
    pytest.param({"language": "es-MX"}, "es-MX", id="parameter"),
    pytest.param({"config": TTSConfig(language="zh-CN")}, "zh-CN", id="config"),
    pytest.param(
        {"language": "es-MX", "config": TTSConfig(language="en")},
        "es-MX",
        id="parameter-overrides-config",
    ),
]


def finish_script(conn):
    """Answer once the text has ended: audio, then finish."""
    while conn.recv().get("event") != "stop":
        pass
    conn.send({"event": "audio", "audio": b"audio"})
    conn.send({"event": "finish", "reason": "stop"})


def finish_after_first_text_script(conn):
    """Finish after the first text, while text_stream is still open."""
    with contextlib.suppress(Exception):  # the client may leave first
        while conn.recv().get("event") != "text":
            pass
        conn.send({"event": "audio", "audio": b"audio"})
        conn.send({"event": "finish", "reason": "stop"})
        conn.wait_gone()


def rejecting_script(conn):
    """What the API does with an invalid start event: an error event, then silence."""
    with contextlib.suppress(Exception):
        conn.recv()
        conn.send({"event": "error", "error": 'Invalid language "en us".'})
        conn.wait_gone()


def silent_script(conn):
    """Read everything and never answer."""
    with contextlib.suppress(Exception):
        conn.wait_gone()


@contextlib.contextmanager
def serving(script):
    server = RealtimeServer(script)
    client = FishAudio(api_key="test-key", base_url=server.url)
    try:
        yield server, client
    finally:
        client.close()
        server.close()


@contextlib.asynccontextmanager
async def aserving(script):
    server = RealtimeServer(script)
    client = AsyncFishAudio(api_key="test-key", base_url=server.url)
    try:
        yield server, client
    finally:
        await client.close()
        server.close()


@pytest.fixture
def short_waits(monkeypatch):
    monkeypatch.setattr(tts_module, "_POLL_SECONDS", 0.02)
    monkeypatch.setattr(tts_module, "_SENDER_CLEANUP_SECONDS", 0.05)


def _consume(client, text_stream, **kwargs):
    """Read the stream in a thread, so a stream that never ends fails the
    test instead of hanging it. Returns (audio, error)."""
    result = {}

    def run():
        try:
            result["audio"] = b"".join(
                client.tts.stream_websocket(text_stream, **kwargs)
            )
        except Exception as e:  # noqa: BLE001 - reported to the test
            result["error"] = e

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(5)
    assert not thread.is_alive(), "stream_websocket did not end"
    return result.get("audio"), result.get("error")


async def _aiter(*items):
    for item in items:
        yield item


async def _aconsume(client, text_stream, **kwargs):
    async def run():
        return b"".join(
            [c async for c in client.tts.stream_websocket(text_stream, **kwargs)]
        )

    # Not asyncio.wait_for: it would wait for a stream that ignores
    # cancellation, and hang the test run instead of failing it.
    task = asyncio.ensure_future(run())
    done, _ = await asyncio.wait({task}, timeout=5)
    assert done, "stream_websocket did not end"
    return task.result()


def _sent_sync(method, kwargs):
    if method == "stream_websocket":
        with serving(finish_script) as (server, client):
            assert b"".join(client.tts.stream_websocket(iter(["Hi"]), **kwargs))
            return server.stop().received[0]["request"]
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, content=SSE_BODY if "time" in method else b"a")

    http = httpx.Client(base_url=BASE_URL, transport=httpx.MockTransport(handler))
    with FishAudio(api_key="test", httpx_client=http) as client:
        result = getattr(client.tts, method)(text="Hi", **kwargs)
        if method.startswith("stream"):
            result.close()
    return ormsgpack.unpackb(seen[0].content)


async def _sent_async(method, kwargs):
    if method == "stream_websocket":
        async with aserving(finish_script) as (server, client):
            assert await _aconsume(client, _aiter("Hi"), **kwargs)
            return server.stop().received[0]["request"]
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, content=SSE_BODY if "time" in method else b"a")

    http = httpx.AsyncClient(base_url=BASE_URL, transport=httpx.MockTransport(handler))
    async with AsyncFishAudio(api_key="test", httpx_client=http) as client:
        result = await getattr(client.tts, method)(text="Hi", **kwargs)
        if method.startswith("stream"):
            await result.aclose()
    return ormsgpack.unpackb(seen[0].content)


def _check(sent, expected):
    if expected is None:
        assert "language" not in sent
    else:
        assert sent["language"] == expected


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("kwargs, expected", CASES)
def test_language_is_sent(method, kwargs, expected):
    _check(_sent_sync(method, kwargs), expected)


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("kwargs, expected", CASES)
async def test_async_language_is_sent(method, kwargs, expected):
    _check(await _sent_async(method, kwargs), expected)


class TestStreamWebsocketEnds:
    """stream_websocket ends on every path below instead of waiting forever."""

    def test_server_error_event(self):
        with serving(rejecting_script) as (server, client):
            _, error = _consume(client, iter(["Hola"]), language="en us")
            server.stop()
        assert isinstance(error, WebSocketError)
        assert 'Invalid language "en us"' in str(error)

    async def test_async_server_error_event(self):
        async with aserving(rejecting_script) as (server, client):
            with pytest.raises(WebSocketError, match='Invalid language "en us"'):
                await _aconsume(client, _aiter("Hola"), language="en us")
            server.stop()

    def test_text_stream_error(self, short_waits):
        error = ValueError("source failed")

        def text_stream():
            yield "Hola"
            raise error

        with serving(silent_script) as (server, client):
            _, raised = _consume(client, text_stream())
            server.stop()
        assert raised is error

    async def test_async_text_stream_error(self, short_waits):
        error = ValueError("source failed")

        async def text_stream():
            yield "Hola"
            raise error

        async with aserving(silent_script) as (server, client):
            with pytest.raises(ValueError) as raised:
                await _aconsume(client, text_stream())
            server.stop()
        assert raised.value is error

    def test_finish_while_text_stream_waits(self):
        release = threading.Event()

        def text_stream():
            yield "Hola"
            release.wait(10)

        try:
            with serving(finish_after_first_text_script) as (server, client):
                audio, error = _consume(client, text_stream())
                server.stop()
        finally:
            release.set()
        assert error is None
        assert audio == b"audio"

    async def test_async_finish_while_text_stream_ignores_cancellation(
        self, short_waits
    ):
        released = asyncio.Event()

        async def text_stream():
            yield "Hola"
            while not released.is_set():
                with contextlib.suppress(asyncio.CancelledError):
                    await asyncio.sleep(10)

        try:
            async with aserving(finish_after_first_text_script) as (server, client):
                assert await _aconsume(client, text_stream()) == b"audio"
                server.stop()
        finally:
            released.set()

    async def test_async_cancelled_handshake(self):
        """A request hook that awaits a cancelled future ends the handshake
        with CancelledError, which is not an Exception: it is raised, not
        waited on."""

        async def refresh_token(request):
            future = asyncio.get_running_loop().create_future()
            future.cancel()
            await future

        async with httpx.AsyncClient(
            base_url=BASE_URL, event_hooks={"request": [refresh_token]}
        ) as http:
            client = AsyncFishAudio(api_key="test", httpx_client=http)
            stream = client.tts.stream_websocket(_aiter("Hola"))
            read = asyncio.ensure_future(stream.__anext__())
            done, _ = await asyncio.wait({read}, timeout=5)
            if not done:
                read.cancel()
            await asyncio.gather(read, return_exceptions=True)
            assert done, "stream_websocket did not end"
            assert read.cancelled()
            await stream.aclose()

    def test_text_stream_error_before_a_finish(self):
        """The server finishes on the text sent before text_stream failed:
        the failure is still raised, as on main."""
        error = ValueError("source failed")
        failed = threading.Event()

        def text_stream():
            yield "Hola"
            failed.set()
            raise error

        with serving(_finish_once(failed)) as (server, client):
            _, raised = _consume(client, text_stream())
            server.stop()
        assert raised is error

    async def test_async_text_stream_error_before_a_finish(self):
        error = ValueError("source failed")
        failed = threading.Event()

        async def text_stream():
            yield "Hola"
            failed.set()
            raise error

        async with aserving(_finish_once(failed)) as (server, client):
            with pytest.raises(ValueError) as raised:
                await _aconsume(client, text_stream())
            server.stop()
        assert raised.value is error


def _finish_once(failed):
    """After the first text, wait until text_stream has failed, then send
    audio and a normal finish at once (well within the receive's poll)."""

    def script(conn):
        with contextlib.suppress(Exception):
            while conn.recv().get("event") != "text":
                pass
            assert failed.wait(5)
            time.sleep(0.05)  # the sender records the failure meanwhile
            conn.send({"event": "audio", "audio": b"audio"})
            conn.send({"event": "finish", "reason": "stop"})
            conn.wait_gone()

    return script
