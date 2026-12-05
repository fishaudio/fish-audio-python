"""What the unified errors must not do: leak the API key into a pickle, touch
a caller's own exception, crash an existing httpx handler, refuse an error
pickled by 1.9.1, call a frame of the wrong type a lost connection, or drop a
trace id the server sent."""

from __future__ import annotations

import asyncio
import pickle
import socket
import time
from typing import Any

import httpx
import pytest
from httpx_ws import (
    WebSocketInvalidTypeReceived,
    WebSocketNetworkError,
    WebSocketSession,
    WebSocketUpgradeError,
)

from fishaudio import (
    APIConnectionError,
    AsyncFishAudio,
    AuthenticationError,
    FishAudio,
    FishAudioError,
    TextEvent,
    WebSocketConnectionError,
    WebSocketError,
    WebSocketOptions,
)

from .realtime_server import SESSION_STARTED, Connection, RealtimeServer

SECRET = "secret-api-key-1205"


def _client(url: str, is_async: bool) -> Any:
    cls = AsyncFishAudio if is_async else FishAudio
    return cls(api_key=SECRET, base_url=url)


def _close(client: Any) -> None:
    if isinstance(client, AsyncFishAudio):
        asyncio.run(client.close())
    else:
        client.close()


def _run_tts(client: Any, source: Any) -> Any:
    """Consume a TTS stream; return what it raised, or None."""
    if isinstance(client, AsyncFishAudio):

        async def go() -> Any:
            stream = client.tts.stream_websocket(source)
            try:
                async for _ in stream:
                    pass
            except BaseException as e:  # noqa: BLE001 - handed to the test
                return e
            finally:
                await stream.aclose()
            return None

        return asyncio.run(asyncio.wait_for(go(), 10))
    try:
        for _ in client.tts.stream_websocket(source):
            pass
    except BaseException as e:  # noqa: BLE001 - handed to the test
        return e
    return None


def _run_asr(client: Any, source: Any) -> Any:
    if isinstance(client, AsyncFishAudio):

        async def go() -> Any:
            try:
                async with client.asr.stream_websocket(source) as stream:
                    async for _ in stream:
                        pass
            except BaseException as e:  # noqa: BLE001 - handed to the test
                return e
            return None

        return asyncio.run(asyncio.wait_for(go(), 10))
    try:
        with client.asr.stream_websocket(source) as stream:
            for _ in stream:
                pass
    except BaseException as e:  # noqa: BLE001 - handed to the test
        return e
    return None


# 1. A pickled error never carries the API key


@pytest.mark.parametrize("is_async", [False, True])
def test_a_refused_asr_handshake_is_as_in_1_9_1(is_async):
    """1.9.1 raised a plain AuthenticationError on realtime ASR: no
    WebSocketUpgradeError base, no response, nothing that holds the key."""
    server = RealtimeServer(lambda conn: None, reject_status=401)
    client = _client(server.url, is_async)
    try:
        error = _run_asr(client, [b"\x00\x00"] if not is_async else _agen(b"\x00"))
    finally:
        _close(client)
        server.close()
    assert type(error) is AuthenticationError
    assert not isinstance(error, WebSocketUpgradeError)
    assert "response" not in vars(error)
    assert error.trace_id == "trace-123"
    assert SECRET.encode() not in pickle.dumps(error)


@pytest.mark.parametrize("is_async", [False, True])
def test_a_pickled_tts_handshake_error_has_no_key(is_async):
    server = RealtimeServer(lambda conn: None, reject_status=401)
    client = _client(server.url, is_async)
    try:
        error = _run_tts(client, ["Hello"] if not is_async else _agen("Hello"))
    finally:
        _close(client)
        server.close()
    # COMPAT(1.9): tests the deprecated 1.9-style catches; remove with them.
    assert isinstance(error, WebSocketUpgradeError)
    assert error.response.request.headers["authorization"] == f"Bearer {SECRET}"
    data = pickle.dumps(error)
    assert SECRET.encode() not in data
    copy = pickle.loads(data)
    assert isinstance(copy, AuthenticationError)
    assert isinstance(copy, WebSocketUpgradeError)
    assert copy.response.status_code == 401
    assert copy.response.headers["x-fish-trace-id"] == "trace-123"
    assert copy.trace_id == "trace-123"


def test_a_pickled_connection_error_has_no_key():
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    client = FishAudio(
        api_key=SECRET,
        httpx_client=httpx.Client(
            base_url="https://api.example",
            transport=httpx.MockTransport(refuse),
            headers={"Authorization": f"Bearer {SECRET}"},
        ),
    )
    with client, pytest.raises(APIConnectionError) as caught:
        client.account.get_credits()
    assert caught.value.request.headers["authorization"] == f"Bearer {SECRET}"
    data = pickle.dumps(caught.value)
    assert SECRET.encode() not in data
    copy = pickle.loads(data)
    assert isinstance(copy, httpx.ConnectError)
    assert str(copy) == str(caught.value)


# 2. A caller's own exception reaches the caller untouched


class SourceError(FishAudioError):
    """The caller's own error, raised from their text or audio source."""


class ReadOnlyTraceError(FishAudioError):
    @property
    def trace_id(self) -> Any:  # type: ignore[override]
        return None


def _agen(item: Any, error: Any = None) -> Any:
    async def gen() -> Any:
        yield item
        if error is not None:
            raise error

    return gen()


def _gen(item: Any, error: Any) -> Any:
    yield item
    raise error


def _tts_quiet(conn: Connection) -> None:
    conn.recv()  # start
    conn.wait_gone()


def _asr_quiet(conn: Connection) -> None:
    conn.recv()  # config
    conn.send(SESSION_STARTED)
    conn.wait_gone()


@pytest.mark.parametrize("error_class", [SourceError, ReadOnlyTraceError])
@pytest.mark.parametrize("path", ["tts", "async tts", "asr", "async asr"])
def test_a_source_error_reaches_the_caller_untouched(path, error_class):
    is_async = path.startswith("async")
    is_asr = path.endswith("asr")
    raised = error_class("my source failed")
    item: Any = b"\x00\x00" if is_asr else "Hello"
    source = _agen(item, raised) if is_async else _gen(item, raised)
    server = RealtimeServer(_asr_quiet if is_asr else _tts_quiet)
    client = _client(server.url, is_async)
    try:
        error = (_run_asr if is_asr else _run_tts)(client, source)
    finally:
        _close(client)
        server.close()
    assert error is raised  # the same object: not wrapped, not a normal end
    assert "trace_id" not in vars(error)  # nothing written onto it
    assert error.trace_id is None


# 3. Existing httpx handlers keep working on the new errors


def _failing_client(error_factory: Any) -> FishAudio:
    def fail(request: httpx.Request) -> httpx.Response:
        raise error_factory(request)

    return FishAudio(
        api_key="k",
        httpx_client=httpx.Client(
            base_url="https://api.example", transport=httpx.MockTransport(fail)
        ),
    )


@pytest.mark.parametrize(
    "factory",
    [
        lambda r: httpx.TimeoutException("timed out", request=r),
        lambda r: httpx.TransportError("broken", request=r),
    ],
    ids=["TimeoutException", "TransportError"],
)
# COMPAT(1.9): tests the deprecated 1.9-style catches; remove with them.
def test_a_plain_httpx_error_keeps_its_request(factory):
    """A custom transport can raise httpx's base classes themselves; the
    SDK's error is then already an instance of them, and must still carry
    the request: ``except httpx.TransportError as e: e.request.url``."""
    client = _failing_client(factory)
    with client, pytest.raises(httpx.TransportError) as caught:
        client.account.get_credits()
    assert isinstance(caught.value, APIConnectionError)
    assert caught.value.request.url.host == "api.example"


class _SlottedError(httpx.ConnectError):
    __slots__ = ("shard",)

    def __init__(self, message: str, shard: str, request: httpx.Request) -> None:
        super().__init__(message, request=request)
        self.shard = shard


class _RequiredNewError(httpx.ConnectError):
    def __new__(cls, message: str, *, request: httpx.Request) -> Any:
        return super().__new__(cls, message)


# COMPAT(1.9): tests the deprecated 1.9-style catches; remove with them.
def test_a_slotted_transport_error_keeps_its_attribute():
    client = _failing_client(lambda r: _SlottedError("failed", "west", r))
    with client, pytest.raises(_SlottedError) as caught:
        client.account.get_credits()
    assert isinstance(caught.value, APIConnectionError)
    assert caught.value.shard == "west"
    assert caught.value.request.url.host == "api.example"


# COMPAT(1.9): tests the deprecated 1.9-style catches; remove with them.
def test_an_error_class_that_cannot_be_rebuilt_still_maps():
    """A class whose __new__ needs arguments cannot be combined: the caller
    gets the SDK's APIConnectionError (an httpx.TransportError with the
    request, the original as __cause__), never a TypeError."""
    client = _failing_client(lambda r: _RequiredNewError("failed", request=r))
    with client, pytest.raises(APIConnectionError) as caught:
        client.account.get_credits()
    assert isinstance(caught.value, httpx.TransportError)
    assert caught.value.request.url.host == "api.example"
    assert isinstance(caught.value.__cause__, _RequiredNewError)


def _drop(conn: Connection) -> None:
    conn.recv()
    conn.send({"event": "audio", "audio": b"aa"})
    conn.drop()


@pytest.mark.parametrize("is_async", [False, True])
def test_an_httpx_handler_that_now_sees_a_dropped_session_does_not_crash(is_async):
    """A dropped session is an APIConnectionError, so ``except
    httpx.TransportError`` catches it (1.9.1 did not). ``e.request`` there
    must work: it is the handshake request."""
    server = RealtimeServer(_drop)
    client = _client(server.url, is_async)
    try:
        error = _run_tts(client, ["Hello"] if not is_async else _agen("Hello"))
    finally:
        _close(client)
        server.close()
    assert isinstance(error, WebSocketConnectionError)
    assert isinstance(error, httpx.TransportError)
    assert error.request.url.path.endswith("/v1/tts/live")
    assert SECRET.encode() not in pickle.dumps(error)


# 5. An error pickled by 1.9.1 loads


# pickle.dumps() of the error a real fish-audio-sdk 1.9.1 install raised for a
# dropped tts.stream_websocket connection (PyPI wheel, py3.12, httpx-ws 0.10.0).
PICKLED_BY_1_9_1 = (
    b"\x80\x04\x95e\x00\x00\x00\x00\x00\x00\x00\x8c\x1cfishaudio.resources.realtime"
    b"\x94\x8c\x1b_rebuild_also_network_error\x94\x93\x94\x8c\x19WebSocket "
    b"connection lost\x94\x85\x94\x85\x94R\x94}\x94b."
)


# COMPAT(1.9): tests the deprecated 1.9-style catches; remove with them.
def test_an_error_pickled_by_1_9_1_loads():
    error = pickle.loads(PICKLED_BY_1_9_1)
    assert isinstance(error, WebSocketError)
    assert isinstance(error, WebSocketNetworkError)
    assert str(error) == "WebSocket connection lost"


# 4. A frame of the wrong type is not a lost connection


def _text_frame_tts(conn: Connection) -> None:
    conn.recv()
    conn.send_text("not audio")
    conn.wait_gone()


def _text_frame_asr(conn: Connection) -> None:
    conn.recv()
    conn.send(SESSION_STARTED)
    conn.send_text("not an event")
    conn.wait_gone()


@pytest.mark.parametrize("path", ["tts", "async tts", "asr", "async asr"])
def test_a_text_frame_is_a_websocket_error_not_a_connection_error(path):
    is_async = path.startswith("async")
    is_asr = path.endswith("asr")
    server = RealtimeServer(_text_frame_asr if is_asr else _text_frame_tts)
    client = _client(server.url, is_async)
    item: Any = b"\x00\x00" if is_asr else "Hello"
    source = _agen(item) if is_async else [item]
    try:
        error = (_run_asr if is_asr else _run_tts)(client, source)
    finally:
        _close(client)
        server.close()
    assert isinstance(error, WebSocketError)
    assert not isinstance(error, WebSocketConnectionError)
    assert isinstance(error.__cause__, WebSocketInvalidTypeReceived)
    assert error.trace_id == "trace-123"
    # COMPAT(1.9): tests the deprecated 1.9-style catches; remove with them.
    if not is_asr:  # 1.9.1 let it through raw on TTS: still catchable as that
        assert isinstance(error, WebSocketInvalidTypeReceived)


# 6. Trace ids the server sent are kept


class _BrokenBody(httpx.SyncByteStream):
    def __iter__(self) -> Any:
        yield b'{"cre'
        raise httpx.ReadError("connection reset")


class _ABrokenBody(httpx.AsyncByteStream):
    async def __aiter__(self) -> Any:
        yield b'{"cre'
        raise httpx.ReadError("connection reset")


@pytest.mark.parametrize("status", [200, 401])
@pytest.mark.parametrize("is_async", [False, True])
def test_a_body_that_breaks_after_the_headers_keeps_the_trace_id(is_async, status):
    def respond(request: httpx.Request) -> httpx.Response:
        body = _ABrokenBody() if is_async else _BrokenBody()
        return httpx.Response(
            status, headers={"x-fish-trace-id": "trace-body"}, stream=body
        )

    transport = httpx.MockTransport(respond)
    if is_async:
        aclient = AsyncFishAudio(
            api_key="k",
            httpx_client=httpx.AsyncClient(
                base_url="https://api.example", transport=transport
            ),
        )

        async def go() -> Any:
            async with aclient:
                try:
                    await aclient.account.get_credits()
                except BaseException as e:  # noqa: BLE001
                    return e
            return None

        error = asyncio.run(go())
    else:
        client = FishAudio(
            api_key="k",
            httpx_client=httpx.Client(
                base_url="https://api.example", transport=transport
            ),
        )
        with client:
            try:
                client.account.get_credits()
                error = None
            except BaseException as e:  # noqa: BLE001
                error = e
    assert isinstance(error, APIConnectionError)
    assert isinstance(error, httpx.ReadError)
    assert error.trace_id == "trace-body"


@pytest.mark.parametrize("is_async", [False, True])
def test_a_failed_asr_control_write_keeps_the_trace_id(is_async, monkeypatch):
    server = RealtimeServer(_asr_quiet)
    client = _client(server.url, is_async)
    broken = {"on": False}

    if is_async:
        from httpx_ws import AsyncWebSocketSession

        send = AsyncWebSocketSession.send_bytes

        async def asend(self: Any, data: bytes) -> None:
            if broken["on"]:
                raise WebSocketNetworkError()
            await send(self, data)

        monkeypatch.setattr(AsyncWebSocketSession, "send_bytes", asend)

        async def go() -> Any:
            async def audio() -> Any:
                await asyncio.sleep(5)
                yield b"\x00\x00"

            async with client.asr.stream_websocket(audio()) as stream:
                await stream.__anext__()  # session_started
                broken["on"] = True
                try:
                    await stream.finalize()
                except BaseException as e:  # noqa: BLE001
                    return e
            return None

        try:
            error = asyncio.run(asyncio.wait_for(go(), 10))
        finally:
            _close(client)
            server.close()
    else:
        sync_send = WebSocketSession.send_bytes

        def ssend(self: Any, data: bytes) -> None:
            if broken["on"]:
                raise WebSocketNetworkError()
            sync_send(self, data)

        monkeypatch.setattr(WebSocketSession, "send_bytes", ssend)

        def audio() -> Any:
            import time

            time.sleep(1)
            yield b"\x00\x00"

        try:
            with client.asr.stream_websocket(audio()) as stream:
                next(stream)  # session_started
                broken["on"] = True
                try:
                    stream.finalize()
                    error = None
                except BaseException as e:  # noqa: BLE001
                    error = e
        finally:
            _close(client)
            server.close()
    assert isinstance(error, WebSocketConnectionError)
    assert error.trace_id == "trace-123"


# 7. The text source check: disabled iteration, and single events


@pytest.mark.parametrize("is_async", [False, True])
def test_a_source_that_disables_iteration_is_refused_at_the_call(is_async):
    class NoIter:
        __iter__ = None
        __aiter__ = None

    with socket.socket() as sock:  # nothing listens: a late check would connect
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    client = _client(url, is_async)
    try:
        with pytest.raises(TypeError):
            client.tts.stream_websocket(NoIter())
    finally:
        _close(client)


def test_the_async_signature_accepts_a_single_event():
    """A single TextEvent or FlushEvent is accepted at run time (as on the
    sync client); the signature must say so, not only inside the iterable."""
    import typing

    from fishaudio import FlushEvent
    from fishaudio.resources.tts import AsyncTTSClient, TTSClient

    for cls in (TTSClient, AsyncTTSClient):
        hints = typing.get_type_hints(cls.stream_websocket)
        accepted = typing.get_args(hints["text_stream"])
        assert TextEvent in accepted, cls
        assert FlushEvent in accepted, cls


# 4. A keepalive ping the server does not answer is a lost connection


def _silent_tts(conn: Connection) -> None:
    conn.recv()  # start; then read nothing, so no ping is answered
    time.sleep(3)


def _silent_asr(conn: Connection) -> None:
    conn.recv()  # config
    conn.send(SESSION_STARTED)
    time.sleep(3)


@pytest.mark.parametrize("path", ["tts", "async tts", "asr", "async asr"])
def test_an_unanswered_keepalive_is_a_lost_connection(path):
    is_async = path.startswith("async")
    is_asr = path.endswith("asr")
    server = RealtimeServer(_silent_asr if is_asr else _silent_tts)
    cls = AsyncFishAudio if is_async else FishAudio
    client = cls(api_key=SECRET, base_url=server.url)
    options = WebSocketOptions(
        keepalive_ping_interval_seconds=0.1, keepalive_ping_timeout_seconds=0.1
    )
    item: Any = b"\x00\x00" if is_asr else "Hello"

    async def slow_async() -> Any:
        yield item
        await asyncio.sleep(5)

    def slow_sync() -> Any:
        yield item
        time.sleep(5)

    source = slow_async() if is_async else slow_sync()
    try:
        if is_asr:
            if is_async:

                async def go() -> Any:
                    try:
                        async with client.asr.stream_websocket(
                            source, ws_options=options
                        ) as stream:
                            async for _ in stream:
                                pass
                    except BaseException as e:  # noqa: BLE001
                        return e
                    return None

                error = asyncio.run(asyncio.wait_for(go(), 10))
            else:
                try:
                    with client.asr.stream_websocket(source, ws_options=options) as s:
                        for _ in s:
                            pass
                    error = None
                except BaseException as e:  # noqa: BLE001
                    error = e
        elif is_async:

            async def go() -> Any:
                stream = client.tts.stream_websocket(source, ws_options=options)
                try:
                    async for _ in stream:
                        pass
                except BaseException as e:  # noqa: BLE001
                    return e
                finally:
                    await stream.aclose()
                return None

            error = asyncio.run(asyncio.wait_for(go(), 10))
        else:
            try:
                for _ in client.tts.stream_websocket(source, ws_options=options):
                    pass
                error = None
            except BaseException as e:  # noqa: BLE001
                error = e
    finally:
        _close(client)
        server.close()
    assert isinstance(error, WebSocketConnectionError), repr(error)
    assert not isinstance(error, httpx.TimeoutException)
    assert error.trace_id == "trace-123"
