"""What the text of a refused call tells the caller to do.

A real local server answers 401, 402 and 403 as the API's gateway does, body
included, to HTTP calls and to WebSocket handshakes. ``str(error)`` ends with
the advice; ``error.message`` stays what the API said.
"""

from __future__ import annotations

import asyncio
import contextlib
import copy
import json
import pickle
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import httpx
import pytest

from fishaudio import (
    AsyncFishAudio,
    AuthenticationError,
    DuplexAudioConfig,
    FishAudio,
    PaymentRequiredError,
    PermissionError,
)
from fishaudio.exceptions import APIError

CHECK_KEY = (
    "Check your API key: the SDK reads it from the api_key argument or the "
    "FISH_API_KEY environment variable. Manage keys at https://fish.audio/app/api-keys"
)
MISSING_SCOPE = (
    "Missing scope: tts:write. Use a key or token that has it. "
    "Edit a key's scopes at https://fish.audio/app/api-keys"
)
NO_CREDIT = (
    "No API credit for this model. For text-to-speech, the model s3-pro-free "
    "is free under fair-use limits. Add API credit at "
    "https://fish.audio/app/developers/billing"
)
SPEND_LIMIT = (
    "The API key reached its spend limit. A team owner or admin can raise or "
    "reset it at https://fish.audio/app/api-keys"
)
BAD_TOKEN = (
    "The ephemeral token is invalid, expired or already used. "
    "Mint a new one for each connection."
)
ORIGIN = (
    "The ephemeral token has allowed_origins, and this request's Origin is "
    "missing or not one of them. Outside a browser, use a token minted without "
    "allowed_origins."
)

SCOPE_TEXT = (
    "this API key or ephemeral token does not have the required scope for this endpoint"
)
SCOPE_HEADERS = {
    "x-fish-error-code": "insufficient_scope",
    "x-fish-required-scope": "tts:write",
}


@contextlib.contextmanager
def refusing(status: int, message: str, headers: dict[str, str]):
    """A server that answers every request, WebSocket handshakes too, alike."""
    body = json.dumps({"status": status, "message": message}).encode()

    class Handler(BaseHTTPRequestHandler):
        def _refuse(self) -> None:
            self.rfile.read(int(self.headers.get("content-length") or 0))
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        do_GET = do_POST = _refuse

        def log_message(self, format: str, *args: Any) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def _http(url: str) -> None:
    with FishAudio(api_key="replace_me", base_url=url) as client:
        client.tts.convert(text="hi")


def _http_async(url: str) -> None:
    async def run() -> None:
        async with AsyncFishAudio(api_key="replace_me", base_url=url) as client:
            await client.tts.convert(text="hi")

    asyncio.run(run())


def _tts(url: str) -> None:
    with FishAudio(api_key="replace_me", base_url=url) as client:
        list(client.tts.stream_websocket(iter(["hi"])))


def _asr(url: str) -> None:
    with FishAudio(api_key="replace_me", base_url=url) as client:
        list(client.asr.stream_websocket(iter([b"\0" * 320])))


async def _items(*items: Any):
    for item in items:
        yield item


def _tts_async(url: str) -> None:
    async def run() -> None:
        async with AsyncFishAudio(api_key="replace_me", base_url=url) as client:
            async for _ in client.tts.stream_websocket(_items("hi")):
                pass

    asyncio.run(run())


def _asr_async(url: str) -> None:
    async def run() -> None:
        async with AsyncFishAudio(api_key="replace_me", base_url=url) as client:
            async for _ in client.asr.stream_websocket(_items(b"\0" * 320)):
                pass

    asyncio.run(run())


MULAW = DuplexAudioConfig(encoding="mulaw", sample_rate=8000)


def _duplex(url: str) -> None:
    with (
        FishAudio(api_key="replace_me", base_url=url) as client,
        client.duplex.converse(iter([b"\0" * 320]), audio=MULAW) as call,
    ):
        list(call)


def _duplex_async(url: str) -> None:
    async def run() -> None:
        async with AsyncFishAudio(api_key="replace_me", base_url=url) as client:
            stream = client.duplex.converse(_items(b"\0" * 320), audio=MULAW)
            async with stream as call:
                async for _ in call:
                    pass

    asyncio.run(run())


HTTP = [_http, _http_async]
REALTIME = [_tts, _tts_async, _asr, _asr_async, _duplex, _duplex_async]


def _refused(call: Any, status: int, message: str, headers: dict[str, str]) -> APIError:
    with refusing(status, message, headers) as url, pytest.raises(APIError) as caught:
        call(url)
    return caught.value


@pytest.mark.parametrize("call", HTTP)
@pytest.mark.parametrize(
    ("status", "message", "headers", "text"),
    [
        pytest.param(
            401,
            "Invalid Token",
            {"x-fish-error-code": "invalid_api_key"},
            f"HTTP 401: Invalid Token. {CHECK_KEY}",
            id="wrong-key",
        ),
        pytest.param(
            401,
            "Invalid token",
            {},
            f"HTTP 401: Invalid token. {CHECK_KEY}",
            id="wrong-key-no-code",
        ),
        pytest.param(
            403,
            SCOPE_TEXT,
            SCOPE_HEADERS,
            f"HTTP 403: {SCOPE_TEXT}. {MISSING_SCOPE}",
            id="missing-scope",
        ),
        pytest.param(
            401,
            "Invalid CLI access token",
            {},
            f"HTTP 401: Invalid CLI access token. {CHECK_KEY}",
            id="wrong-key-agents",
        ),
        # Any other text of a 401 is shown as the API sent it.
        pytest.param(
            401,
            "This endpoint requires a Fish Audio API key.",
            {"x-fish-error-code": "unauthorized"},
            "HTTP 401: This endpoint requires a Fish Audio API key.",
            id="token-minting",
        ),
        pytest.param(
            401,
            "User is banned: spam",
            {},
            "HTTP 401: User is banned: spam",
            id="banned-account",
        ),
        pytest.param(
            401,
            "Token expired",
            {"x-fish-error-code": "invalid_api_key"},
            "HTTP 401: Token expired",
            id="another-text-with-the-key-code",
        ),
        pytest.param(
            401,
            "this ephemeral token has expired",
            {"x-fish-error-code": "ephemeral_token_expired"},
            "HTTP 401: this ephemeral token has expired",
            id="expired-token",
        ),
        pytest.param(
            402,
            "Insufficient API credit for this model.",
            {"x-fish-error-code": "insufficient_balance"},
            "HTTP 402: Insufficient API credit for this model.",
            id="no-credit",
        ),
        pytest.param(
            403, "not yours", {}, "HTTP 403: not yours", id="403-without-a-scope"
        ),
    ],
)
def test_http(call, status, message, headers, text):
    error = _refused(call, status, message, headers)
    assert str(error) == text
    assert error.message == message
    assert json.loads(error.body or "")["message"] == message


@pytest.mark.parametrize("call", REALTIME)
@pytest.mark.parametrize(
    ("status", "headers", "error_class", "phrase", "advice"),
    [
        pytest.param(
            401,
            {"x-fish-error-code": "invalid_api_key"},
            AuthenticationError,
            "Unauthorized",
            CHECK_KEY,
            id="wrong-key",
        ),
        pytest.param(
            401, {}, AuthenticationError, "Unauthorized", CHECK_KEY, id="401-no-code"
        ),
        pytest.param(
            402,
            {"x-fish-error-code": "insufficient_balance"},
            PaymentRequiredError,
            "Payment Required",
            NO_CREDIT,
            id="no-credit",
        ),
        pytest.param(
            403,
            SCOPE_HEADERS,
            PermissionError,
            "Forbidden",
            MISSING_SCOPE,
            id="missing-scope",
        ),
    ],
)
def test_realtime(call, status, headers, error_class, phrase, advice):
    error = _refused(call, status, "lost with the body", headers)
    assert isinstance(error, error_class)
    assert str(error) == f"HTTP {status}: {phrase}. {advice}"
    assert error.message == phrase
    assert error.body is None


@pytest.mark.parametrize(
    ("status", "code", "advice"),
    [
        (402, None, NO_CREDIT),
        (402, "api_key_spend_limit_exceeded", SPEND_LIMIT),
        (401, "invalid_ephemeral_token", BAD_TOKEN),
        (401, "ephemeral_token_already_used", BAD_TOKEN),
        (401, "ephemeral_token_expired", BAD_TOKEN),
        (403, "origin_not_allowed", ORIGIN),
        (402, "a_code_added_later", None),
        (401, "a_code_added_later", None),
        (403, "insufficient_scope", None),  # without the scope's name
        (429, "concurrency_exceeded", None),
        (503, None, None),
    ],
)
def test_realtime_by_code(status, code, advice):
    headers = {"x-fish-error-code": code} if code else {}
    error = _refused(_tts, status, "lost", headers)
    plain = f"HTTP {status}: {error.message}"
    assert str(error) == (f"{plain}. {advice}" if advice else plain)


@pytest.mark.parametrize(
    ("call", "scope"),
    [(_http, "models:write"), (_asr, "stt:write"), (_duplex, "realtime:write")],
)
def test_the_scope_is_the_one_the_api_names(call, scope):
    error = _refused(call, 403, "no", {"x-fish-required-scope": scope})
    assert f"Missing scope: {scope}. " in str(error)


@pytest.mark.parametrize("scope", ["a b", "x" * 65, "tts:write\u00e9", ""])
def test_a_scope_that_is_no_plain_token_is_not_shown(scope):
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            403,
            headers=[(b"x-fish-required-scope", scope.encode())],
            json={"message": "no"},
        )
    )
    http = httpx.Client(base_url="https://api.example", transport=transport)
    with (
        FishAudio(api_key="k", httpx_client=http) as client,
        pytest.raises(PermissionError) as caught,
    ):
        client.tts.convert(text="hi")
    assert str(caught.value) == "HTTP 403: no"


@pytest.mark.parametrize("call", [_http, _tts, _asr])
@pytest.mark.parametrize("again", [copy.copy, lambda e: pickle.loads(pickle.dumps(e))])
def test_the_advice_survives_copy_and_pickle(call, again):
    error = _refused(call, 401, "Invalid Token", {})
    assert CHECK_KEY in str(error)
    assert str(again(error)) == str(error)
    assert again(error).message == error.message


def test_an_error_built_by_hand_has_no_advice():
    assert str(AuthenticationError(401, "Unauthorized")) == "HTTP 401: Unauthorized"
