"""Tests for the text-to-speech `language` option on every entry point.

HTTP requests go through real httpx transports and WebSocket sessions through a
local server (see realtime_server.py), so the assertions read the bytes the SDK
actually sends. An unset language must not appear on the wire at all, not even
as nil.
"""

import asyncio
import contextlib
import inspect
import threading
import time

import httpx
import ormsgpack
import pytest
from httpx_ws import AsyncWebSocketSession, WebSocketSession

from fishaudio import AsyncFishAudio, FishAudio, TTSConfig
from fishaudio.core import AsyncClientWrapper, ClientWrapper
from fishaudio.exceptions import WebSocketError
from fishaudio.resources import tts as tts_module
from fishaudio.resources.tts import AsyncTTSClient, TTSClient
from fishaudio.types import StartEvent, TTSRequest

from .realtime_server import RealtimeServer

BASE_URL = "https://api.test.fish.audio"

SSE_BODY = (
    b'event: message\ndata: {"audio_base64": "", "content": "", "alignment": null}\n\n'
)

# (call kwargs, expected "language" in the body; None means absent)
CASES = [
    pytest.param({}, None, id="unset"),
    pytest.param({"config": TTSConfig()}, None, id="default-config"),
    pytest.param({"language": "es-MX"}, "es-MX", id="parameter"),
    pytest.param({"config": TTSConfig(language="zh-CN")}, "zh-CN", id="config"),
    pytest.param(
        {"language": "es-MX", "config": TTSConfig(language="en")},
        "es-MX",
        id="parameter-overrides-config",
    ),
    pytest.param({"language": "ES_mx"}, "ES_mx", id="sent-as-given"),
    pytest.param({"language": ""}, "", id="empty-string-sent-as-given"),
]


def _check(body, expected):
    if expected is None:
        assert "language" not in body
    else:
        assert body["language"] == expected


def _capture(seen, response_body):
    def handler(request):
        seen.append(request)
        return httpx.Response(200, content=response_body)

    return handler


def _sync_tts(seen, response_body=b"audio"):
    transport = httpx.MockTransport(_capture(seen, response_body))
    http = httpx.Client(base_url=BASE_URL, transport=transport)
    return TTSClient(ClientWrapper(api_key="test", httpx_client=http))


def _async_tts(seen, response_body=b"audio"):
    transport = httpx.MockTransport(_capture(seen, response_body))
    http = httpx.AsyncClient(base_url=BASE_URL, transport=transport)
    return AsyncTTSClient(AsyncClientWrapper(api_key="test", httpx_client=http))


class TestTypes:
    def test_config_defaults_to_unset(self):
        assert TTSConfig().language is None

    def test_request_omits_unset_language_in_every_dump(self):
        request = TTSRequest(text="hi")
        assert "language" not in request.model_dump()
        assert "language" not in request.model_dump(exclude_none=True)
        assert "language" not in StartEvent(request=request).model_dump()["request"]

    def test_request_keeps_a_set_language(self):
        request = TTSRequest(text="hi", language="es-MX")
        assert request.model_dump()["language"] == "es-MX"
        assert StartEvent(request=request).model_dump()["request"]["language"] == (
            "es-MX"
        )

    def test_serialization_schema_keeps_every_field(self):
        # Dropping an unset language must not change the published schema:
        # every field stays described and text stays required.
        schema = TTSRequest.model_json_schema(mode="serialization")
        assert set(schema["properties"]) == set(TTSRequest.model_fields)
        assert schema["required"] == ["text"]
        assert schema["properties"]["language"]["anyOf"] == [
            {"type": "string"},
            {"type": "null"},
        ]
        nested = StartEvent.model_json_schema(mode="serialization")["$defs"]
        assert set(nested["TTSRequest"]["properties"]) == set(TTSRequest.model_fields)

    def test_other_none_fields_are_unchanged(self):
        # Only language is dropped when unset; the start event keeps sending the
        # other optional fields as nil, as it did before.
        dumped = StartEvent(request=TTSRequest(text="")).model_dump()["request"]
        assert dumped["reference_id"] is None
        assert dumped["sample_rate"] is None
        assert dumped["prosody"] is None


class TestHTTP:
    @pytest.mark.parametrize("kwargs, expected", CASES)
    def test_convert(self, kwargs, expected):
        seen = []
        _sync_tts(seen).convert(text="La entrada cuesta $300.", **kwargs)
        assert seen[0].url.path == "/v1/tts"
        _check(ormsgpack.unpackb(seen[0].content), expected)

    @pytest.mark.parametrize("kwargs, expected", CASES)
    def test_stream(self, kwargs, expected):
        seen = []
        _sync_tts(seen).stream(text="Hi", **kwargs).collect()
        _check(ormsgpack.unpackb(seen[0].content), expected)

    @pytest.mark.parametrize("kwargs, expected", CASES)
    def test_convert_with_timestamps(self, kwargs, expected):
        seen = []
        _sync_tts(seen, SSE_BODY).convert_with_timestamps(text="Hi", **kwargs)
        assert seen[0].url.path == "/v1/tts/stream/with-timestamp"
        _check(ormsgpack.unpackb(seen[0].content), expected)

    @pytest.mark.parametrize("kwargs, expected", CASES)
    def test_stream_with_timestamps(self, kwargs, expected):
        seen = []
        _sync_tts(seen, SSE_BODY).stream_with_timestamps(text="Hi", **kwargs).close()
        _check(ormsgpack.unpackb(seen[0].content), expected)

    @pytest.mark.parametrize("kwargs, expected", CASES)
    async def test_async_convert(self, kwargs, expected):
        seen = []
        await _async_tts(seen).convert(text="Hi", **kwargs)
        _check(ormsgpack.unpackb(seen[0].content), expected)

    @pytest.mark.parametrize("kwargs, expected", CASES)
    async def test_async_stream(self, kwargs, expected):
        seen = []
        stream = await _async_tts(seen).stream(text="Hi", **kwargs)
        await stream.collect()
        _check(ormsgpack.unpackb(seen[0].content), expected)

    @pytest.mark.parametrize("kwargs, expected", CASES)
    async def test_async_convert_with_timestamps(self, kwargs, expected):
        seen = []
        await _async_tts(seen, SSE_BODY).convert_with_timestamps(text="Hi", **kwargs)
        _check(ormsgpack.unpackb(seen[0].content), expected)

    @pytest.mark.parametrize("kwargs, expected", CASES)
    async def test_async_stream_with_timestamps(self, kwargs, expected):
        seen = []
        stream = await _async_tts(seen, SSE_BODY).stream_with_timestamps(
            text="Hi", **kwargs
        )
        await stream.aclose()
        _check(ormsgpack.unpackb(seen[0].content), expected)


def tts_script(conn):
    """Read the start event and the text, then answer with audio and finish."""
    while conn.recv().get("event") != "stop":
        pass
    conn.send({"event": "audio", "audio": b"audio"})
    conn.send({"event": "finish", "reason": "stop"})


def rejecting_script(conn):
    """What the API does with an invalid start event: an error event, then silence."""
    conn.recv()
    conn.send({"event": "error", "error": 'Invalid language "en us".'})


def rejecting_after_text_script(conn):
    """Like rejecting_script, but rejects only once the first text has arrived.

    The sender-shutdown tests need the sender to be past its first text and
    blocked in text_stream when the error comes; rejecting right after the
    start event lets the error win that race and the tests time out.
    """
    while conn.recv().get("event") != "text":
        pass
    conn.send({"event": "error", "error": 'Invalid language "en us".'})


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


async def _aiter(*items):
    for item in items:
        yield item


class TestWebSocket:
    @pytest.mark.parametrize("kwargs, expected", CASES)
    def test_start_event(self, kwargs, expected):
        with serving(tts_script) as (server, client):
            audio = b"".join(client.tts.stream_websocket(iter(["Hola"]), **kwargs))
            conn = server.stop()
        assert audio == b"audio"
        assert conn.path == "/v1/tts/live"
        start = conn.received[0]
        assert start["event"] == "start"
        _check(start["request"], expected)

    @pytest.mark.parametrize("kwargs, expected", CASES)
    async def test_async_start_event(self, kwargs, expected):
        async with aserving(tts_script) as (server, client):
            chunks = [
                chunk
                async for chunk in client.tts.stream_websocket(_aiter("Hola"), **kwargs)
            ]
            conn = server.stop()
        assert b"".join(chunks) == b"audio"
        _check(conn.received[0]["request"], expected)

    def test_rejected_start_event_raises_instead_of_hanging(self):
        with serving(rejecting_script) as (server, client):
            with pytest.raises(WebSocketError, match='Invalid language "en us"'):
                list(client.tts.stream_websocket(iter(["Hola"]), language="en us"))
            server.stop()

    async def test_async_rejected_start_event_raises_instead_of_hanging(self):
        async with aserving(rejecting_script) as (server, client):
            with pytest.raises(WebSocketError, match='Invalid language "en us"'):
                async for _ in client.tts.stream_websocket(
                    _aiter("Hola"), language="en us"
                ):
                    pass
            server.stop()

    def test_error_after_text_stops_the_sender_before_its_next_read(self, monkeypatch):
        """Once the stream has raised, the sender neither reads text_stream again nor sends."""
        release = threading.Event()
        attempted = []
        real_send = WebSocketSession.send_bytes

        def held_send(self, data):
            message = ormsgpack.unpackb(data)
            attempted.append(message)
            result = real_send(self, data)
            if message.get("text") == "Hola":
                release.wait(5)  # hold the sender here until the stream has ended
            return result

        monkeypatch.setattr(WebSocketSession, "send_bytes", held_send)
        reads = []

        def text_stream():
            reads.append("Hola")
            yield "Hola"
            reads.append("late")
            yield "late"

        with serving(rejecting_after_text_script) as (server, client):
            with pytest.raises(WebSocketError):
                list(client.tts.stream_websocket(text_stream(), language="en us"))
            release.set()
            time.sleep(0.3)
            server.stop()
        assert reads == ["Hola"]
        assert [m.get("text") for m in attempted if m["event"] == "text"] == ["Hola"]

    async def test_async_error_after_text_cancels_the_sender(self):
        """After the error the sender task is cancelled, not left pending."""
        never = asyncio.Event()
        cancelled = asyncio.Event()

        async def text_stream():
            try:
                yield "Hola"
                await never.wait()
                yield "late"
            finally:
                cancelled.set()

        async with aserving(rejecting_after_text_script) as (server, client):
            with pytest.raises(WebSocketError):
                async for _ in client.tts.stream_websocket(
                    text_stream(), language="en us"
                ):
                    pass
            assert cancelled.is_set()
            server.stop()


def endless_listener_script(conn):
    """Answers the first text with audio, then reads until the client leaves."""
    while conn.recv().get("event") != "text":
        pass
    conn.send({"event": "audio", "audio": b"audio"})


class TestClosingTheStream:
    def test_closing_stops_the_sender(self, monkeypatch):
        sent = []
        real_send = WebSocketSession.send_bytes

        def recording_send(self, data):
            sent.append(ormsgpack.unpackb(data))
            return real_send(self, data)

        monkeypatch.setattr(WebSocketSession, "send_bytes", recording_send)

        def text_stream():
            for i in range(200):
                time.sleep(0.01)
                yield f"chunk {i}"

        with serving(endless_listener_script) as (server, client):
            with contextlib.closing(
                client.tts.stream_websocket(text_stream())
            ) as stream:
                for _ in stream:
                    break
            sent_at_close = len(sent)
            time.sleep(0.3)
            server.stop()
        assert len(sent) == sent_at_close

    async def test_aclose_cancels_the_sender(self, monkeypatch):
        sent = []
        real_send = AsyncWebSocketSession.send_bytes

        async def recording_send(self, data):
            sent.append(ormsgpack.unpackb(data))
            return await real_send(self, data)

        monkeypatch.setattr(AsyncWebSocketSession, "send_bytes", recording_send)

        async def text_stream():
            for i in range(200):
                await asyncio.sleep(0.01)
                yield f"chunk {i}"

        async with aserving(endless_listener_script) as (server, client):
            stream = client.tts.stream_websocket(text_stream())
            try:
                async for _ in stream:
                    break
            finally:
                await stream.aclose()
            sent_at_close = len(sent)
            await asyncio.sleep(0.3)
            server.stop()
        assert len(sent) == sent_at_close


def _record_sends(monkeypatch, session_class, is_async=False):
    """Record every message the SDK tries to send, before it is sent."""
    attempted = []
    real_send = session_class.send_bytes

    if is_async:

        async def recording_send(self, data):
            attempted.append(ormsgpack.unpackb(data))
            return await real_send(self, data)

    else:

        def recording_send(self, data):
            attempted.append(ormsgpack.unpackb(data))
            return real_send(self, data)

    monkeypatch.setattr(session_class, "send_bytes", recording_send)
    return attempted


def early_finish_script(conn):
    """Finishes after the first text, without waiting for the client's stop."""
    while conn.recv().get("event") != "text":
        pass
    conn.send({"event": "audio", "audio": b"audio"})
    conn.send({"event": "finish", "reason": "stop"})


def finish_when(waiting):
    """Like early_finish_script, but finishes only once text_stream has entered
    the read it blocks in (``waiting`` is set right before it): otherwise the
    finish can arrive before the sender reads again, and that read never comes.
    """

    def script(conn):
        while conn.recv().get("event") != "text":
            pass
        assert waiting.wait(5)
        conn.send({"event": "audio", "audio": b"audio"})
        conn.send({"event": "finish", "reason": "stop"})

    return script


class TestTextStreamOutlivesTheStream:
    def test_text_stream_ending_after_an_error_sends_no_stop(self, monkeypatch):
        """text_stream ends only after the stream raised: no stop on a closed socket."""
        attempted = _record_sends(monkeypatch, WebSocketSession)
        gate = threading.Event()
        ended = threading.Event()

        def text_stream():
            try:
                yield "Hola"
                gate.wait(5)  # still waiting for input when the error comes
            finally:
                ended.set()

        with serving(rejecting_after_text_script) as (server, client):
            with pytest.raises(WebSocketError):
                list(client.tts.stream_websocket(text_stream(), language="en us"))
            gate.set()
            assert ended.wait(5)
            time.sleep(0.2)  # let the sender return after text_stream ended
            server.stop()
        assert [m["event"] for m in attempted] == ["start", "text"]

    def test_finish_while_text_stream_waits_ends_the_stream(self, monkeypatch):
        attempted = _record_sends(monkeypatch, WebSocketSession)
        gate = threading.Event()
        waiting = threading.Event()
        late_read = threading.Event()

        def text_stream():
            yield "first"
            waiting.set()
            gate.wait(5)
            late_read.set()
            yield "late"

        result = {}

        def consume(client):
            result["audio"] = b"".join(client.tts.stream_websocket(text_stream()))

        with serving(finish_when(waiting)) as (server, client):
            consumer = threading.Thread(target=consume, args=(client,), daemon=True)
            consumer.start()
            consumer.join(2)
            ended_before_text_stream = not consumer.is_alive()
            gate.set()
            consumer.join(5)
            assert late_read.wait(5)
            time.sleep(0.2)  # the sender's chance to send "late"
            server.stop()
        assert ended_before_text_stream
        assert result["audio"] == b"audio"
        assert [m.get("text") for m in attempted if m["event"] == "text"] == ["first"]

    async def test_async_finish_while_text_stream_waits_ends_the_stream(
        self, monkeypatch
    ):
        attempted = _record_sends(monkeypatch, AsyncWebSocketSession, is_async=True)
        never = asyncio.Event()
        closed = asyncio.Event()

        async def text_stream():
            try:
                yield "first"
                await never.wait()
                yield "late"
            finally:
                closed.set()

        async def consume(client):
            return [chunk async for chunk in client.tts.stream_websocket(text_stream())]

        async with aserving(early_finish_script) as (server, client):
            chunks = await asyncio.wait_for(consume(client), 2)
            await asyncio.wait_for(closed.wait(), 2)
            server.stop()
        assert b"".join(chunks) == b"audio"
        assert [m.get("text") for m in attempted if m["event"] == "text"] == ["first"]

    async def test_async_text_stream_that_ignores_cancellation_sends_nothing_more(
        self, monkeypatch
    ):
        """A text_stream may catch the cancellation and yield again: not sent."""
        attempted = _record_sends(monkeypatch, AsyncWebSocketSession, is_async=True)
        never = asyncio.Event()
        waiting = threading.Event()  # read by the server's thread
        late_yielded = asyncio.Event()

        async def text_stream():
            yield "first"
            try:
                waiting.set()
                await never.wait()
            except asyncio.CancelledError:
                late_yielded.set()
                yield "late"

        async def consume(client):
            return [chunk async for chunk in client.tts.stream_websocket(text_stream())]

        async with aserving(finish_when(waiting)) as (server, client):
            chunks = await asyncio.wait_for(consume(client), 2)
            await asyncio.wait_for(late_yielded.wait(), 2)
            await asyncio.sleep(0.2)  # the sender's chance to send "late"
            server.stop()
        assert b"".join(chunks) == b"audio"
        assert [m["event"] for m in attempted] == ["start", "text"]


def waiting_script(conn):
    """Answers every text with audio and waits for the client's stop."""
    conn.recv()  # start
    while conn.recv().get("event") != "stop":
        conn.send({"event": "audio", "audio": b"audio"})
    conn.send({"event": "finish", "reason": "stop"})


def audio_then_wait_script(conn):
    """Sends audio right after the start event, then waits until the client leaves."""
    conn.recv()  # start
    conn.send({"event": "audio", "audio": b"audio"})
    conn.wait_gone()


def audio_then_finish_script(conn):
    """Sends audio and finishes right after the start event."""
    conn.recv()  # start
    conn.send({"event": "audio", "audio": b"audio"})
    conn.send({"event": "finish", "reason": "stop"})


def _consume_in_thread(client, text_stream, mode="all"):
    """Read the stream in a thread; return (thread, result dict)."""
    result = {}

    def run():
        try:
            it = client.tts.stream_websocket(text_stream)
            if mode == "close_after_first":
                result["audio"] = next(it)
                it.close()
            else:
                result["audio"] = b"".join(it)
        except BaseException as e:  # noqa: BLE001 - reported to the test
            result["error"] = e

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread, result


def _block_text_sends(monkeypatch):
    """Make the async SDK's sends of text events block, as on a server that stopped reading."""
    real_send = AsyncWebSocketSession.send_bytes
    never = asyncio.Event()

    async def send(self, data):
        if ormsgpack.unpackb(data).get("event") == "text":
            await never.wait()
        return await real_send(self, data)

    monkeypatch.setattr(AsyncWebSocketSession, "send_bytes", send)


class TestTextStreamErrorsReachTheCaller:
    """An error in text_stream ends the stream with that error, not a hang."""

    def test_sync_text_stream_error_is_raised(self):
        error = ValueError("text stream failed")

        def text_stream():
            yield "hello"
            raise error

        with serving(waiting_script) as (server, client):
            thread, result = _consume_in_thread(client, text_stream())
            thread.join(3)
            hung = thread.is_alive()
            if not hung:
                server.stop()
        assert not hung, "still waiting for audio after text_stream raised"
        assert result["error"] is error

    def test_sync_item_that_is_not_text_is_raised(self):
        with serving(waiting_script) as (server, client):
            thread, result = _consume_in_thread(client, iter(["hello", None]))
            thread.join(3)
            hung = thread.is_alive()
            if not hung:
                server.stop()
        assert not hung
        assert "text" in str(result["error"])

    async def test_async_text_stream_error_is_raised(self):
        error = ValueError("text stream failed")

        async def text_stream():
            yield "hello"
            await asyncio.sleep(0.02)
            raise error

        async def consume(client):
            return [c async for c in client.tts.stream_websocket(text_stream())]

        async with aserving(waiting_script) as (server, client):
            with pytest.raises(ValueError) as raised:
                await asyncio.wait_for(consume(client), 3)
            server.stop()
        assert raised.value is error

    async def test_async_item_that_is_not_text_is_raised(self):
        async def consume(client):
            return [c async for c in client.tts.stream_websocket(_aiter("hello", None))]

        async with aserving(waiting_script) as (server, client):
            with pytest.raises(Exception, match="text"):
                await asyncio.wait_for(consume(client), 3)
            server.stop()

    async def test_async_caller_cancellation_is_not_swallowed(self):
        """Cancelling the caller's own task while it waits for audio cancels it."""
        never = asyncio.Event()

        async def text_stream():
            yield "hello"
            await never.wait()

        async def consume(client):
            return [c async for c in client.tts.stream_websocket(text_stream())]

        async with aserving(waiting_script) as (server, client):
            task = asyncio.ensure_future(consume(client))
            await asyncio.sleep(0.3)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(task, 3)
            server.stop()


class TestTextStreamIsClosed:
    """The SDK closes a generator text_stream when the stream ends, however it ends."""

    @staticmethod
    def _sync_generator(gate, closed):
        def text_stream():
            try:
                yield "first"
                gate.wait(5)  # the stream ends while this read waits
                yield "late"  # the sender takes it and stops: suspended here
                yield "never"
            finally:
                closed.set()

        return text_stream()

    @pytest.mark.parametrize(
        ("script", "mode", "expect_error"),
        [
            (rejecting_after_text_script, "all", WebSocketError),
            (None, "close_after_first", None),
            (early_finish_script, "all", None),
        ],
        ids=["server_error", "early_close", "normal_end"],
    )
    def test_sync_generator_is_closed(self, script, mode, expect_error):
        if script is None:

            def script(conn):
                while conn.recv().get("event") != "text":
                    pass
                conn.send({"event": "audio", "audio": b"audio"})
                conn.wait_gone()

        gate, closed = threading.Event(), threading.Event()
        gen = self._sync_generator(gate, closed)  # held: not closed by GC
        with serving(script) as (server, client):
            thread, result = _consume_in_thread(client, gen, mode)
            thread.join(3)
            assert not thread.is_alive()
            gate.set()
            assert closed.wait(3), "text_stream was left open"
            server.stop()
        if expect_error:
            assert isinstance(result.get("error"), expect_error)
        else:
            assert result["audio"] == b"audio"

    def test_sync_generator_cleanup_that_hangs_does_not_hold_the_stream(self):
        gate, entered, hang = threading.Event(), threading.Event(), threading.Event()

        def text_stream():
            try:
                yield "first"
                gate.wait(5)
                yield "late"
            finally:
                entered.set()
                hang.wait(5)  # cleanup that does not finish

        gen = text_stream()
        with serving(early_finish_script) as (server, client):
            thread, result = _consume_in_thread(client, gen)
            thread.join(3)
            assert not thread.is_alive()
            gate.set()
            assert entered.wait(3), "text_stream was not closed"
            server.stop()
        hang.set()
        assert result["audio"] == b"audio"

    def test_iterable_that_is_not_a_generator_is_left_alone(self):
        """Guard: only generators are closed; this passes before the change too."""

        class Texts:
            closed = False

            def __iter__(self):
                return iter(["hello"])

            def close(self):
                Texts.closed = True

        with serving(tts_script) as (server, client):
            audio = b"".join(client.tts.stream_websocket(Texts()))
            server.stop()
        assert audio == b"audio"
        assert Texts.closed is False

    @pytest.mark.parametrize(
        ("script", "mode", "expect_error"),
        [
            (rejecting_script, "all", WebSocketError),
            (audio_then_wait_script, "close_after_first", None),
            (audio_then_finish_script, "all", None),
        ],
        ids=["server_error", "early_close", "normal_end"],
    )
    async def test_async_generator_is_closed(
        self, monkeypatch, script, mode, expect_error
    ):
        _block_text_sends(monkeypatch)  # the generator stays suspended at its yield
        closed = asyncio.Event()

        async def text_stream():
            try:
                yield "first"
                yield "never"
            finally:
                closed.set()

        gen = text_stream()  # held: not closed by GC

        async def consume(client):
            stream = client.tts.stream_websocket(gen)
            if mode == "close_after_first":
                try:
                    return await stream.__anext__()
                finally:
                    await stream.aclose()
            return b"".join([c async for c in stream])

        async with aserving(script) as (server, client):
            if expect_error:
                with pytest.raises(expect_error):
                    await asyncio.wait_for(consume(client), 3)
            else:
                assert await asyncio.wait_for(consume(client), 3) == b"audio"
            assert closed.is_set(), "text_stream was left open"
            server.stop()

    async def test_async_generator_cleanup_that_hangs_is_bounded(self, monkeypatch):
        _block_text_sends(monkeypatch)
        entered = asyncio.Event()
        never = asyncio.Event()

        async def text_stream():
            try:
                yield "first"
            finally:
                entered.set()
                await never.wait()  # cleanup that does not finish

        gen = text_stream()

        async def consume(client):
            return b"".join([c async for c in client.tts.stream_websocket(gen)])

        try:
            async with aserving(audio_then_finish_script) as (server, client):
                loop = asyncio.get_running_loop()
                started = loop.time()
                assert await asyncio.wait_for(consume(client), 3) == b"audio"
                elapsed = loop.time() - started
                assert entered.is_set(), "text_stream was not closed"
                server.stop()
        finally:
            never.set()  # let the cleanup end before the event loop closes
            await asyncio.sleep(0.05)
        assert elapsed < 2.5


class TestTextStreamThatIsNotIterable:
    def test_sync(self):
        with serving(waiting_script) as (server, client):
            thread, result = _consume_in_thread(client, 42)
            thread.join(3)
            hung = thread.is_alive()
            if not hung:
                server.stop()
        assert not hung
        assert isinstance(result["error"], TypeError)

    async def test_async(self):
        async def consume(client):
            return [c async for c in client.tts.stream_websocket(["hello"])]

        async with aserving(waiting_script) as (server, client):
            with pytest.raises(TypeError, match="async iterable"):
                await asyncio.wait_for(consume(client), 3)
            server.stop()


class TestClosingTextStreamEdgeCases:
    def test_sync_failed_connection_leaves_an_unread_generator_alone(self):
        """The SDK never read it: its cleanup (and when) stays the caller's."""
        cleaned = []

        def text_stream():
            try:
                yield "first"
                yield "second"
            finally:
                cleaned.append(True)

        gen = text_stream()
        assert next(gen) == "first"  # started by the caller
        server = RealtimeServer(lambda conn: None, reject_status=401)
        client = FishAudio(api_key="test-key", base_url=server.url)
        try:
            with pytest.raises(Exception):  # noqa: B017 - the upgrade error
                list(client.tts.stream_websocket(gen))
        finally:
            client.close()
            server.close()
        assert cleaned == []
        assert inspect.getgeneratorstate(gen) == inspect.GEN_SUSPENDED
        gen.close()  # the caller's to close
        assert cleaned == [True]

    async def test_async_failed_connection_leaves_an_unread_generator_alone(self):
        """The SDK never read it: its context and cleanup stay the caller's."""
        cleaned = []

        async def text_stream():
            try:
                yield "first"
                yield "second"
            finally:
                cleaned.append(True)

        gen = text_stream()
        assert await gen.__anext__() == "first"  # started by the caller
        server = RealtimeServer(lambda conn: None, reject_status=401)
        client = AsyncFishAudio(api_key="test-key", base_url=server.url)
        try:
            with pytest.raises(Exception):  # noqa: B017 - the upgrade error
                async for _ in client.tts.stream_websocket(gen):
                    pass
        finally:
            await client.close()
            server.close()
        assert cleaned == []
        await gen.aclose()  # the caller's to close
        assert cleaned == [True]

    async def test_async_cleanup_already_started_is_not_cut_short(self):
        """After a bad item the sender closes text_stream; that cleanup completes."""
        cleaned = asyncio.Event()

        async def text_stream():
            try:
                yield "hello"
                yield None  # not text: ends the stream
                yield "never"
            finally:
                await asyncio.sleep(0.05)  # cleanup that takes a moment
                cleaned.set()

        async def consume(client):
            return [c async for c in client.tts.stream_websocket(text_stream())]

        async with aserving(waiting_script) as (server, client):
            with pytest.raises(Exception, match="text"):
                await asyncio.wait_for(consume(client), 3)
            assert cleaned.is_set(), "text_stream's cleanup was cut short"
            server.stop()

    @pytest.mark.parametrize("error", [ValueError("no"), AttributeError("inner")])
    async def test_async_error_from_aiter_is_raised_as_is(self, error):
        class Texts:
            def __aiter__(self):
                raise error

        async def consume(client):
            return [c async for c in client.tts.stream_websocket(Texts())]

        async with aserving(waiting_script) as (server, client):
            with pytest.raises(type(error)) as raised:
                await asyncio.wait_for(consume(client), 3)
            server.stop()
        assert raised.value is error


def finish_soon_after_text_script(conn):
    """Finishes shortly after the first text, without waiting for the stop.

    The client may already have raised and left by then (that is what some
    tests check), so a write to a closed connection is not an error here.
    """
    while conn.recv().get("event") != "text":
        pass
    time.sleep(0.05)
    with contextlib.suppress(OSError):
        conn.send({"event": "audio", "audio": b"audio"})
        conn.send({"event": "finish", "reason": "stop"})


class TestSenderErrorDuringSlowCleanup:
    """A send or encoding error is not lost while text_stream's cleanup runs."""

    def test_sync(self):
        def text_stream():
            try:
                yield "first"
                yield "\ud800"  # a lone surrogate: cannot be encoded
            finally:
                time.sleep(0.2)  # cleanup that takes a while

        with serving(finish_soon_after_text_script) as (server, client):
            thread, result = _consume_in_thread(client, text_stream())
            thread.join(3)
            assert not thread.is_alive()
            server.stop()
        assert "error" in result, "a failed send ended as a success"

    async def test_async(self):
        async def text_stream():
            try:
                yield "first"
                yield "\ud800"  # a lone surrogate: cannot be encoded
            finally:
                await asyncio.sleep(0.2)  # cleanup that takes a while

        async def consume(client):
            return [c async for c in client.tts.stream_websocket(text_stream())]

        async with aserving(finish_soon_after_text_script) as (server, client):
            with pytest.raises(TypeError):  # the encoder's own error, not a timeout
                await asyncio.wait_for(consume(client), 3)
            server.stop()


class TestRoundThreeEdgeCases:
    def test_sync_generator_is_closed_on_the_thread_that_ran_it(self):
        """What a generator holds may belong to the thread that made it (an
        sqlite3 connection, for example): it is closed on that thread."""
        gate = threading.Event()
        threads = {}
        closed = threading.Event()

        def text_stream():
            try:
                threads["ran"] = threading.get_ident()
                yield "first"
                gate.wait(5)
                yield "late"
            finally:
                threads["closed"] = threading.get_ident()
                closed.set()

        gen = text_stream()
        with serving(early_finish_script) as (server, client):
            thread, _ = _consume_in_thread(client, gen)
            thread.join(3)
            assert not thread.is_alive()
            gate.set()
            assert closed.wait(3)
            server.stop()
        assert threads["closed"] == threads["ran"]

    def test_sync_base_exception_from_text_stream_is_raised(self):
        error = asyncio.CancelledError("source cancelled")

        def text_stream():
            yield "first"
            raise error

        with serving(finish_soon_after_text_script) as (server, client):
            thread, result = _consume_in_thread(client, text_stream())
            thread.join(3)
            assert not thread.is_alive()
            server.stop()
        assert result.get("error") is error

    def test_sync_item_that_cannot_be_encoded_is_raised(self):
        with serving(waiting_script) as (server, client):
            thread, result = _consume_in_thread(client, iter(["hello", "\ud800"]))
            thread.join(3)
            hung = thread.is_alive()
            if not hung:
                server.stop()
        assert not hung, "still waiting for audio after an item failed to encode"
        assert isinstance(result.get("error"), TypeError)

    async def test_async_item_that_cannot_be_encoded_is_raised(self):
        async def consume(client):
            return [
                c async for c in client.tts.stream_websocket(_aiter("hello", "\ud800"))
            ]

        async with aserving(waiting_script) as (server, client):
            with pytest.raises(TypeError):  # the encoder's own error, not a timeout
                await asyncio.wait_for(consume(client), 3)
            server.stop()


class _SourceInterrupted(BaseException):
    pass


class TestAsyncBaseExceptionFromTextStream:
    async def test_is_raised_not_taken_for_success(self):
        error = _SourceInterrupted("interrupted")

        async def text_stream():
            yield "first"
            raise error

        async def consume(client):
            return [c async for c in client.tts.stream_websocket(text_stream())]

        async with aserving(finish_soon_after_text_script) as (server, client):
            with pytest.raises(_SourceInterrupted) as raised:
                await asyncio.wait_for(consume(client), 3)
            server.stop()
        assert raised.value is error


class TestAsyncCancellationOfTextStream:
    """A cancellation from text_stream reaches the caller as WebSocketError,
    never as a cancellation of the caller's own task."""

    async def test_cancelled_in_aiter(self):
        class Texts:
            def __aiter__(self):
                future = asyncio.get_running_loop().create_future()
                future.cancel()
                return future.result()  # raises CancelledError

        async def consume(client):
            return [c async for c in client.tts.stream_websocket(Texts())]

        async with aserving(waiting_script) as (server, client):
            with pytest.raises(WebSocketError, match="cancelled"):
                await asyncio.wait_for(consume(client), 3)
            server.stop()

    async def test_cancelled_after_the_finish_is_not_a_cancellation(self):
        """text_stream is cancelled after the server's finish has been read:
        the stream had already ended normally (the server decides), and no
        bare CancelledError reaches the caller's task."""
        awaited = asyncio.get_running_loop().create_future()

        async def text_stream():
            yield "first"
            await awaited

        async def steps(client):
            # One task throughout: the stream's connection must be entered
            # and left in the same task.
            stream = client.tts.stream_websocket(text_stream())
            try:
                assert await stream.__anext__() == b"audio"
                await asyncio.sleep(0.2)  # the finish is read and queued
                awaited.cancel()
                await asyncio.sleep(0)
                with pytest.raises(StopAsyncIteration):
                    await stream.__anext__()
            finally:
                await stream.aclose()

        async with aserving(audio_then_finish_after_text_script) as (server, client):
            await asyncio.wait_for(steps(client), 5)
            server.stop()


def audio_then_finish_after_text_script(conn):
    """Sends audio and finishes once the first text has arrived."""
    while conn.recv().get("event") != "text":
        pass
    conn.send({"event": "audio", "audio": b"audio"})
    conn.send({"event": "finish", "reason": "stop"})


def finish_and_close_when(closed):
    """Finishes after the first text and closes the connection (code 1000)
    without waiting for the client's stop, as a server may; sets ``closed``."""

    def script(conn):
        while conn.recv().get("event") != "text":
            pass
        conn.send({"event": "audio", "audio": b"audio"})
        conn.send({"event": "finish", "reason": "stop"})
        conn.close(1000)
        closed.set()

    return script


def _fail_text_sends(monkeypatch, session_class, is_async=False):
    """Make every send of a text event fail; return the error it raises."""
    error = RuntimeError("send failed")
    real_send = session_class.send_bytes

    if is_async:

        async def send(self, data):
            if ormsgpack.unpackb(data).get("event") == "text":
                raise error
            return await real_send(self, data)

    else:

        def send(self, data):
            if ormsgpack.unpackb(data).get("event") == "text":
                raise error
            return real_send(self, data)

    monkeypatch.setattr(session_class, "send_bytes", send)
    return error


class TestWhichOutcomeWins:
    """The server's finish decides over a failed send of ours; a failed send
    decides only when the server says nothing more; an error while the SDK
    cleans up never decides; a request that cannot be encoded fails at once."""

    def test_sync_send_after_the_server_finished_and_closed_is_not_an_error(self):
        closed = threading.Event()
        ended = threading.Event()

        def text_stream():
            try:
                yield "first"
                assert closed.wait(5)
                time.sleep(0.1)  # the client has read the close by now
            finally:
                ended.set()  # its stop is sent next, on a closed connection

        with serving(finish_and_close_when(closed)) as (server, client):
            stream = client.tts.stream_websocket(text_stream())
            first = next(stream)
            assert ended.wait(5)
            time.sleep(0.2)  # the stop has been tried by now
            rest = list(stream)
            server.stop()
        assert [first, *rest] == [b"audio"]

    async def test_async_send_after_the_server_finished_and_closed_is_not_an_error(
        self,
    ):
        closed = threading.Event()
        ended = asyncio.Event()

        async def text_stream():
            try:
                yield "first"
                loop = asyncio.get_running_loop()
                assert await loop.run_in_executor(None, closed.wait, 5)
                await asyncio.sleep(0.1)  # the client has read the close by now
            finally:
                ended.set()  # its stop is sent next, on a closed connection

        async def consume(client):
            stream = client.tts.stream_websocket(text_stream())
            first = await stream.__anext__()
            await ended.wait()
            await asyncio.sleep(0.2)  # the stop has been tried by now
            return [first] + [c async for c in stream]

        async with aserving(finish_and_close_when(closed)) as (server, client):
            assert await asyncio.wait_for(consume(client), 5) == [b"audio"]
            server.stop()

    def test_sync_failed_send_is_raised_when_the_server_says_nothing(self, monkeypatch):
        error = _fail_text_sends(monkeypatch, WebSocketSession)
        with serving(waiting_script) as (server, client):
            thread, result = _consume_in_thread(client, iter(["hello"]))
            thread.join(3)
            assert not thread.is_alive(), "a failed send left the stream waiting"
            server.stop()
        assert isinstance(result.get("error"), WebSocketError)
        assert result["error"].__cause__ is error

    async def test_async_failed_send_is_raised_when_the_server_says_nothing(
        self, monkeypatch
    ):
        error = _fail_text_sends(monkeypatch, AsyncWebSocketSession, is_async=True)

        async def consume(client):
            return [c async for c in client.tts.stream_websocket(_aiter("hello"))]

        async with aserving(waiting_script) as (server, client):
            with pytest.raises(WebSocketError) as raised:
                await asyncio.wait_for(consume(client), 3)
            server.stop()
        assert raised.value.__cause__ is error

    async def test_async_cancellation_in_cleanup_does_not_hide_a_failed_send(
        self, monkeypatch
    ):
        error = _fail_text_sends(monkeypatch, AsyncWebSocketSession, is_async=True)

        async def text_stream():
            try:
                yield "hello"
            finally:
                # Its cleanup awaits something that was cancelled.
                cancelled = asyncio.get_running_loop().create_future()
                cancelled.cancel()
                await cancelled

        async def consume(client):
            return [c async for c in client.tts.stream_websocket(text_stream())]

        async with aserving(waiting_script) as (server, client):
            with pytest.raises(WebSocketError) as raised:
                await asyncio.wait_for(consume(client), 3)
            server.stop()
        assert raised.value.__cause__ is error

    def test_sync_request_that_cannot_be_encoded_is_raised(self):
        result = {}

        def run():
            try:
                result["audio"] = b"".join(
                    client.tts.stream_websocket(iter(["hello"]), language="\ud800")
                )
            except BaseException as e:  # noqa: BLE001 - reported to the test
                result["error"] = e

        with serving(waiting_script) as (server, client):
            thread = threading.Thread(target=run, daemon=True)
            thread.start()
            thread.join(3)
            assert not thread.is_alive(), "an unencodable request hung"
            assert server.connection is None  # raised before connecting
        assert isinstance(result.get("error"), TypeError)

    async def test_async_request_that_cannot_be_encoded_is_raised(self):
        async def consume(client):
            return [
                c
                async for c in client.tts.stream_websocket(
                    _aiter("hello"), language="\ud800"
                )
            ]

        async with aserving(waiting_script) as (server, client):
            with pytest.raises(TypeError):
                await asyncio.wait_for(consume(client), 3)
            assert server.connection is None  # raised before connecting


def close_once(sent_failed):
    """Waits until a send of the client has failed, then closes the
    connection (code 1000) without a finish."""

    def script(conn):
        conn.recv()  # start
        assert sent_failed.wait(5)
        time.sleep(0.1)  # the client has recorded its send error by now
        conn.close(1000)

    return script


def _fail_text_sends_and_signal(monkeypatch, session_class, is_async=False):
    """Like _fail_text_sends, but a send fails only once the client is
    already waiting in a receive; sets the returned event when it fails."""
    error = RuntimeError("send failed")
    sent_failed = threading.Event()
    receiving = threading.Event()
    real_send = session_class.send_bytes
    real_receive = session_class.receive_bytes

    if is_async:

        async def receive(self, *args, **kwargs):
            receiving.set()
            return await real_receive(self, *args, **kwargs)

        async def send(self, data):
            if ormsgpack.unpackb(data).get("event") == "text":
                loop = asyncio.get_running_loop()
                assert await loop.run_in_executor(None, receiving.wait, 5)
                sent_failed.set()
                raise error
            return await real_send(self, data)

    else:

        def receive(self, *args, **kwargs):
            receiving.set()
            return real_receive(self, *args, **kwargs)

        def send(self, data):
            if ormsgpack.unpackb(data).get("event") == "text":
                assert receiving.wait(5)
                sent_failed.set()
                raise error
            return real_send(self, data)

    monkeypatch.setattr(session_class, "receive_bytes", receive)
    monkeypatch.setattr(session_class, "send_bytes", send)
    return error, sent_failed


class _CleanupAbort(BaseException):
    pass


class TestFailedSendWhileReceiving:
    """A send that fails while the receive is already waiting is still the
    reason given when the connection then closes. The receive does not poll
    here (_POLL_SECONDS is long), so only the close wakes it."""

    def test_sync(self, monkeypatch):
        monkeypatch.setattr(tts_module, "_POLL_SECONDS", 30)
        error, sent_failed = _fail_text_sends_and_signal(monkeypatch, WebSocketSession)
        with serving(close_once(sent_failed)) as (server, client):
            thread, result = _consume_in_thread(client, iter(["hello"]))
            thread.join(5)
            assert not thread.is_alive()
            server.stop()
        assert isinstance(result.get("error"), WebSocketError)
        assert result["error"].__cause__ is error

    async def test_async(self, monkeypatch):
        monkeypatch.setattr(tts_module, "_POLL_SECONDS", 30)
        error, sent_failed = _fail_text_sends_and_signal(
            monkeypatch, AsyncWebSocketSession, is_async=True
        )

        async def consume(client):
            return [c async for c in client.tts.stream_websocket(_aiter("hello"))]

        async with aserving(close_once(sent_failed)) as (server, client):
            with pytest.raises(WebSocketError) as raised:
                await asyncio.wait_for(consume(client), 5)
            server.stop()
        assert raised.value.__cause__ is error


class TestCleanupNeverDecides:
    """What closing text_stream raises is logged, not raised: it is not how
    the stream ended. (Async: KeyboardInterrupt and SystemExit still
    propagate.)"""

    def test_sync_close(self):
        def text_stream():
            try:
                yield "first"
            finally:
                raise _CleanupAbort

        items = text_stream()
        next(items)
        tts_module._close_text_stream(items)  # does not raise

    def test_sync_close_logs_even_keyboard_interrupt(self, caplog):
        """It runs on a worker thread, where a raise would reach no one."""

        def text_stream():
            try:
                yield "first"
            finally:
                raise KeyboardInterrupt

        items = text_stream()
        next(items)
        with caplog.at_level("DEBUG", logger=tts_module.logger.name):
            tts_module._close_text_stream(items)  # does not raise
        assert "Closing text_stream failed" in caplog.text

    async def test_async_close(self):
        async def text_stream():
            try:
                yield "first"
            finally:
                raise _CleanupAbort

        items = text_stream()
        await items.__anext__()
        await tts_module._aclose_text_stream(items)  # does not raise


def audio_then_close_when(closed, code, chunks=1):
    """Sends ``chunks`` audio messages after the first text, then closes with
    ``code`` and no finish; sets ``closed``."""

    def script(conn):
        while conn.recv().get("event") != "text":
            pass
        for _ in range(chunks):
            conn.send({"event": "audio", "audio": b"audio"})
        conn.close(code)
        closed.set()

    return script


def chatter_script(conn):
    """Never finishes: sends an unknown event every 20 ms for 3 s."""
    with contextlib.suppress(Exception):  # the client may leave first
        conn.recv()  # start
        for _ in range(150):
            conn.send({"event": "log"})
            time.sleep(0.02)


class TestRefinedOutcomeRules:
    """Rules at the top of fishaudio/resources/realtime.py."""

    def test_sync_server_close_after_a_failed_send_is_a_websocket_error(self):
        """Rule 2: the server's close decides; the failed send is the cause."""
        closed = threading.Event()
        ended = threading.Event()

        def text_stream():
            try:
                yield "first"
                assert closed.wait(5)
                time.sleep(0.1)  # the client has read the close by now
                yield "second"  # its send fails: the server is closing
            finally:
                ended.set()

        with serving(audio_then_close_when(closed, 1011)) as (server, client):
            stream = client.tts.stream_websocket(text_stream())
            assert next(stream) == b"audio"
            assert ended.wait(5)
            with pytest.raises(WebSocketError) as raised:
                list(stream)
            server.stop()
        assert raised.value.__cause__ is not None
        assert "Event" in str(raised.value.__cause__)  # the failed send

    async def test_async_server_close_after_a_failed_send_is_a_websocket_error(
        self,
    ):
        closed = threading.Event()
        ended = asyncio.Event()

        async def text_stream():
            try:
                yield "first"
                loop = asyncio.get_running_loop()
                assert await loop.run_in_executor(None, closed.wait, 5)
                await asyncio.sleep(0.1)  # the client has read the close by now
                yield "second"  # its send fails: the server is closing
            finally:
                ended.set()

        async def consume(client):
            stream = client.tts.stream_websocket(text_stream())
            assert await stream.__anext__() == b"audio"
            await ended.wait()
            await asyncio.sleep(0.1)
            return [c async for c in stream]

        # Two chunks: the receiver holds the second until the caller takes
        # it, so it reads the close only after the send has failed.
        script = audio_then_close_when(closed, 1011, chunks=2)
        async with aserving(script) as (server, client):
            with pytest.raises(WebSocketError) as raised:
                await asyncio.wait_for(consume(client), 5)
            server.stop()
        assert "Event" in str(raised.value.__cause__)  # the failed send

    def test_sync_text_stream_failing_during_a_wait_wins_over_the_close(
        self, monkeypatch
    ):
        """Rule 1, checked when the connection ends, not before the wait."""
        monkeypatch.setattr(tts_module, "_POLL_SECONDS", 30)
        error = ValueError("source failed")
        failed = threading.Event()

        def text_stream():
            yield "first"
            time.sleep(0.2)  # the receive is waiting by now
            failed.set()
            raise error

        def script(conn):
            while conn.recv().get("event") != "text":
                pass
            assert failed.wait(5)
            time.sleep(0.1)
            conn.close(1000)

        with serving(script) as (server, client):
            thread, result = _consume_in_thread(client, text_stream())
            thread.join(5)
            assert not thread.is_alive()
            server.stop()
        assert result.get("error") is error

    async def test_async_text_stream_failure_wins_over_queued_audio(self):
        """Rule 1: a failure before the outcome is decided wins over audio
        still queued, and over the server's error that comes after it."""
        error = ValueError("source failed")
        sent = threading.Event()
        failed = asyncio.Event()

        async def text_stream():
            try:
                yield "first"
                loop = asyncio.get_running_loop()
                assert await loop.run_in_executor(None, sent.wait, 5)
                await asyncio.sleep(0.1)  # the second chunk is queued by now
                raise error
            finally:
                failed.set()

        def script(conn):
            while conn.recv().get("event") != "text":
                pass
            conn.send({"event": "audio", "audio": b"one"})
            conn.send({"event": "audio", "audio": b"two"})
            conn.send({"event": "error", "error": "server failed"})
            sent.set()
            conn.wait_gone()

        async def consume(client):
            stream = client.tts.stream_websocket(text_stream())
            # Holding the first chunk keeps the second queued and the
            # server's error unread.
            assert await stream.__anext__() == b"one"
            await failed.wait()
            await asyncio.sleep(0.05)
            return [c async for c in stream]

        async with aserving(script) as (server, client):
            with pytest.raises(ValueError) as raised:
                await asyncio.wait_for(consume(client), 5)
            server.stop()
        assert raised.value is error

    def test_sync_drain_has_one_budget(self, monkeypatch):
        """Rule 3: messages that keep arriving do not postpone a failed send."""
        error = _fail_text_sends(monkeypatch, WebSocketSession)
        with serving(chatter_script) as (server, client):
            started = time.monotonic()
            thread, result = _consume_in_thread(client, iter(["hello"]))
            thread.join(5)
            elapsed = time.monotonic() - started
            assert not thread.is_alive()
            server.stop()
        assert result["error"].__cause__ is error
        assert elapsed < 1.5, f"the failed send waited {elapsed:.2f} s"

    async def test_async_drain_has_one_budget(self, monkeypatch):
        error = _fail_text_sends(monkeypatch, AsyncWebSocketSession, is_async=True)

        async def consume(client):
            return [c async for c in client.tts.stream_websocket(_aiter("hello"))]

        async with aserving(chatter_script) as (server, client):
            started = time.monotonic()
            with pytest.raises(WebSocketError) as raised:
                await asyncio.wait_for(consume(client), 5)
            elapsed = time.monotonic() - started
            server.stop()
        assert raised.value.__cause__ is error
        assert elapsed < 1.5, f"the failed send waited {elapsed:.2f} s"

    async def test_async_cancellation_keeps_the_original_as_cause(self):
        error = asyncio.CancelledError("source cancelled")

        async def text_stream():
            yield "first"
            raise error

        async def consume(client):
            return [c async for c in client.tts.stream_websocket(text_stream())]

        async with aserving(waiting_script) as (server, client):
            with pytest.raises(WebSocketError) as raised:
                await asyncio.wait_for(consume(client), 3)
            server.stop()
        assert raised.value.__cause__ is error


class TestIterWebsocketAudioWithOnlySendFailed:
    def test_does_not_wait_forever(self):
        """send_failed alone also bounds the wait (no failure check given)."""
        import queue

        from fishaudio.resources.realtime import iter_websocket_audio

        error = RuntimeError("send failed")

        class SilentSession:
            def receive_bytes(self, timeout=None):
                if timeout is None:
                    raise AssertionError("an unbounded receive")
                time.sleep(timeout)
                raise queue.Empty

        with pytest.raises(WebSocketError) as raised:
            list(iter_websocket_audio(SilentSession(), send_failed=lambda: error))
        assert raised.value.__cause__ is error


class TestConnectionLivesInItsOwnTask:
    """The async stream's connection is opened and closed by one task of its
    own, so leaving the stream from another task, or having it finalized by
    the event loop, does not trip httpx-ws's task group."""

    async def test_wait_for_around_anext_then_aclose(self):
        async def text_stream():
            yield "first"
            await asyncio.sleep(60)

        async with aserving(audio_then_wait_script) as (server, client):
            stream = client.tts.stream_websocket(text_stream())
            # wait_for runs __anext__ in a task of its own on Python < 3.12.
            assert await asyncio.wait_for(stream.__anext__(), 3) == b"audio"
            await asyncio.wait_for(stream.aclose(), 3)
            server.stop()

    async def test_error_in_the_loop_body_leaves_the_caller_running(self):
        import gc

        loop = asyncio.get_running_loop()
        loop_errors = []
        previous = loop.get_exception_handler()
        loop.set_exception_handler(lambda _loop, context: loop_errors.append(context))

        async def text_stream():
            yield "first"
            await asyncio.sleep(60)

        async def caller(client):
            with contextlib.suppress(OSError):
                async for _chunk in client.tts.stream_websocket(text_stream()):
                    raise OSError("disk full")  # no aclose: left to the loop
            gc.collect()  # the generator is finalized by the event loop
            await asyncio.sleep(0.3)
            return "still running"

        try:
            async with aserving(audio_then_wait_script) as (server, client):
                assert await asyncio.wait_for(caller(client), 5) == "still running"
                server.stop()
        finally:
            loop.set_exception_handler(previous)
        assert loop_errors == []


# Faults at the lowest layer: the network stream under httpx-ws. Everything
# above it (httpx-ws, wsproto, the SDK) is the real code.


def _break_writes(monkeypatch):
    """Once the returned event is set, every write to the network stream
    fails as a broken connection does (httpcore.WriteError)."""
    import httpcore
    from httpcore._backends.anyio import AnyIOStream
    from httpcore._backends.sync import SyncStream

    broken = threading.Event()
    real_sync_write = SyncStream.write
    real_async_write = AnyIOStream.write

    def sync_write(self, buffer, timeout=None):
        if broken.is_set():
            raise httpcore.WriteError("Broken pipe")
        return real_sync_write(self, buffer, timeout)

    async def async_write(self, buffer, timeout=None):
        if broken.is_set():
            raise httpcore.WriteError("Broken pipe")
        return await real_async_write(self, buffer, timeout)

    monkeypatch.setattr(SyncStream, "write", sync_write)
    monkeypatch.setattr(AnyIOStream, "write", async_write)
    return broken


def _sync_text_breaking_writes(broken, before=None):
    """Yields "hello" with writes broken, so its send fails. ``before`` runs
    first (in the sender thread), before writes break."""
    yield "first"
    if before is not None:
        before()
    broken.set()
    yield "hello"


async def _async_text_breaking_writes(broken, before=None):
    yield "first"
    if before is not None:
        await before()
    broken.set()
    yield "hello"


def _causes(error):
    chain = []
    while error is not None:
        chain.append(error)
        error = error.__cause__ or error.__context__
    return chain


def _has_write_error(error):
    import httpcore

    return any(isinstance(e, httpcore.WriteError) for e in _causes(error))


def answer_first_text_script(then):
    """Answers the first text with audio, then runs ``then(conn)``."""

    def script(conn):
        with contextlib.suppress(Exception):  # the client may leave first
            while conn.recv().get("event") != "text":
                pass
            conn.send({"event": "audio", "audio": b"audio"})
            then(conn)

    return script


class TestRealWriteFailure:
    """Rules 3 and 4, with a real broken write under the real httpx-ws."""

    def test_sync_silent_server(self, monkeypatch):
        broken = _break_writes(monkeypatch)
        script = answer_first_text_script(lambda conn: conn.wait_gone())
        with serving(script) as (server, client):
            started = time.monotonic()
            thread, result = _consume_in_thread(
                client, _sync_text_breaking_writes(broken)
            )
            thread.join(5)
            assert not thread.is_alive(), "a broken write left the stream waiting"
            server.stop()
        assert time.monotonic() - started < 2
        assert isinstance(result.get("error"), WebSocketError)
        assert _has_write_error(result["error"])

    async def test_async_silent_server(self, monkeypatch):
        broken = _break_writes(monkeypatch)
        script = answer_first_text_script(lambda conn: conn.wait_gone())

        async def consume(client):
            return [
                c
                async for c in client.tts.stream_websocket(
                    _async_text_breaking_writes(broken)
                )
            ]

        async with aserving(script) as (server, client):
            with pytest.raises(WebSocketError) as raised:
                await asyncio.wait_for(consume(client), 5)
            server.stop()
        assert _has_write_error(raised.value)

    def test_sync_finish_in_the_same_wait_wins(self, monkeypatch):
        """The server's finish has been received when the write fails: the
        server's word decides (rule 2 over rule 3)."""
        broken = _break_writes(monkeypatch)
        sent = threading.Event()

        def then(conn):
            conn.send({"event": "finish", "reason": "stop"})
            sent.set()

        def before():
            assert sent.wait(5)
            time.sleep(0.1)  # httpx-ws has received the finish by now

        with serving(answer_first_text_script(then)) as (server, client):
            thread, result = _consume_in_thread(
                client, _sync_text_breaking_writes(broken, before)
            )
            thread.join(5)
            assert not thread.is_alive()
            server.stop()
        assert result.get("audio") == b"audio", result.get("error")

    async def test_async_finish_in_the_same_wait_wins(self, monkeypatch):
        broken = _break_writes(monkeypatch)
        sent = threading.Event()

        def then(conn):
            conn.send({"event": "finish", "reason": "stop"})
            sent.set()

        async def before():
            loop = asyncio.get_running_loop()
            assert await loop.run_in_executor(None, sent.wait, 5)
            await asyncio.sleep(0.1)  # httpx-ws has received the finish by now

        async def consume(client):
            return [
                c
                async for c in client.tts.stream_websocket(
                    _async_text_breaking_writes(broken, before)
                )
            ]

        async with aserving(answer_first_text_script(then)) as (server, client):
            assert await asyncio.wait_for(consume(client), 5) == [b"audio"]
            server.stop()

    def test_sync_drain_has_one_budget(self, monkeypatch):
        """A broken write, while unknown events keep arriving every 20 ms."""
        broken = _break_writes(monkeypatch)

        def then(conn):
            for _ in range(150):
                conn.send({"event": "log"})
                time.sleep(0.02)

        with serving(answer_first_text_script(then)) as (server, client):
            started = time.monotonic()
            thread, result = _consume_in_thread(
                client, _sync_text_breaking_writes(broken)
            )
            thread.join(5)
            elapsed = time.monotonic() - started
            assert not thread.is_alive()
            server.stop()
        assert isinstance(result.get("error"), WebSocketError)
        assert elapsed < 1.5, f"the broken write waited {elapsed:.2f} s"

    async def test_async_drain_has_one_budget(self, monkeypatch):
        broken = _break_writes(monkeypatch)

        def then(conn):
            for _ in range(150):
                conn.send({"event": "log"})
                time.sleep(0.02)

        async def consume(client):
            return [
                c
                async for c in client.tts.stream_websocket(
                    _async_text_breaking_writes(broken)
                )
            ]

        async with aserving(answer_first_text_script(then)) as (server, client):
            started = time.monotonic()
            with pytest.raises(WebSocketError):
                await asyncio.wait_for(consume(client), 5)
            elapsed = time.monotonic() - started
            server.stop()
        assert elapsed < 1.5, f"the broken write waited {elapsed:.2f} s"


class TestPairsOfFaultsInOneWait:
    """Two faults arrive while the receive is waiting; the written rules say
    which one decides."""

    def test_sync_text_stream_fails_then_server_error_event(self, monkeypatch):
        """Rule 1: the failure came first, so it wins over the server's error."""
        monkeypatch.setattr(tts_module, "_POLL_SECONDS", 30)
        error = ValueError("source failed")
        failed = threading.Event()

        def text_stream():
            yield "first"
            time.sleep(0.2)  # the receive is waiting by now
            failed.set()
            raise error

        def script(conn):
            # The client may have left by the time the server speaks.
            with contextlib.suppress(Exception):
                while conn.recv().get("event") != "text":
                    pass
                assert failed.wait(5)
                time.sleep(0.1)
                conn.send({"event": "error", "error": "server failed"})
                conn.wait_gone()

        with serving(script) as (server, client):
            thread, result = _consume_in_thread(client, text_stream())
            thread.join(5)
            assert not thread.is_alive()
            server.stop()
        assert result.get("error") is error

    def test_sync_text_stream_fails_then_server_finish(self, monkeypatch):
        """Rule 1: a failed text_stream is not taken for success."""
        monkeypatch.setattr(tts_module, "_POLL_SECONDS", 30)
        error = ValueError("source failed")
        failed = threading.Event()

        def text_stream():
            yield "first"
            time.sleep(0.2)
            failed.set()
            raise error

        def script(conn):
            # The client may have left by the time the server speaks.
            with contextlib.suppress(Exception):
                while conn.recv().get("event") != "text":
                    pass
                assert failed.wait(5)
                time.sleep(0.1)
                conn.send({"event": "finish", "reason": "stop"})
                conn.wait_gone()

        with serving(script) as (server, client):
            thread, result = _consume_in_thread(client, text_stream())
            thread.join(5)
            assert not thread.is_alive()
            server.stop()
        assert result.get("error") is error

    async def test_async_text_stream_fails_then_server_error_event(self):
        error = ValueError("source failed")
        failed = threading.Event()

        async def text_stream():
            yield "first"
            await asyncio.sleep(0.2)
            failed.set()
            raise error

        def script(conn):
            # The client may have left by the time the server speaks.
            with contextlib.suppress(Exception):
                while conn.recv().get("event") != "text":
                    pass
                assert failed.wait(5)
                time.sleep(0.1)
                conn.send({"event": "error", "error": "server failed"})
                conn.wait_gone()

        async def consume(client):
            return [c async for c in client.tts.stream_websocket(text_stream())]

        async with aserving(script) as (server, client):
            with pytest.raises(ValueError) as raised:
                await asyncio.wait_for(consume(client), 5)
            server.stop()
        assert raised.value is error

    def test_sync_sender_stops_at_a_broken_write(self, monkeypatch):
        """The sender stops at a failed send: text_stream is not read again."""
        broken = _break_writes(monkeypatch)
        error = ValueError("source failed")

        def text_stream():
            yield "first"
            broken.set()
            yield "hello"  # this send fails
            raise error  # never reached: the sender stops at the failed send

        script = answer_first_text_script(lambda conn: conn.wait_gone())
        with serving(script) as (server, client):
            thread, result = _consume_in_thread(client, text_stream())
            thread.join(5)
            assert not thread.is_alive()
            server.stop()
        # The sender stops at the failed send, so text_stream never fails:
        # the broken write is the outcome.
        assert isinstance(result.get("error"), WebSocketError)
        assert _has_write_error(result["error"])

    async def test_async_write_breaks_and_server_closes_in_one_wait(self, monkeypatch):
        """Rule 2: the server's close decides; the broken write is its cause."""
        broken = _break_writes(monkeypatch)
        closed = threading.Event()

        def then(conn):
            conn.close(1011)
            closed.set()

        async def before():
            loop = asyncio.get_running_loop()
            assert await loop.run_in_executor(None, closed.wait, 5)
            await asyncio.sleep(0.1)  # httpx-ws has received the close

        async def consume(client):
            return [
                c
                async for c in client.tts.stream_websocket(
                    _async_text_breaking_writes(broken, before)
                )
            ]

        async with aserving(answer_first_text_script(then)) as (server, client):
            with pytest.raises(WebSocketError):
                await asyncio.wait_for(consume(client), 5)
            server.stop()


class TestCleanupNeverDecidesThroughTheStream:
    async def test_async_cleanup_error_after_a_finish(self):
        """Rule 5 through the public API: text_stream's cleanup raises after
        the server has finished; the stream still succeeds."""

        async def text_stream():
            try:
                yield "first"
                await asyncio.sleep(60)
            finally:
                raise _CleanupAbort

        async def consume(client):
            return [c async for c in client.tts.stream_websocket(text_stream())]

        async with aserving(audio_then_finish_after_text_script) as (server, client):
            assert await asyncio.wait_for(consume(client), 5) == [b"audio"]
            server.stop()

    def test_sync_cleanup_error_after_a_finish(self):
        """The SDK's close() of a generator suspended at a yield after the
        finish runs its cleanup, which raises: logged, not the outcome."""
        finished = threading.Event()
        cleaned = threading.Event()

        def text_stream():
            try:
                yield "first"
                assert finished.wait(5)
                time.sleep(0.2)  # the caller has read the finish by now
                yield "second"  # not sent: the stream is over; closed here
            finally:
                cleaned.set()
                raise _CleanupAbort

        def script(conn):
            while conn.recv().get("event") != "text":
                pass
            conn.send({"event": "audio", "audio": b"audio"})
            conn.send({"event": "finish", "reason": "stop"})
            finished.set()

        with serving(script) as (server, client):
            thread, result = _consume_in_thread(client, text_stream())
            thread.join(5)
            assert not thread.is_alive()
            assert cleaned.wait(5)
            server.stop()
        assert result.get("audio") == b"audio", result.get("error")


def _all_answers_then_signal(sent):
    """Sends three audio chunks and a finish as soon as the start arrives,
    then sets ``sent``."""

    def script(conn):
        with contextlib.suppress(Exception):
            conn.recv()  # start
            for _ in range(3):
                conn.send({"event": "audio", "audio": b"audio"})
            conn.send({"event": "finish", "reason": "stop"})
            sent.set()
            conn.wait_gone()

    return script


class TestSlowCallerAfterAFailedSend:
    """Rule 3: time the caller spends on a chunk is not taken from the
    waiting budget, so a finish already received still decides."""

    def test_sync(self, monkeypatch):
        _fail_text_sends(monkeypatch, WebSocketSession)
        sent = threading.Event()

        def text_stream():
            assert sent.wait(5)
            time.sleep(0.1)  # let httpx-ws take the messages in
            yield "hello"  # this send fails

        with serving(_all_answers_then_signal(sent)) as (server, client):
            chunks = []
            for chunk in client.tts.stream_websocket(text_stream()):
                chunks.append(chunk)
                time.sleep(0.1)  # longer than the whole budget
            server.stop()
        assert chunks == [b"audio"] * 3

    async def test_async(self, monkeypatch):
        _fail_text_sends(monkeypatch, AsyncWebSocketSession, is_async=True)
        sent = threading.Event()

        async def text_stream():
            loop = asyncio.get_running_loop()
            assert await loop.run_in_executor(None, sent.wait, 5)
            await asyncio.sleep(0.1)
            yield "hello"

        async def consume(client):
            chunks = []
            async for chunk in client.tts.stream_websocket(text_stream()):
                chunks.append(chunk)
                await asyncio.sleep(0.1)
            return chunks

        async with aserving(_all_answers_then_signal(sent)) as (server, client):
            assert await asyncio.wait_for(consume(client), 5) == [b"audio"] * 3
            server.stop()


class TestAsyncTextStreamFailsThenServerFinish:
    async def test_failure_is_not_taken_for_success(self):
        """Rule 1, async: the failure came first, so a later finish does not
        turn it into success."""
        error = ValueError("source failed")
        failed = threading.Event()

        async def text_stream():
            yield "first"
            await asyncio.sleep(0.2)
            failed.set()
            raise error

        def script(conn):
            with contextlib.suppress(Exception):
                while conn.recv().get("event") != "text":
                    pass
                assert failed.wait(5)
                time.sleep(0.1)
                conn.send({"event": "finish", "reason": "stop"})
                conn.wait_gone()

        async def consume(client):
            return [c async for c in client.tts.stream_websocket(text_stream())]

        async with aserving(script) as (server, client):
            with pytest.raises(ValueError) as raised:
                await asyncio.wait_for(consume(client), 5)
            server.stop()
        assert raised.value is error


class TestAsyncSessionEndsWithoutAnOutcome:
    async def test_cancelled_handshake_is_raised_not_waited_on(self):
        """A request hook that awaits a cancelled future (a shared token
        refresh that was cancelled, say) ends the handshake with
        CancelledError, which is not an Exception: the session task ends
        without queueing an outcome. The read raises it, as before the
        session task existed, instead of waiting forever."""

        async def refresh_token(request):
            future = asyncio.get_running_loop().create_future()
            future.cancel()
            await future

        async def text_stream():
            yield "hello"

        async with httpx.AsyncClient(
            base_url="https://unit.test", event_hooks={"request": [refresh_token]}
        ) as http:
            client = AsyncFishAudio(api_key="test", httpx_client=http)
            stream = client.tts.stream_websocket(text_stream())
            read = asyncio.ensure_future(stream.__anext__())
            done, _ = await asyncio.wait({read}, timeout=2)
            if not done:
                read.cancel()
            await asyncio.gather(read, return_exceptions=True)
            assert done, "the read waited for an outcome that will not come"
            assert read.cancelled()
            await stream.aclose()


class TestAsyncSenderAfterTheStreamEnds:
    async def test_text_stream_is_not_read_again(self, monkeypatch):
        """aclose() while a write has finished but the sender has not yet
        resumed: the sender stops before its next read."""
        reads = []
        written = asyncio.Event()
        release = asyncio.Event()

        async def text_stream():
            reads.append("first")
            yield "first"
            reads.append("second")
            yield "second"

        real_send = AsyncWebSocketSession.send_bytes

        async def send(self, data):
            await real_send(self, data)
            if ormsgpack.unpackb(data).get("text") == "first":
                written.set()
                await release.wait()

        monkeypatch.setattr(AsyncWebSocketSession, "send_bytes", send)

        def script(conn):
            with contextlib.suppress(Exception):
                while conn.recv().get("event") != "text":
                    pass
                conn.send({"event": "audio", "audio": b"audio"})
                conn.wait_gone()

        async with aserving(script) as (server, client):
            stream = client.tts.stream_websocket(text_stream())
            assert await asyncio.wait_for(stream.__anext__(), 5) == b"audio"
            await asyncio.wait_for(written.wait(), 5)
            release.set()  # the sender can resume, but has not yet
            await stream.aclose()
            server.stop()
        assert reads == ["first"]
