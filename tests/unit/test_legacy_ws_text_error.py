"""``WebSocketSession.tts`` of the legacy ``fish_audio_sdk``: a text stream that
raises ends the call with that exception. The server gets no stop event then and
stays silent, so a client that only waits for the server would wait forever."""

from __future__ import annotations

import asyncio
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
    conn.wait_gone()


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
    threads = set(threading.enumerate())
    result, _, server = _outcome(kind, _silent, [*before, error])
    assert result is error
    # The connection was closed with a close frame, and without a stop event.
    conn = server.stop()
    assert conn.close_code == 1000
    # Nothing keeps the process from exiting.
    deadline = time.monotonic() + DEADLINE
    while set(threading.enumerate()) - threads and time.monotonic() < deadline:
        time.sleep(0.01)
    assert set(threading.enumerate()) - threads == set()


@both
def test_an_item_that_cannot_be_sent_reaches_the_caller(kind: str) -> None:
    result, _, server = _outcome(kind, _silent, [object()])
    assert isinstance(result, ValueError)  # pydantic's ValidationError
    server.stop()


@both
def test_audio_received_before_the_failure_is_kept(kind: str) -> None:
    """The text stream fails once the audio for its first text has arrived."""
    arrived = threading.Event()
    error = SourceError("boom")
    server = RealtimeServer(_audio_then_silent)
    received: list[bytes] = []

    def sync_call() -> None:
        def text() -> Iterator[str]:
            yield "Hello"
            assert arrived.wait(DEADLINE)
            raise error

        with WebSocketSession("k", base_url=server.url) as session:
            for chunk in session.tts(TTSRequest(text=""), text()):
                received.append(chunk)
                arrived.set()

    async def async_call() -> None:
        async def text() -> AsyncIterator[str]:
            yield "Hello"
            while not arrived.is_set():
                await asyncio.sleep(0.01)
            raise error

        async with AsyncWebSocketSession("k", base_url=server.url) as session:
            async for chunk in session.tts(TTSRequest(text=""), text()):
                received.append(chunk)
                arrived.set()

    try:
        result = _run(
            sync_call if kind == "sync" else lambda: asyncio.run(async_call())
        )
    finally:
        server.close()
    assert result is error
    assert received == [b"a"]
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
