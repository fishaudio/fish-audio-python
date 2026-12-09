"""What the unified errors must not do: break a pickle round trip, touch a
caller's own exception, crash an existing httpx handler, refuse an error
pickled by 1.9.1, call an ASR frame of the wrong type a lost connection, or
drop a trace id the server sent."""

from __future__ import annotations

import asyncio
import pickle
import threading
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


# 1. A refused handshake, as in 1.9.1, and a pickle round trip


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


@pytest.mark.parametrize("is_async", [False, True])
def test_a_pickled_tts_handshake_error_round_trips(is_async):
    server = RealtimeServer(lambda conn: None, reject_status=401)
    client = _client(server.url, is_async)
    try:
        error = _run_tts(client, ["Hello"] if not is_async else _agen("Hello"))
    finally:
        _close(client)
        server.close()
    # COMPAT(1.9): tests the deprecated 1.9-style catches; remove with them.
    assert isinstance(error, WebSocketUpgradeError)
    copy = pickle.loads(pickle.dumps(error))
    assert isinstance(copy, AuthenticationError)
    assert isinstance(copy, WebSocketUpgradeError)
    assert copy.response.status_code == 401
    assert copy.response.headers["x-fish-trace-id"] == "trace-123"
    assert copy.trace_id == "trace-123"
    assert copy.error_code == "invalid_api_key"
    assert copy.status == 401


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


@pytest.mark.parametrize(
    ("factory", "message"),
    [
        (lambda r: httpx.ReadTimeout("", request=r), "Request timed out: ReadTimeout"),
        (lambda r: httpx.ReadError("", request=r), "Connection failed: ReadError"),
        (
            lambda r: httpx.ConnectError("refused", request=r),
            "Connection failed: refused",
        ),
    ],
    ids=["empty-timeout", "empty-connection", "with-text"],
)
def test_an_httpx_error_without_text_still_says_what_failed(factory, message):
    client = _failing_client(factory)
    with client, pytest.raises(APIConnectionError) as caught:
        client.account.get_credits()
    assert str(caught.value) == message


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
def test_a_text_frame_is_not_a_connection_error(path):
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
    assert not isinstance(error, WebSocketConnectionError)
    if is_asr:
        assert isinstance(error, WebSocketError)
        assert isinstance(error.__cause__, WebSocketInvalidTypeReceived)
        assert error.trace_id == "trace-123"
    else:  # as in 1.9.1: httpx-ws's error, as it is
        assert type(error) is WebSocketInvalidTypeReceived


# 6. Trace ids the server sent are kept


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


# 7. The text source signature: single events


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

    released = threading.Event()

    def slow_sync() -> Any:
        yield item
        # A source blocked waiting for audio: the SDK cannot interrupt it, so
        # the test releases it when it ends instead of leaving its thread behind.
        released.wait(5)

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
        released.set()
        _close(client)
        server.close()
    assert isinstance(error, WebSocketConnectionError), repr(error)
    assert not isinstance(error, httpx.TimeoutException)
    assert error.trace_id == "trace-123"


def test_a_gzip_encoded_refusal_read_by_a_hook_round_trips():
    """A response hook that reads a refused handshake's body leaves the body
    decoded and the Content-Encoding header in place; the pickle must carry
    the response as httpx pickles it, not rebuild (and decode) it again."""
    import gzip

    from fishaudio.core.client_wrapper import _connect_error

    request = httpx.Request("GET", "https://api.example/v1/tts/live")
    response = httpx.Response(
        401,
        headers={
            "content-encoding": "gzip",
            "x-fish-trace-id": "trace-gz",
            "x-fish-error-code": "invalid_api_key",
        },
        content=gzip.compress(b'{"message": "Invalid Token"}'),
        request=request,
    )
    response.read()  # what the hook does
    error = _connect_error(WebSocketUpgradeError(response))
    copy = pickle.loads(pickle.dumps(error))
    assert isinstance(copy, AuthenticationError)
    assert isinstance(copy, WebSocketUpgradeError)
    assert copy.status == 401
    assert copy.trace_id == "trace-gz"
    assert copy.error_code == "invalid_api_key"
    assert copy.response.status_code == 401
    assert copy.response.json() == {"message": "Invalid Token"}


# 5. A keepalive ping whose write fails is a lost connection, on ASR too


@pytest.mark.parametrize("path", ["async tts", "async asr"])
def test_a_failed_keepalive_write_is_a_lost_connection(path, monkeypatch):
    """httpx-ws writes keepalive pings from a background task; a write that
    fails there leaves the connection block as an ExceptionGroup. The caller
    gets the SDK's error, as for any lost connection."""
    from httpx_ws import AsyncWebSocketSession

    async def failing_ping(self: Any, payload: bytes = b"") -> Any:
        raise WebSocketNetworkError()  # what a failed socket write raises

    monkeypatch.setattr(AsyncWebSocketSession, "ping", failing_ping)
    is_asr = path.endswith("asr")
    server = RealtimeServer(_silent_asr if is_asr else _silent_tts)
    client = AsyncFishAudio(api_key=SECRET, base_url=server.url)
    options = WebSocketOptions(keepalive_ping_interval_seconds=0.1)
    item: Any = b"\x00\x00" if is_asr else "Hello"

    async def source() -> Any:
        yield item
        await asyncio.sleep(5)

    async def go() -> Any:
        try:
            if is_asr:
                async with client.asr.stream_websocket(
                    source(), ws_options=options
                ) as stream:
                    async for _ in stream:
                        pass
            else:
                stream = client.tts.stream_websocket(source(), ws_options=options)
                try:
                    async for _ in stream:
                        pass
                finally:
                    await stream.aclose()
        except BaseException as e:  # noqa: BLE001
            return e
        return None

    try:
        error = asyncio.run(asyncio.wait_for(go(), 10))
    finally:
        _close(client)
        server.close()
    assert isinstance(error, WebSocketConnectionError), repr(error)
    assert isinstance(error, WebSocketNetworkError)  # COMPAT(1.9): old catch
    assert error.trace_id == "trace-123"


# Paths a caller reaches that the tests above do not


class _BreakingBody(httpx.SyncByteStream):
    def __iter__(self) -> Any:
        yield b"audio-1"
        raise httpx.ReadError("connection reset")


class _ABreakingBody(httpx.AsyncByteStream):
    async def __aiter__(self) -> Any:
        yield b"audio-1"
        raise httpx.ReadError("connection reset")


@pytest.mark.parametrize("is_async", [False, True])
def test_a_streamed_body_that_breaks_is_a_connection_error(is_async):
    """tts.stream(): the body breaks after the first chunk. The caller gets
    the chunk, then APIConnectionError with the response's trace id."""

    def respond(request: httpx.Request) -> httpx.Response:
        body = _ABreakingBody() if is_async else _BreakingBody()
        return httpx.Response(
            200, headers={"x-fish-trace-id": "trace-stream"}, stream=body
        )

    transport = httpx.MockTransport(respond)
    chunks: list[bytes] = []
    if is_async:

        async def go() -> Any:
            client = AsyncFishAudio(
                api_key="k",
                httpx_client=httpx.AsyncClient(
                    base_url="https://api.example", transport=transport
                ),
            )
            async with client:
                try:
                    async for chunk in await client.tts.stream(text="Hello"):
                        chunks.append(chunk)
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
                for chunk in client.tts.stream(text="Hello"):
                    chunks.append(chunk)  # noqa: PERF402 - one at a time
                error = None
            except BaseException as e:  # noqa: BLE001
                error = e
    assert chunks == [b"audio-1"]
    assert isinstance(error, APIConnectionError)
    assert isinstance(error, httpx.ReadError)  # COMPAT(1.9): old catch
    assert isinstance(error.__cause__, httpx.ReadError)
    assert error.trace_id == "trace-stream"


def test_a_connect_failure_that_is_not_httpxs_passes_unchanged():
    """Only httpx and httpx-ws errors are mapped when a WebSocket connects;
    anything else (here a custom transport's own bug) is the same object."""
    raised = RuntimeError("transport bug")

    def fail(request: httpx.Request) -> httpx.Response:
        raise raised

    client = FishAudio(
        api_key="k",
        httpx_client=httpx.Client(
            base_url="https://api.example", transport=httpx.MockTransport(fail)
        ),
    )
    with client:
        try:
            list(client.tts.stream_websocket(["Hello"]))
            error = None
        except BaseException as e:  # noqa: BLE001
            error = e
    assert error is raised


def _undecodable(conn: Connection) -> None:
    conn.recv()  # start
    conn.send_raw(b"\xc1")  # never valid MessagePack
    conn.wait_gone()


@pytest.mark.parametrize("is_async", [False, True])
def test_an_undecodable_tts_message_raises_the_decoders_error(is_async):
    """Left as it was (docs/guide.md): not a FishAudioError, not a lost connection."""
    import ormsgpack

    server = RealtimeServer(_undecodable)
    client = _client(server.url, is_async)
    try:
        error = _run_tts(client, _agen("Hello") if is_async else ["Hello"])
    finally:
        _close(client)
        server.close()
    assert isinstance(error, ormsgpack.MsgpackDecodeError), repr(error)
    assert not isinstance(error, FishAudioError)


# A write refused because the server is already closing only stops the sender


def _started_then_closed(conn: Connection) -> None:
    conn.recv()  # config
    conn.send(SESSION_STARTED)
    conn.close(1000)  # before the client's audio_done


def _watch_refusals(monkeypatch: Any, marker: bytes) -> threading.Event:
    """Set once wsproto refuses a sync write of a message containing
    ``marker``: the test waits on the refusal itself, not on a clock."""
    from httpx_ws import WebSocketSession
    from wsproto.utilities import LocalProtocolError

    send_bytes = WebSocketSession.send_bytes
    refused = threading.Event()

    def watching(self: Any, data: bytes) -> None:
        try:
            send_bytes(self, data)
        except LocalProtocolError:
            if marker in data:
                refused.set()
            raise

    monkeypatch.setattr(WebSocketSession, "send_bytes", watching)
    return refused


def _until_the_close_is_in(stream: Any) -> None:
    """Return once httpx-ws's reader thread has taken in the server's close
    (the connection is no longer open), however slow the runner is."""
    from wsproto.connection import ConnectionState

    connection = stream._link._ws.connection
    deadline = time.monotonic() + 10
    while connection.state is ConnectionState.OPEN:
        assert time.monotonic() < deadline, "the server's close never arrived"
        time.sleep(0.005)


def _closed_before_session_done(error: Any) -> bool:
    from fishaudio import ASRRealtimeError

    return isinstance(error, ASRRealtimeError) and error.close_code == 1000


def test_sync_asr_audio_done_meeting_a_normal_close_gives_the_close_outcome(
    monkeypatch,
):
    """The caller holds session_started while httpx-ws's reader thread takes
    in the server's close; only then does the audio source end, so audio_done
    is written to a closing connection and wsproto refuses it. As on realtime
    TTS, the close decides the outcome, never wsproto's LocalProtocolError:
    here a close before session_done."""
    refused = _watch_refusals(monkeypatch, b"audio_done")
    server = RealtimeServer(_started_then_closed)
    client = _client(server.url, False)
    source_may_end = threading.Event()

    def audio() -> Any:
        source_may_end.wait(5)
        return
        yield b""  # a generator

    error = None
    try:
        with client.asr.stream_websocket(audio()) as stream:
            events = [next(stream).type]
            _until_the_close_is_in(stream)  # the main loop has not seen it
            source_may_end.set()
            assert refused.wait(10)  # audio_done is refused
            try:
                for event in stream:  # kept even when the loop raises
                    events.append(event.type)
            except BaseException as e:  # noqa: BLE001
                error = e
    finally:
        _close(client)
        server.close()
    assert _closed_before_session_done(error), repr(error)
    assert events == ["session_started"]


def test_async_asr_audio_done_meeting_a_normal_close_gives_the_close_outcome(
    monkeypatch,
):
    """Async twin. The session loop does not wait for the caller, so the
    ordering is forced: wsproto refuses audio_done as it does on a closing
    connection, then the server's normal close arrives."""
    refused = _refuse_writes_after_config(monkeypatch, b"audio_done")
    server = RealtimeServer(_started_then_closed_after(refused))
    client = _client(server.url, True)

    async def audio() -> Any:
        return
        yield b""

    try:
        error = _run_asr(client, audio())
    finally:
        _close(client)
        server.close()
    assert refused.is_set()
    assert _closed_before_session_done(error), repr(error)


def _hold_until_close_is_in(script: Any, control: bool, monkeypatch: Any) -> Any:
    """Run sync ASR against ``script``; the caller holds session_started
    while the close comes in, then the audio source ends (or, with
    ``control``, the caller calls finalize()). Returns (events, error,
    control_error)."""
    refused = _watch_refusals(monkeypatch, b"audio_done")
    server = RealtimeServer(script)
    client = _client(server.url, False)
    source_may_end = threading.Event()
    events: list[str] = []
    error = control_error = None

    def audio() -> Any:
        source_may_end.wait(5)
        return
        yield b""

    try:
        with client.asr.stream_websocket(audio()) as stream:
            events.append(next(stream).type)
            _until_the_close_is_in(stream)
            if control:
                try:
                    stream.finalize()
                except BaseException as e:  # noqa: BLE001
                    control_error = e
            source_may_end.set()
            assert refused.wait(10)  # audio_done is refused
            for event in stream:  # kept even when the loop raises
                events.append(event.type)
    except BaseException as e:  # noqa: BLE001
        error = e
    finally:
        _close(client)
        server.close()
    return events, error, control_error


def test_a_control_message_on_a_closing_sync_asr_session_is_a_websocket_error(
    monkeypatch,
):
    events, error, control_error = _hold_until_close_is_in(
        _started_then_closed, True, monkeypatch
    )
    assert isinstance(control_error, WebSocketError), repr(control_error)
    assert control_error.trace_id == "trace-123"
    assert _closed_before_session_done(error), repr(error)  # the close decides
    assert events == ["session_started"]


def test_after_a_refused_audio_done_an_abnormal_close_gives_its_error(monkeypatch):
    from fishaudio import ASRRealtimeError

    def script(conn: Connection) -> None:
        conn.recv()  # config
        conn.send(SESSION_STARTED)
        conn.close(1011, "internal error")

    _, error, _ = _hold_until_close_is_in(script, False, monkeypatch)
    assert isinstance(error, ASRRealtimeError), repr(error)
    assert error.close_code == 1011


@pytest.mark.parametrize("is_async", [False, True])
def test_a_local_protocol_error_from_the_audio_source_reaches_the_caller(is_async):
    """Only the SDK's own refused write is forgiven: a source relaying audio
    from another wsproto socket raises its own LocalProtocolError, and the
    caller gets that same exception."""
    from wsproto.utilities import LocalProtocolError

    raised = LocalProtocolError("from the caller's other socket")

    def script(conn: Connection) -> None:
        conn.recv()  # config
        conn.send(SESSION_STARTED)
        conn.quiet_for(5)

    if is_async:

        async def source() -> Any:
            yield b"\x00" * 320
            raise raised

    else:

        def source() -> Any:
            yield b"\x00" * 320
            raise raised

    server = RealtimeServer(script)
    client = _client(server.url, is_async)
    try:
        error = _run_asr(client, source())
    finally:
        _close(client)
        server.close()
    assert error is raised


def _refuse_writes_after_config(monkeypatch: Any, marker: bytes) -> threading.Event:
    """Make wsproto refuse every async write after the session config, as it
    does once the connection is closing. The event is set when a refused
    write contains ``marker``."""
    from httpx_ws import AsyncWebSocketSession
    from wsproto.utilities import LocalProtocolError

    send_bytes = AsyncWebSocketSession.send_bytes
    sent: list[bytes] = []
    refused = threading.Event()

    async def refusing(self: Any, data: bytes) -> None:
        if sent:
            if marker in data:
                refused.set()
            raise LocalProtocolError("cannot be sent in state REMOTE_CLOSING")
        sent.append(data)
        await send_bytes(self, data)

    monkeypatch.setattr(AsyncWebSocketSession, "send_bytes", refusing)
    return refused


def _started_then_closed_after(refused: threading.Event) -> Any:
    """A server that closes normally only once the test's write was refused."""

    def script(conn: Connection) -> None:
        conn.recv()  # config
        conn.send(SESSION_STARTED)
        refused.wait(10)
        conn.close(1000)

    return script


def test_async_asr_audio_write_meeting_a_normal_close_gives_the_close_outcome(
    monkeypatch,
):
    """Async twin of a refused write mid-stream: the sender stops, and the
    server's normal close decides the outcome."""
    refused = _refuse_writes_after_config(monkeypatch, b"audio")
    server = RealtimeServer(_started_then_closed_after(refused))
    client = _client(server.url, True)

    async def audio() -> Any:
        yield b"\x00" * 320
        yield b"\x00" * 320

    try:
        error = _run_asr(client, audio())
    finally:
        _close(client)
        server.close()
    assert refused.is_set()
    assert _closed_before_session_done(error), repr(error)


def test_a_control_message_on_a_closing_async_asr_session_is_a_websocket_error(
    monkeypatch,
):
    refused = _refuse_writes_after_config(monkeypatch, b"finalize")
    server = RealtimeServer(_started_then_closed_after(refused))
    client = _client(server.url, True)

    async def audio() -> Any:
        return
        yield b""

    async def go() -> Any:
        control_error = error = None
        events: list[str] = []
        try:
            async with client.asr.stream_websocket(audio()) as stream:
                async for event in stream:
                    events.append(event.type)
                    if event.type == "session_started":
                        try:
                            await stream.finalize()
                        except BaseException as e:  # noqa: BLE001
                            control_error = e
        except BaseException as e:  # noqa: BLE001
            error = e
        return events, error, control_error

    try:
        events, error, control_error = asyncio.run(asyncio.wait_for(go(), 10))
    finally:
        _close(client)
        server.close()
    assert isinstance(control_error, WebSocketError), repr(control_error)
    assert str(control_error) == "Failed to send: WebSocket is closing"
    assert control_error.trace_id == "trace-123"
    assert _closed_before_session_done(error), repr(error)  # the close decides
    assert events == ["session_started"]


@pytest.mark.parametrize("is_async", [False, True])
def test_a_refused_config_write_gives_the_close_outcome(is_async, monkeypatch):
    """A server that closes right after the upgrade: wsproto refuses the
    config, and the close decides the outcome, not LocalProtocolError."""
    from httpx_ws import AsyncWebSocketSession, WebSocketSession
    from wsproto.utilities import LocalProtocolError

    from fishaudio import ASRRealtimeError

    closed = threading.Event()

    def refuse(*_: Any) -> None:
        assert closed.wait(5)
        raise LocalProtocolError("cannot be sent in state REMOTE_CLOSING")

    async def arefuse(*_: Any) -> None:
        refuse()

    monkeypatch.setattr(WebSocketSession, "send_bytes", refuse)
    monkeypatch.setattr(AsyncWebSocketSession, "send_bytes", arefuse)

    def script(conn: Connection) -> None:
        conn.close(1011, "internal error")
        closed.set()

    server = RealtimeServer(script)
    client = _client(server.url, is_async)
    try:
        error = _run_asr(client, _agen(b"") if is_async else iter([]))
    finally:
        _close(client)
        server.close()
    assert isinstance(error, ASRRealtimeError), repr(error)
    assert error.close_code == 1011
