"""The calls that predate ``send()``: voices, account and asr of ``fishaudio``,
and ``Session`` of the legacy ``fish_audio_sdk``. They follow the rules of
``send()``: an id is one path segment, and a 200 that is not the API's JSON
answer raises an error, not ``JSONDecodeError``."""

from __future__ import annotations

import contextlib
import sys
from typing import Any, Callable

import httpx
import pytest

from fishaudio import APIError, AsyncFishAudio, FishAudio

HTML = httpx.Response(200, content=b"<html>Sign in</html>")
EMPTY = httpx.Response(200)


def _clients(reply: httpx.Response) -> tuple[list[httpx.Request], Any, Any]:
    sent: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(
            reply.status_code, headers=reply.headers, content=reply.content
        )

    transport = httpx.MockTransport(answer)
    sync = FishAudio(
        api_key="k",
        httpx_client=httpx.Client(transport=transport, base_url="https://x"),
    )
    a = AsyncFishAudio(
        api_key="k",
        httpx_client=httpx.AsyncClient(transport=transport, base_url="https://x"),
    )
    return sent, sync, a


BY_ID: dict[str, Callable[[Any, str], Any]] = {
    "get": lambda c, i: c.voices.get(i),
    "update": lambda c, i: c.voices.update(i, title="t"),
    "delete": lambda c, i: c.voices.delete(i),
}


@pytest.mark.parametrize("call", BY_ID)
@pytest.mark.parametrize("voice_id", ["", " ", ".", ".."])
async def test_an_id_that_is_no_segment_is_refused(call: str, voice_id: str) -> None:
    sent, sync, a = _clients(EMPTY)
    with pytest.raises(ValueError, match="voice_id must be an id"):
        BY_ID[call](sync, voice_id)
    with pytest.raises(ValueError, match="voice_id must be an id"):
        await BY_ID[call](a, voice_id)
    assert sent == []


async def _run(result: Any) -> Any:
    """Await ``result`` if the async client returned a coroutine."""
    return await result if hasattr(result, "__await__") else result


@pytest.mark.parametrize("call", BY_ID)
async def test_an_id_is_one_path_segment(call: str) -> None:
    sent, sync, a = _clients(EMPTY)
    for client in (sync, a):
        if call == "get":
            with pytest.raises(APIError):  # no voice in the empty answer
                await _run(BY_ID[call](client, "a/b?c#d"))
        else:  # an empty 200 is the answer of update and delete
            assert await _run(BY_ID[call](client, "a/b?c#d")) is None
    assert [r.url.raw_path for r in sent] == [b"/model/a%2Fb%3Fc%23d"] * 2


NON_JSON: dict[str, Callable[[Any], Any]] = {
    "voices.list": lambda c: c.voices.list(),
    "voices.get": lambda c: c.voices.get("v"),
    "voices.create": lambda c: c.voices.create(title="t", voices=[b"a"]),
    "voices.update": lambda c: c.voices.update("v", title="t"),
    "voices.delete": lambda c: c.voices.delete("v"),
    "account.get_credits": lambda c: c.account.get_credits(),
    "account.get_package": lambda c: c.account.get_package(),
    "asr.transcribe": lambda c: c.asr.transcribe(audio=b"a"),
}


@pytest.mark.parametrize("call", NON_JSON)
async def test_a_200_that_is_not_json_raises_api_error(call: str) -> None:
    _, sync, a = _clients(HTML)
    with pytest.raises(APIError) as error:
        NON_JSON[call](sync)
    assert error.value.body == "<html>Sign in</html>"
    with pytest.raises(APIError):
        await NON_JSON[call](a)


@pytest.mark.parametrize("call", ["account.get_credits", "voices.delete"])
async def test_a_200_too_deeply_nested_to_parse_raises_api_error(call: str) -> None:
    _, sync, a = _clients(httpx.Response(200, content=b"[" * 100_000))
    with pytest.raises(APIError):
        NON_JSON[call](sync)
    with pytest.raises(APIError):
        await NON_JSON[call](a)


# The legacy package. Its schemas do not import on Python 3.9 (`int | None`).
if sys.version_info >= (3, 10):
    from fish_audio_sdk import (
        AsyncWebSocketSession,
        HttpCodeErr,
        Session,
        WebSocketSession,
    )

    KEY_TAKERS = {
        "Session": Session,
        "WebSocketSession": WebSocketSession,
        "AsyncWebSocketSession": AsyncWebSocketSession,
    }

legacy = pytest.mark.skipif(sys.version_info < (3, 10), reason="needs 3.10")


def _session(reply: httpx.Response) -> tuple[list[httpx.Request], Any]:
    sent: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(
            reply.status_code, headers=reply.headers, content=reply.content
        )

    session = Session("k", base_url="https://x")
    transport = httpx.MockTransport(answer)
    headers = session._sync_client.headers
    session._sync_client = httpx.Client(
        transport=transport, base_url="https://x", headers=headers
    )
    session._async_client = httpx.AsyncClient(
        transport=transport, base_url="https://x", headers=headers
    )
    return sent, session


LEGACY_BY_ID: dict[str, Callable[[Any, str], Any]] = {
    "get_model": lambda s, i: s.get_model(i),
    "update_model": lambda s, i: s.update_model(i, title="t"),
    "delete_model": lambda s, i: s.delete_model(i),
}


@legacy
@pytest.mark.parametrize("call", LEGACY_BY_ID)
def test_legacy_ids_are_one_path_segment(call: str) -> None:
    sent, session = _session(EMPTY)
    for voice_id in ("", ".", ".."):
        with pytest.raises(ValueError, match="model_id must be an id"):
            LEGACY_BY_ID[call](session, voice_id)
    with contextlib.suppress(HttpCodeErr):
        LEGACY_BY_ID[call](session, "a/b?c#d")
    assert [r.url.raw_path for r in sent] == [b"/model/a%2Fb%3Fc%23d"]


@legacy
@pytest.mark.parametrize(
    "call",
    [
        lambda s: s.get_model("v"),
        lambda s: s.list_models(),
        lambda s: s.get_api_credit(),
        lambda s: s.update_model("v", title="t"),
        lambda s: s.delete_model("v"),
    ],
    ids=["get_model", "list_models", "get_api_credit", "update_model", "delete_model"],
)
def test_legacy_a_200_that_is_not_json_raises_http_code_err(call: Any) -> None:
    _, session = _session(HTML)
    with pytest.raises(HttpCodeErr) as error:
        call(session)
    assert error.value.status == 200


@legacy
@pytest.mark.parametrize(
    ("reply", "message"),
    [
        (httpx.Response(502, content=b"<html>Bad gateway</html>"), "Bad Gateway"),
        (httpx.Response(502, json={"message": "Bad gateway"}), "Bad gateway"),
        (httpx.Response(422, json={"detail": "No such field"}), "No such field"),
        (httpx.Response(500, json=["oops"]), "Internal Server Error"),
        (httpx.Response(401, json={"status": 401, "message": "Bad key"}), "Bad key"),
    ],
    ids=["html", "message only", "detail", "list", "status and message"],
)
async def test_legacy_an_error_raises_http_code_err_with_the_http_status(
    reply: httpx.Response, message: str
) -> None:
    _, session = _session(reply)
    with pytest.raises(HttpCodeErr) as error:
        session.get_api_credit()
    assert (error.value.status, error.value.message) == (reply.status_code, message)
    with pytest.raises(HttpCodeErr) as error:
        await session.get_api_credit.awaitable()
    assert (error.value.status, error.value.message) == (reply.status_code, message)


@legacy
@pytest.mark.parametrize(
    "make", ["Session", "WebSocketSession", "AsyncWebSocketSession"]
)
@pytest.mark.parametrize(
    "key", ["sk-FAKE-SECRET-123\x00", "sk-FAKE-SECRET-123\nx", "sk-FAKE-SECRET-123é"]
)
def test_legacy_a_key_that_cannot_be_sent_is_refused_without_quoting_it(
    make: str, key: str
) -> None:
    with pytest.raises(ValueError, match="API key") as error:
        KEY_TAKERS[make](key)
    assert "FAKE" not in repr(error.value)


@legacy
@pytest.mark.parametrize(
    "make", ["Session", "WebSocketSession", "AsyncWebSocketSession"]
)
@pytest.mark.parametrize("key", ["", " \n"])
def test_legacy_an_empty_key_is_refused(make: str, key: str) -> None:
    with pytest.raises(ValueError, match="API key must be provided"):
        KEY_TAKERS[make](key)
