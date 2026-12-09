"""Closing a realtime TTS stream from another thread (sync) or task (async).

The promise (docs/guide.md, "Real-time Streaming"): ``close()`` returns at once from
any thread and ``aclose()`` from another task returns once the connection is
closed; the waiting loop then ends without an error, closes the connection,
and hands out no audio that arrived after the call. Once the stream has been
closed, the loop ends without an error, whatever ends the session.
"""

import asyncio
import collections.abc
import gc
import random
import socket
import threading
import time
import weakref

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


# What a first outside review found


def _one_chunk_then_silent(conn):
    conn.recv()  # start
    conn.recv()  # text
    conn.send({"event": "audio", "audio": b"a" * 64})
    while True:
        conn.recv()


@pytest.mark.asyncio
async def test_aclose_between_chunks_then_the_next_read_ends():
    # A barge-in task closes while the playback loop is busy with a chunk;
    # the loop then asks for the next one.
    server = RealtimeServer(_one_chunk_then_silent)
    async with AsyncFishAudio(api_key="test", base_url=server.url) as client:
        stream = client.tts.stream_websocket("Hello there.")
        assert await stream.__anext__() == b"a" * 64
        closing = asyncio.create_task(stream.aclose())
        await asyncio.sleep(0)  # the close is under way
        with pytest.raises(StopAsyncIteration):
            await stream.__anext__()
        await asyncio.wait_for(closing, 2)


@pytest.mark.asyncio
async def test_two_acloses_between_chunks():
    server = RealtimeServer(_one_chunk_then_silent)
    async with AsyncFishAudio(api_key="test", base_url=server.url) as client:
        stream = client.tts.stream_websocket("Hello there.")
        assert await stream.__anext__() == b"a" * 64
        await asyncio.wait_for(asyncio.gather(stream.aclose(), stream.aclose()), 2)
        assert await _read_all(stream) == []


class _HeldRefusal:
    """Accepts the TCP connection, then answers the handshake with 401 when told to."""

    def __init__(self):
        self._listener = socket.create_server(("127.0.0.1", 0))
        self.url = f"http://127.0.0.1:{self._listener.getsockname()[1]}"
        self.accepted = threading.Event()
        self.answer = threading.Event()
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        sock, _ = self._listener.accept()
        with sock:
            sock.recv(65536)
            self.accepted.set()
            self.answer.wait(5)
            sock.sendall(
                b"HTTP/1.1 401 Unauthorized\r\ncontent-length: 0\r\n"
                b"connection: close\r\n\r\n"
            )
        self._listener.close()


def test_close_during_a_handshake_that_then_fails_raises_nothing():
    server = _HeldRefusal()
    out = {}
    with FishAudio(api_key="test", base_url=server.url) as client:
        stream = client.tts.stream_websocket(iter(["Hello there."]))
        reader = _reader(stream, out)
        assert server.accepted.wait(5)
        stream.close()
        server.answer.set()
        reader.join(LOOP_END)
        assert not reader.is_alive()
        assert out["error"] is None


@pytest.mark.asyncio
async def test_aclose_during_a_handshake_that_then_fails_raises_nothing():
    server = _HeldRefusal()
    async with AsyncFishAudio(api_key="test", base_url=server.url) as client:
        stream = client.tts.stream_websocket("Hello there.")
        reader = asyncio.create_task(_read_all(stream))
        assert await asyncio.to_thread(server.accepted.wait, 5)
        closing = asyncio.create_task(stream.aclose())
        await asyncio.sleep(0)
        server.answer.set()
        await asyncio.wait_for(closing, 2)
        assert await reader == []


def test_the_streams_are_generators():
    # So code that closes a generator it was given, such as the realtime ASR
    # sender with a TTS stream as its audio, closes these too.
    with FishAudio(api_key="test", base_url="http://127.0.0.1:9") as client:
        stream = client.tts.stream_websocket(iter([]))
        assert isinstance(stream, collections.abc.Generator)
        stream.close()


@pytest.mark.asyncio
async def test_the_async_streams_are_async_generators():
    async with AsyncFishAudio(api_key="test", base_url="http://127.0.0.1:9") as client:
        stream = client.tts.stream_websocket("x")
        assert isinstance(stream, collections.abc.AsyncGenerator)
        await stream.aclose()


class _Source:
    def __init__(self):
        self._items = iter(["Hello there."])

    def __iter__(self):
        return self

    def __next__(self):
        return next(self._items)


def _finishes(conn):
    while conn.recv()["event"] != "stop":
        pass
    conn.send({"event": "finish", "reason": "stop"})


def test_a_finished_stream_keeps_no_text_source():
    server = RealtimeServer(_finishes)
    with FishAudio(api_key="test", base_url=server.url) as client:
        source = _Source()
        alive = weakref.ref(source)
        stream = client.tts.stream_websocket(source)
        del source
        assert list(stream) == []
        gc.collect()
        assert alive() is None  # while the stream is still held


@pytest.mark.asyncio
async def test_a_finished_async_stream_keeps_no_text_source():
    server = RealtimeServer(_finishes)

    class AsyncSource:
        def __init__(self):
            self._sent = False

        def __aiter__(self):
            return self

        async def __anext__(self):
            if self._sent:
                raise StopAsyncIteration
            self._sent = True
            return "Hello there."

    async with AsyncFishAudio(api_key="test", base_url=server.url) as client:
        source = AsyncSource()
        alive = weakref.ref(source)
        stream = client.tts.stream_websocket(source)
        del source
        assert await _read_all(stream) == []
        gc.collect()
        assert alive() is None


# The rest of the generator interface, and the narrow windows


def _start_then_chunks(seen):
    def handler(conn):
        seen["start"] = conn.recv()  # start
        conn.recv()  # text
        conn.send({"event": "audio", "audio": b"a" * 64})
        conn.send({"event": "audio", "audio": b"b" * 64})
        while True:
            conn.recv()

    return handler


def test_send_throw_and_the_request_options_pass_through():
    seen = {}
    server = RealtimeServer(_start_then_chunks(seen))
    with FishAudio(api_key="test", base_url=server.url) as client:
        stream = client.tts.stream_websocket(
            iter(["Hello there."]), format="pcm", latency="normal", speed=1.5
        )
        assert stream.send(None) == b"a" * 64  # send(None) is next()
        with pytest.raises(KeyError):
            stream.throw(KeyError("from the caller"))  # raised inside, ends it
        assert list(stream) == []
    request = seen["start"]["request"]
    assert (request["format"], request["latency"]) == ("pcm", "normal")
    assert request["prosody"]["speed"] == 1.5
    assert server.finished.wait(5), "the connection was not closed"


@pytest.mark.asyncio
async def test_asend_and_athrow_pass_through():
    seen = {}
    server = RealtimeServer(_start_then_chunks(seen))
    async with AsyncFishAudio(api_key="test", base_url=server.url) as client:
        stream = client.tts.stream_websocket(
            "Hello there.", format="pcm", latency="normal", speed=1.5
        )
        assert await stream.asend(None) == b"a" * 64
        with pytest.raises(KeyError):
            await stream.athrow(KeyError("from the caller"))
        assert await _read_all(stream) == []
    request = seen["start"]["request"]
    assert (request["format"], request["latency"]) == ("pcm", "normal")
    assert request["prosody"]["speed"] == 1.5
    assert server.finished.wait(5), "the connection was not closed"


def test_close_while_the_first_read_prepares_opens_no_connection(monkeypatch):
    # close() from another thread after the first read began, before it connects.
    from fishaudio.resources import tts as tts_module

    holder = {}
    build = tts_module.Prosody.from_speed_override

    def close_meanwhile(*args, **kwargs):
        closer = threading.Thread(target=holder["stream"].close)
        closer.start()
        closer.join(QUICK)
        assert not closer.is_alive()  # returned at once, though a read runs
        return build(*args, **kwargs)

    monkeypatch.setattr(tts_module.Prosody, "from_speed_override", close_meanwhile)
    server = RealtimeServer(_silent)
    with FishAudio(api_key="test", base_url=server.url) as client:
        source = _Source()
        alive = weakref.ref(source)
        holder["stream"] = client.tts.stream_websocket(source, speed=1.2)
        del source
        assert list(holder["stream"]) == []
        gc.collect()
        assert alive() is None  # the early end keeps nothing either
    time.sleep(0.2)
    assert server.connection is None
    server.close()


def test_a_read_after_close_ends_even_while_the_old_read_is_unwinding():
    # Not "already executing": after close() every read ends.
    server = RealtimeServer(_silent)
    out = {}
    with FishAudio(api_key="test", base_url=server.url) as client:
        stream = client.tts.stream_websocket(iter(["Hello there."]))
        reader = _reader(stream, out)
        time.sleep(0.5)
        stream.close()
        assert list(stream) == []  # the first reader may still be polling
        reader.join(LOOP_END)
        assert out["error"] is None


# What a second outside review found


def test_close_on_the_reading_thread_while_the_outcome_is_being_recorded():
    # A signal handler runs on the reading thread, possibly inside record().
    from fishaudio.resources.realtime import SyncTTSSession

    session = SyncTTSSession(b"", iter([]), True)
    done = threading.Event()

    def handler():
        with session._lock:  # as if interrupted inside record()
            session.stop()
        done.set()

    thread = threading.Thread(target=handler, daemon=True)
    thread.start()
    assert done.wait(1), "close() deadlocked on its own thread"


class _HeldCleanup:
    """An async text source whose cleanup waits until released."""

    def __init__(self):
        self.release = asyncio.Event()
        self.cleaning = asyncio.Event()
        self._sent = False

    def __aiter__(self):
        return self._items()

    async def _items(self):
        try:
            yield "Hello there."
            await asyncio.Event().wait()  # never more text
        finally:
            self.cleaning.set()
            await self.release.wait()


@pytest.mark.asyncio
async def test_aclose_while_athrow_runs_waits_for_it():
    server = RealtimeServer(_one_chunk_then_silent)
    source = _HeldCleanup()
    async with AsyncFishAudio(api_key="test", base_url=server.url) as client:
        stream = client.tts.stream_websocket(source)
        assert await stream.__anext__() == b"a" * 64
        throwing = asyncio.create_task(stream.athrow(KeyError("barge-in")))
        await asyncio.wait_for(source.cleaning.wait(), 2)  # athrow is cleaning up
        closing = asyncio.create_task(stream.aclose())
        await asyncio.sleep(0.05)
        source.release.set()
        with pytest.raises(KeyError):
            await asyncio.wait_for(throwing, 3)
        await asyncio.wait_for(closing, 3)  # no "already running"
        assert await _read_all(stream) == []


@pytest.mark.asyncio
async def test_a_cancelled_aclose_keeps_no_text_source():
    server = RealtimeServer(_one_chunk_then_silent)
    source = _HeldCleanup()
    alive = weakref.ref(source)
    async with AsyncFishAudio(api_key="test", base_url=server.url) as client:
        stream = client.tts.stream_websocket(source)
        assert await stream.__anext__() == b"a" * 64
        closing = asyncio.create_task(stream.aclose())
        await asyncio.wait_for(source.cleaning.wait(), 2)
        release = source.release
        del source
        closing.cancel()
        with pytest.raises(asyncio.CancelledError):
            await closing
        del closing  # its traceback holds the frames it ran in
        release.set()
        await asyncio.sleep(0.1)
        gc.collect()
        assert stream._stop._session is None
        assert alive() is None  # while the stream is still held
        assert stream is not None


# Review threads: deterministic boundaries, and what the SDK closes


def _entered():
    """A silent server that says when the first read has connected and sent text.

    The first read holds the stream from before it connects, so once the
    text arrives, that read owns the generator.
    """
    entered = threading.Event()

    def handler(conn):
        conn.recv()  # start
        conn.recv()  # text
        entered.set()
        while True:
            conn.recv()

    return entered, handler


def _late(event):
    """Sends ``event`` as soon as the text arrives; the client stops before reading it."""

    def handler(conn):
        conn.recv()  # start
        conn.recv()  # text
        conn.send(event)
        while True:
            conn.recv()

    return handler


def _stop_before_decoding(monkeypatch, stop):
    """Calls ``stop()`` when the first frame reaches the client, before it is read."""
    from fishaudio.resources import realtime

    decode = realtime._decode
    seen = []

    def decode_after_stop(message):
        if not seen:
            stop()
        seen.append(message)
        return decode(message)

    monkeypatch.setattr(realtime, "_decode", decode_after_stop)
    return seen


def _close_from_another_thread(stream):
    closer = threading.Thread(target=stream.close)
    closer.start()
    closer.join(QUICK)
    assert not closer.is_alive()  # returned at once, though a read runs


@pytest.mark.parametrize(
    "event",
    [{"event": "error", "error": "boom"}, {"event": "audio", "audio": b"late" * 16}],
    ids=["error", "audio"],
)
def test_a_frame_read_after_close_is_neither_raised_nor_handed_out(monkeypatch, event):
    holder = {}
    seen = _stop_before_decoding(
        monkeypatch, lambda: _close_from_another_thread(holder["stream"])
    )
    server = RealtimeServer(_late(event))
    with FishAudio(api_key="test", base_url=server.url) as client:
        holder["stream"] = client.tts.stream_websocket(iter(["Hello there."]))
        assert list(holder["stream"]) == []  # no error, no audio
    assert seen, "the frame never reached the client"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "event",
    [{"event": "error", "error": "boom"}, {"event": "audio", "audio": b"late" * 16}],
    ids=["error", "audio"],
)
async def test_a_frame_read_after_aclose_is_neither_raised_nor_handed_out(
    monkeypatch, event
):
    holder = {}
    # aclose() from another task begins with this request; the rest of it
    # waits for the read below to end.
    seen = _stop_before_decoding(monkeypatch, lambda: holder["stream"]._stop.request())
    server = RealtimeServer(_late(event))
    async with AsyncFishAudio(api_key="test", base_url=server.url) as client:
        holder["stream"] = client.tts.stream_websocket("Hello there.")
        assert await _read_all(holder["stream"]) == []
    assert seen, "the frame never reached the client"


def _contend(call):
    """Runs ``call`` in a helper thread; returns what it raised, within a deadline."""
    out = {}

    def run():
        try:
            call()
            out["raised"] = None
        except BaseException as e:  # noqa: BLE001 - what the test looks at
            out["raised"] = e

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(QUICK)
    assert not thread.is_alive(), "the competing call waited behind the read"
    return out["raised"]


@pytest.mark.parametrize(
    "call",
    [lambda stream: next(stream), lambda stream: stream.throw(KeyError("x"))],
    ids=["next", "throw"],
)
def test_a_competing_read_or_throw_is_refused_at_once(call):
    entered, handler = _entered()
    server = RealtimeServer(handler)
    out = {}
    with FishAudio(api_key="test", base_url=server.url) as client:
        stream = client.tts.stream_websocket(iter(["Hello there."]))
        reader = _reader(stream, out)
        try:
            assert entered.wait(5)
            raised = _contend(lambda: call(stream))
            assert isinstance(raised, ValueError)
            assert "already executing" in str(raised)
        finally:
            stream.close()
        reader.join(LOOP_END)
        assert out["error"] is None


def test_close_during_a_throw_that_leaves_the_generator_suspended(monkeypatch):
    # A close() that comes while throw() runs leaves the session to that
    # thread, as for a read. Here throw(42) inside the session's generator
    # unwinds it anyway (the TypeError is raised inside); a throw refused
    # before it reaches the generator would leave it suspended, so the
    # stand-in below refuses it that way.
    server = RealtimeServer(_one_chunk_then_silent)
    with FishAudio(api_key="test", base_url=server.url) as client:
        stream = client.tts.stream_websocket(iter(["Hello there."]))
        assert next(stream) == b"a" * 64
        audio = stream._audio

        class RefusesBeforeEntering:
            def throw(self, *args):
                _close_from_another_thread(stream)
                raise TypeError("refused before entering the generator")

            def close(self):
                return audio.close()

        monkeypatch.setattr(stream, "_audio", RefusesBeforeEntering())
        with pytest.raises(TypeError):
            stream.throw(42)
        try:
            # Still held, and not read again: closed all the same, by the client.
            assert server.finished.wait(2), "the connection was not closed"
            assert server.connection.close_code is not None
        finally:
            audio.close()  # if it was not, so a failure does not hang


class _Feed(collections.abc.Generator):
    """A caller's reusable feed that implements the generator protocol."""

    def __init__(self, items):
        self._items = iter(items)
        self.closed = False

    def send(self, value):
        return next(self._items)

    def throw(self, typ, val=None, tb=None):
        raise typ if val is None else val

    def close(self):
        self.closed = True


class _AsyncFeed(collections.abc.AsyncGenerator):
    def __init__(self, items):
        self._items = iter(items)
        self.closed = False

    async def asend(self, value):
        try:
            return next(self._items)
        except StopIteration:
            raise StopAsyncIteration from None

    async def athrow(self, typ, val=None, tb=None):
        raise typ if val is None else val

    async def aclose(self):
        self.closed = True


def test_a_text_feed_that_is_not_a_native_generator_stays_open():
    server = RealtimeServer(_finishes)
    feed = _Feed(["Hello there."])
    with FishAudio(api_key="test", base_url=server.url) as client:
        assert list(client.tts.stream_websocket(feed)) == []
    assert feed.closed is False


@pytest.mark.asyncio
async def test_an_async_text_feed_that_is_not_a_native_generator_stays_open():
    server = RealtimeServer(_finishes)
    feed = _AsyncFeed(["Hello there."])
    async with AsyncFishAudio(api_key="test", base_url=server.url) as client:
        assert await _read_all(client.tts.stream_websocket(feed)) == []
    assert feed.closed is False


def test_asr_closes_a_tts_stream_but_not_a_callers_feed():
    from fishaudio.resources.realtime import TTSAudioStream

    from .test_asr_realtime import CHUNK, open_ended_script, serving

    closed = threading.Event()

    def run(stop):
        try:
            while True:
                yield CHUNK
                time.sleep(0.01)
        finally:
            closed.set()

    feed = _Feed([CHUNK] * 1000)
    for source in (TTSAudioStream(run), feed):
        with serving(open_ended_script) as (server, client):
            with client.asr.stream_websocket(source) as stream:
                next(stream)
            server.stop()
    assert closed.wait(2)  # the SDK's own stream: closed
    assert feed.closed is False  # the caller's feed: left open


@pytest.mark.asyncio
async def test_async_asr_closes_a_tts_stream_but_not_a_callers_feed():
    from fishaudio.resources.realtime import AsyncTTSAudioStream

    from .test_asr_realtime import CHUNK, aserving, astop, open_ended_script

    closed = asyncio.Event()

    async def run(stop):
        try:
            while True:
                yield CHUNK
                await asyncio.sleep(0.01)
        finally:
            closed.set()

    feed = _AsyncFeed([CHUNK] * 1000)
    for source in (AsyncTTSAudioStream(run), feed):
        async with aserving(open_ended_script) as (server, client):
            async with client.asr.stream_websocket(source) as stream:
                await stream.__anext__()
            await astop(server)
    assert closed.is_set()
    assert feed.closed is False
