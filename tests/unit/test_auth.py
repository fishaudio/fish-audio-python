"""``client.auth.tokens.create``: the request it sends, the token it returns,
and the error of each refusal, through the real client and transport."""

from __future__ import annotations

import asyncio
import json
import logging
import traceback
from typing import Any

import httpx
import pytest

from fishaudio import (
    APIError,
    AsyncFishAudio,
    AuthenticationError,
    FishAudio,
    PermissionError,
    RateLimitError,
    UnprocessableEntityError,
)
from fishaudio.core.models import HIDDEN
from fishaudio.types import EphemeralToken

SECRET = "ek-fish-secretTokenValue"
MINTED = {
    "token": SECRET,
    "token_id": "etk_4c9f8b2e",
    "expires_at": "2026-12-04T04:02:00Z",
    "expires_in": 120,
    "scopes": ["stt:write"],
    "single_use": True,
    "max_session_duration_seconds": 1800,
}


def _mint(
    answer: httpx.Response,
    is_async: bool,
    sent: list[httpx.Request] | None = None,
    **params: Any,
) -> Any:
    """Mint through a client whose transport answers ``answer``; returns the
    result and the requests sent, which go into ``sent`` if given."""
    sent = [] if sent is None else sent

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return answer

    transport = httpx.MockTransport(handler)
    if is_async:

        async def run() -> Any:
            async with AsyncFishAudio(
                api_key="sk-fish-parent",
                httpx_client=httpx.AsyncClient(
                    base_url="https://api.example", transport=transport
                ),
            ) as client:
                return await client.auth.tokens.create(**params)

        return asyncio.run(run()), sent
    with FishAudio(
        api_key="sk-fish-parent",
        httpx_client=httpx.Client(base_url="https://api.example", transport=transport),
    ) as client:
        return client.auth.tokens.create(**params), sent


@pytest.mark.parametrize("is_async", [False, True])
def test_it_sends_the_fields_given_and_returns_the_token(is_async):
    answer = httpx.Response(
        201,
        json=MINTED,
        headers={"x-fish-trace-id": "t-1", "cache-control": "no-store"},
    )
    token, sent = _mint(
        answer,
        is_async,
        scopes=["stt:write"],
        ttl_seconds=120,
        max_session_duration_seconds=1800,
        allowed_origins=("https://app.example.com",),
        end_user_id="user_42",
    )
    assert len(sent) == 1
    assert sent[0].method == "POST"
    assert sent[0].url == "https://api.example/v1/auth/tokens"
    assert sent[0].headers["authorization"] == "Bearer sk-fish-parent"
    assert sent[0].headers["content-type"] == "application/json"
    assert json.loads(sent[0].content) == {
        "scopes": ["stt:write"],
        "ttl_seconds": 120,
        "max_session_duration_seconds": 1800,
        "allowed_origins": ["https://app.example.com"],
        "end_user_id": "user_42",
    }
    assert isinstance(token, EphemeralToken)
    assert token.token == SECRET
    assert token.token_id == "etk_4c9f8b2e"
    assert token.expires_at == "2026-12-04T04:02:00Z"
    assert token.expires_in == 120
    assert token.scopes == ["stt:write"]
    assert token.single_use is True
    assert token.max_session_duration_seconds == 1800
    assert token.headers["x-fish-trace-id"] == "t-1"


@pytest.mark.parametrize("is_async", [False, True])
def test_a_field_left_out_is_not_sent(is_async):
    _, sent = _mint(httpx.Response(201, json=MINTED), is_async, scopes=["tts:write"])
    assert json.loads(sent[0].content) == {"scopes": ["tts:write"]}


@pytest.mark.parametrize("is_async", [False, True])
def test_none_is_sent_as_null(is_async):
    _, sent = _mint(
        httpx.Response(201, json=MINTED),
        is_async,
        scopes=["tts:write"],
        allowed_origins=None,
        end_user_id=None,
    )
    assert json.loads(sent[0].content) == {
        "scopes": ["tts:write"],
        "allowed_origins": None,
        "end_user_id": None,
    }


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize(
    ("status", "body", "error_class"),
    [
        (401, {"status": 401, "message": "Invalid token"}, AuthenticationError),
        # As the API answered a Classic key on 2026-12-14.
        (
            403,
            {
                "code": "classic_key_cannot_mint",
                "message": "Classic API keys cannot mint ephemeral tokens. Create a "
                "scoped API key with the 'tokens:mint' scope instead.",
            },
            PermissionError,
        ),
        (
            422,
            {"status": 422, "message": "ttl_seconds: too large"},
            UnprocessableEntityError,
        ),
        (429, {"code": "rate_limit_exceeded", "message": "slow down"}, RateLimitError),
    ],
)
def test_a_refusal_raises_its_class_and_is_not_sent_again(
    is_async, status, body, error_class
):
    answer = httpx.Response(status, json=body, headers={"retry-after": "1"})
    sent: list[httpx.Request] = []
    with pytest.raises(error_class) as caught:
        _mint(answer, is_async, sent, scopes=["stt:write"])
    assert len(sent) == 1
    assert caught.value.status == status
    assert body["message"] in str(caught.value)
    assert caught.value.reason == body.get("code")


def test_the_token_is_masked_when_printed_or_logged(caplog):
    token, _ = _mint(httpx.Response(201, json=MINTED), False, scopes=["stt:write"])
    for text in (repr(token), str(token), f"{token}", f"{token!r}"):
        assert SECRET not in text
        assert f"token='{HIDDEN}'" in text
        assert "etk_4c9f8b2e" in text
    with caplog.at_level(logging.DEBUG):
        logging.getLogger("app").info("minted %s %r", token, token)
    assert SECRET not in caplog.text
    assert token.to_dict()["token"] == SECRET


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize(
    "params",
    [
        {"scopes": "stt:write"},
        {"scopes": ["stt:write"], "allowed_origins": "https://app.example.com"},
        {"scopes": {"stt:write": True, "tts:write": False}},
        {"scopes": ["stt:write"], "allowed_origins": {"https://a.example": False}},
        {"scopes": {"stt:write"}},
        {"scopes": (s for s in ["stt:write"])},
        {"scopes": [5]},
        {"scopes": ["stt:write"], "allowed_origins": [b"https://a.example"]},
    ],
)
def test_a_value_that_is_not_a_list_is_refused_before_sending(is_async, params):
    sent: list[httpx.Request] = []
    with pytest.raises(TypeError, match="takes a list of strings") as caught:
        _mint(httpx.Response(201, json=MINTED), is_async, sent, **params)
    assert sent == []
    assert "tts:write" not in str(caught.value)
    assert "a.example" not in str(caught.value)


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize(
    ("status", "body", "problem"),
    [
        (201, {**MINTED, "token": None}, 'no "token"'),
        (201, {k: v for k, v in MINTED.items() if k != "token"}, 'no "token"'),
        (201, {**MINTED, "token": ""}, 'no "token"'),
        (201, {**MINTED, "token": 7}, 'no "token"'),
        (201, {"token": {"value": SECRET}}, 'no "token"'),
        (201, [SECRET], "a body that is not a JSON object"),
        (201, SECRET, "a body that is not a JSON object"),
        (200, f"token={SECRET}", "a body that is not a JSON object"),
        (201, "deep", "a body nested too deeply"),
        (201, "surrogate", "a body the token type refuses"),
    ],
)
def test_a_success_without_a_usable_token_raises_without_the_body(
    is_async, status, body, problem
):
    """A 304 never gets here: the client raises it as a status error."""
    if body == "deep":  # json reads it; copying the model's body does not
        deep = "[" * 900 + "]" * 900
        answer = httpx.Response(status, text=f'{{"token":"{SECRET}","x":{deep}}}')
    elif body == "surrogate":  # json reads a lone surrogate; pydantic refuses it
        answer = httpx.Response(status, text=f'{{"token":"{SECRET}","\\ud800":1}}')
    elif isinstance(body, str) and body.startswith("token="):
        answer = httpx.Response(status, text=body)
    else:
        answer = httpx.Response(status, json=body)
    with pytest.raises(APIError) as caught:
        _mint(answer, is_async, scopes=["stt:write"])
    error = caught.value
    assert type(error) is APIError
    assert error.status == status
    assert error.message == f"POST /v1/auth/tokens answered {status} with {problem}."
    assert error.body is None and error.data is None
    for shown in (str(error), repr(error), repr(error.__dict__)):
        assert SECRET not in shown
    # Error reporters such as Sentry record each frame's local variables;
    # those of the SDK's own frames hold nothing of the body.
    frames = traceback.TracebackException.from_exception(error, capture_locals=True)
    sdk = [f for f in frames.stack if "/src/fishaudio/" in f.filename]
    assert sdk
    assert all(SECRET not in repr(f.locals) for f in sdk)
