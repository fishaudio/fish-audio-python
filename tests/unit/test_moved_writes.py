"""The voice writes and ``asr.transcribe``, which now go through ``send()``.
Each sends on the wire what it sent through ``request()`` in release 1.14.0
(``writes_before_move``), raises what it raised, and is never sent again."""

from __future__ import annotations

import inspect
import io
import warnings
from typing import TYPE_CHECKING, Any, Callable, Optional

import httpx
import ormsgpack
import pytest

from fishaudio import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AsyncFishAudio,
    FishAudio,
    RequestOptions,
)
from fishaudio.resources.asr import _asr_field

from . import writes_before_move as before
from .test_moved_calls import VOICE

if TYPE_CHECKING:
    import pathlib

ASR = {"text": "hi", "duration": 1.0, "segments": []}

Answer = Callable[[httpx.Request], httpx.Response]


def _ok(request: httpx.Request) -> httpx.Response:
    if request.url.path.endswith("/v1/asr"):
        return httpx.Response(200, json=ASR, headers={"x-fish-trace-id": "t-asr"})
    if request.method == "POST":
        return httpx.Response(200, json=VOICE)
    return httpx.Response(200)


def _clients(answer: Answer) -> tuple[list[httpx.Request], FishAudio, AsyncFishAudio]:
    sent: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        request.read()
        sent.append(request)
        return answer(request)

    transport = httpx.MockTransport(record)
    sync = FishAudio(
        api_key="k",
        httpx_client=httpx.Client(transport=transport, base_url="https://x/base"),
    )
    a = AsyncFishAudio(
        api_key="k",
        httpx_client=httpx.AsyncClient(transport=transport, base_url="https://x/base"),
    )
    return sent, sync, a


def _parts(content_type: str, body: bytes) -> list[tuple[Any, ...]]:
    """A multipart body as its parts in order: each part's headers (the
    boundary left out) and payload."""
    boundary = content_type.split("boundary=", 1)[1].encode()
    chunks = body.split(b"--" + boundary)
    assert chunks[0] == b"" and chunks[-1] == b"--\r\n", body
    parts = []
    for chunk in chunks[1:-1]:
        assert chunk.startswith(b"\r\n") and chunk.endswith(b"\r\n")
        head, payload = chunk[2:-2].split(b"\r\n\r\n", 1)
        parts.append((tuple(head.split(b"\r\n")), payload))
    return parts


def _wire(request: httpx.Request) -> tuple[Any, ...]:
    """What reaches the API: method, URL, every header, the body, and the
    timeout. A multipart body is compared by its parts, since each request
    has its own boundary; a MessagePack body byte for byte and decoded."""
    headers = dict(request.headers.multi_items())
    content_type = headers.get("content-type", "")
    body: Any = request.content
    if content_type.startswith("multipart/form-data"):
        body = ("multipart", _parts(content_type, request.content))
        headers["content-type"] = "multipart/form-data; boundary=*"
    elif content_type == "application/msgpack":
        body = ("msgpack", request.content, ormsgpack.unpackb(request.content))
    assert len(request.headers.multi_items()) == len(headers), "a repeated header"
    return (
        request.method,
        str(request.url),
        sorted(headers.items()),
        body,
        request.extensions.get("timeout"),
    )


def _file(name: str, content: bytes) -> Callable[[], io.BytesIO]:
    def make() -> io.BytesIO:
        f = io.BytesIO(content)
        f.name = f"/some/dir/{name}"
        return f

    return make


# Arguments of a call, as functions: a file object is read by the call, so
# each call gets a new one.
CREATE = {
    "two voices, texts, tags, cover": lambda: {
        "title": "T",
        "voices": [b"\x00voice-1", b"voice-2\xff"],
        "description": "d",
        "texts": ["one", "two"],
        "tags": ["a", "b c"],
        "cover_image": b"\x89PNG",
        "visibility": "public",
        "train_mode": "fast",
        "enhance_audio_quality": False,
    },
    "one voice": lambda: {"title": "T", "voices": [b"v"]},
    "no voice": lambda: {"title": "T", "voices": []},
    "None and empty lists": lambda: {
        "title": "T",
        "voices": [b"v"],
        "description": None,
        "texts": [],
        "tags": None,
        "cover_image": None,
    },
    "file objects": lambda: {
        "title": "T",
        "voices": [_file("a.wav", b"A")(), _file("b.mp3", b"B")()],
        "cover_image": _file("c.png", b"C")(),
    },
    "named tuples": lambda: {
        "title": "T",
        "voices": [("a.wav", b"A", "audio/wav"), ("b.wav", b"B")],
    },
}
UPDATE = {
    "fields": lambda: {
        "title": "T",
        "description": "d e",
        "visibility": "unlist",
        "tags": ["a", "b"],
    },
    "cover image": lambda: {"title": "T", "cover_image": b"\x89PNG", "tags": ["a"]},
    "nothing": dict,
    "empty tags": lambda: {"tags": []},
}
TRANSCRIBE = {
    "audio only": lambda: {"audio": b"\x00audio"},
    "every field": lambda: {
        "audio": b"audio",
        "language": "en",
        "include_timestamps": False,
        "model": "transcribe-2-pro",
        "tag_audio_events": False,
        "diarize": "auto",
        "num_speakers": 2,
        "text_format": "spoken",
        "verbatim": False,
        "keyterms": ["Fish Audio", "s2"],
    },
    "speaker bounds": lambda: {
        "audio": b"audio",
        "language": None,
        "min_speakers": 1,
        "max_speakers": 3,
        "model": "transcribe-1-pro",
    },
}

ID = "v/1 x"

OPTIONS: dict[str, Callable[[], Any]] = {
    "none": lambda: None,
    "options": lambda: RequestOptions(
        timeout=7.5,
        max_retries=4,
        additional_headers={"X-Extra": "1", "model": "s1", "Content-Type": "x/y"},
        additional_query_params={"q": "1", "gone": None},
        additional_body_params={"title": "caller", "extra": 1, "tags": ["z"]},
    ),
    "ElevenLabs names": lambda: RequestOptions(
        timeout_in_seconds=9,
        additional_query_parameters={"q": "2"},
        additional_body_parameters={"cover_image": "field", "voices": "v"},
    ),
    "dict": lambda: {
        "timeout_in_seconds": 3,
        "additional_headers": {"user-agent": "mine/1"},
        "additional_body_parameters": {"description": None, "other": "o"},
    },
}
ASR_OPTIONS: dict[str, Callable[[], Any]] = {
    **OPTIONS,
    "MessagePack fields": lambda: RequestOptions(
        additional_headers={"Model": "transcribe-2-pro"},
        additional_body_params={
            "language": "fr",
            "audio": bytearray(b"other"),
            "keyterms": ["k"],
            "file": io.BytesIO(b"bin"),
        },
    ),
    "a field MessagePack cannot send": lambda: {
        "additional_body_params": {"x": object()}
    },
    "dict, MessagePack": lambda: {
        "additional_body_parameters": {"ignore_timestamps": True, "x": {"a": [1]}}
    },
}

# name: (new call, old call, cases, options)
CALLS: dict[str, tuple[Any, Any, Any, Any, dict, dict]] = {
    "voices.create": (
        lambda c, o, kw: c.voices.create(**kw, request_options=o),
        before.create,
        before.acreate,
        lambda w: (w,),
        CREATE,
        OPTIONS,
    ),
    "voices.update": (
        lambda c, o, kw: c.voices.update(ID, **kw, request_options=o),
        before.update,
        before.aupdate,
        lambda w: (w, ID),
        UPDATE,
        OPTIONS,
    ),
    "voices.delete": (
        lambda c, o, kw: c.voices.delete(ID, **kw, request_options=o),
        before.delete,
        before.adelete,
        lambda w: (w, ID),
        {"id": dict},
        OPTIONS,
    ),
    "asr.transcribe": (
        lambda c, o, kw: c.asr.transcribe(**kw, request_options=o),
        before.transcribe,
        before.atranscribe,
        lambda w: (w,),
        TRANSCRIBE,
        ASR_OPTIONS,
    ),
}

CASES = [
    (call, case, option)
    for call, (*_, cases, options) in CALLS.items()
    for case in cases
    for option in options
]


async def _old(call: str, wrapper: Any, options: Any, kwargs: dict, sync: bool) -> Any:
    _, old, aold, args, _, _ = CALLS[call]
    if sync:
        return old(*args(wrapper), **kwargs, request_options=options)
    return await aold(*args(wrapper), **kwargs, request_options=options)


async def _new(call: str, client: Any, options: Any, kwargs: dict) -> Any:
    result = CALLS[call][0](client, options, kwargs)
    return await result if hasattr(result, "__await__") else result


async def _call(call: str, run: str, client: Any, options: Any, kwargs: dict) -> Any:
    """The call as it is now (``run="new"``) or as it was before the move."""
    if run == "new":
        return await _new(call, client, options, kwargs)
    sync = isinstance(client, FishAudio)
    return await _old(call, client._client_wrapper, options, kwargs, sync)


async def _try(call: str, run: str, client: Any, options: Any, kwargs: dict) -> Any:
    """What the call returned, or the class and text of what it raised."""
    try:
        result = await _call(call, run, client, options, kwargs)
    except Exception as e:  # noqa: BLE001 - compared, not handled
        return ("raised", type(e), str(e))
    # The response headers of a result are not part of its equality.
    headers = getattr(result, "headers", None)
    return ("returned", result, dict(headers) if headers is not None else None)


def _outcome(run: Callable[[], Any]) -> Any:
    """What a call returned, or the class and text of what it raised."""
    try:
        return ("returned", run())
    except Exception as e:  # noqa: BLE001 - compared, not handled
        return ("raised", type(e), str(e))


@pytest.mark.filterwarnings("ignore::FutureWarning")
@pytest.mark.parametrize(("call", "case", "option"), CASES)
async def test_a_moved_write_sends_what_it_sent_before(
    call: str, case: str, option: str
) -> None:
    cases, options = CALLS[call][4], CALLS[call][5]
    sent, sync, a = _clients(_ok)
    for client in (sync, a):
        results = [
            await _try(call, run, client, options[option](), cases[case]())
            for run in ("old", "new")
        ]
        assert results[0] == results[1]
    assert len(sent) in (0, 4), "both sent, or neither"
    if sent:
        assert _wire(sent[0]) == _wire(sent[1])
        assert _wire(sent[2]) == _wire(sent[3])
        assert _wire(sent[0]) == _wire(sent[2])


async def test_the_comparison_sees_each_part_of_a_form() -> None:
    sent, sync, _ = _clients(_ok)
    sync.voices.create(title="T", voices=[b"1", b"2"])
    sync.voices.create(title="T", voices=[b"2", b"1"])
    sync.voices.create(title="T", voices=[b"1"])
    assert _wire(sent[0]) != _wire(sent[1])
    assert _wire(sent[0]) != _wire(sent[2])
    parts = _wire(sent[0])[3][1]
    names = [p[0][0] for p in parts]
    assert (
        names.count(b'Content-Disposition: form-data; name="voices"; filename="upload"')
        == 2
    )


@pytest.mark.parametrize("call", CALLS)
async def test_a_moved_write_names_its_operation_in_errors(call: str) -> None:
    """A body that is not the API's answer raises as before, also for a 2xx
    with no JSON; an update or a delete takes any 2xx without a body."""
    for status, content in [
        (200, b"<html>sign in</html>"),
        (200, b""),
        (204, b""),
        (202, b'{"ok": true}'),
        (201, b"[1]"),
    ]:
        _, sync, a = _clients(
            lambda _, s=status, c=content: httpx.Response(s, content=c)
        )
        kw = next(iter(CALLS[call][4].values()))
        for client in (sync, a):
            old = await _try(call, "old", client, None, kw())
            new = await _try(call, "new", client, None, kw())
            assert old == new, (status, content)


STATUSES = [400, 401, 402, 403, 404, 409, 410, 422, 425, 429, 500, 502, 503]


@pytest.mark.filterwarnings("ignore::FutureWarning")
@pytest.mark.parametrize("status", STATUSES)
@pytest.mark.parametrize("call", CALLS)
async def test_a_moved_write_raises_what_it_raised(call: str, status: int) -> None:
    failure = httpx.Response(
        status,
        headers={"x-fish-trace-id": "t-1", "Retry-After": "0"},
        json={"detail": "no", "reason": "r", "retry_after": 1},
    )
    sent, sync, a = _clients(
        lambda _: httpx.Response(
            failure.status_code, headers=failure.headers, content=failure.content
        )
    )
    kw = next(iter(CALLS[call][4].values()))
    for client in (sync, a):
        errors = []
        for run in ("old", "new"):
            with pytest.raises(APIError) as caught:
                await _call(call, run, client, None, kw())
            errors.append(caught.value)
        old, new = errors
        assert type(new) is type(old)
        assert (str(new), new.status, new.body, new.trace_id, new.retry_after) == (
            str(old),
            old.status,
            old.body,
            old.trace_id,
            old.retry_after,
        )
        assert dict(new.headers) == dict(old.headers)
    assert len(sent) == 4, "each sent once"


FAILURES = [
    httpx.Response(503, headers={"Retry-After": "0"}),
    httpx.Response(500),
    httpx.Response(502),
    httpx.Response(429, headers={"Retry-After": "0"}),
    httpx.Response(408),
    httpx.ReadError("Server disconnected"),
    httpx.RemoteProtocolError("Server disconnected without sending a response."),
    httpx.ReadTimeout("timed out"),
    httpx.ConnectError("refused"),
]


@pytest.mark.filterwarnings("ignore::FutureWarning")
@pytest.mark.parametrize("max_retries", [None, 0, 5])
@pytest.mark.parametrize(
    "failure",
    FAILURES,
    ids=[getattr(f, "status_code", None) or type(f).__name__ for f in FAILURES],
)
@pytest.mark.parametrize("call", CALLS)
async def test_a_moved_write_is_never_sent_again(
    call: str, failure: Any, max_retries: Optional[int]
) -> None:
    def answer(_: httpx.Request) -> httpx.Response:
        if isinstance(failure, Exception):
            raise failure
        return httpx.Response(failure.status_code, headers=failure.headers)

    kw = next(iter(CALLS[call][4].values()))
    for make in ("sync", "async"):
        sent, sync, a = _clients(answer)
        client = sync if make == "sync" else a
        with pytest.raises((APIError, APIConnectionError)):
            await _new(call, client, RequestOptions(max_retries=max_retries), kw())
        assert len(sent) == 1


# Every httpx error raised for an attempt that got no response, and whether
# the request may have reached the API.
REACHED = {
    httpx.ReadError: True,
    httpx.WriteError: True,
    httpx.CloseError: True,
    httpx.RemoteProtocolError: True,
    httpx.ReadTimeout: True,
    httpx.WriteTimeout: True,
    httpx.ConnectError: False,
    httpx.ConnectTimeout: False,
    httpx.PoolTimeout: False,
    httpx.ProxyError: False,
    httpx.UnsupportedProtocol: False,
    httpx.LocalProtocolError: False,
}


def test_every_transport_error_is_classified() -> None:
    """Each class of httpx's own that a failed attempt raises, the most
    specific ones (the SDK's catchable copies left out)."""
    kinds = {
        kind
        for kind in vars(httpx).values()
        if isinstance(kind, type) and issubclass(kind, httpx.TransportError)
    }
    leaves = {
        k for k in kinds if not any(o is not k and issubclass(o, k) for o in kinds)
    }
    assert leaves == set(REACHED)


@pytest.mark.filterwarnings("ignore::FutureWarning")
@pytest.mark.parametrize(
    ("failure", "error", "note"),
    [
        (
            kind("Server disconnected."),
            APITimeoutError
            if issubclass(kind, httpx.TimeoutException)
            else APIConnectionError,
            reached,
        )
        for kind, reached in REACHED.items()
    ],
    ids=[kind.__name__ for kind in REACHED],
)
@pytest.mark.parametrize("call", CALLS)
async def test_a_moved_write_says_it_may_have_been_processed(
    call: str, failure: Exception, error: type, note: bool
) -> None:
    """The one change of the move: a write whose request may have reached the
    API says so; one that never left (refused, no connection in time) does
    not. Same class, same cause and the same text before the note."""

    def answer(_: httpx.Request) -> httpx.Response:
        raise failure

    advice = " The API may have processed the request: check before you send it again."
    kw = next(iter(CALLS[call][4].values()))
    sent, sync, a = _clients(answer)
    for client in (sync, a):
        raised = []
        for run in ("old", "new"):
            with pytest.raises(error) as caught:
                await _call(call, run, client, None, kw())
            raised.append(caught.value)
        old, new = raised
        assert type(new) is type(old)
        assert type(new.__cause__) is type(old.__cause__)
        assert isinstance(new, type(failure))  # still catchable as before
        expected = str(old).rstrip(".") + "." + advice if note else str(old)
        assert str(new) == expected
        assert ".." not in str(new)
    assert len(sent) == 4


def test_a_path_is_not_taken_as_a_voice_file(tmp_path: pathlib.Path) -> None:
    """As before the move, a voice file is bytes, a file object or a tuple;
    a Path is not read (that would be a new feature, not a move)."""
    path = tmp_path / "v.wav"
    path.write_bytes(b"RIFF")
    sent, sync, _ = _clients(_ok)
    old = _outcome(
        lambda: before.create(sync._client_wrapper, title="T", voices=[path])
    )
    new = _outcome(lambda: sync.voices.create(title="T", voices=[path]))  # type: ignore[list-item]
    assert old[:2] == new[:2]
    assert len(sent) == 0


@pytest.mark.parametrize(
    "bodies",
    [
        {"body": {"a": 1}, "msgpack": {"a": 1}},
        {"form": {"a": 1}, "msgpack": {"a": 1}},
        {"parts": [("f", b"x")], "msgpack": {"a": 1}},
        {"body": {"a": 1}, "parts": [("f", b"x")]},
    ],
)
def test_a_request_has_one_body(bodies: dict) -> None:
    sent, sync, _ = _clients(_ok)
    with pytest.raises(TypeError, match="one body"):
        sync._client_wrapper.send("POST", "/w", **bodies)
    assert sent == []


@pytest.mark.parametrize("call", CALLS)
async def test_an_unknown_keyword_is_refused_as_before(call: str) -> None:
    sent, sync, a = _clients(_ok)
    kw = {**next(iter(CALLS[call][4].values()))(), "typo": True}
    if call == "asr.transcribe":
        kw["model"] = "transcribe-2-pro"
    for client in (sync, a):
        old = await _try(call, "old", client, None, dict(kw))
        new = await _try(call, "new", client, None, dict(kw))
        assert old[:2] == new[:2] == ("raised", TypeError)
    assert sent == []


@pytest.mark.parametrize("model", [None, "", "transcribe-1"])
async def test_a_model_warning_made_an_error_stops_the_call_as_before(
    model: Optional[str],
) -> None:
    sent, sync, a = _clients(_ok)
    for client in (sync, a):
        outcomes = []
        for run in ("old", "new"):
            with warnings.catch_warnings():
                warnings.simplefilter("error", FutureWarning)
                kw = {"audio": b"a", "model": model}
                outcomes.append(await _try("asr.transcribe", run, client, None, kw))
        assert outcomes[0] == outcomes[1]
        assert outcomes[0][:2] == ("raised", FutureWarning)
    assert sent == []


async def test_an_operation_header_has_one_value_per_name() -> None:
    sent, sync, a = _clients(_ok)
    headers = {"content-type": "application/x-msgpack", "MODEL": "m", "Model": "n"}
    sync._client_wrapper.send("POST", "/v1/asr", msgpack={}, headers=headers)
    await a._client_wrapper.send("POST", "/v1/asr", msgpack={}, headers=headers)
    for request in sent:
        assert request.headers.get_list("content-type") == ["application/x-msgpack"]
        assert request.headers.get_list("model") == ["n"]


@pytest.mark.filterwarnings("ignore::FutureWarning")
async def test_a_transcription_keeps_the_response_headers() -> None:
    _, sync, a = _clients(_ok)
    for client in (sync, a):
        outcome = await _try("asr.transcribe", "new", client, None, {"audio": b"a"})
        assert outcome[2]["x-fish-trace-id"] == "t-asr"


async def test_the_model_warning_points_at_the_callers_line() -> None:
    _, sync, a = _clients(_ok)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        line = inspect.currentframe().f_lineno + 1  # type: ignore[union-attr]
        sync.asr.transcribe(audio=b"a")
        await a.asr.transcribe(audio=b"a", model="transcribe-1")
    places = [(w.filename, w.lineno) for w in caught]
    assert places[:2] == [(__file__, line), (__file__, line + 1)]


@pytest.mark.parametrize("retry", ["read", "idempotency"])
async def test_a_messagepack_body_is_packed_once(retry: str) -> None:
    """Every attempt sends the same bytes; a file among the additional body
    fields is read once."""
    answers: list[Any] = []
    sent, sync, a = _clients(lambda _: answers.pop(0))
    for wrapper in (sync._client_wrapper, a._client_wrapper):
        answers[:] = [
            httpx.Response(503, headers={"Retry-After": "0"}),
            httpx.Response(200),
        ]
        options = RequestOptions(additional_body_params={"audio": io.BytesIO(b"real")})
        result = wrapper.send(
            "POST",
            "/v1/asr",
            msgpack={"audio": b"orig", "n": 1},
            msgpack_field=_asr_field,
            retry=retry,
            request_options=options,
        )
        if hasattr(result, "__await__"):
            await result
    assert len(sent) == 4
    bodies = {request.content for request in sent}
    assert len(bodies) == 1
    assert ormsgpack.unpackb(bodies.pop()) == {"audio": b"real", "n": 1}


@pytest.mark.parametrize(
    "files", [[("source", "README.md")], [("source", b"raw")], (("s", b"x"),)]
)
async def test_client_request_takes_files_only_by_field(files: Any) -> None:
    sent, sync, a = _clients(_ok)
    with pytest.raises(TypeError, match="files takes a mapping"):
        sync.request("POST", "/v1/x", files=files)
    with pytest.raises(TypeError, match="files takes a mapping"):
        await a.request("POST", "/v1/x", files=files)
    assert sent == []
