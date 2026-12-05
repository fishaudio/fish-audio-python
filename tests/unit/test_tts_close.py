"""Closing a realtime TTS stream from another thread (sync) or task (async).

The promise (README, "Real-time Streaming"): ``close()`` returns at once from
any thread and ``aclose()`` from another task returns once the connection is
closed; the waiting loop then ends without an error, closes the connection,
and hands out no audio that arrived after the call. Once the stream has been
closed, the loop ends without an error, whatever ends the session.
"""

import asyncio
import random
import threading
import time

import pytest

from fishaudio import AsyncFishAudio, FishAudio

from .realtime_server import ClientGone, RealtimeServer

QUICK = 0.1  # "at once"
LOOP_END = 1.0  # the loop's check runs every 0.25 s


def _silent(conn):
    """Reads start and text, then says nothing until the client goes."""
    while True:
        conn.recv()


def _reader(stream, out):
    def read():
        try:
            out["chunks"] = list(stream)
            out["error"] = None
        except BaseException as e:  # noqa: BLE001 - what the test looks at
            out["error"] = e
        out["ended"] = time.monotonic()

    thread = threading.Thread(target=read, daemon=True)
    thread.start()
    return thread


# Sync


def test_close_from_another_thread_ends_a_waiting_loop():
    server = RealtimeServer(_silent)
    out = {}
    with FishAudio(api_key="test", base_url=server.url) as client:
        stream = client.tts.stream_websocket(iter(["Hello there."]))
        reader = _reader(stream, out)
        time.sleep(0.5)  # connected, waiting for audio
        started = time.monotonic()
        stream.close()
        assert time.monotonic() - started < QUICK
        reader.join(LOOP_END)
        assert not reader.is_alive()
        assert out["error"] is None
        assert out["chunks"] == []
    assert server.finished.wait(5), "the connection was not closed"
    assert server.connection is not None and server.connection.close_code is not None


def test_close_before_the_first_read_opens_no_connection():
    server = RealtimeServer(_silent)
    with FishAudio(api_key="test", base_url=server.url) as client:
        stream = client.tts.stream_websocket(iter(["Hello there."]))
        stream.close()
        assert list(stream) == []
        stream.close()  # twice: nothing happens
    time.sleep(0.2)
    assert server.connection is None
    server.close()


def test_close_twice_from_two_threads_and_after_the_end():
    server = RealtimeServer(_silent)
    out = {}
    with FishAudio(api_key="test", base_url=server.url) as client:
        stream = client.tts.stream_websocket(iter(["Hello there."]))
        reader = _reader(stream, out)
        time.sleep(0.5)
        closers = [threading.Thread(target=stream.close) for _ in range(2)]
        for closer in closers:
            closer.start()
        for closer in closers:
            closer.join(QUICK)
            assert not closer.is_alive()
        reader.join(LOOP_END)
        assert out["error"] is None
        stream.close()  # after the loop ended
        assert list(stream) == []


def test_an_error_after_close_is_not_raised():
    closed = threading.Event()

    def error_after_close(conn):
        conn.recv()  # start
        conn.recv()  # text
        closed.wait(5)
        conn.send({"event": "error", "error": "boom"})
        while True:
            conn.recv()

    server = RealtimeServer(error_after_close)
    out = {}
    with FishAudio(api_key="test", base_url=server.url) as client:
        stream = client.tts.stream_websocket(iter(["Hello there."]))
        reader = _reader(stream, out)
        time.sleep(0.5)
        stream.close()
        closed.set()
        reader.join(LOOP_END)
        assert out["error"] is None


@pytest.mark.parametrize("run", range(20))
def test_close_racing_the_end_of_the_stream(run):
    def finishes(conn):
        conn.recv()  # start
        conn.recv()  # text
        conn.send({"event": "audio", "audio": b"a" * 64})
        conn.send({"event": "finish", "reason": "stop"})
        with pytest.raises(ClientGone):
            while True:
                conn.recv()

    server = RealtimeServer(finishes)
    out = {}
    random.seed(run)
    with FishAudio(api_key="test", base_url=server.url) as client:
        stream = client.tts.stream_websocket(iter(["Hello there."]))
        reader = _reader(stream, out)
        time.sleep(random.uniform(0, 0.3))  # before, during or after the end
        stream.close()
        reader.join(LOOP_END)
        assert not reader.is_alive()
        assert out["error"] is None
        assert out["chunks"] in ([], [b"a" * 64])


def test_a_second_reader_is_still_refused():
    server = RealtimeServer(_silent)
    out = {}
    with FishAudio(api_key="test", base_url=server.url) as client:
        stream = client.tts.stream_websocket(iter(["Hello there."]))
        reader = _reader(stream, out)
        time.sleep(0.5)
        with pytest.raises(ValueError, match="already executing"):
            next(stream)
        stream.close()
        reader.join(LOOP_END)
        assert out["error"] is None


# Async


async def _read_all(stream):
    return [chunk async for chunk in stream]


@pytest.mark.asyncio
async def test_aclose_from_another_task_ends_a_waiting_loop():
    server = RealtimeServer(_silent)
    async with AsyncFishAudio(api_key="test", base_url=server.url) as client:
        stream = client.tts.stream_websocket("Hello there.")
        reader = asyncio.create_task(_read_all(stream))
        await asyncio.sleep(0.5)
        await asyncio.wait_for(stream.aclose(), 2)
        # aclose() returned once the connection was closed: the loop is over.
        assert reader.done()
        assert await reader == []
    assert await asyncio.to_thread(server.finished.wait, 5)
    assert server.connection is not None and server.connection.close_code is not None


@pytest.mark.asyncio
async def test_aclose_before_the_first_read_opens_no_connection():
    server = RealtimeServer(_silent)
    async with AsyncFishAudio(api_key="test", base_url=server.url) as client:
        stream = client.tts.stream_websocket("Hello there.")
        await stream.aclose()
        assert await _read_all(stream) == []
        await stream.aclose()
    await asyncio.sleep(0.2)
    assert server.connection is None
    server.close()


@pytest.mark.asyncio
async def test_aclose_twice_from_two_tasks():
    server = RealtimeServer(_silent)
    async with AsyncFishAudio(api_key="test", base_url=server.url) as client:
        stream = client.tts.stream_websocket("Hello there.")
        reader = asyncio.create_task(_read_all(stream))
        await asyncio.sleep(0.5)
        await asyncio.wait_for(asyncio.gather(stream.aclose(), stream.aclose()), 2)
        assert await reader == []
        await stream.aclose()


@pytest.mark.asyncio
async def test_an_error_after_aclose_is_not_raised():
    closed = threading.Event()

    def error_after_close(conn):
        conn.recv()  # start
        conn.recv()  # text
        closed.wait(5)
        conn.send({"event": "error", "error": "boom"})
        while True:
            conn.recv()

    server = RealtimeServer(error_after_close)
    async with AsyncFishAudio(api_key="test", base_url=server.url) as client:
        stream = client.tts.stream_websocket("Hello there.")
        reader = asyncio.create_task(_read_all(stream))
        await asyncio.sleep(0.5)
        closing = asyncio.create_task(stream.aclose())
        await asyncio.sleep(0)  # the stop request is made
        closed.set()
        await asyncio.wait_for(closing, 2)
        assert await reader == []


@pytest.mark.asyncio
@pytest.mark.parametrize("run", range(20))
async def test_aclose_racing_the_end_of_the_stream(run):
    def finishes(conn):
        conn.recv()  # start
        conn.recv()  # text
        conn.send({"event": "audio", "audio": b"a" * 64})
        conn.send({"event": "finish", "reason": "stop"})
        with pytest.raises(ClientGone):
            while True:
                conn.recv()

    server = RealtimeServer(finishes)
    random.seed(run)
    async with AsyncFishAudio(api_key="test", base_url=server.url) as client:
        stream = client.tts.stream_websocket("Hello there.")
        reader = asyncio.create_task(_read_all(stream))
        await asyncio.sleep(random.uniform(0, 0.3))
        await asyncio.wait_for(stream.aclose(), 2)
        assert reader.done()
        assert await reader in ([], [b"a" * 64])


@pytest.mark.asyncio
async def test_a_second_async_reader_is_still_refused():
    server = RealtimeServer(_silent)
    async with AsyncFishAudio(api_key="test", base_url=server.url) as client:
        stream = client.tts.stream_websocket("Hello there.")
        reader = asyncio.create_task(_read_all(stream))
        await asyncio.sleep(0.5)
        with pytest.raises(RuntimeError, match="already running"):
            await stream.__anext__()
        await stream.aclose()
        assert await reader == []
