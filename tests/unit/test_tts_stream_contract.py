"""What a developer can rely on from tts.stream_websocket(), one test per situation.

Each test drives the real transport (httpx + httpx-ws) against the scripted
server in realtime_server.py, and runs the stream under a hard deadline so that
a hang fails the test instead of blocking the run.

The situations: a normal finish; the server's error event; the text source
raising; a slow text source; the caller stopping early; the caller's task being
cancelled; the network dropping; a failed write after the server's error.
"""

from __future__ import annotations

import asyncio
import contextlib
import importlib.metadata
import logging
import pickle
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable

import httpx
import ormsgpack
import pytest
from httpx_ws import AsyncWebSocketSession, WebSocketNetworkError

from fishaudio import AsyncFishAudio, FishAudio
from fishaudio.core import WebSocketOptions
from fishaudio.exceptions import WebSocketConnectionError, WebSocketError
from fishaudio.resources import realtime

from .realtime_server import CAN_SEE_UNREAD_BYTES, Connection, RealtimeServer

# The contract: once the outcome is known, the stream ends within this (async).
WAIT_LIMIT = 1.5
# The sync close: close frame (0.5 s) and the reader thread (0.5 s).
SYNC_CLOSE_LIMIT = 1.0
# Margin on top of a promised bound, for scheduling on a loaded machine. The
# elapsed times below are measured from before the stream starts, so they also
# include the handshake and the scripted server's own steps (a few ms locally).
SLACK = 0.25
# How long a test waits before it calls the stream hung.
HANG = 6.0


# Server scripts


def finishing(conn: Connection) -> None:
    """One audio chunk per text; finish after the client's stop."""
    assert conn.recv()["event"] == "start"
    while True:
        message = conn.recv()
        if message["event"] == "stop":
            conn.send({"event": "finish", "reason": "stop"})
            return
        conn.send({"event": "audio", "audio": b"<" + message["text"].encode() + b">"})


def finish_after_first_text(conn: Connection) -> None:
    """The server ends the session on its own while the source still waits."""
    conn.recv()
    conn.recv()
    conn.send({"event": "audio", "audio": b"a"})
    conn.send({"event": "finish", "reason": "stop"})


def error_after_first_text(conn: Connection) -> None:
    """What the API does for an unknown reference_id: an error event, then
    silence with the socket left open (seen live on 2026-12-03)."""
    conn.recv()
    conn.recv()
    conn.send({"event": "audio", "audio": b"a"})
    conn.send({"event": "error", "error": "Reference not found"})


def quiet(conn: Connection) -> None:
    """Accepts the session and never answers."""
    conn.recv()


def drop_after_first_text(conn: Connection) -> None:
    conn.recv()
    conn.recv()
    conn.send({"event": "audio", "audio": b"a"})
    time.sleep(0.05)
    conn.drop()


def three_chunks_after_first_text(conn: Connection) -> None:
    conn.recv()
    conn.recv()
    for chunk in (b"A", b"B", b"C"):
        conn.send({"event": "audio", "audio": chunk})
    conn.wait_gone()


def audio_error_then_drop(conn: Connection) -> None:
    """Audio, the server's error, then the connection goes at once."""
    conn.recv()
    conn.recv()
    conn.send({"event": "audio", "audio": b"a"})
    conn.send({"event": "error", "error": "Reference not found"})
    time.sleep(0.05)
    conn.drop()


def backlog(conn: Connection) -> None:
    """Many small audio frames at once, then keeps reading: the caller stops
    while frames it never asked for are still arriving."""
    conn.recv()
    conn.recv()
    conn.send_repeated({"event": "audio", "audio": b"a"}, 450)
    conn.wait_gone()


def error_then_drop(conn: Connection) -> None:
    """The server's error, then the connection goes: the client's next write fails."""
    conn.recv()
    conn.recv()
    conn.send({"event": "error", "error": "Reference not found"})
    time.sleep(0.2)
    conn.drop()


# Async helpers


class Watch:
    """Collects what the event loop's exception handler would print."""

    def __init__(self) -> None:
        self.unhandled: list[dict[str, Any]] = []

    def __enter__(self) -> Watch:  # noqa: PYI034 - py3.9 has no typing.Self
        self._loop = asyncio.get_running_loop()
        self._previous = self._loop.get_exception_handler()
        self._loop.set_exception_handler(lambda _loop, ctx: self.unhandled.append(ctx))
        return self

    def __exit__(self, *exc_info: object) -> None:
        self._loop.set_exception_handler(self._previous)


async def settle() -> None:
    """Let background work end and garbage collection report leftovers."""
    import gc

    await asyncio.sleep(0.2)
    gc.collect()
    await asyncio.sleep(0.05)


async def deadline(coro: Any, seconds: float = HANG) -> tuple[Any, float]:
    """Run ``coro``; fail if it is still running after ``seconds``.

    Returns (result or raised exception, elapsed seconds). Uses asyncio.wait, not
    wait_for, so that a task that ignores cancellation cannot hold the test.
    """
    task = asyncio.ensure_future(coro)
    started = time.monotonic()
    await asyncio.wait({task}, timeout=seconds)
    elapsed = time.monotonic() - started
    if not task.done():
        task.cancel()
        pytest.fail(f"still running after {seconds} s (hang)")
    if task.cancelled():
        try:
            task.result()
        except asyncio.CancelledError as e:  # the task's own, not a new one
            return e, elapsed
    error = task.exception()
    return (error if error is not None else task.result()), elapsed


class AsyncSource:
    """An async text source that records what happened to it."""

    def __init__(self, *items: Any, then: Callable[[], Any] | None = None) -> None:
        self.items = items
        self.then = then  # awaited after the items (wait, or raise)
        self.pulled = 0
        self.iterators = 0  # calls of __aiter__: the SDK asked for its iterator
        self.cancelled = False
        self.closed = False

    def __aiter__(self) -> Any:
        self.iterators += 1
        return self._items()

    async def _items(self) -> Any:
        try:
            for item in self.items:
                self.pulled += 1
                yield item
            if self.then is not None:
                await self.then()
        except asyncio.CancelledError:
            self.cancelled = True
            raise
        finally:
            self.closed = True


async def forever() -> None:
    await asyncio.Event().wait()


async def collect(stream: Any, into: list[bytes]) -> None:
    async for chunk in stream:
        into.append(chunk)


async def first_audio(task: asyncio.Future[Any], chunks: list[bytes]) -> None:
    """Wait until ``task`` has collected a chunk; fail, not hang, if it ends
    first or nothing comes."""
    until = time.monotonic() + HANG
    while not chunks:
        if task.done():
            task.result()  # its failure, if any
            pytest.fail("the stream ended before any audio")
        if time.monotonic() > until:
            pytest.fail(f"no audio after {HANG} s (hang)")
        await asyncio.sleep(0.01)


# Sync helpers


def in_thread(fn: Callable[[], Any], seconds: float = HANG) -> tuple[Any, float]:
    """Run ``fn`` in a daemon thread; fail if it is still running after ``seconds``."""
    box: dict[str, Any] = {}

    def run() -> None:
        try:
            box["result"] = fn()
        except BaseException as e:  # noqa: BLE001 - handed to the test
            box["result"] = e

    thread = threading.Thread(target=run, daemon=True)
    started = time.monotonic()
    thread.start()
    thread.join(seconds)
    elapsed = time.monotonic() - started
    if thread.is_alive():
        pytest.fail(f"still running after {seconds} s (hang)")
    return box.get("result"), elapsed


class SyncSource:
    """A sync text source that records what happened to it."""

    def __init__(
        self, *items: Any, then: Callable[[], Any] | None = None, delay: float = 0
    ) -> None:
        self.items = items
        self.then = then
        self.delay = delay  # between items, like a model producing text
        self.pulled = 0
        self.iterators = 0  # calls of __iter__: the SDK asked for its iterator
        self.closed = threading.Event()

    def __iter__(self) -> Any:
        self.iterators += 1
        return self._items()

    def _items(self) -> Any:
        try:
            for item in self.items:
                self.pulled += 1
                yield item
                time.sleep(self.delay)
            if self.then is not None:
                self.then()
        finally:
            self.closed.set()


def serve(script: Callable[[Connection], None]) -> tuple[RealtimeServer, FishAudio]:
    server = RealtimeServer(script)
    return server, FishAudio(api_key="test-key", base_url=server.url)


class Boom(Exception):
    """A text source's own error. Falsy on purpose: it must still be reported."""

    def __bool__(self) -> bool:
        return False


# COMPAT(1.9): tests the deprecated 1.9-style catches; remove with them.
def assert_caught_as_on_1_9(error: BaseException) -> None:
    """1.9.0 raised httpx-ws's WebSocketNetworkError for a lost connection.
    The SDK's error is also one, so a handler written for 1.9.0 still runs."""
    assert isinstance(error, WebSocketError)
    assert isinstance(error, WebSocketNetworkError)
    assert str(error) == "WebSocket connection lost"
    assert isinstance(error, WebSocketConnectionError)
    assert repr(error) == "WebSocketConnectionError('WebSocket connection lost')"
    assert isinstance(error.__cause__, WebSocketNetworkError)
    assert type(error.__cause__) is WebSocketNetworkError  # the original
    copy = pickle.loads(pickle.dumps(error))
    assert isinstance(copy, WebSocketError)
    assert isinstance(copy, WebSocketNetworkError)
    assert str(copy) == str(error)


# 1. Normal finish


class TestNormalFinish:
    async def test_async_all_audio_then_normal_end(self):
        server = RealtimeServer(finishing)
        source = AsyncSource("Hello", "world")
        chunks: list[bytes] = []
        with Watch() as watch:
            async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
                result, _ = await deadline(
                    collect(client.tts.stream_websocket(source), chunks)
                )
            await settle()
        conn = await asyncio.to_thread(server.stop)
        assert result is None
        assert chunks == [b"<Hello>", b"<world>"]
        assert [m["event"] for m in conn.received] == ["start", "text", "text", "stop"]
        assert conn.close_code == 1000
        assert conn.write_lost_to_close is None  # every server write landed
        assert watch.unhandled == []

    async def test_async_finish_while_the_source_waits(self):
        server = RealtimeServer(finish_after_first_text)
        source = AsyncSource("Hello", then=forever)
        chunks: list[bytes] = []
        with Watch() as watch:
            async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
                result, elapsed = await deadline(
                    collect(client.tts.stream_websocket(source), chunks)
                )
            await settle()
        await asyncio.to_thread(server.stop)
        assert result is None
        assert chunks == [b"a"]
        assert elapsed < WAIT_LIMIT + SLACK
        assert source.cancelled and source.closed
        assert watch.unhandled == []

    def test_sync_all_audio_then_normal_end(self):
        server, client = serve(finishing)
        with client:
            result, _ = in_thread(
                lambda: list(client.tts.stream_websocket(SyncSource("Hello", "world")))
            )
        conn = server.stop()
        assert result == [b"<Hello>", b"<world>"]
        assert [m["event"] for m in conn.received] == ["start", "text", "text", "stop"]
        assert conn.close_code == 1000
        assert conn.write_lost_to_close is None  # every server write landed

    def test_sync_finish_while_the_source_waits(self):
        release = threading.Event()
        source = SyncSource("Hello", then=lambda: release.wait(10))
        server, client = serve(finish_after_first_text)
        try:
            with client:
                result, elapsed = in_thread(
                    lambda: list(client.tts.stream_websocket(source))
                )
        finally:
            release.set()
        conn = server.stop()
        assert result == [b"a"]
        assert elapsed < WAIT_LIMIT + SLACK
        assert source.closed.wait(2)  # closed in the sender thread once next() returned
        assert [m["event"] for m in conn.received] == ["start", "text"]


# httpx-ws before 0.8.1 (0.7.2 is the newest on Python 3.9) keeps the in-process
# transport's task group open until the HTTP client closes, so the client must
# be closed by the task that connected. The SDK connects from its own task.
_HTTPX_WS = tuple(int(p) for p in importlib.metadata.version("httpx-ws").split(".")[:3])


class TestInProcessTransport:
    @pytest.mark.xfail(
        _HTTPX_WS < (0, 8, 1),
        raises=RuntimeError,
        strict=True,
        reason="stated limit: httpx-ws < 0.8.1 closes the ASGI transport cross-task",
    )
    async def test_async_with_httpx_ws_asgi_transport(self):
        """Testing an app in process with httpx-ws's ASGIWebSocketTransport."""
        from httpx_ws.transport import ASGIWebSocketTransport

        async def app(scope: Any, receive: Any, send: Any) -> None:
            await receive()  # websocket.connect
            await send({"type": "websocket.accept"})
            while True:
                message = await receive()
                if message["type"] != "websocket.receive":
                    return
                event = ormsgpack.unpackb(message["bytes"])
                if event["event"] == "text":
                    audio = {"event": "audio", "audio": event["text"].encode()}
                    await send(
                        {"type": "websocket.send", "bytes": ormsgpack.packb(audio)}
                    )
                elif event["event"] == "stop":
                    finish = {"event": "finish", "reason": "stop"}
                    await send(
                        {"type": "websocket.send", "bytes": ormsgpack.packb(finish)}
                    )

        chunks: list[bytes] = []
        transport = ASGIWebSocketTransport(app)
        async with httpx.AsyncClient(
            base_url="http://app", transport=transport
        ) as http:
            client = AsyncFishAudio(api_key="k", httpx_client=http)
            error, _ = await deadline(
                collect(client.tts.stream_websocket(AsyncSource("Hello")), chunks)
            )
        assert error is None
        assert chunks == [b"Hello"]


# 2. The server's error event


class TestServerError:
    async def test_async_server_error_stops_and_closes_the_source(self):
        server = RealtimeServer(error_after_first_text)
        source = AsyncSource("Hello", then=forever)
        chunks: list[bytes] = []
        with Watch() as watch:
            async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
                error, elapsed = await deadline(
                    collect(client.tts.stream_websocket(source), chunks)
                )
            await settle()
        conn = await asyncio.to_thread(server.stop)
        assert isinstance(error, WebSocketError)
        assert "Reference not found" in str(error)
        assert chunks == [b"a"]
        assert elapsed < WAIT_LIMIT + SLACK
        assert source.closed
        assert conn.close_code == 1000
        assert watch.unhandled == []

    def test_sync_server_error_stops_the_source(self):
        source = SyncSource("Hello", *["more"] * 50, delay=0.02)
        server, client = serve(error_after_first_text)
        pulled_at_error: list[int] = []

        def consume() -> None:
            try:
                list(client.tts.stream_websocket(source))
            except WebSocketError:
                pulled_at_error.append(source.pulled)
                raise

        with client:
            error, _ = in_thread(consume)
        conn = server.stop()
        assert isinstance(error, WebSocketError)
        assert "Reference not found" in str(error)
        assert source.closed.wait(2)
        # At most one more pull once the stream has ended (contract, sync).
        assert source.pulled <= pulled_at_error[0] + 1
        assert conn.close_code == 1000


# 3. The text source raises


class TestSourceRaises:
    async def test_async_the_source_s_own_exception_object(self):
        boom = Boom("model call failed")

        async def fail() -> None:
            raise boom

        server = RealtimeServer(quiet)
        with Watch() as watch:
            async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
                error, elapsed = await deadline(
                    collect(
                        client.tts.stream_websocket(AsyncSource("Hello", then=fail)),
                        [],
                    )
                )
            await settle()
        conn = await asyncio.to_thread(server.stop)
        assert error is boom
        assert elapsed < WAIT_LIMIT + SLACK
        assert conn.close_code == 1000
        assert watch.unhandled == []

    async def test_async_a_finish_right_after_the_error_does_not_hide_it(self):
        def finish_soon(conn: Connection) -> None:
            conn.recv()
            conn.recv()
            time.sleep(0.05)
            conn.send({"event": "finish", "reason": "stop"})

        boom = Boom("model call failed")

        async def fail() -> None:
            raise boom

        server = RealtimeServer(finish_soon)
        async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
            error, _ = await deadline(
                collect(
                    client.tts.stream_websocket(AsyncSource("Hello", then=fail)), []
                )
            )
        await asyncio.to_thread(server.stop)
        assert error is boom

    async def test_async_a_source_cancelled_by_itself(self):
        async def cancelled() -> None:
            raise asyncio.CancelledError

        server = RealtimeServer(quiet)
        async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
            error, _ = await deadline(
                collect(
                    client.tts.stream_websocket(AsyncSource("Hello", then=cancelled)),
                    [],
                )
            )
        await asyncio.to_thread(server.stop)
        assert isinstance(error, WebSocketError)
        assert "cancelled" in str(error)

    async def test_async_an_item_that_cannot_be_sent(self):
        server = RealtimeServer(quiet)
        async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
            error, _ = await deadline(
                collect(client.tts.stream_websocket(AsyncSource("Hello", 42)), [])
            )
        await asyncio.to_thread(server.stop)
        assert isinstance(error, Exception) and not isinstance(error, WebSocketError)

    async def test_async_a_base_exception_from_the_source_is_wrapped(self):
        """Identity holds for Exception subclasses. A direct BaseException
        subclass ends the stream with a WebSocketError that carries it."""

        class Abort(BaseException):
            pass

        abort = Abort()

        async def fail() -> None:
            raise abort

        server = RealtimeServer(quiet)
        with Watch() as watch:
            async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
                error, elapsed = await deadline(
                    collect(
                        client.tts.stream_websocket(AsyncSource("Hello", then=fail)),
                        [],
                    )
                )
            await settle()
        conn = await asyncio.to_thread(server.stop)
        assert isinstance(error, WebSocketError)
        assert str(error) == "WebSocket session ended unexpectedly"
        assert error.__cause__ is abort
        assert elapsed < WAIT_LIMIT + SLACK
        assert conn.close_code == 1000
        assert watch.unhandled == []

    def test_sync_an_item_that_cannot_be_sent(self):
        server, client = serve(quiet)
        source = SyncSource("Hello", 42)
        with client:
            error, _ = in_thread(lambda: list(client.tts.stream_websocket(source)))
        server.stop()
        assert isinstance(error, Exception) and not isinstance(error, WebSocketError)
        assert source.closed.wait(2)

    async def test_async_a_source_whose_methods_live_on_its_type(self):
        """Python looks up __aiter__ / __anext__ on the type, as `async for`
        does. A source that hides them as instance attributes (a proxy, for
        example) works, as on 1.9.0."""

        async def words() -> Any:
            yield "Hello"

        class Proxy:
            def __getattribute__(self, name: str) -> Any:
                if name == "__aiter__":
                    raise AttributeError(name)
                return object.__getattribute__(self, name)

            def __aiter__(self) -> Any:
                return words()

        server = RealtimeServer(finishing)
        chunks: list[bytes] = []
        async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
            error, _ = await deadline(
                collect(client.tts.stream_websocket(Proxy()), chunks)
            )
        await asyncio.to_thread(server.stop)
        assert error is None
        assert chunks == [b"<Hello>"]

    async def test_async_a_source_that_fails_to_start(self):
        boom = Boom("cannot start")

        class Source:
            def __aiter__(self) -> Any:
                raise boom

        server = RealtimeServer(finishing)
        with Watch() as watch:
            async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
                error, elapsed = await deadline(
                    collect(client.tts.stream_websocket(Source()), [])
                )
            await settle()
        await asyncio.to_thread(server.stop)
        assert error is boom
        assert elapsed < WAIT_LIMIT + SLACK
        assert watch.unhandled == []

    async def test_async_all_audio_read_before_the_error_is_delivered(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        """Whatever the SDK has read from the socket reaches the caller, even
        while the caller is still busy with an earlier chunk."""
        read: list[bytes] = []
        receive_bytes = AsyncWebSocketSession.receive_bytes

        async def recording(self: Any, *args: Any, **kwargs: Any) -> bytes:
            message = await receive_bytes(self, *args, **kwargs)
            event = ormsgpack.unpackb(message)
            if event.get("event") == "audio":
                read.append(event["audio"])
            return message

        monkeypatch.setattr(AsyncWebSocketSession, "receive_bytes", recording)
        boom = Boom("source failed")

        async def fail_later() -> None:
            await asyncio.sleep(0.3)
            raise boom

        server = RealtimeServer(three_chunks_after_first_text)
        received: list[bytes] = []
        with Watch() as watch:
            async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
                stream = client.tts.stream_websocket(
                    AsyncSource("word", then=fail_later)
                )

                async def slow_caller() -> None:
                    async for chunk in stream:
                        received.append(chunk)
                        await asyncio.sleep(0.6)  # busy while the rest arrives

                error, _ = await deadline(slow_caller())
            await settle()
        await asyncio.to_thread(server.stop)
        assert error is boom
        assert received == read
        assert received[:1] == [b"A"]
        assert watch.unhandled == []

    async def test_async_a_source_cancelled_while_starting(self):
        """CancelledError from __aiter__() is the source's, not the caller's."""

        class Source:
            def __aiter__(self) -> Any:
                raise asyncio.CancelledError

        server = RealtimeServer(finishing)
        async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
            error, _ = await deadline(
                collect(client.tts.stream_websocket(Source()), [])
            )
        await asyncio.to_thread(server.stop)
        assert isinstance(error, WebSocketError)
        assert str(error) == "text_stream was cancelled"

    async def test_async_a_source_that_cancels_its_own_task(self):
        """The source cancels the task it runs in (the SDK's sender) and then
        yields: the cancel lands in the SDK's write, not in a pull. Still the
        source's cancel, not the caller's: reported within the wait limit."""
        closed: list[bool] = []

        async def source() -> Any:
            try:
                current = asyncio.current_task()
                assert current is not None
                current.cancel()
                yield "last"
            finally:
                closed.append(True)

        server = RealtimeServer(quiet)
        with Watch() as watch:
            async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
                error, elapsed = await deadline(
                    collect(client.tts.stream_websocket(source()), [])
                )
            await settle()
        await asyncio.to_thread(server.stop)
        assert isinstance(error, WebSocketError)
        assert str(error) == "text_stream was cancelled"
        assert elapsed < WAIT_LIMIT + SLACK
        assert closed
        assert watch.unhandled == []

    @pytest.mark.parametrize("server_finishes", [True, False])
    async def test_async_a_self_cancel_is_reported_before_the_source_s_cleanup(
        self, server_finishes: bool
    ):
        """As above, with a slow cleanup in the source. The cancel is the
        outcome from the moment it lands, not once the cleanup is over: a
        finish the server sends meanwhile does not turn it into an empty
        success, and a silent server does not keep the caller waiting."""
        in_cleanup = threading.Event()
        release = asyncio.Event()

        async def source() -> Any:
            try:
                current = asyncio.current_task()
                assert current is not None
                current.cancel()
                yield "last"
            finally:
                in_cleanup.set()
                await release.wait()

        def script(conn: Connection) -> None:
            conn.recv()
            assert in_cleanup.wait(HANG)
            if server_finishes:
                conn.send({"event": "finish", "reason": "stop"})
            conn.wait_gone()

        server = RealtimeServer(script)
        with Watch() as watch:
            async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
                error, elapsed = await deadline(
                    collect(client.tts.stream_websocket(source()), [])
                )
                release.set()
            await settle()
        await asyncio.to_thread(server.stop)
        assert isinstance(error, WebSocketError)
        assert str(error) == "text_stream was cancelled"
        assert elapsed < WAIT_LIMIT + SLACK
        assert watch.unhandled == []

    @pytest.mark.parametrize("shape", ["static __aiter__", "property __anext__"])
    async def test_async_a_source_bound_the_way_async_for_binds_it(self, shape: str):
        """Whatever `async for` accepts is accepted: the methods are looked up
        on the type and bound as descriptors, so a staticmethod __aiter__ or a
        property that returns __anext__ work, as on 1.9.0."""

        async def words() -> Any:
            yield "Hello"

        class StaticAiter:
            __aiter__ = staticmethod(words)

        class PropertyAnext:
            def __init__(self) -> None:
                self._words = words()

            def __aiter__(self) -> Any:
                return self

            @property
            def __anext__(self) -> Any:
                return self._words.__anext__

        source = StaticAiter() if shape == "static __aiter__" else PropertyAnext()
        assert [w async for w in source] == ["Hello"]  # what Python itself accepts
        source = StaticAiter() if shape == "static __aiter__" else PropertyAnext()

        server = RealtimeServer(finishing)
        chunks: list[bytes] = []
        async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
            error, _ = await deadline(
                collect(client.tts.stream_websocket(source), chunks)
            )
        await asyncio.to_thread(server.stop)
        assert error is None
        assert chunks == [b"<Hello>"]

    async def test_async_a_source_raising_stop_iteration_while_starting(self):
        """StopIteration cannot pass through a generator (Python turns it into
        RuntimeError); the SDK says what happened and keeps it as the cause."""
        stop = StopAsyncIteration()

        class Source:
            def __aiter__(self) -> Any:
                raise stop

        server = RealtimeServer(finishing)
        async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
            error, _ = await deadline(
                collect(client.tts.stream_websocket(Source()), [])
            )
        await asyncio.to_thread(server.stop)
        assert isinstance(error, WebSocketError)
        assert "text_stream" in str(error)
        assert error.__cause__ is stop

    async def test_async_a_source_that_is_not_async_iterable(self):
        """A plain list given to the async stream: TypeError at the call,
        naming the type and what to use instead, before any connection."""
        server = RealtimeServer(finishing)
        async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
            with pytest.raises(TypeError) as caught:
                client.tts.stream_websocket(["Hello"])  # type: ignore[arg-type]
        assert "list" in str(caught.value)
        assert "FishAudio" in str(caught.value)
        assert server.connection is None
        server.close()

    def test_sync_a_source_cancelled_while_starting(self):
        """A sync source that runs asyncio itself while it starts (here
        asyncio.run() of a coroutine that is cancelled): its CancelledError
        would look like a cancel of the caller's own task if the stream is
        consumed from async code, so it becomes WebSocketError, the cause
        kept, as in async."""

        async def fetch_prompt() -> str:
            current = asyncio.current_task()
            assert current is not None
            current.cancel()
            await asyncio.sleep(0)
            return "never"

        class Source:
            def __iter__(self) -> Any:
                return iter([asyncio.run(fetch_prompt())])

        server, client = serve(finishing)
        with client:
            error, _ = in_thread(lambda: list(client.tts.stream_websocket(Source())))
        server.stop()
        assert isinstance(error, WebSocketError)
        assert str(error) == "text_stream was cancelled"
        assert isinstance(error.__cause__, asyncio.CancelledError)

    def test_sync_a_source_raising_stop_iteration_while_starting(self):
        stop = StopIteration()

        class Source:
            def __iter__(self) -> Any:
                raise stop

        server, client = serve(finishing)
        with client:
            error, _ = in_thread(lambda: list(client.tts.stream_websocket(Source())))
        server.stop()
        assert isinstance(error, WebSocketError)
        assert "text_stream" in str(error)
        assert error.__cause__ is stop

    def test_sync_the_end_and_its_error_are_published_together(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        """The sender thread records the source's error while the caller's
        thread reads. The reader never sees "ended" without the error: here
        the sender stops right after the first value record() stores, for long
        enough that the reader looks several times."""
        from fishaudio.resources import realtime, tts

        boom = Boom("model call failed")
        armed = threading.local()

        class PausedAfterFirstStore(realtime.SyncTTSSession):
            def record(self, error: BaseException | None) -> None:
                armed.on = error is boom
                try:
                    super().record(error)
                finally:
                    armed.on = False

            def __setattr__(self, name: str, value: Any) -> None:
                super().__setattr__(name, value)
                if getattr(armed, "on", False):
                    armed.on = False
                    time.sleep(4 * realtime._POLL_SECONDS)

        def fail() -> None:
            raise boom

        def script(conn: Connection) -> None:
            conn.recv()
            conn.wait_gone()

        monkeypatch.setattr(tts, "SyncTTSSession", PausedAfterFirstStore)
        server, client = serve(script)
        with client:
            error, _ = in_thread(
                lambda: list(
                    client.tts.stream_websocket(SyncSource("Hello", then=fail))
                )
            )
        server.stop()
        assert error is boom

    def test_sync_a_source_that_fails_to_start(self):
        boom = Boom("cannot start")

        class Source:
            def __iter__(self) -> Any:
                raise boom

        server, client = serve(finishing)
        with client:
            error, elapsed = in_thread(
                lambda: list(client.tts.stream_websocket(Source()))
            )
        server.stop()
        assert error is boom
        assert elapsed < WAIT_LIMIT + SLACK

    def test_sync_the_source_s_own_exception_object(self):
        boom = Boom("model call failed")

        def fail() -> None:
            raise boom

        server, client = serve(quiet)
        with client:
            error, elapsed = in_thread(
                lambda: list(
                    client.tts.stream_websocket(SyncSource("Hello", then=fail))
                )
            )
        conn = server.stop()
        assert error is boom
        assert elapsed < WAIT_LIMIT + SLACK
        assert conn.close_code == 1000


# 4. A slow text source


class TestSlowSource:
    async def test_async_audio_flows_while_the_source_waits_then_stop_cancels_it(self):
        server = RealtimeServer(finishing)
        source = AsyncSource("Hello", then=forever)
        got_first = 0.0
        async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
            stream = client.tts.stream_websocket(source)
            started = time.monotonic()
            first, _ = await deadline(stream.__anext__())
            got_first = time.monotonic() - started
            result, elapsed = await deadline(stream.aclose())
        await asyncio.to_thread(server.stop)
        assert first == b"<Hello>"
        assert got_first < 2
        assert result is None
        assert elapsed < WAIT_LIMIT + SLACK
        assert source.cancelled and source.closed

    def test_sync_stopping_while_the_source_blocks_returns_at_once(self):
        release = threading.Event()
        closed = threading.Event()
        pulled_after_release = []

        def source() -> Any:
            try:
                yield "Hello"
                release.wait(10)  # blocked in next(): the SDK cannot interrupt this
                while True:
                    pulled_after_release.append(1)
                    yield "more"
                    time.sleep(0.01)
            finally:
                closed.set()

        server, client = serve(finishing)

        def take_one() -> bytes:
            stream = client.tts.stream_websocket(source())
            first = next(stream)
            stream.close()
            return first

        with client:
            first, elapsed = in_thread(take_one)
            release.set()
            # The pull in flight may finish; then the SDK closes the generator.
            assert closed.wait(2)
        conn = server.stop()
        assert first == b"<Hello>"
        assert elapsed < WAIT_LIMIT + SLACK
        assert len(pulled_after_release) <= 1
        assert [m["event"] for m in conn.received] == ["start", "text"]


# 5. The caller stops early


class TestCallerStops:
    async def test_async_aclose_returns_none_and_closes_everything(self):
        server = RealtimeServer(finishing)
        source = AsyncSource(*["word"] * 20, then=forever)
        with Watch() as watch:
            async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
                stream = client.tts.stream_websocket(source)
                first, _ = await deadline(stream.__anext__())
                assert isinstance(first, bytes), first
                result, elapsed = await deadline(stream.aclose())
            await settle()
        conn = await asyncio.to_thread(server.stop)
        assert result is None  # not BaseExceptionGroup([GeneratorExit])
        assert elapsed < WAIT_LIMIT + SLACK
        assert source.closed
        assert conn.close_code == 1000
        assert watch.unhandled == []

    async def test_async_a_slow_source_cleanup_is_left_to_finish(self):
        """aclose() returns within the wait limit; the source's own cleanup,
        if it takes longer, carries on in the background and is not cut."""
        cleanup: list[str] = []
        release = asyncio.Event()

        async def source() -> Any:
            try:
                yield "word"
                await forever()
            finally:
                cleanup.append("started")
                await release.wait()
                cleanup.append("finished")

        server = RealtimeServer(finishing)
        with Watch() as watch:
            async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
                stream = client.tts.stream_websocket(source())
                first, _ = await deadline(stream.__anext__())
                assert isinstance(first, bytes), first
                try:
                    result, elapsed = await deadline(stream.aclose())
                    at_return = list(cleanup)
                finally:
                    release.set()
                until = time.monotonic() + HANG
                while cleanup != ["started", "finished"] and time.monotonic() < until:
                    await asyncio.sleep(0.01)
            await settle()
        await asyncio.to_thread(server.stop)
        assert result is None
        assert elapsed < WAIT_LIMIT + SLACK
        assert at_return == ["started"]  # aclose() did not wait for the cleanup
        assert cleanup == ["started", "finished"]  # and the cleanup was not cut
        assert watch.unhandled == []

    async def test_async_a_source_whose_cleanup_fails_is_logged_not_raised(
        self, caplog: pytest.LogCaptureFixture
    ):
        """Anything after the outcome is logged at debug level, never raised."""

        async def source() -> Any:
            try:
                yield "Hello"
                await forever()
            finally:
                raise Boom("cleanup failed")

        server = RealtimeServer(finishing)
        caplog.set_level(logging.DEBUG, logger="fishaudio.resources.realtime")
        with Watch() as watch:
            async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
                stream = client.tts.stream_websocket(source())
                first, _ = await deadline(stream.__anext__())
                assert isinstance(first, bytes), first
                result, elapsed = await deadline(stream.aclose())
            await settle()
        conn = await asyncio.to_thread(server.stop)
        assert result is None
        assert elapsed < WAIT_LIMIT + SLACK
        assert conn.close_code == 1000
        assert watch.unhandled == []
        assert any(
            r.exc_info and isinstance(r.exc_info[1], Boom) for r in caplog.records
        )

    def test_sync_a_source_whose_cleanup_fails_is_logged_not_raised(
        self, caplog: pytest.LogCaptureFixture
    ):
        def source() -> Any:
            try:
                yield "Hello"
                time.sleep(0.3)  # the caller closes the stream meanwhile
                yield "world"  # dropped; the SDK closes the source here
            finally:
                raise Boom("cleanup failed")

        server, client = serve(finishing)
        caplog.set_level(logging.DEBUG, logger="fishaudio.resources.realtime")

        def leave_early() -> None:
            stream = client.tts.stream_websocket(source())
            next(stream)
            stream.close()

        with client:
            result, elapsed = in_thread(leave_early)
        conn = server.stop()
        assert result is None
        assert elapsed < SYNC_CLOSE_LIMIT + SLACK
        assert conn.close_code == 1000
        logged = [r for r in caplog.records if r.exc_info]
        for _ in range(20):  # the sender thread closes the source on its own time
            if any(isinstance(r.exc_info[1], Boom) for r in logged):
                break
            time.sleep(0.05)
            logged = [r for r in caplog.records if r.exc_info]
        assert any(isinstance(r.exc_info[1], Boom) for r in logged)

    async def test_async_break_does_not_cancel_the_caller(self):
        server = RealtimeServer(finishing)
        with Watch() as watch:
            async with AsyncFishAudio(api_key="k", base_url=server.url) as client:

                async def leave_early() -> str:
                    async for _ in client.tts.stream_websocket(
                        AsyncSource(*["word"] * 20, then=forever)
                    ):
                        break
                    await asyncio.sleep(
                        0.5
                    )  # main on httpx-ws 0.9+: CancelledError here
                    return "carried on"

                result, _ = await deadline(leave_early())
            await settle()
        await asyncio.to_thread(server.stop)
        assert result == "carried on"
        assert watch.unhandled == []

    def test_sync_close_with_unread_audio_is_prompt(self):
        """httpx-ws's reader thread puts each frame in a bounded queue; with
        nobody reading it, the reader must not hold up the close."""
        server = RealtimeServer(backlog)
        client = FishAudio(api_key="test-key", base_url=server.url)

        def leave_early() -> float:
            stream = client.tts.stream_websocket(
                SyncSource(*["word"] * 5, delay=0.5),
                ws_options=WebSocketOptions(queue_size=1),
            )
            next(stream)
            time.sleep(0.3)  # the backlog arrives
            started = time.monotonic()
            stream.close()
            return time.monotonic() - started

        with client:
            closing, _ = in_thread(leave_early, seconds=12)
        conn = server.stop()
        assert closing < SYNC_CLOSE_LIMIT + SLACK
        assert conn.close_code == 1000

    def test_sync_break_stops_the_sender_and_closes(self):
        source = SyncSource(*["word"] * 50, delay=0.02)
        server, client = serve(finishing)
        pulled_at_break: list[int] = []

        def leave_early() -> None:
            for _ in client.tts.stream_websocket(source):
                pulled_at_break.append(source.pulled)
                break

        with client:
            result, _ = in_thread(leave_early)
            assert source.closed.wait(2)
        conn = server.stop()
        assert result is None
        # At most one more pull once the stream has ended (contract, sync).
        assert source.pulled <= pulled_at_break[0] + 1
        assert conn.close_code == 1000


# 6. The caller's task is cancelled


class TestCallerCancelled:
    async def test_async_cancel_is_delivered_and_the_source_closed(self):
        server = RealtimeServer(finishing)
        source = AsyncSource("Hello", then=forever)
        chunks: list[bytes] = []
        with Watch() as watch:
            async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
                caught: list[BaseException] = []

                async def consume() -> None:
                    try:
                        await collect(client.tts.stream_websocket(source), chunks)
                    except BaseException as e:
                        caught.append(e)
                        raise

                task = asyncio.ensure_future(consume())
                await first_audio(task, chunks)
                task.cancel("caller's own cancel")
                _, elapsed = await deadline(task)
            await settle()
        conn = await asyncio.to_thread(server.stop)
        assert task.cancelled()
        # What reached the caller's code is its own cancel, unchanged.
        assert isinstance(caught[0], asyncio.CancelledError)
        assert "caller's own cancel" in str(caught[0])
        assert elapsed < WAIT_LIMIT + SLACK
        assert source.closed
        assert conn.close_code == 1000
        assert watch.unhandled == []

    async def test_async_second_cancel_during_cleanup_is_raised_at_once(self):
        release = asyncio.Event()

        async def slow_cleanup_source() -> Any:
            try:
                yield "Hello"
                await forever()
            finally:
                await release.wait()  # a cleanup that takes its time

        server = RealtimeServer(finishing)
        chunks: list[bytes] = []
        with Watch() as watch:
            async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
                task = asyncio.ensure_future(
                    collect(client.tts.stream_websocket(slow_cleanup_source()), chunks)
                )
                await first_audio(task, chunks)
                task.cancel()
                await asyncio.sleep(0.1)
                assert not task.done()  # still in cleanup: the second cancel matters
                task.cancel()
                result, elapsed = await deadline(task)
                release.set()
                await asyncio.sleep(1.6)  # let the SDK finish closing
            await settle()
        await asyncio.to_thread(server.stop)
        assert task.cancelled()
        assert isinstance(result, asyncio.CancelledError)
        assert elapsed < 0.5
        assert watch.unhandled == []


class TestCallerCancelledWhileConnecting:
    async def test_async_the_handshake_does_not_outlive_the_call(self):
        """A server that accepts the TCP connection and never answers the
        upgrade: once the caller is cancelled, nothing keeps connecting."""
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        accepted: list[socket.socket] = []
        upgrade_requested = threading.Event()

        def accept() -> None:
            conn, _ = listener.accept()
            accepted.append(conn)
            conn.settimeout(HANG)
            request = b""
            while b"\r\n\r\n" not in request:  # read the upgrade, never answer
                data = conn.recv(65536)
                if not data:
                    return
                request += data
            upgrade_requested.set()

        acceptor = threading.Thread(target=accept, daemon=True)
        acceptor.start()
        try:
            with Watch() as watch:
                async with AsyncFishAudio(
                    api_key="k", base_url=f"http://127.0.0.1:{port}"
                ) as client:
                    task = asyncio.ensure_future(
                        collect(client.tts.stream_websocket(AsyncSource("word")), [])
                    )
                    # The upgrade request was sent; the SDK waits for the answer.
                    assert await asyncio.to_thread(upgrade_requested.wait, HANG)
                    task.cancel()
                    _, elapsed = await deadline(asyncio.wait({task}))
                    assert task.cancelled()
                    assert elapsed < WAIT_LIMIT + SLACK

                    # The connection attempt was dropped with the call.
                    await asyncio.to_thread(acceptor.join, 2)
                    conn = accepted[0]
                    conn.settimeout(WAIT_LIMIT)
                    with contextlib.suppress(ConnectionError):
                        while conn.recv(65536):
                            pass  # EOF (or a reset): the client let go
                await settle()
            assert watch.unhandled == []
        finally:
            listener.close()
            for conn in accepted:
                conn.close()


# 7. The network drops


class TestNetworkDrops:
    async def test_async_connection_lost(self):
        server = RealtimeServer(drop_after_first_text)
        source = AsyncSource("Hello", then=forever)
        chunks: list[bytes] = []
        with Watch() as watch:
            async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
                error, elapsed = await deadline(
                    collect(client.tts.stream_websocket(source), chunks)
                )
            await settle()
        await asyncio.to_thread(server.stop)
        assert_caught_as_on_1_9(error)
        assert chunks == [b"a"]
        assert elapsed < WAIT_LIMIT + SLACK
        assert source.closed
        assert watch.unhandled == []

    async def test_async_the_cause_is_kept_when_the_connection_fails_behind_unread_audio(
        self,
    ):
        """The caller is slow, audio waits unread, and the connection ends
        behind it: the server closes (1001) while a short keepalive runs. On
        httpx-ws 0.7.2 / 0.8.x this fails in httpx-ws's own background task
        (the pong is stuck behind the audio); on 0.9+ it arrives as a
        disconnect. Either way the cause is kept."""

        def close_behind_audio(conn: Connection) -> None:
            conn.recv()
            conn.recv()
            for chunk in (b"A", b"B"):
                conn.send({"event": "audio", "audio": chunk})
            conn.close(1001, "going away")

        server = RealtimeServer(close_behind_audio)
        received: list[bytes] = []
        async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
            stream = client.tts.stream_websocket(
                AsyncSource("one", then=forever),
                ws_options=WebSocketOptions(
                    keepalive_ping_interval_seconds=0.12,
                    keepalive_ping_timeout_seconds=0.12,
                ),
            )

            async def slow_caller() -> None:
                async for chunk in stream:
                    received.append(chunk)
                    await asyncio.sleep(0.3)

            error, _ = await deadline(slow_caller())
        await asyncio.to_thread(server.stop)
        assert isinstance(error, WebSocketError)
        assert str(error) != "WebSocket session ended unexpectedly"
        assert error.__cause__ is not None

    async def test_async_a_write_that_fails_is_connection_lost(self):
        """One write of text fails in the transport while the server keeps
        sending audio and then finishes. Same as sync: connection lost, with
        the transport's error kept as the cause."""
        import httpcore
        from httpcore._backends.anyio import AnyIOStream

        write = AnyIOStream.write
        failure = httpcore.WriteError("transport write failed")
        failed = threading.Event()

        async def failing(self: Any, buffer: bytes, timeout: Any = None) -> None:
            if len(buffer) > 500:  # the text item, not the start message
                failed.set()
                raise failure
            await write(self, buffer, timeout)

        def keeps_talking(conn: Connection) -> None:
            conn.recv()
            assert failed.wait(2)
            for _ in range(16):
                conn.send({"event": "audio", "audio": b"a"})
                time.sleep(0.05)
            conn.send({"event": "finish", "reason": "stop"})

        server = RealtimeServer(keeps_talking)
        with pytest.MonkeyPatch.context() as mp, Watch() as watch:
            mp.setattr(AnyIOStream, "write", failing)
            async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
                error, _ = await deadline(
                    collect(client.tts.stream_websocket(AsyncSource("x" * 700)), [])
                )
            await settle()
        await asyncio.to_thread(server.stop)
        assert isinstance(error, WebSocketError)
        assert str(error) == "WebSocket connection lost"
        assert error.__cause__ is not None
        assert watch.unhandled == []

    async def test_async_a_source_whose_cleanup_fails_after_a_failed_write(
        self, caplog: pytest.LogCaptureFixture
    ):
        """The write of an item fails, so the SDK closes the source where it
        waits, at its yield, and the source's cleanup raises. The caller gets
        the connection loss; the cleanup's error is logged, never raised."""
        import httpcore
        from httpcore._backends.anyio import AnyIOStream

        write = AnyIOStream.write

        async def failing(self: Any, buffer: bytes, timeout: Any = None) -> None:
            if len(buffer) > 500:  # the text item, not the start message
                raise httpcore.WriteError("transport write failed")
            await write(self, buffer, timeout)

        async def source() -> Any:
            try:
                yield "x" * 700
                await forever()
            finally:
                raise Boom("cleanup failed")

        def script(conn: Connection) -> None:
            conn.recv()
            conn.wait_gone()

        server = RealtimeServer(script)
        caplog.set_level(logging.DEBUG, logger="fishaudio.resources.realtime")
        with pytest.MonkeyPatch.context() as mp, Watch() as watch:
            mp.setattr(AnyIOStream, "write", failing)
            async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
                error, _ = await deadline(
                    collect(client.tts.stream_websocket(source()), [])
                )
            await settle()
        await asyncio.to_thread(server.stop)
        assert isinstance(error, WebSocketError)
        assert str(error) == "WebSocket connection lost"
        assert watch.unhandled == []
        assert any(
            r.exc_info and isinstance(r.exc_info[1], Boom) for r in caplog.records
        )

    async def test_async_the_start_message_cannot_be_written(self):
        """The start message, the first frame after the handshake, cannot be
        written: connection lost, the cause kept, and the text source is
        never asked for its iterator."""
        import httpcore
        from httpcore._backends.anyio import AnyIOStream

        write = AnyIOStream.write
        writes: list[int] = []
        failure = httpcore.WriteError("transport write failed")

        async def failing(self: Any, buffer: bytes, timeout: Any = None) -> None:
            if buffer[:1] == b"\x82" and not writes:  # the first binary frame
                writes.append(len(buffer))
                raise failure
            await write(self, buffer, timeout)

        def script(conn: Connection) -> None:
            conn.wait_gone()

        source = AsyncSource("Hello")
        server = RealtimeServer(script)
        with pytest.MonkeyPatch.context() as mp, Watch() as watch:
            mp.setattr(AnyIOStream, "write", failing)
            async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
                error, _ = await deadline(
                    collect(client.tts.stream_websocket(source), [])
                )
            await settle()
        await asyncio.to_thread(server.stop)
        assert_caught_as_on_1_9(error)  # the cause is httpx-ws's own
        assert writes  # the start message was the write that failed
        assert source.iterators == 0  # never asked for its iterator
        assert source.pulled == 0
        assert watch.unhandled == []

    def test_sync_the_start_message_cannot_be_written(self):
        """As above, sync."""
        import httpcore
        from httpcore._backends.sync import SyncStream

        write = SyncStream.write
        writes: list[int] = []
        failure = httpcore.WriteError("transport write failed")

        def failing(self: Any, data: bytes, timeout: Any = None) -> None:
            if data[:1] == b"\x82" and not writes:  # the first binary frame
                writes.append(len(data))
                raise failure
            write(self, data, timeout)

        def script(conn: Connection) -> None:
            conn.wait_gone()

        source = SyncSource("Hello")
        server, client = serve(script)
        with pytest.MonkeyPatch.context() as mp, client:
            mp.setattr(SyncStream, "write", failing)
            error, _ = in_thread(lambda: list(client.tts.stream_websocket(source)))
        server.stop()
        assert_caught_as_on_1_9(error)  # the cause is httpx-ws's own
        assert writes  # the start message was the write that failed
        assert source.iterators == 0  # never asked for its iterator
        assert source.pulled == 0

    def test_sync_a_write_that_fails_is_not_hidden_by_a_later_finish(self):
        """One write fails (the text never reaches the server) while the
        server keeps sending audio and then finishes. The caller must not get
        a normal end: the text it gave was not all sent."""
        import httpcore
        from httpcore._backends.sync import SyncStream

        write = SyncStream.write
        failure = httpcore.WriteTimeout("transport write timed out")
        failed = threading.Event()

        def failing(self: Any, data: bytes, timeout: Any = None) -> None:
            if len(data) > 500:  # the text item, not the start message
                failed.set()
                raise failure
            write(self, data, timeout)

        def keeps_talking(conn: Connection) -> None:
            conn.recv()
            assert failed.wait(2)
            for _ in range(16):
                conn.send({"event": "audio", "audio": b"a"})
                time.sleep(0.05)
            conn.send({"event": "finish", "reason": "stop"})

        server, client = serve(keeps_talking)
        with pytest.MonkeyPatch.context() as mp, client:
            mp.setattr(SyncStream, "write", failing)
            error, _ = in_thread(lambda: list(client.tts.stream_websocket(["x" * 700])))
        server.stop()
        assert isinstance(error, WebSocketError)
        assert str(error) == "WebSocket connection lost"

    def test_sync_connection_lost(self):
        source = SyncSource("Hello", then=lambda: time.sleep(10))
        server, client = serve(drop_after_first_text)
        with client:
            error, _ = in_thread(lambda: list(client.tts.stream_websocket(source)))
        server.stop()
        assert_caught_as_on_1_9(error)

    async def test_async_a_1_9_handler_still_catches_the_drop(self):
        server = RealtimeServer(drop_after_first_text)
        caught = []

        async def as_on_1_9(client: AsyncFishAudio) -> None:
            try:
                async for _ in client.tts.stream_websocket(
                    AsyncSource("Hello", then=forever)
                ):
                    pass
            except WebSocketNetworkError as e:  # 1.9.0 code
                caught.append(e)

        async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
            result, _ = await deadline(as_on_1_9(client))
        await asyncio.to_thread(server.stop)
        assert result is None
        assert len(caught) == 1
        assert_caught_as_on_1_9(caught[0])

    def test_sync_a_1_9_handler_still_catches_the_drop(self):
        server, client = serve(drop_after_first_text)
        caught = []

        def as_on_1_9() -> None:
            try:
                for _ in client.tts.stream_websocket(
                    SyncSource("Hello", then=lambda: time.sleep(10))
                ):
                    pass
            except WebSocketNetworkError as e:  # 1.9.0 code
                caught.append(e)

        with client:
            result, _ = in_thread(as_on_1_9)
        server.stop()
        assert result is None
        assert len(caught) == 1
        assert_caught_as_on_1_9(caught[0])


# 8. A write fails after the server's error has been read


class TestWriteFailsAfterServerError:
    async def test_async_the_server_s_error_is_kept(self):
        closed = []

        async def chatty() -> Any:
            try:
                while True:
                    yield "more text"
                    await asyncio.sleep(0.02)
            finally:
                closed.append(True)

        server = RealtimeServer(error_then_drop)
        with Watch() as watch:
            async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
                error, _ = await deadline(
                    collect(client.tts.stream_websocket(chatty()), [])
                )
                assert closed  # stopped and closed by the time the error is raised
            await settle()
        await asyncio.to_thread(server.stop)
        assert isinstance(error, WebSocketError)
        assert "Reference not found" in str(error)
        assert watch.unhandled == []

    async def test_async_a_write_in_flight_when_the_error_is_read(self):
        """Forced: the server stops reading, so a large write is blocked in the
        socket, then reports its error and drops the connection. The error is
        read while the write is in flight; the SDK cancels that write (the
        socket stays open until it has, so a failing socket cannot end it
        instead) and the caller gets the server's error."""
        write_cancelled = threading.Event()

        def stall_error_drop(conn: Connection) -> None:
            conn.recv()
            time.sleep(0.3)  # the client's writes fill the buffers meanwhile
            conn.send({"event": "error", "error": "Reference not found"})
            write_cancelled.wait(HANG / 2)  # bounded, so a missing cancel fails
            conn.drop()

        writes: list[str] = []
        send_bytes = AsyncWebSocketSession.send_bytes

        async def tracking(self: Any, data: bytes) -> None:
            writes.append("started")
            try:
                await send_bytes(self, data)
            except asyncio.CancelledError:
                writes.append("cancelled")
                write_cancelled.set()
                raise
            except Exception:
                writes.append("failed")
                raise
            writes.append("done")

        async def flood() -> Any:
            while True:
                yield "x" * 1_000_000

        server = RealtimeServer(stall_error_drop)
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(AsyncWebSocketSession, "send_bytes", tracking)
            async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
                error, _ = await deadline(
                    collect(client.tts.stream_websocket(flood()), [])
                )
        await asyncio.to_thread(server.stop)
        assert isinstance(error, WebSocketError)
        assert "Reference not found" in str(error)
        assert writes[-1] == "cancelled"  # the write in flight was cancelled

    def test_sync_a_write_that_fails_after_the_error_is_read(
        self, caplog: pytest.LogCaptureFixture
    ):
        """Forced: as above, sync. The sender's write cannot be cancelled; it
        fails when the connection goes. The caller gets the server's error and
        the failed write is logged at debug level."""

        def stall_error_drop(conn: Connection) -> None:
            conn.recv()
            time.sleep(0.3)
            conn.send({"event": "error", "error": "Reference not found"})
            time.sleep(0.3)
            conn.drop()

        def flood() -> Any:
            while True:
                yield "x" * 1_000_000

        server, client = serve(stall_error_drop)
        with caplog.at_level(logging.DEBUG, logger="fishaudio.resources.realtime"):
            with client:
                error, _ = in_thread(lambda: list(client.tts.stream_websocket(flood())))
            time.sleep(0.5)  # the sender thread's failed write
        server.stop()
        assert isinstance(error, WebSocketError)
        assert "Reference not found" in str(error)
        logged = [r.exc_info[1] for r in caplog.records if r.exc_info]
        assert any(
            isinstance(e, WebSocketError) and str(e) == "WebSocket connection lost"
            for e in logged
        )

    def test_sync_the_server_s_error_is_kept(self):
        def chatty() -> Any:
            while True:
                yield "more text"
                time.sleep(0.02)

        server, client = serve(error_then_drop)
        with client:
            error, _ = in_thread(lambda: list(client.tts.stream_websocket(chatty())))
        server.stop()
        assert isinstance(error, WebSocketError)
        assert "Reference not found" in str(error)

    def test_sync_an_error_not_read_yet_when_a_write_fails(self):
        """The caller is busy with a chunk while the server reports its error
        and the connection drops, and the sender keeps writing. Contract:
        "connection lost" when the write hits the dropped socket first; the
        server's own error when httpx-ws noticed the drop first (the write is
        then refused and the reader reads the error that came before the
        drop). Never a normal end."""

        def chatty() -> Any:
            while True:
                yield "more text"
                time.sleep(0.02)

        def late_caller() -> None:
            for _ in client.tts.stream_websocket(chatty()):
                time.sleep(0.6)

        server, client = serve(audio_error_then_drop)
        with client:
            error, _ = in_thread(late_caller)
        server.stop()
        assert isinstance(error, WebSocketError)
        assert str(error) in (
            "WebSocket connection lost",
            "WebSocket stream failed: Reference not found",
        )
        if str(error) == "WebSocket connection lost":
            assert error.__cause__ is not None


# The close is bounded even when the server has stopped reading


def test_the_test_server_imports_without_fcntl():
    """Windows has no fcntl or termios: every test module that imports the
    server must still be collected there."""
    code = (
        "import sys; sys.modules['fcntl'] = None; sys.modules['termios'] = None; "
        "import tests.unit.realtime_server as s; assert not s.CAN_SEE_UNREAD_BYTES"
    )
    subprocess.run(
        [sys.executable, "-c", code], cwd=Path(__file__).parents[2], check=True
    )


@pytest.mark.skipif(
    not CAN_SEE_UNREAD_BYTES, reason="needs FIONREAD (fcntl, termios): not on Windows"
)
class TestStalledServer:
    async def test_async_server_error_while_the_server_does_not_read(self):
        def stall(conn: Connection) -> None:
            conn.recv()
            # Reads nothing more: the client's large writes fill the buffers.
            # The error comes once a write is blocked, so the close frame
            # cannot be written either.
            conn.wait_for_a_stalled_write()
            conn.send({"event": "error", "error": "Reference not found"})
            time.sleep(4)

        async def flood() -> Any:
            while True:
                yield "x" * 1_000_000

        error_read_at: list[float] = []
        decode = realtime._decode

        def timed(message: bytes) -> Any:
            # When the SDK reads the server's error: the shutdown starts here.
            try:
                return decode(message)
            except WebSocketError:
                error_read_at.append(time.monotonic())
                raise

        server = RealtimeServer(stall)
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(realtime, "_decode", timed)
            async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
                error, _ = await deadline(  # the overall hang guard
                    collect(client.tts.stream_websocket(flood()), [])
                )
                returned_at = time.monotonic()
        await asyncio.to_thread(server.stop)
        assert isinstance(error, WebSocketError)
        assert str(error) == "WebSocket stream failed: Reference not found"
        assert len(error_read_at) == 1
        assert returned_at - error_read_at[0] < WAIT_LIMIT + SLACK
