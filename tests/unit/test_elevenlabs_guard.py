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

import hashlib
import io
import json
import sys
import warnings
from types import SimpleNamespace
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
from fishaudio.types import Prosody, ReferenceAudio, Voice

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


def _timeouts(seconds: float) -> dict[str, float]:
    return dict.fromkeys(("connect", "read", "write", "pool"), seconds)


# api_key argument, FISH_API_KEY, supplied httpx client, its timeout per phase
SETUPS = {
    "argument wins over env": ("fish-key", "env-key", False, 240.0),
    "env when no argument": (None, "fish-key", False, 240.0),
    "supplied client without base_url": ("fish-key", None, True, 5.0),
}


class TestClientSetup:
    @ASYNC
    @pytest.mark.parametrize("setup", list(SETUPS))
    async def test_base_url_path_bearer_key_and_timeout(
        self, monkeypatch, is_async, setup
    ):
        api_key, env_key, supplied, seconds = SETUPS[setup]
        api = API(monkeypatch)
        if env_key is None:
            monkeypatch.delenv("FISH_API_KEY", raising=False)
        else:
            monkeypatch.setenv("FISH_API_KEY", env_key)
        kwargs: dict[str, Any] = {"api_key": api_key, "base_url": BASE + "/"}
        if supplied:
            kwargs["httpx_client"] = (httpx.AsyncClient if is_async else httpx.Client)()
        await _run(_client(is_async, **kwargs).tts.convert(text="hi"))
        assert str(api.last.url) == "https://eu.example/v1/tts"
        assert api.last.headers["authorization"] == "Bearer fish-key"
        assert api.last.extensions["timeout"] == _timeouts(seconds)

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
        assert api.last.headers["content-type"] == "application/msgpack"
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
        assert api.last.headers["content-type"] == "application/json"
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
        assert b"".join(stream) == b"chunks"
        assert isinstance(client.voices.get("v1"), Voice)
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
        assert b"".join([chunk async for chunk in stream]) == b"chunks"
        assert isinstance(await client.voices.get("v1"), Voice)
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
    "asr.transcribe": lambda c: c.asr.transcribe(audio=b"x"),
    "voices.delete": lambda c: c.voices.delete("v1"),
}

# Reads are sent again, as elevenlabs-python sends its ordinary requests again.
RESENT = {
    "voices.list": lambda c: c.voices.list(),
    "voices.get": lambda c: c.voices.get("v1"),
    "account.get_credits": lambda c: c.account.get_credits(),
    "account.get_package": lambda c: c.account.get_package(),
}


class TestRetries:
    """Speech calls are sent once, as elevenlabs-python sends its speech
    stream once. Voice and account reads and ``client.request`` with GET are
    sent again; writes are not."""

    @ASYNC
    @pytest.mark.parametrize("call", list(RESENT))
    async def test_voice_and_account_reads_are_sent_again_twice_on_503(
        self, monkeypatch, waits, is_async, call
    ):
        api = API(monkeypatch, httpx.Response(503, json={"message": "busy"}))
        with pytest.raises(ServerError):
            await _run(RESENT[call](_client(is_async)))
        assert len(api.requests) == 3
        assert len(waits) == 2

    @ASYNC
    @pytest.mark.parametrize(
        ("status", "error"), [(503, ServerError), (429, RateLimitError)]
    )
    @pytest.mark.parametrize("call", list(SENT_ONCE))
    async def test_speech_calls_and_writes_are_sent_once(
        self, monkeypatch, waits, is_async, status, error, call
    ):
        api = API(monkeypatch, httpx.Response(status, json={"message": "busy"}))
        with pytest.raises(error):
            await _run(SENT_ONCE[call](_client(is_async)))
        assert len(api.requests) == 1
        assert waits == []

    @ASYNC
    @pytest.mark.parametrize("max_retries", [None, 3])
    async def test_request_post_is_sent_once_on_503(
        self, monkeypatch, waits, is_async, max_retries
    ):
        api = API(monkeypatch, httpx.Response(503, json={"message": "busy"}))
        options = RequestOptions(max_retries=max_retries)
        with pytest.raises(ServerError):
            await _run(
                _client(is_async).request(
                    "POST", "/v1/tts", body={"text": "hi"}, request_options=options
                )
            )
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
        assert api.last.extensions["timeout"] == _timeouts(0.05)
        assert len(api.requests) == 1


# The ElevenLabs Python SDK (2.82.0, elevenlabs/core/request_options.py) names
# three request options differently. Each pair: ours, theirs, a value, and
# what the value must do on the wire.
ALIASES = {
    "timeout": ("timeout", "timeout_in_seconds", 7),
    "query": ("additional_query_params", "additional_query_parameters", {"x": "1"}),
    "body": ("additional_body_params", "additional_body_parameters", {"extra": "e"}),
}
PACKAGE = {
    "id": "p",
    "user_id": "u",
    "type": "standard",
    "total": 1,
    "balance": 1,
    "created_at": "2024-01-01T00:00:00Z",
    "updated_at": "2024-01-01T00:00:00Z",
    "finished_at": "2024-12-31T23:59:59Z",
}
# Calls through request() (old path) and through send() (shared core). A GET
# takes no body, so the body option is tried on a call with one.
CALLS = {
    "voices.list (request)": (
        lambda c, o: c.voices.list(request_options=o),
        httpx.Response(200, json={"total": 0, "items": []}),
    ),
    "account.get_package (send)": (
        lambda c, o: c.account.get_package(request_options=o),
        httpx.Response(200, json=PACKAGE),
    ),
}
BODY_CALLS = {
    "voices.update (request)": (
        lambda c, o: c.voices.update("v1", title="T", request_options=o),
        httpx.Response(200, json={}),
    ),
    "client.request POST (send)": (
        lambda c, o: c.request("POST", "/v1/x", body={"a": 1}, request_options=o),
        httpx.Response(200, json={}),
    ),
}


def _wire(request: httpx.Request) -> tuple[Any, ...]:
    return (
        request.method,
        str(request.url),
        sorted(request.headers.multi_items()),
        request.content,
        request.extensions["timeout"],
    )


def _calls(option: str) -> dict[str, Any]:
    return BODY_CALLS if option == "body" else CALLS


class TestElevenLabsOptionNames:
    """``request_options`` as an ElevenLabs user writes it: their names, as a
    dict or as RequestOptions arguments, with the effect of ours."""

    @ASYNC
    @pytest.mark.parametrize("as_dict", [False, True], ids=["object", "dict"])
    @pytest.mark.parametrize(
        "option,call",
        [(o, c) for o in ALIASES for c in _calls(o)],
    )
    async def test_alias_has_the_effect_of_our_name(
        self, monkeypatch, is_async, as_dict, option, call
    ):
        ours, theirs, value = ALIASES[option]
        run, reply = _calls(option)[call]
        api = API(monkeypatch, reply)
        client = _client(is_async)
        sent = []
        for name in (ours, theirs):
            options = {name: value} if as_dict else RequestOptions(**{name: value})
            await _run(run(client, options))
            sent.append(_wire(api.last))
        assert sent[0] == sent[1]
        if option == "timeout":
            assert api.last.extensions["timeout"] == _timeouts(7)
        elif option == "query":
            assert api.last.url.params["x"] == "1"
        else:
            assert b"extra" in api.last.content

    @ASYNC
    @pytest.mark.parametrize("call", list(CALLS))
    async def test_dict_with_our_names_is_the_object(self, monkeypatch, is_async, call):
        run, reply = CALLS[call]
        api = API(monkeypatch, reply)
        client = _client(is_async)
        options = {
            "timeout": 9,
            "max_retries": 0,
            "additional_headers": {"x-h": "v"},
            "additional_query_params": {"q": "2"},
        }
        await _run(run(client, RequestOptions(**options)))
        await _run(run(client, dict(options)))
        assert _wire(api.requests[0]) == _wire(api.requests[1])
        assert api.last.headers["x-h"] == "v"

    @ASYNC
    @pytest.mark.parametrize("as_dict", [False, True], ids=["object", "dict"])
    @pytest.mark.parametrize("option", list(ALIASES))
    async def test_both_names_raise_value_error_before_sending(
        self, monkeypatch, is_async, as_dict, option
    ):
        ours, theirs, value = ALIASES[option]
        api = API(monkeypatch, CALLS["account.get_package (send)"][1])
        with pytest.raises(ValueError, match=f"{ours} and {theirs}"):
            options = {ours: value, theirs: value}
            if not as_dict:
                options = RequestOptions(**options)
            await _run(_client(is_async).account.get_package(request_options=options))
        assert api.requests == []

    @ASYNC
    @pytest.mark.parametrize("call", list(CALLS))
    @pytest.mark.parametrize("key", ["chunk_size", "timout"])
    async def test_unknown_key_raises_type_error_before_sending(
        self, monkeypatch, is_async, call, key
    ):
        run, reply = CALLS[call]
        api = API(monkeypatch, reply)
        with pytest.raises(TypeError, match=repr(key)):
            await _run(run(_client(is_async), {key: 1024}))
        assert api.requests == []

    @ASYNC
    async def test_dict_on_an_agents_call(self, monkeypatch, is_async):
        api = API(monkeypatch, httpx.Response(200, json={"llm_models": []}))
        await _run(
            _client(is_async).agents.llm_models.list(
                request_options={"timeout_in_seconds": 3}
            )
        )
        assert str(api.last.url) == BASE + "/v1/agent/llm-models"
        assert api.last.extensions["timeout"] == _timeouts(3)

    @ASYNC
    async def test_dict_model_header_counts_on_transcribe(self, monkeypatch, is_async):
        api = API(
            monkeypatch,
            httpx.Response(200, json={"text": "hi", "duration": 1.0, "segments": []}),
        )
        options = {"additional_headers": {"model": "transcribe-2-pro"}}
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            await _run(
                _client(is_async).asr.transcribe(audio=b"a", request_options=options)
            )
        assert api.last.headers["model"] == "transcribe-2-pro"

    @ASYNC
    @pytest.mark.parametrize("as_dict", [False, True], ids=["object", "dict"])
    @pytest.mark.parametrize("option", list(ALIASES))
    @pytest.mark.parametrize("none", ["ours", "theirs", "both"])
    async def test_an_explicit_none_counts_as_given(
        self, monkeypatch, is_async, as_dict, option, none
    ):
        ours, theirs, value = ALIASES[option]
        api = API(monkeypatch, CALLS["account.get_package (send)"][1])
        options = {
            ours: None if none in ("ours", "both") else value,
            theirs: None if none in ("theirs", "both") else value,
        }
        with pytest.raises(ValueError, match=f"{ours} and {theirs}"):
            if not as_dict:
                options = RequestOptions(**options)
            await _run(_client(is_async).account.get_package(request_options=options))
        assert api.requests == []

    @ASYNC
    @pytest.mark.parametrize("call", list(CALLS))
    async def test_an_object_with_the_attributes_is_used_as_it_is(
        self, monkeypatch, is_async, call
    ):
        run, reply = CALLS[call]
        api = API(monkeypatch, reply)
        options = SimpleNamespace(**vars(RequestOptions(timeout=5)))
        await _run(run(_client(is_async), options))
        assert api.last.extensions["timeout"] == _timeouts(5)

    @ASYNC
    async def test_transcribe_converts_a_dict_once(self, monkeypatch, is_async):
        API(
            monkeypatch,
            httpx.Response(200, json={"text": "hi", "duration": 1.0, "segments": []}),
        )
        made: list[Any] = []
        init = RequestOptions.__init__

        def counted(self: RequestOptions, **kwargs: Any) -> None:
            made.append(kwargs)
            init(self, **kwargs)

        monkeypatch.setattr(RequestOptions, "__init__", counted)
        options = {"additional_headers": {"model": "transcribe-2-pro"}}
        await _run(
            _client(is_async).asr.transcribe(audio=b"a", request_options=options)
        )
        assert len(made) == 1

    def test_play_takes_notebook_and_use_ffmpeg_by_position(self, monkeypatch):
        from fishaudio import play

        played: list[Any] = []

        class Sounddevice:
            @staticmethod
            def play(*args: Any) -> None:
                played.append(args)

            @staticmethod
            def wait() -> None:
                pass

        class Soundfile:
            @staticmethod
            def read(_file: Any) -> tuple[str, int]:
                return ("samples", 44100)

        monkeypatch.setitem(sys.modules, "sounddevice", Sounddevice)
        monkeypatch.setitem(sys.modules, "soundfile", Soundfile)
        # As in elevenlabs/play.py: play(audio, notebook, use_ffmpeg)
        play(b"audio", False, False)
        assert played == [("samples", 44100)]


# The MessagePack bodies of TTS and ASR, as origin/main (e33dce2) sent them
# for the calls below without additional body fields: sha256 and length.
MAIN_BODIES = {
    "tts.convert": (
        "880d6564c5f84f377afe430c91a2d7cb903f959e37b50765ab7fc6e1bfd66ec7",
        286,
    ),
    "tts.stream": (
        "0fc71e1221cacf97d407ebd037e3dd30381e59be0e3a66a92f12914f28b08163",
        283,
    ),
    "tts.convert_with_timestamps": (
        "4e2a856a538d1d9b9f52d20c16c336066d5983d2df06d926e876993d6119da89",
        286,
    ),
    "tts.stream_with_timestamps": (
        "adedf1e088d32d8d3d8dfe9b30021df0f3cc3cebfd50b0d8757e95b2fdbb0e5b",
        265,
    ),
    "asr.transcribe": (
        "d560c257f2605dc31657c2dd1ce38599b1959294607431461cf0b97e5ed00017",
        42,
    ),
}
REFS = [ReferenceAudio(audio=b"\x00\x01\xff", text="ref")]
ASR_REPLY = httpx.Response(200, json={"text": "hi", "duration": 1.0, "segments": []})
SSE_REPLY = httpx.Response(200, headers={"content-type": "text/event-stream"})
MSGPACK_CALLS: dict[str, tuple[Any, httpx.Response]] = {
    "tts.convert": (
        lambda c, **o: c.tts.convert(text="hi", references=REFS, format="wav", **o),
        httpx.Response(200, content=b"audio"),
    ),
    "tts.stream": (
        lambda c, **o: c.tts.stream(text="hi", reference_id="v1", **o),
        httpx.Response(200, content=b"audio"),
    ),
    "tts.convert_with_timestamps": (
        lambda c, **o: c.tts.convert_with_timestamps(text="hi", references=REFS, **o),
        SSE_REPLY,
    ),
    "tts.stream_with_timestamps": (
        lambda c, **o: c.tts.stream_with_timestamps(text="hi", **o),
        SSE_REPLY,
    ),
    "asr.transcribe": (
        lambda c, **o: c.asr.transcribe(
            audio=b"\x01\x02", language="en", model="transcribe-2-pro", **o
        ),
        ASR_REPLY,
    ),
}
BODY_NAMES = ["additional_body_params", "additional_body_parameters"]


class TestMessagePackBodyFields:
    """``additional_body_params`` (either name) on the MessagePack calls of
    TTS and ASR: top-level fields over the body, the caller's winning."""

    @ASYNC
    @pytest.mark.parametrize("call", list(MSGPACK_CALLS))
    async def test_without_the_option_the_body_is_main_s(
        self, monkeypatch, is_async, call
    ):
        run, reply = MSGPACK_CALLS[call]
        api = API(monkeypatch, reply)
        await _run(run(_client(is_async)))
        body = api.last.content
        assert (hashlib.sha256(body).hexdigest(), len(body)) == MAIN_BODIES[call]

    @ASYNC
    @pytest.mark.parametrize("name", BODY_NAMES)
    @pytest.mark.parametrize("call", list(MSGPACK_CALLS))
    async def test_fields_replace_and_add_top_level_fields(
        self, monkeypatch, is_async, name, call
    ):
        run, reply = MSGPACK_CALLS[call]
        api = API(monkeypatch, reply)
        client = _client(is_async)
        await _run(run(client))
        before = ormsgpack.unpackb(api.last.content)
        extra = {"language": "de", "new_field": 3}
        await _run(run(client, request_options={name: extra}))
        assert api.last.headers["content-type"] == "application/msgpack"
        assert ormsgpack.unpackb(api.last.content) == {**before, **extra}

    @ASYNC
    @pytest.mark.parametrize("name", BODY_NAMES)
    @pytest.mark.parametrize("as_dicts", [False, True], ids=["objects", "dicts"])
    async def test_tts_references_are_encoded_as_the_argument(
        self, monkeypatch, is_async, name, as_dicts
    ):
        api = API(monkeypatch)
        client = _client(is_async)
        await _run(client.tts.convert(text="hi", references=REFS))
        refs: list[Any] = [r.model_dump() for r in REFS] if as_dicts else REFS
        await _run(
            client.tts.convert(text="hi", request_options={name: {"references": refs}})
        )
        assert api.requests[0].content == api.requests[1].content
        sent = ormsgpack.unpackb(api.last.content)["references"]
        assert sent == [{"audio": b"\x00\x01\xff", "text": "ref"}]

    @ASYNC
    async def test_asr_file_goes_as_bytes(self, monkeypatch, is_async):
        api = API(monkeypatch, ASR_REPLY)
        options = {"additional_body_params": {"audio": io.BytesIO(b"\x09"), "n": 1.5}}
        await _run(
            _client(is_async).asr.transcribe(
                audio=b"\x01", model="transcribe-2-pro", request_options=options
            )
        )
        sent = ormsgpack.unpackb(api.last.content)
        assert sent["audio"] == b"\x09"
        assert sent["n"] == 1.5

    @ASYNC
    async def test_asr_bytearray_goes_as_bytes(self, monkeypatch, is_async):
        api = API(monkeypatch, ASR_REPLY)
        options = {"additional_body_params": {"audio": bytearray(b"\x07")}}
        await _run(
            _client(is_async).asr.transcribe(
                audio=b"\x01", model="transcribe-2-pro", request_options=options
            )
        )
        assert ormsgpack.unpackb(api.last.content)["audio"] == b"\x07"

    @ASYNC
    async def test_tts_model_value_goes_as_its_fields(self, monkeypatch, is_async):
        api = API(monkeypatch)
        options = {"additional_body_params": {"prosody": Prosody(speed=1.5)}}
        await _run(_client(is_async).tts.convert(text="hi", request_options=options))
        sent = ormsgpack.unpackb(api.last.content)["prosody"]
        assert sent == Prosody(speed=1.5).model_dump(exclude_none=True)

    @ASYNC
    @pytest.mark.parametrize(
        "value", [None, ["Fish Audio"], {"a": 1}], ids=["none", "list", "dict"]
    )
    async def test_asr_other_values_are_sent_as_given(
        self, monkeypatch, is_async, value
    ):
        api = API(monkeypatch, ASR_REPLY)
        await _run(
            _client(is_async).asr.transcribe(
                audio=b"\x01",
                model="transcribe-2-pro",
                request_options={"additional_body_parameters": {"keyterms": value}},
            )
        )
        assert ormsgpack.unpackb(api.last.content)["keyterms"] == value

    @ASYNC
    @pytest.mark.parametrize("name", BODY_NAMES)
    async def test_asr_text_file_raises_type_error_naming_the_field(
        self, monkeypatch, is_async, name
    ):
        api = API(monkeypatch, ASR_REPLY)
        with pytest.raises(TypeError, match=f"{name}: field 'audio'.*binary mode"):
            await _run(
                _client(is_async).asr.transcribe(
                    audio=b"\x01",
                    model="transcribe-2-pro",
                    request_options={name: {"audio": io.StringIO("text")}},
                )
            )
        assert api.requests == []

    @ASYNC
    @pytest.mark.parametrize("name", BODY_NAMES)
    async def test_tts_value_that_cannot_be_packed_raises_naming_the_field(
        self, monkeypatch, is_async, name
    ):
        api = API(monkeypatch)
        with pytest.raises(TypeError, match=f"{name}: field 'odd'"):
            await _run(
                _client(is_async).tts.convert(
                    text="hi", request_options={name: {"odd": object()}}
                )
            )
        assert api.requests == []

    @ASYNC
    @pytest.mark.parametrize("name", BODY_NAMES)
    async def test_a_get_names_the_option_as_written(self, monkeypatch, is_async, name):
        api = API(monkeypatch, httpx.Response(200, json={"total": 0, "items": []}))
        with pytest.raises(TypeError, match=f"does not take {name}$"):
            await _run(_client(is_async).voices.list(request_options={name: {"x": 1}}))
        assert api.requests == []


JSON_REPLY = httpx.Response(200, json={})


class TestOptionValuesAsElevenLabs:
    """None and odd bodies with the option names of either SDK, as the
    ElevenLabs SDK treats them."""

    @ASYNC
    @pytest.mark.parametrize("body", [[], [{"a": 1}], 0], ids=["empty", "list", "zero"])
    async def test_a_json_body_that_is_not_an_object_is_sent_unchanged(
        self, monkeypatch, is_async, body
    ):
        api = API(monkeypatch, JSON_REPLY)
        options = {"additional_body_parameters": {"x": 1}}
        await _run(
            _client(is_async).request(
                "POST", "/v1/x", body=body, request_options=options
            )
        )
        assert json.loads(api.last.content) == body

    @ASYNC
    @pytest.mark.parametrize("method", ["HEAD", "OPTIONS"])
    async def test_head_and_options_take_no_body_fields(
        self, monkeypatch, is_async, method
    ):
        api = API(monkeypatch, JSON_REPLY)
        with pytest.raises(TypeError, match="does not take additional_body_parameters"):
            await _run(
                _client(is_async).request(
                    method,
                    "/v1/x",
                    request_options={"additional_body_parameters": {"x": 1}},
                )
            )
        assert api.requests == []

    @ASYNC
    async def test_none_leaves_a_query_parameter_out(self, monkeypatch, is_async):
        api = API(monkeypatch, JSON_REPLY)
        options = {"additional_query_parameters": {"title": None, "n": 5}}
        await _run(
            _client(is_async).request(
                "GET", "/v1/x", query={"title": "foo"}, request_options=options
            )
        )
        assert dict(api.last.url.params) == {"n": "5"}

    @ASYNC
    async def test_none_leaves_a_header_out(self, monkeypatch, is_async):
        api = API(monkeypatch, JSON_REPLY)
        options = {"additional_headers": {"x-opt": None, "x-on": "1"}}
        await _run(_client(is_async).request("GET", "/v1/x", request_options=options))
        assert "x-opt" not in api.last.headers
        assert api.last.headers["x-on"] == "1"

    @ASYNC
    async def test_upload_leaves_none_out_and_a_field_replaces_a_file(
        self, monkeypatch, is_async
    ):
        api = API(monkeypatch, httpx.Response(200, json=VOICE))
        options = {
            "additional_body_parameters": {"description": None, "cover_image": "x"}
        }
        await _run(
            _client(is_async).voices.create(
                title="T",
                voices=[b"w"],
                description="d",
                cover_image=b"img",
                request_options=options,
            )
        )
        body = api.last.content
        assert b'name="description"' not in body
        assert body.count(b'name="cover_image"') == 1

    @ASYNC
    async def test_none_also_removes_a_header_given_before_it(
        self, monkeypatch, is_async
    ):
        api = API(monkeypatch, JSON_REPLY)
        options = {"additional_headers": {"X-Opt": "1", "x-opt": None}}
        await _run(_client(is_async).request("GET", "/v1/x", request_options=options))
        assert "x-opt" not in api.last.headers

    @ASYNC
    async def test_request_files_a_field_replaces_a_file_and_none_is_left_out(
        self, monkeypatch, is_async
    ):
        api = API(monkeypatch, JSON_REPLY)
        options = {"additional_body_parameters": {"file": "x", "note": None}}
        await _run(
            _client(is_async).request(
                "POST",
                "/v1/x",
                form={"note": "n"},
                files={"file": ("a.bin", b"data")},
                request_options=options,
            )
        )
        body = api.last.content
        assert body.count(b'name="file"') == 1
        assert b"a.bin" not in body
        assert b'name="note"' not in body

    @ASYNC
    async def test_upload_without_its_last_file_is_still_multipart(
        self, monkeypatch, is_async
    ):
        api = API(monkeypatch, httpx.Response(200, json=VOICE))
        options = {"additional_body_parameters": {"cover_image": None}}
        await _run(
            _client(is_async).voices.update(
                "v1", title="T", cover_image=b"img", request_options=options
            )
        )
        boundary = api.last.headers["content-type"].split("boundary=")[1]
        assert boundary.encode() in api.last.content
        assert b'name="title"' in api.last.content
        assert b'name="cover_image"' not in api.last.content
