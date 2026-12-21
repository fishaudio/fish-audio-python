"""``tts.stream``, ``tts.convert``, ``tts.stream_with_timestamps`` and
``tts.convert_with_timestamps``, which now go through ``send(stream=True)``.
Each sends on the wire what it sent through ``request()`` in release 1.14.1
(``tts_before_move``), hands the caller the same chunks, events and errors,
closes its response as before, and is never sent again. The differences,
each asserted on its own:

- a connection that breaks or times out after the request left says that
  the API may have processed it, as a voice write or ``asr.transcribe`` does;
- the timestamps calls refuse a 2xx that is not ``text/event-stream`` with an
  ``APIError``, where they returned no audio as success;
- the timestamps calls raise ``TTSStreamError`` (kind "incomplete") when the
  body ends in the middle of an event, where they returned the audio before
  it as success;
- an error inside a timestamps stream is a ``TTSStreamError`` with a
  ``kind``, a subclass of the ``FishAudioError`` raised before, with the same
  message and trace id."""

from __future__ import annotations

import base64
import contextlib
import gc
import inspect
import json
import socket
import threading
import time
import warnings
from typing import Any, Callable, Optional

import anyio
import httpx
import ormsgpack
import pytest

from fishaudio import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AsyncFishAudio,
    FishAudio,
    FishAudioError,
    ReferenceAudio,
    RequestOptions,
    TTSConfig,
    TTSStreamError,
)
from fishaudio.types import Prosody

from . import tts_before_move as before
from .test_moved_writes import REACHED, _wire

NOTE = (
    " The API may have generated the audio; sending "
    "it again is safe, but may bill it twice."
)

# --- the server ---


class Body(httpx.SyncByteStream, httpx.AsyncByteStream):
    """A response body, sync or async: each item is sent as one chunk, an
    exception is raised where it stands. Records how far it was read and
    whether it was closed."""

    def __init__(self, items: list[Any]) -> None:
        self.items = items
        self.produced = 0
        self.closed = False

    def __iter__(self):
        for item in self.items:
            if isinstance(item, BaseException):
                raise item
            self.produced += 1
            yield item

    async def __aiter__(self):
        for item in self.items:
            if isinstance(item, BaseException):
                raise item
            self.produced += 1
            yield item

    def close(self) -> None:
        self.closed = True

    async def aclose(self) -> None:
        self.closed = True


def _payload(audio: bytes, *, seq: int = 0, alignment: Any = None) -> dict:
    return {
        "audio_base64": base64.b64encode(audio).decode(),
        "content": "Hello world.",
        "alignment": alignment,
        "chunk_seq": seq,
        "chunk_audio_offset_sec": 0.0,
    }


def _sse(payload: Any, event: str = "message") -> bytes:
    data = payload if isinstance(payload, str) else json.dumps(payload)
    return f"event: {event}\r\ndata: {data}\r\n\r\n".encode()


_ALIGNED = {
    "segments": [{"text": "Hello", "start": 0.0, "end": 0.5}],
    "audio_duration": 0.6,
}
_EVENTS = (
    _sse(_payload(b"aa"))
    + b": keep-alive\n\n"
    + _sse(_payload(b"bb", alignment=_ALIGNED))
)
# The events cut at arbitrary places, an empty chunk among them.
SSE_CHUNKS = [_EVENTS[:7], b"", _EVENTS[7:60], _EVENTS[60:61], _EVENTS[61:]]
AUDIO_CHUNKS = [b"\x00a", b"", b"bc", b"\xff" * 3]
TRACE = {"x-fish-trace-id": "t-tts", "x-other": "o"}


def _is_timestamps(request: httpx.Request) -> bool:
    return request.url.path.endswith("/with-timestamp")


def _sse_type(request: httpx.Request) -> dict[str, str]:
    """The content type of an event stream, on the answer of a timestamps
    request: since this release the SDK refuses a 2xx without it."""
    return {"content-type": "text/event-stream"} if _is_timestamps(request) else {}


# A scenario answers each request with a new response.
Scenario = Callable[[httpx.Request], httpx.Response]


def _streamed(audio: list[Any], sse: list[Any]) -> Scenario:
    def answer(request: httpx.Request) -> httpx.Response:
        if _is_timestamps(request):
            headers = {**TRACE, "content-type": "text/event-stream"}
            return httpx.Response(200, headers=headers, stream=Body(list(sse)))
        headers = {**TRACE, "content-type": "audio/mpeg"}
        return httpx.Response(200, headers=headers, stream=Body(list(audio)))

    return answer


def _body(status: int, content: bytes, content_type: str) -> Scenario:
    return lambda _: httpx.Response(
        status,
        headers={**TRACE, "content-type": content_type},
        stream=Body([content]),
    )


SCENARIOS: dict[str, Scenario] = {
    "audio and events in chunks": _streamed(AUDIO_CHUNKS, SSE_CHUNKS),
    "empty body": _streamed([], []),
    "a 2xx that is not JSON": _body(200, b"<html>sign in</html>", "text/html"),
    "a 202 with JSON": _body(202, b'{"ok": true}', "application/json"),
    "an event of an error": _streamed(
        [b"a"], [_sse(_payload(b"aa")), _sse("model overloaded", "error")]
    ),
    "an event that is not JSON": _streamed([b"a"], [_sse("not json")]),
    "an event without audio": _streamed([b"a"], [_sse({"content": "x"})]),
}

# --- the calls ---

CALLS: dict[str, tuple[Callable, Callable, Callable, bool]] = {
    # name: (new call, old sync, old async, returns a stream)
    "tts.stream": (
        lambda c, kw: c.tts.stream(**kw),
        before.stream,
        before.astream,
        True,
    ),
    "tts.convert": (
        lambda c, kw: c.tts.convert(**kw),
        before.convert,
        before.aconvert,
        False,
    ),
    "tts.stream_with_timestamps": (
        lambda c, kw: c.tts.stream_with_timestamps(**kw),
        before.stream_with_timestamps,
        before.astream_with_timestamps,
        True,
    ),
    "tts.convert_with_timestamps": (
        lambda c, kw: c.tts.convert_with_timestamps(**kw),
        before.convert_with_timestamps,
        before.aconvert_with_timestamps,
        False,
    ),
}

ARGS: dict[str, Callable[[], dict]] = {
    "text only": lambda: {"text": "Hello"},
    "every argument": lambda: {
        "text": "Hola, ¿qué tal? 你好",
        "reference_id": "r/1 x",
        "references": [ReferenceAudio(audio=b"\x00\xffwav", text="sample")],
        "format": "wav",
        "latency": "low",
        "speed": 1.25,
        "language": "es-MX",
        "config": TTSConfig(
            format="opus",
            sample_rate=48000,
            opus_bitrate=32,
            normalize=False,
            chunk_length=150,
            prosody=Prosody(speed=0.8, volume=3.0),
            top_p=0.5,
            temperature=0.3,
            max_new_tokens=512,
            repetition_penalty=1.1,
            min_chunk_length=20,
            condition_on_previous_chunks=False,
            early_stop_threshold=0.5,
            reference_id="config-voice",
            language="fr",
        ),
        "model": "s2-pro",
    },
    "config only": lambda: {
        "text": "x",
        "config": TTSConfig(
            format="pcm",
            mp3_bitrate=64,
            latency="normal",
            references=[ReferenceAudio(audio=b"r", text="t")],
            prosody=Prosody(speed=1.5),
        ),
    },
    "an unknown model": lambda: {"text": "x", "model": "my-own-model"},
    "a deprecated model": lambda: {"text": "x", "model": "s1"},
}

OPTIONS: dict[str, Callable[[], Any]] = {
    "none": lambda: None,
    "options": lambda: RequestOptions(
        timeout=7.5,
        max_retries=4,
        additional_headers={
            "X-Extra": "1",
            "model": "s1",
            "Content-Type": "x/y",
            "Accept": "a/b",
        },
        additional_query_params={"q": "1", "gone": None},
        additional_body_params={
            "text": "caller",
            "extra": 1,
            "references": [{"audio": b"ref", "text": "t"}],
            "prosody": Prosody(speed=2.0),
        },
    ),
    "ElevenLabs names": lambda: RequestOptions(
        timeout_in_seconds=9,
        additional_query_parameters={"q": "2"},
        additional_body_parameters={"format": "pcm", "latency": None},
    ),
    "dict": lambda: {
        "timeout_in_seconds": 3,
        "max_retries": 0,
        "additional_headers": {"user-agent": "mine/1", "Model": "s2-pro"},
        "additional_body_parameters": {"normalize": True, "x": {"a": [1]}},
    },
    "dict, ElevenLabs query name": lambda: {
        "timeout": 4.5,
        "additional_query_parameters": {"page": 2},
    },
    "a field MessagePack cannot send": lambda: {
        "additional_body_params": {"x": object()}
    },
    "references that are not references": lambda: {
        "additional_body_params": {"references": "nope"}
    },
}


def _clients(answer: Scenario) -> tuple[list[httpx.Request], FishAudio, AsyncFishAudio]:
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


def _error(e: BaseException) -> tuple[Any, ...]:
    """What a caller can see of an error."""
    seen: tuple[Any, ...] = (type(e), str(e), getattr(e, "trace_id", None))
    if isinstance(e, APIError):
        seen += (e.status, e.body, e.retry_after, dict(e.headers))
    return (*seen, type(e.__cause__))


async def _start(call: str, run: str, client: Any, kwargs: dict) -> Any:
    """The call as it is now (``run="new"``) or as it was before the move."""
    new, old, aold, _ = CALLS[call]
    if run == "new":
        result = new(client, kwargs)
        return await result if inspect.isawaitable(result) else result
    if isinstance(client, FishAudio):
        return old(client._client_wrapper, **kwargs)
    return await aold(client._client_wrapper, **kwargs)


async def _read(stream: Any) -> tuple[list[Any], Optional[tuple]]:
    """The items of a stream one by one, as the caller gets them, and what
    ended it with an error; the stream is closed after."""
    items: list[Any] = []
    try:
        if hasattr(stream, "__aiter__"):
            async for item in stream:
                items.append(item)
        else:
            for item in stream:
                items.append(item)  # noqa: PERF402 - one at a time, as a caller reads
    except Exception as e:  # noqa: BLE001 - compared, not handled
        return items, _error(e)
    finally:
        closing = getattr(stream, "aclose", None) or stream.close
        result = closing()
        if inspect.isawaitable(result):
            await result
    return items, None


async def _outcome(call: str, run: str, client: Any, kwargs: dict) -> Any:
    """Everything the caller sees: what the call raised, or the items it
    streamed and the error that ended them, or the value it returned, with
    the response headers."""
    try:
        result = await _start(call, run, client, kwargs)
    except Exception as e:  # noqa: BLE001 - compared, not handled
        return ("raised", _error(e))
    if CALLS[call][3]:
        items, error = await _read(result)
        return ("streamed", items, error, dict(result.headers))
    headers = getattr(result, "headers", None)
    return ("returned", result, dict(headers) if headers is not None else None)


def _note(outcome: Any) -> Any:
    """``outcome`` with the note that the API may have processed the
    request added to the message of its connection error."""
    kind, *rest = outcome
    error = rest[1] if kind == "streamed" else rest[0]
    if error is None or not issubclass(error[0], APIConnectionError):
        return outcome
    noted = (error[0], str(error[1]).rstrip(".") + "." + NOTE, *error[2:])
    if kind == "streamed":
        return (kind, rest[0], noted, rest[2])
    return (kind, noted)


# --- the wire, the chunks, the events, the values ---


@pytest.mark.filterwarnings("ignore::FutureWarning")
@pytest.mark.parametrize("option", OPTIONS)
@pytest.mark.parametrize("case", ARGS)
@pytest.mark.parametrize("call", CALLS)
async def test_a_moved_tts_call_sends_and_hands_out_what_it_did(
    call: str, case: str, option: str
) -> None:
    sent, sync, a = _clients(SCENARIOS["audio and events in chunks"])
    for client in (sync, a):
        old, new = [
            await _outcome(
                call,
                run,
                client,
                {**ARGS[case](), "request_options": OPTIONS[option]()},
            )
            for run in ("old", "new")
        ]
        assert old == new
    assert len(sent) in (0, 4), "both sent, or neither"
    if sent:
        assert _wire(sent[0]) == _wire(sent[1])
        assert _wire(sent[2]) == _wire(sent[3])
        assert _wire(sent[0]) == _wire(sent[2])
        assert sent[1].headers["content-type"] == "application/msgpack"


_TIMESTAMPS = [call for call in CALLS if "timestamps" in call]
# Answers the timestamps calls now refuse; see the test after this one.
_NOT_EVENTS = ("a 2xx that is not JSON", "a 202 with JSON")


def _as_before(outcome: Any) -> Any:
    """``outcome`` with a ``TTSStreamError`` seen as the ``FishAudioError``
    the calls raised before; ``test_an_error_in_a_timestamps_stream_has_a_kind``
    asserts the new class."""

    def old_class(error: Any) -> Any:
        if error is not None and error[0] is TTSStreamError:
            return (FishAudioError, *error[1:])
        return error

    if outcome[0] == "streamed":
        return (outcome[0], outcome[1], old_class(outcome[2]), outcome[3])
    if outcome[0] == "raised":
        return ("raised", old_class(outcome[1]))
    return outcome


@pytest.mark.parametrize(
    ("call", "scenario"),
    [
        (call, scenario)
        for call in CALLS
        for scenario in SCENARIOS
        if not (call in _TIMESTAMPS and scenario in _NOT_EVENTS)
    ],
)
async def test_a_moved_tts_call_reads_each_answer_as_before(
    call: str, scenario: str
) -> None:
    """Audio chunks, events cut anywhere, an empty body, a 2xx that is not
    audio or not events, and the events the SDK refuses."""
    _, sync, a = _clients(SCENARIOS[scenario])
    for client in (sync, a):
        old = await _outcome(call, "old", client, {"text": "x"})
        new = await _outcome(call, "new", client, {"text": "x"})
        assert old == _as_before(new)


_KINDS = {
    "an event of an error": "server_error",
    "an event that is not JSON": "malformed_event",
    "an event without audio": "malformed_event",
}


@pytest.mark.parametrize("scenario", _KINDS)
@pytest.mark.parametrize("call", _TIMESTAMPS)
async def test_an_error_in_a_timestamps_stream_has_a_kind(
    call: str, scenario: str
) -> None:
    _, sync, a = _clients(SCENARIOS[scenario])
    for client in (sync, a):
        with pytest.raises(TTSStreamError) as error:
            result = await _start(call, "new", client, {"text": "x"})
            if CALLS[call][3]:
                await _read_raising(result)
        assert error.value.kind == _KINDS[scenario]
        assert error.value.trace_id == "t-tts"


async def _read_raising(stream: Any) -> None:
    if hasattr(stream, "__aiter__"):
        async with stream:
            async for _ in stream:
                pass
    else:
        with stream:
            for _ in stream:
                pass


# A 2xx that is not an event stream, with and without a final newline (on
# 1.20.0 the newline decided between an error and empty success), and real
# events without a content type.
_NOT_AN_EVENT_STREAM = {
    "html": (200, b"<html>sign in</html>", "text/html"),
    "html, newline": (200, b"<html>sign in</html>\n", "text/html"),
    "json 202": (202, b'{"ok": true}', "application/json"),
    "json 202, newline": (202, b'{"ok": true}\n', "application/json; charset=utf-8"),
    "events without a content type": (200, _sse(_payload(b"aa")), None),
}


@pytest.mark.parametrize("answer", _NOT_AN_EVENT_STREAM)
@pytest.mark.parametrize("call", _TIMESTAMPS)
async def test_a_timestamps_call_refuses_a_2xx_that_is_not_an_event_stream(
    call: str, answer: str
) -> None:
    """Before: no error, the audio of whatever events the body held. Now:
    ``APIError`` from the call, with the status, the content type, the trace
    id and the start of the body; the response is closed."""
    status, content, content_type = _NOT_AN_EVENT_STREAM[answer]
    bodies: list[Body] = []

    def respond(_: httpx.Request) -> httpx.Response:
        bodies.append(Body([content]))
        headers = {**TRACE, **({"content-type": content_type} if content_type else {})}
        return httpx.Response(status, headers=headers, stream=bodies[-1])

    audio = b"aa" if content_type is None else b""
    what = f"content type {content_type}" if content_type else "no content type"
    _, sync, a = _clients(respond)
    for client in (sync, a):
        old = await _outcome(call, "old", client, {"text": "x"})
        if old[0] == "streamed":
            assert old[2] is None
            assert b"".join(event.audio for event in old[1]) == audio
        else:
            assert old[0] == "returned" and old[1].audio == audio
        new = await _outcome(call, "new", client, {"text": "x"})
        assert new == (
            "raised",
            (
                APIError,
                (
                    f"HTTP {status}: POST /v1/tts/stream/with-timestamp answered "
                    f"{status} with {what}, not an event stream."
                ),
                "t-tts",
                status,
                content.decode(),
                None,
                {**TRACE, **({"content-type": content_type} if content_type else {})},
                type(None),
            ),
        )
        assert bodies[-1].closed


# The body ends in the middle of the third event: inside its data line (no
# final newline), or after that line, before the blank line that ends it.
_LAST = _sse(_payload(b"cc"))
_CUT_OFF = {
    "inside a data line": _EVENTS + _LAST[: len(_LAST) // 2],
    "before the blank line": _EVENTS + _LAST[:-2],
}


@pytest.mark.parametrize("cut", _CUT_OFF)
@pytest.mark.parametrize("call", _TIMESTAMPS)
async def test_a_timestamps_call_raises_when_the_body_ends_inside_an_event(
    call: str, cut: str
) -> None:
    """Before: the audio of the complete events, as success. Now: the same
    events, then ``TTSStreamError`` (kind "incomplete") with the trace id;
    ``convert_with_timestamps`` raises it."""
    _, sync, a = _clients(_streamed([], [_CUT_OFF[cut]]))
    error = (
        TTSStreamError,
        (
            "Text-to-speech stream ended in the middle of an event; "
            "the audio is incomplete."
        ),
        "t-tts",
        type(None),
    )
    for client in (sync, a):
        old = await _outcome(call, "old", client, {"text": "x"})
        new = await _outcome(call, "new", client, {"text": "x"})
        if old[0] == "streamed":
            assert [event.audio for event in old[1]] == [b"aa", b"bb"]
            assert old[2] is None
            assert new == (old[0], old[1], error, old[3])
        else:
            assert old[0] == "returned" and old[1].audio == b"aabb"
            assert new == ("raised", error)


def test_the_comparison_sees_each_chunk() -> None:
    """Chunks joined or split differently are a difference."""
    _, sync, _ = _clients(_streamed([b"ab", b"c"], []))
    _, other, _ = _clients(_streamed([b"a", b"bc"], []))
    assert list(sync.tts.stream(text="x")) != list(other.tts.stream(text="x"))
    assert sync.tts.convert(text="x") == other.tts.convert(text="x")


STATUSES = [400, 401, 402, 403, 404, 409, 410, 413, 422, 429, 500, 502, 503]


@pytest.mark.parametrize("status", STATUSES)
@pytest.mark.parametrize("call", CALLS)
async def test_a_moved_tts_call_raises_a_status_as_before(
    call: str, status: int
) -> None:
    """The error before the body: class, message, status, body, trace id,
    retry_after and headers, raised by the call, not by the first read."""
    content = json.dumps({"detail": "no", "reason": "r", "retry_after": 1}).encode()
    sent, sync, a = _clients(
        lambda _: httpx.Response(
            status,
            headers={**TRACE, "Retry-After": "0", "content-type": "application/json"},
            stream=Body([content[:5], content[5:]]),
        )
    )
    for client in (sync, a):
        old = await _outcome(call, "old", client, {"text": "x"})
        new = await _outcome(call, "new", client, {"text": "x"})
        assert old == new
        assert old[0] == "raised" and issubclass(old[1][0], APIError)
        assert old[1][2] == "t-tts"
    assert len(sent) == 4, "each sent once"


async def test_an_error_status_whose_body_breaks_raises_as_before() -> None:
    _, sync, a = _clients(
        lambda _: httpx.Response(
            503, headers=TRACE, stream=Body([b"{", httpx.ReadError("gone")])
        )
    )
    for call in CALLS:
        for client in (sync, a):
            old = await _outcome(call, "old", client, {"text": "x"})
            assert old == await _outcome(call, "new", client, {"text": "x"})
            assert old[0] == "raised" and old[1][2] == "t-tts"
            assert old[1][3] == 503


# --- connections that break ---

MID_BODY = {
    "connection lost": lambda: httpx.ReadError("Server disconnected"),
    "peer closed": lambda: httpx.RemoteProtocolError(
        "peer closed connection without sending complete message body"
    ),
    "timeout between chunks": lambda: httpx.ReadTimeout("timed out"),
    "timeout without a message": lambda: httpx.ReadTimeout(""),
}


@pytest.mark.parametrize("failure", MID_BODY)
@pytest.mark.parametrize("call", CALLS)
async def test_a_break_in_the_body_raises_as_before_and_says_it_may_have_been_processed(
    call: str, failure: str
) -> None:
    """The chunks and events before the break reach the caller as before,
    then the same class with the trace id and the cause; its message adds
    that the API may have processed the request (the request was answered,
    so it reached the API). The response is closed."""
    bodies: list[Body] = []

    def answer(request: httpx.Request) -> httpx.Response:
        first = _sse(_payload(b"aa")) if _is_timestamps(request) else b"aa"
        bodies.append(Body([first, MID_BODY[failure]()]))
        return httpx.Response(
            200, headers={**TRACE, **_sse_type(request)}, stream=bodies[-1]
        )

    sent, sync, a = _clients(answer)
    for client in (sync, a):
        old = await _outcome(call, "old", client, {"text": "x"})
        new = await _outcome(call, "new", client, {"text": "x"})
        assert new == _note(old)
        assert new != old
        error = new[2] if new[0] == "streamed" else new[1]
        timeout = "timeout" in failure
        assert issubclass(error[0], APITimeoutError) == timeout
        assert issubclass(error[0], APIConnectionError)
        assert error[2] == "t-tts"
        assert str(error[1]).endswith(NOTE) and ".." not in error[1]
    assert len(sent) == 4, "never sent again"
    assert all(body.closed for body in bodies)


@pytest.mark.parametrize(
    ("failure", "reached"),
    [(kind, reached) for kind, reached in REACHED.items()],
    ids=[kind.__name__ for kind in REACHED],
)
@pytest.mark.parametrize("call", CALLS)
async def test_a_failure_before_the_answer_says_it_may_have_been_processed(
    call: str, failure: type, reached: bool
) -> None:
    """As for a voice write: a request that may have reached the API says
    so; one that never left (refused, no connection in time) does not."""

    def answer(_: httpx.Request) -> httpx.Response:
        raise failure("Server disconnected.")

    sent, sync, a = _clients(answer)
    for client in (sync, a):
        old = await _outcome(call, "old", client, {"text": "x"})
        new = await _outcome(call, "new", client, {"text": "x"})
        assert new == (_note(old) if reached else old)
        assert issubclass(new[1][0], failure), "still catchable as before"
    assert len(sent) == 4


FAILURES = {
    "503": lambda: httpx.Response(503, headers={"Retry-After": "0"}),
    "500": lambda: httpx.Response(500),
    "502": lambda: httpx.Response(502),
    "429": lambda: httpx.Response(429, headers={"Retry-After": "0"}),
    "408": lambda: httpx.Response(408),
    "ReadError": lambda: httpx.ReadError("Server disconnected"),
    "RemoteProtocolError": lambda: httpx.RemoteProtocolError("disconnected"),
    "ReadTimeout": lambda: httpx.ReadTimeout("timed out"),
    "ConnectError": lambda: httpx.ConnectError("refused"),
    "break in the body": lambda: httpx.Response(
        200, stream=Body([b"a", httpx.ReadError("gone")])
    ),
}


@pytest.mark.parametrize("max_retries", [None, 0, 5])
@pytest.mark.parametrize("failure", FAILURES)
@pytest.mark.parametrize("call", CALLS)
async def test_a_moved_tts_call_is_never_sent_again(
    call: str, failure: str, max_retries: Optional[int]
) -> None:
    def answer(_: httpx.Request) -> httpx.Response:
        made = FAILURES[failure]()
        if isinstance(made, Exception):
            raise made
        return made

    for make in ("sync", "async"):
        sent, sync, a = _clients(answer)
        client = sync if make == "sync" else a
        options = RequestOptions(max_retries=max_retries)
        outcome = await _outcome(
            call, "new", client, {"text": "x", "request_options": options}
        )
        error = outcome[2] if outcome[0] == "streamed" else outcome[1]
        assert issubclass(error[0], (APIError, APIConnectionError))
        assert len(sent) == 1


# --- closing ---


STREAMS = ["tts.stream", "tts.stream_with_timestamps"]


def _closing_answer(bodies: list[Body], fail: bool) -> Scenario:
    """Two items and one never read; with ``fail`` the second is a broken
    connection (audio) or an event the SDK cannot read (timestamps)."""

    def answer(request: httpx.Request) -> httpx.Response:
        if _is_timestamps(request):
            items: list[Any] = [_sse(_payload(b"aa")), _sse(_payload(b"bb"))]
            if fail:
                items[1] = _sse("not json")
        else:
            items = [b"a", b"b"]
            if fail:
                items[1] = httpx.ReadError("gone")
        bodies.append(Body([*items, _sse(_payload(b"zz"))]))
        return httpx.Response(200, headers=_sse_type(request), stream=bodies[-1])

    return answer


async def _consume_sync(stream: Any, how: str) -> list[Any]:
    seen: list[Any] = []
    if how == "close before reading":
        stream.close()
    elif how == "break":
        for item in stream:
            seen.append(item)
            break
        stream.close()
    elif how == "with block":
        with stream:
            for item in stream:
                seen.append(item)
                break
    else:
        with pytest.raises(FishAudioError):
            for item in stream:
                seen.append(item)  # noqa: PERF402 - one at a time, as a caller reads
    return seen


async def _consume_async(stream: Any, how: str) -> list[Any]:
    seen: list[Any] = []
    if how == "close before reading":
        await stream.aclose()
    elif how == "break":
        async for item in stream:
            seen.append(item)
            break
        await stream.aclose()
    elif how == "with block":
        async with stream:
            async for item in stream:
                seen.append(item)
                break
    else:
        with pytest.raises(FishAudioError):
            async for item in stream:
                seen.append(item)
    return seen


@pytest.mark.parametrize("call", STREAMS)
@pytest.mark.parametrize(
    "how", ["break", "close before reading", "with block", "error"]
)
async def test_the_response_is_closed_as_before(call: str, how: str) -> None:
    """After the first item, before any, by leaving a with block, and when
    the second item is an error: the caller saw what it should, and the body
    is closed and read no further, for the old and the new call alike."""
    expected_seen = 0 if how == "close before reading" else 1
    results = []
    for run in ("old", "new"):
        for make in ("sync", "async"):
            bodies: list[Body] = []
            _, sync, a = _clients(_closing_answer(bodies, how == "error"))
            client = sync if make == "sync" else a
            stream = await _start(call, run, client, {"text": "x"})
            if make == "sync":
                seen = await _consume_sync(stream, how)
            else:
                seen = await _consume_async(stream, how)
            assert len(seen) == expected_seen, (run, make)
            assert bodies[0].closed, (run, make)
            assert bodies[0].produced <= 2, (run, make)
            results.append((make, len(seen), bodies[0].produced))
    assert results[:2] == results[2:]


@pytest.mark.parametrize("call", STREAMS)
async def test_closing_the_iterator_before_the_first_read_releases_the_response(
    call: str,
) -> None:
    """``iter(stream)`` handed to code that closes it unread (for example
    ``contextlib.closing``). 1.14.1 left the response of ``tts.stream`` open
    here; the timestamp stream already closed it."""
    for make in ("sync", "async"):
        bodies: list[Body] = []
        _, sync, a = _clients(_closing_answer(bodies, False))
        if make == "sync":
            iterator = iter(await _start(call, "new", sync, {"text": "x"}))
            iterator.close()  # type: ignore[attr-defined]
        else:
            stream = await _start(call, "new", a, {"text": "x"})
            await stream.__aiter__().aclose()
        assert bodies[0].closed, make
        assert bodies[0].produced == 0, make


async def test_the_core_body_closes_its_response_before_the_first_read() -> None:
    from fishaudio.core.client_wrapper import aiter_body, iter_body

    for make in ("sync", "async"):
        bodies: list[Body] = []
        _, sync, a = _clients(_closing_answer(bodies, False))
        if make == "sync":
            response = sync._client_wrapper.send("POST", "/v1/tts", stream=True)
            iter_body(response).close()
        else:
            response = await a._client_wrapper.send("POST", "/v1/tts", stream=True)
            await aiter_body(response).aclose()
        assert response.is_closed and bodies[0].closed, make


@pytest.mark.parametrize("keep", [True, False], ids=["stream kept", "call in the loop"])
@pytest.mark.parametrize("call", STREAMS)
async def test_a_bare_break_leaves_the_response_as_before(
    call: str, keep: bool
) -> None:
    """``break`` without ``close()`` or a with block. A stream kept in a
    variable stays open until it is closed, as in 1.14.1 (documented: close
    it, or use a with block). A loop over the call itself drops the stream,
    and CPython closes the response, as in 1.14.1."""
    results = []
    for run in ("old", "new"):
        bodies: list[Body] = []
        _, sync, _ = _clients(_closing_answer(bodies, False))
        if keep:
            stream = await _start(call, run, sync, {"text": "x"})
            for _ in stream:
                break
        else:
            for _ in await _start(call, run, sync, {"text": "x"}):
                break
            gc.collect()
        results.append((bodies[0].produced, bodies[0].closed))
        if keep:
            stream.close()
    assert results[0] == results[1]
    assert results[1] == (1, not keep)


# --- latency ---


class GatedBody(httpx.SyncByteStream, httpx.AsyncByteStream):
    """Sends the first chunk, then the second only when the test opens the
    gate (or after a while, recorded as not opened)."""

    def __init__(self, first: bytes, second: bytes) -> None:
        self.first, self.second = first, second
        self.gate = threading.Event()
        self.second_sent: Optional[bool] = None

    def __iter__(self):
        yield self.first
        self.second_sent = self.gate.wait(2)
        yield self.second

    async def __aiter__(self):
        yield self.first
        with anyio.move_on_after(2):
            while not self.gate.is_set():
                await anyio.sleep(0.005)
        self.second_sent = self.gate.is_set()
        yield self.second


@pytest.mark.parametrize("call", ["tts.stream", "tts.stream_with_timestamps"])
async def test_the_first_chunk_reaches_the_caller_before_the_server_sends_the_second(
    call: str,
) -> None:
    for make in ("sync", "async"):
        bodies: list[GatedBody] = []

        def answer(
            request: httpx.Request, bodies: list[GatedBody] = bodies
        ) -> httpx.Response:
            if _is_timestamps(request):
                bodies.append(GatedBody(_sse(_payload(b"1")), _sse(_payload(b"2"))))
            else:
                bodies.append(GatedBody(b"first", b"second"))
            return httpx.Response(200, headers=_sse_type(request), stream=bodies[-1])

        _, sync, a = _clients(answer)
        started = time.monotonic()
        if make == "sync":
            stream = (
                sync.tts.stream(text="x")
                if call == "tts.stream"
                else sync.tts.stream_with_timestamps(text="x")
            )
            items = iter(stream)
            first = next(items)
        else:
            stream = await (
                a.tts.stream(text="x")
                if call == "tts.stream"
                else a.tts.stream_with_timestamps(text="x")
            )
            items = stream.__aiter__()
            first = await items.__anext__()
        assert time.monotonic() - started < 1
        assert bodies[0].second_sent is None, "the server has not sent the second chunk"
        assert (first if call == "tts.stream" else first.audio) in (b"first", b"1")
        bodies[0].gate.set()
        rest = list(items) if make == "sync" else [item async for item in items]
        assert len(rest) == 1
        assert bodies[0].second_sent is True


# --- the read timeout, on a real connection ---


def _serve(pauses: list[float]) -> tuple[str, threading.Thread]:
    """An HTTP/1.1 server for one request: it answers 200 at once, then
    sends a chunk after each pause."""
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)

    def run() -> None:
        conn, _ = listener.accept()
        with conn, listener:
            data = b""
            while b"\r\n\r\n" not in data:
                data += conn.recv(65536)
            head, _, rest = data.partition(b"\r\n\r\n")
            length = int(
                next(
                    line.split(b":")[1]
                    for line in head.split(b"\r\n")
                    if line.lower().startswith(b"content-length")
                )
            )
            while len(rest) < length:
                rest += conn.recv(65536)
            conn.sendall(
                b"HTTP/1.1 200 OK\r\nx-fish-trace-id: t-real\r\n"
                b"transfer-encoding: chunked\r\n\r\n"
            )
            with contextlib.suppress(OSError):
                for pause in pauses:
                    time.sleep(pause)
                    conn.sendall(b"2\r\nab\r\n")
                conn.sendall(b"0\r\n\r\n")

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return f"http://127.0.0.1:{listener.getsockname()[1]}", thread


@pytest.mark.parametrize("run", ["old", "new"])
@pytest.mark.parametrize("make", ["sync", "async"])
async def test_the_timeout_limits_each_wait_for_the_next_bytes(
    run: str, make: str
) -> None:
    """Three pauses of 0.25 s under a timeout of 0.5 s: the whole body takes
    longer than the timeout and still arrives. One pause of 1.5 s raises
    APITimeoutError after the chunk before it, with the trace id."""
    options = {"timeout": 0.5}
    outcomes = []
    for pauses in ([0.25, 0.25, 0.25], [0.0, 1.5]):
        url, thread = _serve(pauses)
        if make == "sync":
            client: Any = FishAudio(api_key="k", base_url=url)
        else:
            client = AsyncFishAudio(api_key="k", base_url=url)
        kw = {"text": "x", "request_options": options}
        try:
            outcomes.append(await _outcome("tts.stream", run, client, kw))
        finally:
            # Closed here, so no socket is left for a later test's warnings.
            closed = client.close()
            if inspect.isawaitable(closed):
                await closed
        thread.join(3)
    whole, cut = outcomes
    assert whole[1] == [b"ab"] * 3 and whole[2] is None
    assert cut[1] == [b"ab"]
    assert issubclass(cut[2][0], APITimeoutError) and cut[2][2] == "t-real"
    assert cut[2][1].endswith(NOTE) == (run == "new")


# --- before anything is sent ---


@pytest.mark.parametrize("call", CALLS)
async def test_an_unknown_keyword_is_refused_as_before(call: str) -> None:
    sent, sync, a = _clients(SCENARIOS["empty body"])
    for client in (sync, a):
        old = await _outcome(call, "old", client, {"text": "x", "typo": True})
        new = await _outcome(call, "new", client, {"text": "x", "typo": True})
        assert old[0] == new[0] == "raised"
        assert old[1][0] is new[1][0] is TypeError
    assert sent == []


@pytest.mark.parametrize("call", CALLS)
async def test_a_model_warning_made_an_error_stops_the_call_as_before(
    call: str,
) -> None:
    sent, sync, a = _clients(SCENARIOS["empty body"])
    for client in (sync, a):
        outcomes = []
        for run in ("old", "new"):
            with warnings.catch_warnings():
                warnings.simplefilter("error", FutureWarning)
                outcomes.append(
                    await _outcome(call, run, client, {"text": "x", "model": "s1"})
                )
        assert outcomes[0] == outcomes[1]
        assert outcomes[0][1][0] is FutureWarning
    assert sent == []


async def test_the_model_warning_points_at_the_callers_line() -> None:
    _, sync, a = _clients(SCENARIOS["empty body"])
    with warnings.catch_warnings(record=True) as caught:
        # Only the model warnings: a ResourceWarning for an object of
        # another test can be raised wherever the garbage collector runs.
        warnings.simplefilter("ignore")
        warnings.simplefilter("always", FutureWarning)
        line = inspect.currentframe().f_lineno + 1  # type: ignore[union-attr]
        sync.tts.convert(text="x", model="s1")
        stream = await a.tts.stream(text="x", model="speech-1.5")
        sync.tts.convert_with_timestamps(text="x", model="s1")
        timestamps = await a.tts.stream_with_timestamps(text="x", model="s1")
    await stream.aclose()
    await timestamps.aclose()
    places = [(w.filename, w.lineno) for w in caught]
    assert places == [(__file__, line + i) for i in range(4)]


def test_the_body_is_the_same_messagepack() -> None:
    """A direct look at one body, besides the comparison."""
    sent, sync, _ = _clients(SCENARIOS["empty body"])
    sync.tts.convert(text="x", request_options={"additional_body_params": {"a": 1}})
    body = ormsgpack.unpackb(sent[0].content)
    assert body["text"] == "x" and body["a"] == 1


# --- what the reference says ---

_METHODS = ["stream", "convert", "stream_with_timestamps", "convert_with_timestamps"]


@pytest.mark.parametrize("cls", ["TTSClient", "AsyncTTSClient"])
@pytest.mark.parametrize("name", _METHODS)
def test_the_docstring_says_when_each_error_comes(cls: str, name: str) -> None:
    from fishaudio.resources import tts

    doc = inspect.getdoc(getattr(getattr(tts, cls), name)) or ""
    flat = " ".join(doc.split())
    assert "The SDK never sends it again itself" in flat
    assert "can still send it again below the SDK" in flat
    raises = flat.split("Raises:")[1].split("Example:")[0]
    assert ("TTSStreamError:" in raises) == ("timestamps" in name)
    if name.startswith("stream"):
        assert "Raised by this call, before the stream is returned" in raises
        assert "while you iterate the stream" in raises


@pytest.mark.parametrize("wrapper", ["ClientWrapper", "AsyncClientWrapper"])
def test_send_says_what_a_stream_resends(wrapper: str) -> None:
    from fishaudio import core

    flat = " ".join((inspect.getdoc(getattr(core, wrapper).send) or "").split())
    assert "``retry`` resends it as without ``stream``" in flat
    assert "is never sent again" in flat


async def test_a_streamed_read_is_resent_on_a_status_but_not_after_the_body_breaks() -> (
    None
):
    """What ``send(stream=True)`` documents, with ``retry="read"``."""
    from fishaudio.core.client_wrapper import aiter_body, iter_body

    def answer(request: httpx.Request) -> httpx.Response:
        answer.count += 1  # type: ignore[attr-defined]
        if answer.count % 2:  # type: ignore[attr-defined]
            return httpx.Response(503, headers={"Retry-After": "0"})
        return httpx.Response(200, stream=Body([b"a", httpx.ReadError("gone")]))

    answer.count = 0  # type: ignore[attr-defined]
    for make in ("sync", "async"):
        sent, sync, a = _clients(answer)
        with pytest.raises(APIConnectionError):
            if make == "sync":
                response = sync._client_wrapper.send(
                    "GET", "/v1/x", retry="read", stream=True
                )
                list(iter_body(response))
            else:
                response = await a._client_wrapper.send(
                    "GET", "/v1/x", retry="read", stream=True
                )
                [chunk async for chunk in aiter_body(response)]
        assert len(sent) == 2, make
