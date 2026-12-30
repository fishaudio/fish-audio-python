"""How many received messages wait for a slow caller, and who decides it.

``tts.stream_websocket`` holds 512 audio chunks on both clients. The sync number
is httpx-ws's queue and follows ``WebSocketOptions.queue_size``; the async one is
fixed, and setting the option there warns.
"""

from __future__ import annotations

import asyncio
import threading
import time
import warnings
from typing import Any

import ormsgpack
import pytest

from fishaudio import AsyncFishAudio, DuplexAudioConfig, FishAudio
from fishaudio.core import WebSocketOptions
from fishaudio.exceptions import WebSocketConnectionError, WebSocketError
from fishaudio.resources import realtime, tts

from .realtime_server import Connection, RealtimeServer
from .test_tts_stream_contract import (
    SLACK,
    WAIT_LIMIT,
    AsyncSource,
    Watch,
    collect,
    deadline,
    forever,
    in_thread,
    settle,
)

CHUNKS = [b"%d" % i for i in range(22)]
# A ping after 0.2 s whose answer must be read within 1 s, and a caller who
# needs 2.6 s for the audio.
PING = {"keepalive_ping_interval_seconds": 0.2, "keepalive_ping_timeout_seconds": 1.0}
PER_CHUNK = 0.12


def all_at_once(conn: Connection) -> None:
    """All the audio in one go; the finish only after the client's stop. Until
    then the server answers pings, behind the audio."""
    conn.recv()
    conn.recv()
    for chunk in CHUNKS:
        conn.send({"event": "audio", "audio": chunk})
    while conn.recv()["event"] != "stop":
        pass
    conn.send({"event": "finish", "reason": "stop"})


def six_hundred(conn: Connection) -> None:
    conn.recv()
    conn.recv()
    conn.send_repeated({"event": "audio", "audio": b"a"}, 600)
    conn.wait_gone()


class TestSlowCaller:
    async def test_async_gets_all_the_audio(self):
        """With room for one chunk, the answer to the ping waited behind the
        unread audio and the connection was closed as lost."""
        server = RealtimeServer(all_at_once)
        chunks: list[bytes] = []
        done = asyncio.Event()

        async def play(client: AsyncFishAudio) -> None:
            source = AsyncSource("word", then=done.wait)
            options = WebSocketOptions(**PING)
            async for chunk in client.tts.stream_websocket(source, ws_options=options):
                chunks.append(chunk)
                await asyncio.sleep(PER_CHUNK)
                if len(chunks) == len(CHUNKS):
                    done.set()

        async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
            result, _ = await deadline(play(client), 12)
        await asyncio.to_thread(server.stop)
        assert result is None
        assert chunks == CHUNKS

    @pytest.mark.parametrize("queue_size", [None, 1])
    def test_sync_follows_queue_size(self, queue_size: int | None):
        """Unchanged: all the audio by default, a lost connection with a queue
        too small for what waits."""
        server = RealtimeServer(all_at_once)
        chunks: list[bytes] = []
        done = threading.Event()

        def source() -> Any:
            yield "word"
            done.wait(10)

        def play() -> None:
            options = WebSocketOptions(queue_size=queue_size, **PING)
            try:
                for chunk in client.tts.stream_websocket(source(), ws_options=options):
                    chunks.append(chunk)
                    time.sleep(PER_CHUNK)
                    if len(chunks) == len(CHUNKS):
                        done.set()
            finally:
                done.set()

        with FishAudio(api_key="k", base_url=server.url) as client:
            result, _ = in_thread(play, 12)
        if queue_size is None:
            server.stop()
            assert result is None
            assert chunks == CHUNKS
        else:
            server.close()
            assert isinstance(result, WebSocketConnectionError)
            assert 0 < len(chunks) < len(CHUNKS)


class EndlessAudio:
    """A connection that always has another chunk ready."""

    def __init__(self) -> None:
        self.reads = 0

    async def receive_bytes(self) -> bytes:
        self.reads += 1
        return ormsgpack.packb({"event": "audio", "audio": b"%d" % self.reads})


async def _filled(
    stream: Any, sessions: list[realtime.AsyncTTSSession]
) -> realtime.AsyncTTSSession:
    """Read one chunk, then wait until the stream holds all it may."""
    assert await stream.__anext__() == b"a"
    until = time.monotonic() + 5
    while len(sessions[0]._audio) < 512 and time.monotonic() < until:
        await asyncio.sleep(0.01)
    await asyncio.sleep(0.2)  # the rest has arrived too
    return sessions[0]


@pytest.fixture
def sessions(monkeypatch) -> list[realtime.AsyncTTSSession]:
    """The sessions that stream_websocket creates."""
    created: list[realtime.AsyncTTSSession] = []

    class Seen(realtime.AsyncTTSSession):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            created.append(self)

    monkeypatch.setattr(tts, "AsyncTTSSession", Seen)
    return created


class TestTheBound:
    @pytest.mark.parametrize("size", [None, 1, 3])
    async def test_the_session_reads_only_when_there_is_room(self, size: int | None):
        """One chunk unless told otherwise: the legacy package relies on it."""
        kwargs = {} if size is None else {"audio_queue_size": size}
        room = size or 1
        session = realtime.AsyncTTSSession(lambda: None, b"", AsyncSource(), **kwargs)
        ws = EndlessAudio()
        receiver = asyncio.ensure_future(session._receive(ws))
        await asyncio.sleep(0.01)
        assert ws.reads == room
        assert await session.next_audio() == b"1"
        await asyncio.sleep(0.01)
        assert ws.reads == room + 1
        receiver.cancel()
        await asyncio.wait({receiver})

    async def test_the_async_stream_holds_512_and_closes_with_them(self, sessions):
        server = RealtimeServer(six_hundred)
        with Watch() as watch:
            async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
                stream = client.tts.stream_websocket(AsyncSource("word", then=forever))
                session = await _filled(stream, sessions)
                assert len(session._audio) == 512

                result, elapsed = await deadline(stream.aclose())
                assert result is None
                assert elapsed < WAIT_LIMIT + SLACK
                with pytest.raises(StopAsyncIteration):
                    await stream.__anext__()
            await settle()
        conn = await asyncio.to_thread(server.stop)
        assert conn.close_code == 1000
        assert watch.unhandled == []

    @pytest.mark.parametrize("how", ["aclose", "cancel"])
    async def test_an_interruption_reaches_a_caller_who_never_waits(
        self, sessions, how: str
    ):
        """Waiting chunks are handed out one per turn of the event loop. In one
        go, nothing else could run, an interruption included, before the last."""
        server = RealtimeServer(six_hundred)
        after: list[bytes] = []
        async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
            stream = client.tts.stream_websocket(AsyncSource("word", then=forever))
            await _filled(stream, sessions)
            reading = asyncio.ensure_future(collect(stream, after))
            await asyncio.sleep(0)  # the reading has begun
            if how == "aclose":
                closed, _ = await deadline(stream.aclose())
                assert closed is None
            else:
                reading.cancel()
            result, _ = await deadline(reading)
            assert reading.cancelled() == (how == "cancel")
            if how == "aclose":
                assert result is None  # the reading ended without an error
        await asyncio.to_thread(server.stop)
        assert len(after) < 10

    @pytest.mark.parametrize("how", ["aclose", "cancel"])
    async def test_a_caller_who_leaves_drops_the_waiting_audio_at_once(
        self, sessions, how: str
    ):
        """Not when the last reference goes: a cancelled task that is kept, and a
        text source still cleaning up, both hold the session."""
        release = asyncio.Event()

        async def slow_cleanup_source() -> Any:
            try:
                yield "word"
                await forever()
            finally:
                await release.wait()

        server = RealtimeServer(six_hundred)
        async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
            stream = client.tts.stream_websocket(slow_cleanup_source())
            session = await _filled(stream, sessions)
            assert len(session._audio) == 512
            if how == "aclose":
                leaving = asyncio.ensure_future(stream.aclose())
            else:
                leaving = asyncio.ensure_future(collect(stream, []))
                await asyncio.sleep(0)  # the reading has begun
                leaving.cancel()
            await asyncio.sleep(0.1)
            assert not leaving.done()  # the source is still cleaning up
            waiting = len(session._audio)
            release.set()
            result, _ = await deadline(leaving)
            assert leaving.cancelled() == (how == "cancel")
            if how == "aclose":
                assert result is None
        await asyncio.to_thread(server.stop)
        assert waiting == 0
        assert len(session._audio) == 0  # and nothing was added while it closed


class TestAudioBeforeTheEnd:
    """What arrived before the stream ended is handed out first, however far
    behind the caller is."""

    @pytest.mark.parametrize("ending", ["finish", "error", "drop"])
    async def test_async_hands_out_what_it_holds(self, ending: str):
        ended = threading.Event()

        def script(conn: Connection) -> None:
            conn.recv()
            conn.recv()
            for chunk in CHUNKS:
                conn.send({"event": "audio", "audio": chunk})
            if ending == "finish":
                conn.send({"event": "finish", "reason": "stop"})
            elif ending == "error":
                conn.send({"event": "error", "error": "Reference not found"})
            else:
                time.sleep(0.1)
                conn.drop()
            ended.set()

        server = RealtimeServer(script)
        chunks: list[bytes] = []
        async with AsyncFishAudio(api_key="k", base_url=server.url) as client:
            stream = client.tts.stream_websocket(AsyncSource("word", then=forever))
            chunks.append(await stream.__anext__())
            assert await asyncio.to_thread(ended.wait, 5)
            await asyncio.sleep(0.2)  # the end reaches the SDK, not the caller
            result, _ = await deadline(collect(stream, chunks))
        server.close()
        assert chunks == CHUNKS
        if ending == "finish":
            assert result is None
        elif ending == "error":
            assert isinstance(result, WebSocketError)
            assert "Reference not found" in str(result)
        else:
            assert isinstance(result, WebSocketConnectionError)


def _open(client: Any, path: str, options: WebSocketOptions | None) -> Any:
    source: Any = AsyncSource() if isinstance(client, AsyncFishAudio) else iter([])
    if path == "duplex":
        audio = DuplexAudioConfig(encoding="pcm_s16le", sample_rate=24000)
        return client.duplex.converse(source, audio=audio, ws_options=options)
    return getattr(client, path).stream_websocket(source, ws_options=options)


@pytest.mark.parametrize("path", ["tts", "asr", "duplex"])
class TestQueueSizeWarning:
    async def test_an_async_call_warns_at_the_callers_line(self, path: str):
        async with AsyncFishAudio(api_key="k", base_url="http://127.0.0.1:1") as client:
            with pytest.warns(FutureWarning, match="queue_size has no effect") as seen:
                _open(client, path, WebSocketOptions(queue_size=512))
        assert [w.filename for w in seen] == [__file__]

    async def test_no_warning_without_it(self, path: str):
        async with AsyncFishAudio(api_key="k", base_url="http://127.0.0.1:1") as client:
            with warnings.catch_warnings():
                warnings.simplefilter("error")
                _open(client, path, None)
                _open(client, path, WebSocketOptions(max_message_size_bytes=1024))

    def test_no_warning_from_a_sync_call(self, path: str):
        client = FishAudio(api_key="k", base_url="http://127.0.0.1:1")
        with client, warnings.catch_warnings():
            warnings.simplefilter("error")
            _open(client, path, WebSocketOptions(queue_size=512))
