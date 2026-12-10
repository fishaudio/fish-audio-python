"""What a user who comes from elevenlabs-python relies on in this SDK.

Each test drives the public client (``FishAudio`` / ``AsyncFishAudio``) through
a mocked transport and checks what goes on the wire: URL, headers, body, how
often a request is sent. Changing an assertion here is a deliberate change to
what migrating users rely on, not a test fix.

Also guarded elsewhere, so not repeated here:
- tests/unit/test_error_mapping.py::TestConnection::test_http_timeout
  (an httpx timeout becomes APITimeoutError on convert, stream and credits)
- tests/unit/test_streaming.py::TestSyncStreaming::test_request_options_timeout_applies
  (RequestOptions(timeout=...) reaches the request of tts.stream)
- tests/unit/test_tts_timestamps.py (convert_with_timestamps and
  stream_with_timestamps, their default model s3-pro)
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import ormsgpack
import pytest

from fishaudio import (
    APITimeoutError,
    AsyncAudioStream,
    AsyncFishAudio,
    AudioStream,
    FishAudio,
    RateLimitError,
    RequestOptions,
    ServerError,
)

BASE = "https://eu.example"
VOICE = {
    "_id": "v1",
    "type": "tts",
    "title": "T",
    "description": "",
    "cover_image": "",
    "train_mode": "fast",
    "state": "trained",
    "tags": [],
    "samples": [],
    "created_at": "2024-01-01T00:00:00Z",
    "updated_at": "2024-01-01T00:00:00Z",
    "languages": ["en"],
    "visibility": "private",
    "lock_visibility": False,
    "like_count": 0,
    "mark_count": 0,
    "shared_count": 0,
    "task_count": 0,
    "liked": False,
    "marked": False,
    "author": {"_id": "a", "nickname": "n", "avatar": ""},
}


class API:
    """A mocked API: answers with ``replies`` in turn (the last one repeats)
    and keeps every request it got. The client it builds owns its httpx
    client, as one built from ``FishAudio(api_key=..., base_url=...)`` does."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, *replies: Any) -> None:
        self.requests: list[httpx.Request] = []
        self.replies = list(replies) or [httpx.Response(200, content=b"audio")]
        transport = httpx.MockTransport(self._answer)

        class Client(httpx.Client):
            def __init__(self, **kwargs: Any) -> None:
                super().__init__(transport=transport, **kwargs)

        class AsyncClient(httpx.AsyncClient):
            def __init__(self, **kwargs: Any) -> None:
                super().__init__(transport=transport, **kwargs)

        monkeypatch.setattr(httpx, "Client", Client)
        monkeypatch.setattr(httpx, "AsyncClient", AsyncClient)

    def _answer(self, request: httpx.Request) -> httpx.Response:
        request.read()
        self.requests.append(request)
        reply = self.replies[min(len(self.requests), len(self.replies)) - 1]
        if isinstance(reply, type):
            raise reply("stalled", request=request)
        return httpx.Response(
            reply.status_code, headers=reply.headers, content=reply.content
        )

    @property
    def last(self) -> httpx.Request:
        return self.requests[-1]


async def _run(result: Any) -> Any:
    """Await ``result`` if the async client returned a coroutine."""
    if hasattr(result, "__await__"):
        return await result
    return result


def _client(is_async: bool, **kwargs: Any) -> Any:
    kwargs.setdefault("api_key", "fish-key")
    kwargs.setdefault("base_url", BASE)
    return AsyncFishAudio(**kwargs) if is_async else FishAudio(**kwargs)


@pytest.fixture(autouse=True)
def waits(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """The waits before a resend, which take no time here."""
    seconds: list[float] = []

    async def sleep(delay: float) -> None:
        seconds.append(delay)

    monkeypatch.setattr("fishaudio.core.client_wrapper.time.sleep", seconds.append)
    monkeypatch.setattr("fishaudio.core.client_wrapper.anyio.sleep", sleep)
    return seconds


ASYNC = pytest.mark.parametrize("is_async", [False, True], ids=["sync", "async"])


class TestClientSetup:
    @ASYNC
    @pytest.mark.parametrize("base_url", [BASE, BASE + "/"], ids=["plain", "slash"])
    @pytest.mark.parametrize("key_from", ["argument", "environment"])
    async def test_base_url_path_bearer_key_and_240s_timeout(
        self, monkeypatch, is_async, base_url, key_from
    ):
        api = API(monkeypatch)
        if key_from == "environment":
            monkeypatch.setenv("FISH_API_KEY", "fish-key")
            client = _client(is_async, api_key=None, base_url=base_url)
        else:
            monkeypatch.delenv("FISH_API_KEY", raising=False)
            client = _client(is_async, base_url=base_url)
        await _run(client.tts.convert(text="hi"))
        assert str(api.last.url) == "https://eu.example/v1/tts"
        assert api.last.headers["authorization"] == "Bearer fish-key"
        assert api.last.extensions["timeout"]["read"] == 240.0

    @ASYNC
    async def test_caller_header_passes_through_next_to_the_bearer_key(
        self, monkeypatch, is_async
    ):
        api = API(monkeypatch)
        options = RequestOptions(additional_headers={"xi-api-key": "k"})
        await _run(_client(is_async).tts.convert(text="hi", request_options=options))
        assert api.last.headers.get_list("xi-api-key") == ["k"]
        assert api.last.headers.get_list("authorization") == ["Bearer fish-key"]


class TestPassThrough:
    @ASYNC
    async def test_any_model_string_is_sent_unchanged_default_s3_pro(
        self, monkeypatch, is_async
    ):
        api = API(monkeypatch)
        client = _client(is_async)
        await _run(client.tts.convert(text="hi", model="eleven_multilingual_v2"))
        assert api.last.headers["model"] == "eleven_multilingual_v2"
        await _run(client.tts.convert(text="hi"))
        assert api.last.headers["model"] == "s3-pro"
        assert ormsgpack.unpackb(api.last.content)["text"] == "hi"

    @ASYNC
    async def test_request_sends_json_body_keys_unchanged(self, monkeypatch, is_async):
        api = API(monkeypatch)
        body = {"text": "hi", "model_id": "eleven_multilingual_v2"}
        path = "/compat/elevenlabs/v1/text-to-speech/default"
        response = await _run(_client(is_async).request("POST", path, body=body))
        assert response.content == b"audio"
        assert api.last.method == "POST"
        assert str(api.last.url) == BASE + path
        assert json.loads(api.last.content) == body


class TestSharedVerbs:
    def test_sync_verbs_and_what_they_return(self, monkeypatch):
        api = API(
            monkeypatch,
            httpx.Response(200, content=b"audio"),
            httpx.Response(200, content=b"chunks"),
            httpx.Response(200, json=VOICE),
            httpx.Response(200, json={}),
            httpx.Response(200, json={}),
        )
        client = _client(False)
        assert client.tts.convert(text="hi") == b"audio"
        stream = client.tts.stream(text="hi")
        assert isinstance(stream, AudioStream)
        assert all(isinstance(chunk, bytes) for chunk in stream)
        assert client.voices.get("v1").id == "v1"
        assert client.voices.update("v1", title="New") is None
        assert client.voices.delete("v1") is None
        assert [(r.method, r.url.path) for r in api.requests] == [
            ("POST", "/v1/tts"),
            ("POST", "/v1/tts"),
            ("GET", "/model/v1"),
            ("PATCH", "/model/v1"),
            ("DELETE", "/model/v1"),
        ]

    async def test_async_verbs_and_what_they_return(self, monkeypatch):
        api = API(
            monkeypatch,
            httpx.Response(200, content=b"audio"),
            httpx.Response(200, content=b"chunks"),
            httpx.Response(200, json=VOICE),
            httpx.Response(200, json={}),
            httpx.Response(200, json={}),
        )
        client = _client(True)
        assert await client.tts.convert(text="hi") == b"audio"
        stream = await client.tts.stream(text="hi")
        assert isinstance(stream, AsyncAudioStream)
        assert all([isinstance(chunk, bytes) async for chunk in stream])
        assert (await client.voices.get("v1")).id == "v1"
        assert await client.voices.update("v1", title="New") is None
        assert await client.voices.delete("v1") is None
        assert [(r.method, r.url.path) for r in api.requests] == [
            ("POST", "/v1/tts"),
            ("POST", "/v1/tts"),
            ("GET", "/model/v1"),
            ("PATCH", "/model/v1"),
            ("DELETE", "/model/v1"),
        ]


SENT_ONCE = {
    "tts.convert": lambda c: c.tts.convert(text="hi"),
    "tts.convert max_retries=3": lambda c: c.tts.convert(
        text="hi", request_options=RequestOptions(max_retries=3)
    ),
    "voices.get": lambda c: c.voices.get("v1"),
    "account.get_credits": lambda c: c.account.get_credits(),
}


class TestRetries:
    """Unlike elevenlabs-python, speech, voice and account calls are not sent
    again; only ``client.request`` with GET is."""

    @ASYNC
    @pytest.mark.parametrize(
        ("status", "error"), [(503, ServerError), (429, RateLimitError)]
    )
    @pytest.mark.parametrize("call", list(SENT_ONCE))
    async def test_speech_voice_account_calls_are_sent_once(
        self, monkeypatch, waits, is_async, status, error, call
    ):
        api = API(monkeypatch, httpx.Response(status, json={"message": "busy"}))
        with pytest.raises(error):
            await _run(SENT_ONCE[call](_client(is_async)))
        assert len(api.requests) == 1
        assert waits == []

    @ASYNC
    async def test_request_get_is_sent_again_twice_on_503(
        self, monkeypatch, waits, is_async
    ):
        api = API(monkeypatch, httpx.Response(503, json={"message": "busy"}))
        with pytest.raises(ServerError):
            await _run(_client(is_async).request("GET", "/model/v1"))
        assert len(api.requests) == 3
        assert len(waits) == 2


class TestTimeout:
    @ASYNC
    async def test_request_options_timeout_on_convert_raises_api_timeout_error(
        self, monkeypatch, is_async
    ):
        api = API(monkeypatch, httpx.ReadTimeout)
        options = RequestOptions(timeout=0.05)
        with pytest.raises(APITimeoutError):
            await _run(
                _client(is_async).tts.convert(text="hi", request_options=options)
            )
        assert api.last.extensions["timeout"]["read"] == 0.05
        assert len(api.requests) == 1
