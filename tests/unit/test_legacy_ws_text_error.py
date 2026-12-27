"""``WebSocketSession.tts`` of the legacy ``fish_audio_sdk``: a text stream that
raises ends the call with that exception. The server gets no stop event then and
stays silent, so a client that only waits for the server would wait forever."""

from __future__ import annotations

import asyncio
import signal
import subprocess
import sys
import threading
import time
from typing import TYPE_CHECKING, Any, Callable

import httpx_ws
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
    websocket,
)

from .realtime_server import Connection, RealtimeServer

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
def test_audio_that_has_arrived_is_handed_out_before_the_error(kind: str) -> None:
    error = SourceError("boom")
    result, received = _fail_after_first_chunk(kind, _audio_then_silent, error)
    assert result is error
    assert received == [b"a", b"b"]


@both
@pytest.mark.parametrize(
    "script", [_audio_then_close, _audio_then_finish_error, _audio_then_drop]
)
def test_the_text_streams_exception_wins_over_the_end_that_follows(
    kind: str, script: Callable[[Connection], None]
) -> None:
    error = SourceError("boom")
    result, received = _fail_after_first_chunk(kind, script, error)
    assert result is error
    assert received == [b"a", b"b"]


@both
def test_audio_that_arrives_soon_after_the_failure_is_handed_out(
    kind: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The sessions wait 0.25 s for it, from when they notice the failure. It is
    sent well inside that, for a slow CI worker."""
    noticed = threading.Event()
    sender_failure = websocket._sender_failure

    def watched(sender: Any) -> Any:
        failure = sender_failure(sender)
        if failure is not None:
            noticed.set()
        return failure

    monkeypatch.setattr(websocket, "_sender_failure", watched)

    def script(conn: Connection) -> None:
        conn.recv()
        conn.recv()
        assert noticed.wait(DEADLINE)
        time.sleep(0.08)
        conn.send({"event": "audio", "audio": b"late"})
        conn.wait_gone()

    error = SourceError("boom")

    def text() -> Iterator[str]:
        yield "Hello"
        raise error

    async def atext() -> AsyncIterator[str]:
        yield "Hello"
        raise error

    server = RealtimeServer(script)
    received: list[bytes] = []

    def sync_call() -> None:
        with WebSocketSession("k", base_url=server.url) as session:
            received.extend(session.tts(TTSRequest(text=""), text()))

    async def async_call() -> None:
        async with AsyncWebSocketSession("k", base_url=server.url) as session:
            async for chunk in session.tts(TTSRequest(text=""), atext()):
                received.append(chunk)

    try:
        result = _run(
            sync_call if kind == "sync" else lambda: asyncio.run(async_call())
        )
    finally:
        server.close()
    assert result is error
    assert received == [b"late"]
    server.stop()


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
def test_a_deadline_the_caller_sets_with_a_signal_still_ends_the_call() -> None:
    """The session polls with a timeout; the caller's TimeoutError is not its own."""
    error = TimeoutError("caller deadline")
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
            pytest.raises(TimeoutError) as raised,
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
