"""Closing an async realtime session when AnyIO drops the cancel that closes it.

``aclose()`` cancels the session's task once. When that comes in the same
event-loop step as a cancel of AnyIO's own (a TCP connect that has just won, a
receive that has just timed out), AnyIO takes the two for its own and drops
them: agronholm/anyio#1214. The session must end all the same.
"""

import asyncio
import contextlib
import copy
import gc
import sys

import anyio
import ormsgpack
import pytest
from wsproto.events import BytesMessage

from fishaudio import AsyncFishAudio
from fishaudio.types import DuplexAudioConfig

from .realtime_server import SESSION_STARTED as ASR_STARTED
from .test_duplex import SESSION_STARTED as DUPLEX_STARTED

CHUNK = b"\x01\x00" * 480
STARTED = {"asr": ASR_STARTED, "duplex": DUPLEX_STARTED}


def open_stream(client, api, audio):
    if api == "asr":
        return client.asr.stream_websocket(audio)
    return client.duplex.converse(
        audio,
        audio=DuplexAudioConfig(encoding="pcm_s16le", sample_rate=24000),
        silence_fill=False,
    )


class Connection:
    """A stub of ``aconnect_ws`` where a cancel is lost, while the session is
    ``connecting``, ``waiting`` for a server that never starts the session, or
    ``receiving`` with audio being sent. It is lost by the ``stub``, on every
    version, or by ``anyio`` itself, where that still does it."""

    def __init__(self, api, at, by):
        self.api, self.at, self.by = api, at, by
        self.scope = anyio.CancelScope()
        self.waiting = asyncio.Event()  # for the cancel it will drop
        self.sent = []
        self.opened = self.started = self.closed = self.left = False

    async def drop_a_cancel(self):
        self.waiting.set()
        if self.by == "anyio":
            with self.scope:
                await asyncio.sleep(60)
        else:
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.sleep(60)

    @contextlib.asynccontextmanager
    async def connect(self, *args, **kwargs):
        if self.at == "connecting":
            await self.drop_a_cancel()
        self.opened = True
        try:
            yield self
        finally:
            self.left = True

    async def send_bytes(self, data):
        self.sent.append(ormsgpack.unpackb(data)["type"])

    async def receive(self, timeout=None):
        return BytesMessage(data=await self.receive_bytes(timeout))

    async def receive_bytes(self, timeout=None):
        if not self.started and self.at != "waiting":
            self.started = True
            return ormsgpack.packb(STARTED[self.api])
        if self.at in ("waiting", "receiving") and not self.waiting.is_set():
            await self.drop_a_cancel()
        else:
            await asyncio.sleep(timeout)
        raise TimeoutError

    async def close(self, *args, **kwargs):
        self.closed = True


@pytest.mark.parametrize("api", ["asr", "duplex"])
@pytest.mark.parametrize("at", ["connecting", "waiting", "receiving"])
@pytest.mark.parametrize("how", ["aclose", "exit", "drop"])
@pytest.mark.parametrize("by", ["stub", "anyio"])
async def test_a_session_whose_cancel_was_lost_ends(monkeypatch, api, at, how, by):
    connection = Connection(api, at, by)
    monkeypatch.setattr(
        sys.modules[f"fishaudio.resources.{api}"], "aconnect_ws", connection.connect
    )
    source = []

    async def audio():
        try:
            while True:
                yield CHUNK
                await asyncio.sleep(0)  # as fast as it is taken
        finally:
            await asyncio.sleep(0.02)
            source.append("cleaned up")

    stream = open_stream(AsyncFishAudio(api_key="test-key"), api, audio())
    if how != "drop":

        async def read():
            return [event async for event in stream]

        reader = asyncio.create_task(read())
    else:  # a read that waits would hold the stream: begin one and leave it
        begun = stream.__anext__()
        begun.send(None)
        begun.close()
    await asyncio.wait_for(connection.waiting.wait(), 2)
    await asyncio.sleep(0.03)
    session = stream._task
    before = len(connection.sent)

    # AnyIO's own cancel, in the step in which ours comes.
    if how != "drop":
        closing = stream.aclose() if how == "aclose" else stream.__aexit__(*[None] * 3)
        closer = asyncio.create_task(closing)
        connection.scope.cancel()
        await asyncio.wait_for(closer, 2)
        assert session.done()
        await asyncio.wait_for(reader, 2)  # ends without an error
    else:
        connection.scope.cancel()
        del stream
        gc.collect()
        await asyncio.wait({session}, timeout=2)
        assert session.done()

    # AnyIO that keeps our cancel never gets as far as an open connection.
    assert connection.opened or (at, by) == ("connecting", "anyio")
    assert connection.closed == connection.left == connection.opened
    if at == "connecting":
        assert connection.sent == []  # not even the first message
    elif at == "waiting":
        assert len(connection.sent) == 1  # the first message, and no audio
    else:
        assert "audio" in connection.sent
        assert source == ["cleaned up"]
        # At once: only a chunk that was already on its way.
        assert len(connection.sent) - before <= 1
    sent = len(connection.sent)
    await asyncio.sleep(0.05)
    assert len(connection.sent) == sent


@pytest.mark.parametrize("api", ["asr", "duplex"])
async def test_a_close_that_is_still_due_sends_the_close_frame(monkeypatch, api):
    """``aclose()`` can also come while the session's task is running (an httpx
    response hook with eager tasks): its cancel is not lost, only not raised yet.
    It must not break off the goodbye to the server."""
    connection = Connection(api, "receiving", "stub")

    @contextlib.asynccontextmanager
    async def connect(*args, **kwargs):
        async with connection.connect() as ws:
            closing = stream.aclose()
            closing.send(None)  # up to its wait for the session
            closing.close()
            yield ws

    async def close(*args, **kwargs):
        await asyncio.sleep(0)  # a write: a cancel still due would end it here
        connection.closed = True

    connection.close = close
    monkeypatch.setattr(
        sys.modules[f"fishaudio.resources.{api}"], "aconnect_ws", connect
    )

    async def audio():
        yield CHUNK

    stream = open_stream(AsyncFishAudio(api_key="test-key"), api, audio())
    assert [event async for event in stream] == []
    await asyncio.wait_for(stream.aclose(), 2)
    assert connection.closed
    assert connection.left


@pytest.mark.parametrize("api", ["asr", "duplex"])
async def test_closing_a_stream_does_not_stop_a_copy_of_it(monkeypatch, api):
    connections = []

    def connect(*args, **kwargs):
        connections.append(Connection(api, "open", "stub"))
        return connections[-1].connect()

    monkeypatch.setattr(
        sys.modules[f"fishaudio.resources.{api}"], "aconnect_ws", connect
    )

    class Audio:  # can be read more than once
        async def __aiter__(self):
            while True:
                yield CHUNK
                await asyncio.sleep(0.01)

    stream = open_stream(AsyncFishAudio(api_key="test-key"), api, Audio())
    other = copy.copy(stream)
    for one in (stream, other):
        assert (await asyncio.wait_for(one.__anext__(), 2)).type in (
            "session_started",
            "session.started",
        )
        await asyncio.wait_for(one.aclose(), 2)
    assert [c.closed for c in connections] == [True, True]
