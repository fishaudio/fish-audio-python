"""How a call of the legacy ``fish_audio_sdk``'s ``WebSocketSession.tts`` ends, sync
and async: once, with the call's own error, and without taking more text.

A text stream that raises ends the call with that exception. The server gets no
stop event then and stays silent, so a client that only waits for the server
would wait forever."""

from __future__ import annotations

import asyncio
import gc
import queue
import signal
import subprocess
import sys
import threading
import time
from typing import TYPE_CHECKING, Any, Callable

import httpx_ws
import pydantic
import pytest

if sys.version_info < (3, 10):
    pytest.skip(
        "fish_audio_sdk schemas use int | None and do not import on Python 3.9",
        allow_module_level=True,
    )

from fish_audio_sdk import (
    AsyncWebSocketSession,
    TTSRequest,
    WebSocketErr,
    WebSocketSession,
)
from fishaudio.exceptions import WebSocketError

from .realtime_server import CAN_SEE_UNREAD_BYTES, Connection, RealtimeServer

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator

# Far above what the call needs, below what a CI job would notice as a hang.
DEADLINE = 5


class SourceError(Exception):
    pass


def _silent(conn: Connection) -> None:
    """Reads, answers pings and sends nothing, as the API does without a stop."""
    conn.wait_gone()


def _audio_then_silent(conn: Connection) -> None:
    assert conn.recv()["event"] == "start"
    assert conn.recv()["event"] == "text"
    conn.send({"event": "audio", "audio": b"a"})
    conn.send({"event": "audio", "audio": b"b"})
    conn.wait_gone()


def _audio_then_close(conn: Connection) -> None:
    conn.recv()
    conn.recv()
    conn.send({"event": "audio", "audio": b"a"})
    conn.send({"event": "audio", "audio": b"b"})
    conn.close(1011)


def _audio_then_finish_error(conn: Connection) -> None:
    conn.recv()
    conn.recv()
    conn.send({"event": "audio", "audio": b"a"})
    conn.send({"event": "audio", "audio": b"b"})
    conn.send({"event": "finish", "reason": "error"})
    conn.wait_gone()


def _audio_then_drop(conn: Connection) -> None:
    """The connection ends without a close frame."""
    conn.recv()
    conn.recv()
    conn.send({"event": "audio", "audio": b"a"})
    conn.send({"event": "audio", "audio": b"b"})
    conn.drop()


def _steady_audio(conn: Connection) -> None:
    conn.recv()
    for _ in range(2 * DEADLINE * 5):
        conn.send({"event": "audio", "audio": b"a"})
        time.sleep(0.2)


def _finish_error(conn: Connection) -> None:
    conn.recv()
    conn.send({"event": "finish", "reason": "error"})
    conn.wait_gone()


def _close_early(conn: Connection) -> None:
    conn.recv()
    conn.close(1011)


def _run(call: Callable[[], Any]) -> Any:
    """The exception ``call`` ends with, or its result; fails if it hangs."""
    outcome: list[Any] = []

    def target() -> None:
        try:
            outcome.append(call())
        except BaseException as e:  # noqa: BLE001 - checked by the test
            outcome.append(e)

    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    thread.join(DEADLINE)
    assert outcome, f"tts() did not end within {DEADLINE} s"
    return outcome[0]


def _call(kind: str, url: str, items: list[Any], received: list[bytes]) -> None:
    """Send ``items`` (an exception is raised instead) and collect the audio."""
    request = TTSRequest(text="")

    if kind == "sync":

        def text() -> Iterator[Any]:
            for item in items:
                if isinstance(item, BaseException):
                    raise item
                yield item

        with WebSocketSession("k", base_url=url) as session:
            received.extend(session.tts(request, text()))
        return

    async def atext() -> AsyncIterator[Any]:
        for item in items:
            if isinstance(item, BaseException):
                raise item
            yield item

    async def run() -> None:
        async with AsyncWebSocketSession("k", base_url=url) as session:
            async for chunk in session.tts(request, atext()):
                received.append(chunk)

    asyncio.run(run())


def _outcome(
    kind: str, script: Callable[[Connection], None], items: list[Any]
) -> tuple[Any, list[bytes], RealtimeServer]:
    server = RealtimeServer(script)
    received: list[bytes] = []
    try:
        result = _run(lambda: _call(kind, server.url, items, received))
    finally:
        server.close()
    return result, received, server


both = pytest.mark.parametrize("kind", ["sync", "async"])


@both
@pytest.mark.parametrize("before", [[], ["Hello"]])
def test_the_text_streams_exception_reaches_the_caller(
    kind: str, before: list[str]
) -> None:
    error = SourceError("boom")
    result, _, server = _outcome(kind, _silent, [*before, error])
    assert result is error
    # The connection was closed with a close frame, and without a stop event.
    conn = server.stop()
    assert conn.close_code == 1000
    assert [m["event"] for m in conn.received] == ["start", *("text" for _ in before)]


_SCRIPT = """
import asyncio, sys
from fish_audio_sdk import AsyncWebSocketSession, TTSRequest, WebSocketSession

kind, url = sys.argv[1:]

def text():
    yield "Hello"
    raise RuntimeError("boom")

async def atext():
    yield "Hello"
    raise RuntimeError("boom")

async def run():
    async with AsyncWebSocketSession("k", base_url=url) as session:
        async for _ in session.tts(TTSRequest(text=""), atext()):
            pass

if kind == "sync":
    with WebSocketSession("k", base_url=url) as session:
        list(session.tts(TTSRequest(text=""), text()))
else:
    asyncio.run(run())
"""


@both
def test_the_process_exits_with_the_text_streams_exception(kind: str) -> None:
    server = RealtimeServer(_silent)
    try:
        done = subprocess.run(
            [sys.executable, "-c", _SCRIPT, kind, server.url],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    finally:
        server.close()
    assert done.returncode == 1
    assert done.stderr.strip().endswith("RuntimeError: boom")
    server.stop()


@both
def test_an_item_that_cannot_be_sent_reaches_the_caller(kind: str) -> None:
    result, _, server = _outcome(kind, _silent, [object()])
    assert isinstance(result, ValueError)  # pydantic's ValidationError
    server.stop()


@both
def test_an_item_that_is_none_says_what_to_change(kind: str) -> None:
    """What an LLM's stream gives for a chunk that carries no text."""
    result, _, server = _outcome(kind, _silent, ["Hello", None])
    assert isinstance(result, pydantic.ValidationError)
    assert "text_stream yielded None" in str(result)
    assert "`if text: yield text`" in str(result)
    server.stop()


def _finish_on_stop(conn: Connection) -> None:
    """As the API does, also when it got no text."""
    while conn.recv()["event"] != "stop":
        pass
    conn.send({"event": "finish", "reason": "stop"})


@both
@pytest.mark.parametrize("used", [False, True])
def test_a_generator_that_has_finished_is_refused_and_an_empty_one_is_not(
    kind: str, used: bool
) -> None:
    """The first is mostly the generator of a call that ended early: silence
    would look like success."""

    def text() -> Iterator[str]:
        yield from ()

    async def atext() -> AsyncIterator[str]:
        for item in ():
            yield item

    server = RealtimeServer(_finish_on_stop)

    def sync_call() -> list[bytes]:
        source = text()
        if used:
            source.close()
        with WebSocketSession("k", base_url=server.url) as session:
            return list(session.tts(TTSRequest(text=""), source))

    async def async_call() -> list[bytes]:
        source = atext()
        if used:
            await source.aclose()
        async with AsyncWebSocketSession("k", base_url=server.url) as session:
            return [c async for c in session.tts(TTSRequest(text=""), source)]

    try:
        result = _run(
            sync_call if kind == "sync" else lambda: asyncio.run(async_call())
        )
    finally:
        server.close()
    if used:
        # Not a WebSocketErr, which a caller may answer with the same call again.
        assert type(result) is RuntimeError
        assert "create a new generator for each call" in str(result)
    else:
        assert result == []


def _fail_after_first_chunk(
    kind: str, script: Callable[[Connection], None], error: Exception
) -> tuple[Any, list[bytes]]:
    """The text stream raises while the caller still holds the first chunk."""
    server = RealtimeServer(script)
    received: list[bytes] = []
    arrived, failed = threading.Event(), threading.Event()

    def sync_call() -> None:
        def text() -> Iterator[str]:
            yield "Hello"
            assert arrived.wait(DEADLINE)
            failed.set()
            raise error

        with WebSocketSession("k", base_url=server.url) as session:
            for chunk in session.tts(TTSRequest(text=""), text()):
                received.append(chunk)
                arrived.set()
                assert failed.wait(DEADLINE)
                time.sleep(0.05)

    async def async_call() -> None:
        async def text() -> AsyncIterator[str]:
            yield "Hello"
            while not arrived.is_set():
                await asyncio.sleep(0.01)
            # Linux holds the server's second small message back for about 40 ms.
            await asyncio.sleep(0.25)
            failed.set()
            raise error

        async with AsyncWebSocketSession("k", base_url=server.url) as session:
            async for chunk in session.tts(TTSRequest(text=""), text()):
                received.append(chunk)
                arrived.set()
                while not failed.is_set():
                    await asyncio.sleep(0.01)
                await asyncio.sleep(0.05)

    try:
        result = _run(
            sync_call if kind == "sync" else lambda: asyncio.run(async_call())
        )
    finally:
        server.close()
    server.stop()
    return result, received


@both
@pytest.mark.parametrize(
    "script",
    [
        _audio_then_silent,
        _audio_then_close,
        _audio_then_finish_error,
        _audio_then_drop,
    ],
)
def test_the_text_streams_exception_comes_before_anything_that_follows(
    kind: str, script: Callable[[Connection], None]
) -> None:
    """Whatever the server does next, and without waiting for more audio. The
    async session reads one chunk ahead: that one is still handed out."""
    error = SourceError("boom")
    result, received = _fail_after_first_chunk(kind, script, error)
    assert result is error
    assert received == ([b"a"] if kind == "sync" else [b"a", b"b"])


@both
def test_audio_that_keeps_arriving_does_not_postpone_the_error(kind: str) -> None:
    error = SourceError("boom")
    result, _, server = _outcome(kind, _steady_audio, ["Hello", error])
    assert result is error
    server.stop()


def test_a_cancelled_text_stream_does_not_look_like_a_cancelled_caller() -> None:
    result, _, server = _outcome("async", _silent, [asyncio.CancelledError()])
    assert isinstance(result, WebSocketErr)
    server.stop()


@both
@pytest.mark.parametrize("script", [_finish_error, _close_early])
def test_a_failure_of_the_server_is_still_a_websocket_err(
    kind: str, script: Callable[[Connection], None]
) -> None:
    result, _, server = _outcome(kind, script, ["Hello"])
    assert type(result) is WebSocketErr
    server.stop()


@both
def test_a_write_that_fails_without_a_close_is_a_websocket_err(
    kind: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """httpx-ws closes on a failed write, and may tell the reader nothing."""
    error = httpx_ws.WebSocketNetworkError()

    def fail(self: Any, data: bytes) -> None:
        raise error

    async def afail(self: Any, data: bytes) -> None:
        raise error

    monkeypatch.setattr(httpx_ws.WebSocketSession, "send_bytes", fail)
    monkeypatch.setattr(httpx_ws.AsyncWebSocketSession, "send_bytes", afail)
    result, _, server = _outcome(kind, _silent, ["Hello"])
    assert type(result) is WebSocketErr
    assert result.__cause__ is error
    server.stop()


def _drop_after_stop(conn: Connection) -> None:
    while conn.recv()["event"] != "stop":
        pass
    conn.drop()


@both
def test_a_connection_lost_while_reading_is_httpx_ws_own_error(kind: str) -> None:
    """Not also a WebSocketErr: of two except clauses, the same one runs as ever."""
    result, _, server = _outcome(kind, _drop_after_stop, ["Hello"])
    assert type(result) is httpx_ws.WebSocketNetworkError
    server.stop()


def _unknown_voice(conn: Connection) -> None:
    """As the API does for a reference_id that does not exist: an ``error`` event,
    then silence."""
    conn.recv()
    conn.send({"event": "error", "error": "Reference not found"})
    conn.wait_gone()


@both
def test_the_servers_error_event_ends_the_call(kind: str) -> None:
    result, _, server = _outcome(kind, _unknown_voice, ["Hello"])
    assert type(result) is WebSocketErr
    assert "Reference not found" in str(result)
    server.stop()


@both
def test_an_sdk_error_of_the_callers_text_stream_is_not_replaced(kind: str) -> None:
    """The text may come from the ``fishaudio`` package, which has its own errors."""
    error = WebSocketError("from another session")
    result, _, server = _outcome(kind, _silent, ["Hello", error])
    assert result is error
    server.stop()


async def test_cancelling_the_caller_ends_the_call() -> None:
    waiting = threading.Event()

    def script(conn: Connection) -> None:
        conn.recv()
        conn.recv()
        waiting.set()
        conn.wait_gone()

    server = RealtimeServer(script)

    async def text() -> AsyncIterator[str]:
        yield "Hello"
        await asyncio.sleep(2 * DEADLINE)

    async def call() -> None:
        async with AsyncWebSocketSession("k", base_url=server.url) as session:
            async for _ in session.tts(TTSRequest(text=""), text()):
                pass

    task = asyncio.create_task(call())
    assert await asyncio.to_thread(waiting.wait, DEADLINE)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, DEADLINE)
    await asyncio.to_thread(server.stop)


@pytest.mark.skipif(not hasattr(signal, "setitimer"), reason="needs POSIX signals")
@pytest.mark.parametrize("error_class", [TimeoutError, SourceError])
def test_a_deadline_the_caller_sets_with_a_signal_still_ends_the_call(
    error_class: type[Exception],
) -> None:
    """The session polls with a timeout; the caller's TimeoutError is not its own."""
    error = error_class("caller deadline")
    release = threading.Event()

    def text() -> Iterator[str]:
        yield "Hello"
        # Now: the session is connected and its caller waits for audio.
        signal.setitimer(signal.ITIMER_REAL, 0.4)
        release.wait(2 * DEADLINE)

    def on_alarm(signum: int, frame: Any) -> None:
        raise error

    server = RealtimeServer(_silent)
    # Ends the call if the deadline is swallowed: the text stream then finishes
    # and the connection is cut.
    rescue = threading.Timer(DEADLINE, lambda: server.connection.drop())  # type: ignore[union-attr]
    before = signal.signal(signal.SIGALRM, on_alarm)
    try:
        rescue.start()
        with (
            pytest.raises(error_class) as raised,
            WebSocketSession("k", base_url=server.url) as session,
        ):
            list(session.tts(TTSRequest(text=""), text()))
        assert raised.value is error
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)
        rescue.cancel()
        release.set()
        server.close()
    server.stop()


# Ending early


class _Queued:
    """A text stream the caller goes on using after the call: a queue."""

    def __init__(self) -> None:
        self.items: asyncio.Queue[str] = asyncio.Queue()
        self.items.put_nowait("Hello")
        self.reading = False

    def __aiter__(self) -> _Queued:
        return self

    async def __anext__(self) -> str:
        self.reading = True
        try:
            return await self.items.get()
        finally:
            self.reading = False


async def _end_early(how: str, text: AsyncIterator[str]) -> list[Any]:
    """A call that ends while its sender waits for the second text. Returns what
    the server received."""
    waiting = threading.Event()
    connections: list[Connection] = []

    def script(conn: Connection) -> None:
        conn.recv()
        conn.recv()
        connections.append(conn)
        waiting.set()
        if how == "finish error":
            conn.send({"event": "finish", "reason": "error"})
        elif how == "error event":
            conn.send({"event": "error", "error": "Reference not found"})
        elif how == "finish":
            conn.send({"event": "finish", "reason": "stop"})
        elif how != "cancel":
            conn.send({"event": "audio", "audio": b"a"})
        conn.wait_gone()

    async def call() -> None:
        async with AsyncWebSocketSession("k", base_url=server.url) as session:
            audio = session.tts(TTSRequest(text=""), text)
            async for _ in audio:
                if how == "aclose":
                    await audio.aclose()
                elif how == "cancel in the loop":
                    await asyncio.sleep(2 * DEADLINE)
                break

    server = RealtimeServer(script)
    task = asyncio.create_task(call())
    assert await asyncio.to_thread(waiting.wait, DEADLINE)
    if how in ("cancel", "cancel in the loop"):
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, DEADLINE)
    elif how in ("finish error", "error event"):
        with pytest.raises(WebSocketErr):
            await asyncio.wait_for(task, DEADLINE)
    else:
        await asyncio.wait_for(task, DEADLINE)
    del task
    gc.collect()  # a generator the caller left
    await asyncio.to_thread(server.stop)
    return connections[0].received


early_ends = pytest.mark.parametrize(
    "how",
    [
        "cancel",
        "cancel in the loop",
        "aclose",
        "break",
        "finish",
        "finish error",
        "error event",
    ],
)


@early_ends
async def test_a_call_that_ended_early_takes_no_more_text(
    how: str, caplog: pytest.LogCaptureFixture
) -> None:
    text = _Queued()
    received = await _end_early(how, text)
    if how in ("break", "cancel in the loop"):
        # The caller did not close the audio generator: Python does, soon after.
        deadline = time.monotonic() + DEADLINE
        while text.reading and time.monotonic() < deadline:
            await asyncio.sleep(0.01)
    text.items.put_nowait("for the next call")
    await asyncio.sleep(0.05)
    gc.collect()
    assert text.items.qsize() == 1
    assert [m["event"] for m in received] == ["start", "text"]
    assert not [r for r in caplog.records if r.name == "asyncio"]


@early_ends
async def test_a_call_that_ended_early_has_closed_its_text_generator(how: str) -> None:
    async def text() -> AsyncIterator[str]:
        try:
            yield "Hello"
            await asyncio.sleep(2 * DEADLINE)
        finally:
            closed.set()

    closed = asyncio.Event()
    source = text()  # kept: garbage collection must not be what closes it
    await _end_early(how, source)
    await asyncio.wait_for(closed.wait(), DEADLINE)


async def test_text_given_in_answer_to_the_cancel_is_not_sent(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A stream that swallows the cancel: the call takes no item after that one,
    and the text reaches neither the server nor asyncio's error log."""

    class Stubborn(_Queued):
        async def __anext__(self) -> str:
            try:
                return await super().__anext__()
            except asyncio.CancelledError:
                return "PRIVATE"

    text = Stubborn()
    received = await _end_early("error event", text)
    text.items.put_nowait("for the next call")
    await asyncio.sleep(0.05)
    gc.collect()
    assert text.items.qsize() == 1
    assert [m["event"] for m in received] == ["start", "text"]
    assert not [r for r in caplog.records if r.name == "asyncio"]


@pytest.mark.parametrize("script", [_finish_error, _unknown_voice])
def test_a_sync_call_that_ended_early_closes_its_text_generator(
    script: Callable[[Connection], None],
) -> None:
    """A sync read cannot be interrupted: the item it still brings is dropped, and
    the generator is closed then, not asked again."""
    texts: queue.Queue[str] = queue.Queue()
    reading, closed = threading.Event(), threading.Event()

    def once_read(conn: Connection) -> None:
        assert reading.wait(DEADLINE)
        script(conn)

    def text() -> Iterator[str]:
        try:
            reading.set()
            while True:
                yield texts.get(timeout=2 * DEADLINE)
        finally:
            closed.set()

    source = text()  # kept: garbage collection must not be what closes it
    server = RealtimeServer(once_read)
    with (
        WebSocketSession("k", base_url=server.url) as session,
        pytest.raises(WebSocketErr),
    ):
        list(session.tts(TTSRequest(text=""), source))
    for item in ("dropped", "for the next call"):
        texts.put(item)
    assert closed.wait(DEADLINE)
    assert texts.get_nowait() == "for the next call"
    server.stop()


@pytest.mark.skipif(not CAN_SEE_UNREAD_BYTES, reason="needs FIONREAD")
@both
def test_the_servers_error_reaches_the_caller_while_a_write_is_stuck(kind: str) -> None:
    """The server reports an error and reads no more: neither the pending write nor
    the close frame can finish."""
    released = threading.Event()

    def script(conn: Connection) -> None:
        conn.recv()
        conn.wait_for_a_stalled_write()
        conn.send({"event": "finish", "reason": "error"})
        released.wait(2 * DEADLINE)

    server = RealtimeServer(script)
    try:
        result = _run(lambda: _call(kind, server.url, ["x" * 20_000_000], []))
    finally:
        released.set()
        server.close()
    assert isinstance(result, WebSocketErr)
