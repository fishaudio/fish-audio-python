"""An APIError carries the headers of the error response.

The tests run the real client against a local HTTP server, and a refused
WebSocket handshake against the scripted server in realtime_server.py.
"""

import contextlib
import pickle
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx
import pytest
from httpx_ws import WebSocketUpgradeError

from fishaudio import APIError, AsyncFishAudio, AuthenticationError, FishAudio
from fishaudio.core.client_wrapper import _raise_for_status
from fishaudio.exceptions import (
    DependencyError,
    NotFoundError,
    PermissionError,
    RateLimitError,
    ServerError,
)

from .realtime_server import RealtimeServer


class _Refuse(BaseHTTPRequestHandler):
    """401 with the API's diagnostic headers on /v1, a bare 404 elsewhere."""

    def _respond(self):
        self.rfile.read(int(self.headers.get("content-length", 0)))
        if self.path.startswith("/v1/"):
            body = b'{"status":401,"message":"Invalid Token"}'
            self.send_response(401)
            self.send_header("x-fish-trace-id", "trace-123")
            self.send_header("x-fish-error-code", "invalid_api_key")
        else:
            body = b'{"status":404,"message":"Not found"}'
            self.send_response(404)
            self.send_header("x-detail", "café")
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = _respond

    def log_message(self, *args):
        pass


@contextlib.contextmanager
def refusing_server():
    server = HTTPServer(("127.0.0.1", 0), _Refuse)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_http_error_carries_the_response_headers():
    with (
        refusing_server() as url,
        FishAudio(api_key="k", base_url=url) as client,
        pytest.raises(AuthenticationError) as exc_info,
    ):
        client.tts.convert(text="hi")
    error = exc_info.value
    assert error.status == 401
    assert error.message == "Invalid Token"
    assert error.headers["x-fish-trace-id"] == "trace-123"
    assert error.headers["X-Fish-Error-Code"] == "invalid_api_key"  # any casing


async def test_http_error_carries_the_response_headers_async():
    with refusing_server() as url:
        async with AsyncFishAudio(api_key="k", base_url=url) as client:
            with pytest.raises(AuthenticationError) as exc_info:
                await client.tts.convert(text="hi")
    assert exc_info.value.headers["x-fish-trace-id"] == "trace-123"


def test_headers_the_response_does_not_have_are_absent():
    with (
        refusing_server() as url,
        FishAudio(api_key="k", base_url=url) as client,
        pytest.raises(APIError) as exc_info,
    ):
        client.account.get_credits()
    assert exc_info.value.status == 404
    assert exc_info.value.headers["content-type"] == "application/json"
    assert exc_info.value.headers.get("x-fish-trace-id") is None


async def test_headers_the_response_does_not_have_are_absent_async():
    with refusing_server() as url:
        async with AsyncFishAudio(api_key="k", base_url=url) as client:
            with pytest.raises(APIError) as exc_info:
                await client.account.get_credits()
    assert exc_info.value.status == 404
    assert exc_info.value.headers["content-type"] == "application/json"
    assert exc_info.value.headers.get("x-fish-trace-id") is None


def test_a_header_value_outside_ascii_arrives_as_sent():
    with (
        refusing_server() as url,
        FishAudio(api_key="k", base_url=url) as client,
        pytest.raises(APIError) as exc_info,
    ):
        client.account.get_credits()
    assert exc_info.value.headers["x-detail"] == "café"


def test_error_built_by_hand_takes_a_header_value_outside_ascii():
    error = APIError(400, "Bad Request", headers={"x-detail": "café"})
    assert error.headers["x-detail"] == "café"


def test_error_built_without_headers_has_empty_headers():
    error = APIError(400, "Bad Request")
    assert error.headers.get("x-fish-trace-id") is None
    assert len(error.headers) == 0


def test_refused_tts_websocket_keeps_the_upgrade_error_as_its_cause():
    """Earlier releases raised the bare upgrade error; it is now the cause."""
    server = RealtimeServer(lambda conn: None, reject_status=401)
    try:
        with (
            FishAudio(api_key="k", base_url=server.url) as client,
            pytest.raises(AuthenticationError) as exc_info,
        ):
            list(client.tts.stream_websocket(iter(["hi"])))
    finally:
        server.close()
    cause = exc_info.value.__cause__
    assert isinstance(cause, WebSocketUpgradeError)
    assert cause.response.status_code == 401
    assert cause.response.headers["x-fish-trace-id"] == "trace-123"


@pytest.mark.parametrize(
    ("status", "error_class"),
    [(401, AuthenticationError), (429, RateLimitError), (503, ServerError)],
)
def test_refused_tts_websocket_raises_the_sdk_class_with_headers(status, error_class):
    server = RealtimeServer(lambda conn: None, reject_status=status)
    try:
        with (
            FishAudio(api_key="k", base_url=server.url) as client,
            pytest.raises(APIError) as exc_info,
        ):
            list(client.tts.stream_websocket(iter(["hi"])))
    finally:
        server.close()
    assert type(exc_info.value) is error_class
    assert exc_info.value.status == status
    assert exc_info.value.headers["x-fish-trace-id"] == "trace-123"


@pytest.mark.asyncio
async def test_refused_async_tts_websocket_raises_the_sdk_class_with_headers():
    server = RealtimeServer(lambda conn: None, reject_status=429)

    async def text():
        yield "hi"

    try:
        async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
            with pytest.raises(RateLimitError) as exc_info:
                async for _ in client.tts.stream_websocket(text()):
                    pass
    finally:
        server.close()
    assert exc_info.value.headers["x-fish-trace-id"] == "trace-123"
    assert isinstance(exc_info.value.__cause__, WebSocketUpgradeError)


def test_only_the_handshake_is_mapped():
    """An upgrade error raised inside the connection (for example by
    text_stream) is not the server refusing this one: it passes unchanged."""
    from fishaudio.resources.tts import _MappedHandshake

    response = httpx.Response(
        429, request=httpx.Request("GET", "https://api.fish.audio/v1/tts/live")
    )
    own = WebSocketUpgradeError(response)
    with (
        pytest.raises(WebSocketUpgradeError) as exc_info,
        _MappedHandshake(contextlib.nullcontext()),
    ):
        raise own
    assert exc_info.value is own


@pytest.mark.parametrize(
    ("status", "error_class"),
    [
        (400, APIError),
        (401, AuthenticationError),
        (403, PermissionError),
        (404, NotFoundError),
        (429, RateLimitError),
        (503, ServerError),
    ],
)
def test_every_error_class_carries_the_headers(status, error_class):
    response = httpx.Response(
        status,
        headers={"x-fish-trace-id": "trace-123"},
        json={"message": "refused"},
        request=httpx.Request("GET", "https://api.fish.audio/v1/tts"),
    )

    with pytest.raises(APIError) as caught:
        _raise_for_status(response)

    assert type(caught.value) is error_class
    assert caught.value.headers["x-fish-trace-id"] == "trace-123"


@pytest.mark.parametrize("body", [b"null", b"[]", b"not json"])
def test_an_error_whose_body_is_not_an_object_carries_the_headers(body):
    response = httpx.Response(
        500,
        headers={"x-fish-trace-id": "trace-123"},
        content=body,
        request=httpx.Request("POST", "https://api.fish.audio/v1/tts"),
    )
    with pytest.raises(APIError) as caught:
        _raise_for_status(response)
    assert caught.value.headers["x-fish-trace-id"] == "trace-123"


@pytest.mark.parametrize("error_class", [APIError, AuthenticationError, RateLimitError])
def test_error_survives_pickle(error_class):
    """Errors cross process boundaries (worker pools) intact."""
    error = error_class(
        429,
        "Too Many Requests",
        body='{"detail": "slow down"}',
        headers=[("x-fish-trace-id", "t"), ("set-cookie", "a"), ("set-cookie", "b")],
    )
    copy = pickle.loads(pickle.dumps(error))
    assert type(copy) is error_class
    assert (copy.status, copy.message, copy.body) == (
        error.status,
        error.message,
        error.body,
    )
    assert copy.headers.multi_items() == error.headers.multi_items()
    assert str(copy) == str(error)


def test_dependency_error_survives_pickle():
    copy = pickle.loads(pickle.dumps(DependencyError("sounddevice", "pip install x")))
    assert (copy.dependency, copy.install_command) == ("sounddevice", "pip install x")


def test_error_pickle_keeps_raw_header_bytes_and_extra_state():
    headers = httpx.Headers([(b"x-raw", b"\xff"), (b"x-fish-trace-id", b"t")])
    error = AuthenticationError(401, "Unauthorized", headers=headers)
    error.job = "job 42"  # extra state a caller attached, as add_note does
    copy = pickle.loads(pickle.dumps(error))
    assert copy.headers.raw == error.headers.raw
    assert copy.job == "job 42"
    if hasattr(error, "add_note"):  # Python 3.11+
        error.add_note("job 42")
        assert pickle.loads(pickle.dumps(error)).__notes__ == ["job 42"]


# A caller's subclasses that change construction pickle exactly as any
# exception does (as on 1.8.1): these tests pass on origin/main too.


class _QuotaError(APIError):
    """One constructor argument, kept in args."""

    def __init__(self, job):
        super().__init__(429, f"quota for {job}")
        self.args = (job,)
        self.job = job


class _JobError(APIError):
    """A __new__ that needs its argument."""

    def __new__(cls, job):
        return super().__new__(cls, job)

    def __init__(self, job):
        super().__init__(500, f"job {job} failed")
        self.args = (job,)
        self.job = job


class _SlotError(APIError):
    """A field kept in a slot, set in __init__."""

    __slots__ = ("job",)

    def __init__(self, job):
        super().__init__(400, f"job {job} rejected")
        self.args = (job,)
        self.job = job


class _OneArgument(type):
    """A metaclass that constructs the error from one argument."""

    def __call__(cls, job):
        error = cls.__new__(cls)
        APIError.__init__(error, 409, f"job {job} conflicts")
        error.args = (job,)
        error.job = job
        return error


class _MetaError(APIError, metaclass=_OneArgument):
    """__init__ and __new__ are the SDK's; the metaclass constructs."""


class _ToolMissing(DependencyError):
    def __init__(self, tool):
        super().__init__(tool, f"pip install {tool}")
        self.args = (tool,)


def _raise(kind, job):
    raise kind(job)


def _double(value):
    return value * 2


@pytest.mark.parametrize(
    "kind", [_QuotaError, _JobError, _SlotError, _MetaError, _ToolMissing]
)
def test_a_subclass_that_changes_construction_pickles_as_any_exception(kind):
    error = kind("job 7")
    for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
        copy = pickle.loads(pickle.dumps(error, protocol))
        assert type(copy) is kind
        assert copy.args == error.args
        assert str(copy) == str(error)
        if kind is not _ToolMissing:
            assert (copy.job, copy.status, copy.message) == (
                error.job,
                error.status,
                error.message,
            )


@pytest.mark.parametrize("kind", [_QuotaError, _JobError, _MetaError])
def test_a_worker_pool_delivers_a_subclass_error_and_takes_the_next_job(kind):
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(max_workers=1) as pool:
        with pytest.raises(kind) as caught:
            pool.submit(_raise, kind, "job 7").result(timeout=60)
        assert caught.value.job == "job 7"
        assert pool.submit(_double, 21).result(timeout=60) == 42


def test_a_worker_pool_delivers_the_sdks_own_error_and_takes_the_next_job():
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(max_workers=1) as pool:
        with pytest.raises(RateLimitError) as caught:
            pool.submit(_raise_rate_limit).result(timeout=60)
        assert caught.value.headers.multi_items() == [
            ("set-cookie", "a"),
            ("set-cookie", "b"),
        ]
        assert pool.submit(_double, 21).result(timeout=60) == 42


def _raise_rate_limit():
    raise RateLimitError(
        429, "Too Many Requests", headers=[("set-cookie", "a"), ("set-cookie", "b")]
    )


def test_realtime_asr_error_survives_pickle():
    from fishaudio.exceptions import ASRRealtimeError

    error = ASRRealtimeError(
        "bad config", error_type="invalid_config", request_id="req", close_code=4400
    )
    for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
        copy = pickle.loads(pickle.dumps(error, protocol))
        assert copy.__dict__ == error.__dict__
        assert copy.args == error.args


def test_a_structured_message_becomes_text_and_the_body_keeps_it():
    import json

    detail = [{"loc": ["body", "text"], "msg": "field required"}]
    response = httpx.Response(
        422,
        json={"detail": detail},
        request=httpx.Request("POST", "https://api.fish.audio/v1/tts"),
    )
    with pytest.raises(APIError) as caught:
        _raise_for_status(response)
    assert isinstance(caught.value.message, str)
    assert json.loads(caught.value.message) == detail
    assert json.loads(caught.value.body)["detail"] == detail
