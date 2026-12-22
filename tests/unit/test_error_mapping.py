"""One situation raises one exception class, on every surface.

HTTP calls, the TTS and ASR WebSocket handshakes, streamed bodies and
WebSocket streams all map a status, a refused or broken connection and a
timeout the same way, keep the original exception as ``__cause__``, and expose
``trace_id`` and ``error_code`` as attributes.
"""

from __future__ import annotations

import asyncio
import json
import socket
from typing import Any

import httpx
import pytest
from httpx_ws import WebSocketUpgradeError

from fishaudio import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    ASRRealtimeError,
    AsyncFishAudio,
    AuthenticationError,
    BadRequestError,
    FishAudio,
    FishAudioError,
    NotFoundError,
    PaymentRequiredError,
    PermissionError,
    RateLimitError,
    ServerError,
    TTSStreamError,
    UnprocessableEntityError,
    WebSocketConnectionError,
    WebSocketError,
)

from .realtime_server import WS_PATHS, RealtimeServer, consume, open_stream

STATUS_CLASSES = [
    (400, BadRequestError),
    (401, AuthenticationError),
    (402, PaymentRequiredError),
    (403, PermissionError),
    (404, NotFoundError),
    (418, APIError),
    (422, UnprocessableEntityError),
    (429, RateLimitError),
    (500, ServerError),
    (503, ServerError),
]

HEADERS = {"x-fish-trace-id": "trace-123", "x-fish-error-code": "invalid_api_key"}


def _client(url: str, is_async: bool) -> Any:
    if is_async:
        return AsyncFishAudio(api_key="test-key", base_url=url)
    return FishAudio(api_key="test-key", base_url=url)


def _close(client: Any) -> None:
    if isinstance(client, AsyncFishAudio):
        asyncio.run(client.close())
    else:
        client.close()


def _http_client(transport: httpx.MockTransport, is_async: bool) -> Any:
    if is_async:
        return AsyncFishAudio(
            api_key="k",
            httpx_client=httpx.AsyncClient(
                base_url="https://api.example", transport=transport
            ),
        )
    return FishAudio(
        api_key="k",
        httpx_client=httpx.Client(base_url="https://api.example", transport=transport),
    )


def _auth_hook(authorization: str, is_async: bool) -> Any:
    """An httpx request hook that sends ``authorization`` instead of the key."""

    def hook(request: httpx.Request) -> None:
        request.headers["authorization"] = authorization

    async def async_hook(request: httpx.Request) -> None:
        hook(request)

    return async_hook if is_async else hook


def _call(client: Any, surface: str) -> None:
    """Run one HTTP surface to its end (a stream is read through)."""

    async def run_async() -> None:
        if surface == "credits":
            await client.account.get_credits()
        elif surface == "convert":
            await client.tts.convert(text="hi")
        else:
            async for _ in await client.tts.stream(text="hi"):
                pass

    if isinstance(client, AsyncFishAudio):
        asyncio.run(run_async())
    elif surface == "credits":
        client.account.get_credits()
    elif surface == "convert":
        client.tts.convert(text="hi")
    else:
        client.tts.stream(text="hi").collect()


HTTP_SURFACES = [
    (surface, is_async)
    for surface in ("credits", "convert", "stream")
    for is_async in (False, True)
]


def _closed_port_url() -> str:
    """A local URL nothing listens on, so connecting is refused."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    return f"http://127.0.0.1:{port}"


class TestStatus:
    @pytest.mark.parametrize(("surface", "is_async"), HTTP_SURFACES)
    @pytest.mark.parametrize(("status", "error_class"), STATUS_CLASSES)
    def test_http_status_raises_its_class(self, surface, is_async, status, error_class):
        transport = httpx.MockTransport(
            lambda request: httpx.Response(
                status, headers=HEADERS, json={"message": "refused"}
            )
        )
        client = _http_client(transport, is_async)
        with pytest.raises(APIError) as caught:
            _call(client, surface)
        _close(client)
        assert type(caught.value) is error_class
        assert caught.value.status == status
        assert caught.value.trace_id == "trace-123"
        assert caught.value.error_code == "invalid_api_key"

    @pytest.mark.parametrize("path", WS_PATHS)
    @pytest.mark.parametrize(("status", "error_class"), STATUS_CLASSES)
    def test_refused_handshake_raises_the_same_class(self, path, status, error_class):
        server = RealtimeServer(lambda conn: None, reject_status=status)
        client = _client(server.url, path.startswith("async"))
        try:
            with pytest.raises(APIError) as caught:
                consume(open_stream(client, path))
        finally:
            _close(client)
            server.close()
        assert isinstance(caught.value, error_class)
        assert type(caught.value).__name__ == error_class.__name__
        assert caught.value.status == status
        assert caught.value.trace_id == "trace-123"
        assert caught.value.error_code == "invalid_api_key"
        assert isinstance(caught.value.__cause__, WebSocketUpgradeError)
        if path.endswith("asr"):
            # As in 1.9: the plain status class, without the response (whose
            # request holds the API key).
            assert type(caught.value) is error_class
            assert "response" not in vars(caught.value)
            return
        # COMPAT(1.9): tests the deprecated 1.9-style catches; remove with them.
        # Code written for 1.9, which let httpx-ws's error through, still works.
        assert isinstance(caught.value, WebSocketUpgradeError)
        assert caught.value.response.status_code == status
        assert caught.value.response.headers["x-fish-trace-id"] == "trace-123"

    @pytest.mark.parametrize(
        ("body", "headers", "code"),
        [
            ({"message": "x"}, {"x-fish-error-code": "a_header"}, "a_header"),
            ({"code": "a_code"}, {"x-fish-error-code": "a_header"}, "a_header"),
            ({"code": "invalid_audio"}, {}, "invalid_audio"),
            ({"reason": "a_reason"}, {}, "a_reason"),
            ({"reason": "a_reason", "code": "a_code"}, {}, "a_reason"),
            ({"reason": "", "code": "a_code"}, {}, "a_code"),
            ({"code": "a_code"}, {"x-fish-error-code": ""}, "a_code"),
            ({"code": 7}, {"x-fish-error-code": "", "x-fish-trace-id": ""}, None),
            # Only a short plain token is a code, wherever it comes from.
            ({"reason": "denied\nBearer x", "code": "a_code"}, {}, "a_code"),
            ({"reason": "\ud800"}, {}, None),
            ({"code": "a_code\n"}, {}, None),
            ({"code": "a" * 64}, {}, "a" * 64),
            ({"code": "a" * 65}, {}, None),
            ({"code": "a_code"}, {"x-fish-error-code": "two words"}, "a_code"),
            ({"code": "a_code"}, {"x-fish-trace-id": "t" * 129}, "a_code"),
            (
                {"code": "a_code"},
                [("x-fish-error-code", ""), ("x-fish-error-code", "")]
                + [("x-fish-trace-id", "a"), ("x-fish-trace-id", "b")],
                "a_code",
            ),
        ],
    )
    @pytest.mark.parametrize("is_async", [False, True])
    def test_error_code_is_the_header_else_the_body(
        self, is_async, body, headers, code
    ):
        transport = httpx.MockTransport(
            lambda request: httpx.Response(
                400, headers=headers, content=json.dumps(body)
            )
        )
        client = _http_client(transport, is_async)
        with pytest.raises(BadRequestError) as caught:
            _call(client, "convert")
        _close(client)
        assert caught.value.error_code == code
        assert caught.value.trace_id is None

    @pytest.mark.parametrize("is_async", [False, True])
    def test_a_body_with_a_byte_order_mark_gives_its_code(self, is_async):
        content = b'\xef\xbb\xbf{"code":"invalid_audio"}'
        transport = httpx.MockTransport(
            lambda request: httpx.Response(400, content=content)
        )
        client = _http_client(transport, is_async)
        with pytest.raises(BadRequestError) as caught:
            _call(client, "convert")
        _close(client)
        assert caught.value.error_code == "invalid_audio"
        # As before: what is sent again depends on the reason.
        assert caught.value.reason is None

    @pytest.mark.parametrize("is_async", [False, True])
    @pytest.mark.parametrize("encoding", ["utf-16", "utf-16-be", "utf-16-le"])
    @pytest.mark.parametrize("label", ["", "; charset=utf-16"])
    def test_the_code_is_read_as_the_message_is(self, is_async, encoding, label):
        response = httpx.Response(
            400,
            headers={"content-type": f"application/json{label}"},
            content='{"code":"invalid_audio"}'.encode(encoding),
        )
        client = _http_client(httpx.MockTransport(lambda request: response), is_async)
        with pytest.raises(BadRequestError) as caught:
            _call(client, "convert")
        _close(client)
        assert caught.value.message == caught.value.error_code == "invalid_audio"

    @pytest.mark.parametrize("kind", [bytes, bytearray])
    def test_a_body_of_bytes_still_builds(self, kind):
        body = kind(b'{"code":"invalid_audio"}')
        assert APIError(400, "bad", body).error_code == "invalid_audio"

    @pytest.mark.parametrize("is_async", [False, True])
    @pytest.mark.parametrize("sent", ["demo-secret", "x.demo-secret"])
    @pytest.mark.parametrize("override", [False, True])
    def test_an_echoed_credential_is_no_code_and_no_trace_id(
        self, is_async, sent, override
    ):
        replies = [
            httpx.Response(400, json={"reason": sent}),
            httpx.Response(200, json=["not an object"]),
        ]
        for reply in replies:
            reply.headers["x-fish-trace-id"] = sent
            reply.headers["x-fish-error-code"] = sent
            kind = AsyncFishAudio if is_async else FishAudio
            http = httpx.AsyncClient if is_async else httpx.Client
            auth = "Bearer demo-secret"
            client = kind(
                api_key="another-key" if override else "demo-secret",
                httpx_client=http(
                    base_url="https://api.example",
                    transport=httpx.MockTransport(lambda request, r=reply: r),
                    event_hooks={"request": [_auth_hook(auth, is_async)]}
                    if override
                    else {},
                ),
            )
            with pytest.raises(APIError) as caught:
                _call(client, "credits")
            _close(client)
            assert (caught.value.trace_id, caught.value.error_code) == (None, None)
            assert caught.value.headers["x-fish-trace-id"] == sent

    def test_a_placeholder_key_does_not_hide_the_code(self):
        client = FishAudio(
            api_key="key",
            httpx_client=httpx.Client(
                base_url="https://api.example",
                transport=httpx.MockTransport(
                    lambda request: httpx.Response(401, headers=HEADERS)
                ),
            ),
        )
        with pytest.raises(AuthenticationError) as caught:
            client.account.get_credits()
        client.close()
        assert caught.value.error_code == "invalid_api_key"

    @pytest.mark.parametrize("is_async", [False, True])
    def test_an_echoed_credential_is_no_trace_id_of_a_stream(self, is_async):
        async def content():
            yield b"event: error\ndata: failed\n\n"

        headers = {**HEADERS, "content-type": "text/event-stream"}
        body: Any = content() if is_async else b"event: error\ndata: failed\n\n"
        transport = httpx.MockTransport(
            lambda request: httpx.Response(200, headers=headers, content=body)
        )
        if is_async:

            async def read(closed):
                http = httpx.AsyncClient(base_url="https://a", transport=transport)
                client = AsyncFishAudio(api_key="trace-123", httpx_client=http)
                stream = await client.tts.stream_with_timestamps(text="hi")
                if closed:
                    await stream.aclose()
                await stream.collect()

            def run(closed):
                asyncio.run(read(closed))
        else:

            def run(closed):
                http = httpx.Client(base_url="https://a", transport=transport)
                client = FishAudio(api_key="trace-123", httpx_client=http)
                stream = client.tts.stream_with_timestamps(text="hi")
                if closed:
                    stream.close()
                stream.collect()

        for closed in (True, False):
            with pytest.raises(TTSStreamError) as caught:
                run(closed)
            assert caught.value.kind == ("closed" if closed else "server_error")
            assert caught.value.trace_id is None

    @pytest.mark.parametrize("path", WS_PATHS)
    @pytest.mark.parametrize("status", [401, None])
    def test_an_echoed_credential_is_no_trace_id_of_a_session(self, path, status):
        server = RealtimeServer(lambda conn: conn.drop(), reject_status=status)
        kind = AsyncFishAudio if path.startswith("async") else FishAudio
        client = kind(api_key="trace-123", base_url=server.url)
        try:
            with pytest.raises(FishAudioError) as caught:
                consume(open_stream(client, path))
        finally:
            _close(client)
            server.close()
        assert caught.value.trace_id is None

    @pytest.mark.parametrize("sent", ["denied\nBearer x", "a" * 65, 7])
    def test_a_realtime_error_type_is_a_code_only_as_a_plain_token(self, sent):
        error = ASRRealtimeError("m", error_type=sent)
        assert (error.error_type, error.error_code) == (sent, None)
        assert ASRRealtimeError("m", error_type="a_type").error_code == "a_type"

    def test_a_subclass_with_a_reason_property_can_be_built(self):
        class MyError(APIError):
            def __init__(self, status, message, body):
                super().__init__(status, message, body)
                self.prefix = "app"

            @property
            def reason(self):
                return f"{self.prefix}.{self._reason}"

            @reason.setter
            def reason(self, value):
                self._reason = value

        error = MyError(400, "bad", '{"code":"invalid_audio"}')
        assert (error.reason, error.error_code) == (
            "app.invalid_audio",
            "invalid_audio",
        )

    def test_code_that_catches_and_reads_as_before_still_works(self):
        transport = httpx.MockTransport(
            lambda request: httpx.Response(
                401, headers=HEADERS, json={"message": "Invalid Token", "code": "c"}
            )
        )
        client = _http_client(transport, False)
        try:
            _call(client, "convert")
        except AuthenticationError as error:
            assert isinstance(error, APIError)
            assert isinstance(error, FishAudioError)
            assert (error.status, error.message) == (401, "Invalid Token")
            assert str(error) == "HTTP 401: Invalid Token"
            assert error.headers["x-fish-trace-id"] == error.trace_id == "trace-123"
            assert error.headers["x-fish-error-code"] == error.error_code
            assert error.reason == "c"
        else:
            pytest.fail("no error")
        finally:
            _close(client)

    def test_an_error_without_the_headers_has_none(self):
        error = APIError(400, "Bad Request")
        assert error.trace_id is None
        assert error.error_code is None

    def test_every_sdk_error_has_the_attributes(self):
        error = FishAudioError("anything")
        assert error.trace_id is None
        assert error.error_code is None


class TestConnection:
    @pytest.mark.parametrize(("surface", "is_async"), HTTP_SURFACES)
    def test_refused_http_connection(self, surface, is_async):
        client = _client(_closed_port_url(), is_async)
        with pytest.raises(APIConnectionError) as caught:
            _call(client, surface)
        _close(client)
        assert not isinstance(caught.value, APITimeoutError)
        # Code that caught httpx's errors still catches it.
        assert isinstance(caught.value, httpx.ConnectError)
        assert caught.value.request.url.host == "127.0.0.1"
        assert isinstance(caught.value.__cause__, httpx.ConnectError)

    @pytest.mark.parametrize("path", WS_PATHS)
    def test_refused_websocket_connection(self, path):
        client = _client(_closed_port_url(), path.startswith("async"))
        with pytest.raises(APIConnectionError) as caught:
            consume(open_stream(client, path))
        _close(client)
        # COMPAT(1.9): tests the deprecated 1.9-style catches; remove with them.
        assert isinstance(caught.value, httpx.ConnectError)
        assert isinstance(caught.value.__cause__, httpx.ConnectError)

    @pytest.mark.parametrize(("surface", "is_async"), HTTP_SURFACES)
    def test_http_timeout(self, surface, is_async):
        def timeout(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("timed out", request=request)

        client = _http_client(httpx.MockTransport(timeout), is_async)
        with pytest.raises(APITimeoutError) as caught:
            _call(client, surface)
        _close(client)
        assert isinstance(caught.value, APIConnectionError)
        assert isinstance(caught.value, httpx.ReadTimeout)
        assert isinstance(caught.value.__cause__, httpx.ReadTimeout)

    def test_old_catches_still_work(self):
        """The 1.9 README pattern and an httpx catch, unchanged."""
        server = RealtimeServer(lambda conn: None, reject_status=401)
        client = FishAudio(api_key="k", base_url=server.url)
        try:
            try:
                list(client.tts.stream_websocket(iter(["hi"])))
            except WebSocketUpgradeError as e:
                assert e.response.status_code == 401
                assert e.response.headers["x-fish-trace-id"] == "trace-123"
            else:
                pytest.fail("not raised")
        finally:
            client.close()
            server.close()

        client = FishAudio(api_key="k", base_url=_closed_port_url())
        try:
            client.account.get_credits()
        # COMPAT(1.9): tests the deprecated 1.9-style catches; remove with them.
        except httpx.ConnectError as e:
            assert e.request.method == "GET"
        else:
            pytest.fail("not raised")
        finally:
            client.close()

    def test_a_handshake_error_pickles_with_both_classes(self):
        import pickle

        server = RealtimeServer(lambda conn: None, reject_status=402)
        client = FishAudio(api_key="k", base_url=server.url)
        try:
            with pytest.raises(PaymentRequiredError) as caught:
                list(client.tts.stream_websocket(iter(["hi"])))
        finally:
            client.close()
            server.close()
        copy = pickle.loads(pickle.dumps(caught.value))
        assert isinstance(copy, PaymentRequiredError)
        # COMPAT(1.9): tests the deprecated 1.9-style catches; remove with them.
        assert isinstance(copy, WebSocketUpgradeError)
        assert copy.status == 402
        assert copy.trace_id == "trace-123"
        assert copy.response.status_code == 402
        assert str(copy) == str(caught.value)

    def test_the_error_pickles(self):
        import pickle

        error = APITimeoutError("Request timed out: read")
        error.trace_id = "trace-1"
        copy = pickle.loads(pickle.dumps(error))
        assert type(copy) is APITimeoutError
        assert str(copy) == "Request timed out: read"


def _drop_after_audio(conn: Any) -> None:
    conn.recv()  # start
    conn.send({"event": "audio", "audio": b"aa"})
    conn.drop()


def _error_event(conn: Any) -> None:
    conn.recv()
    conn.send({"event": "error", "error": "Reference not found"})


@pytest.mark.parametrize("is_async", [False, True])
class TestTTSWebSocketStream:
    def test_a_dropped_connection_is_a_connection_error(self, is_async):
        server = RealtimeServer(_drop_after_audio)
        client = _client(server.url, is_async)
        try:
            with pytest.raises(WebSocketConnectionError) as caught:
                consume(open_stream(client, "async tts" if is_async else "tts"))
        finally:
            _close(client)
            server.close()
        assert isinstance(caught.value, WebSocketError)
        assert isinstance(caught.value, APIConnectionError)
        assert caught.value.trace_id == "trace-123"
        assert caught.value.__cause__ is not None

    def test_a_server_error_event_carries_the_trace_id(self, is_async):
        server = RealtimeServer(_error_event)
        client = _client(server.url, is_async)
        try:
            with pytest.raises(WebSocketError) as caught:
                consume(open_stream(client, "async tts" if is_async else "tts"))
        finally:
            _close(client)
            server.close()
        assert not isinstance(caught.value, APIConnectionError)
        assert "Reference not found" in str(caught.value)
        assert caught.value.trace_id == "trace-123"


@pytest.mark.parametrize("is_async", [False, True])
def test_an_sse_error_event_carries_the_trace_id(is_async):
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            headers={"x-fish-trace-id": "trace-9", "content-type": "text/event-stream"},
            content=b"event: error\ndata: backend unavailable\n\n",
        )
    )
    client = _http_client(transport, is_async)

    async def run_async() -> None:
        async for _ in await client.tts.stream_with_timestamps(text="hi"):
            pass

    with pytest.raises(FishAudioError) as caught:
        if is_async:
            asyncio.run(run_async())
        else:
            for _ in client.tts.stream_with_timestamps(text="hi"):
                pass
    _close(client)
    assert caught.value.trace_id == "trace-9"
