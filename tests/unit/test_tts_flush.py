"""Automatic flush when the text source pauses after a sentence (docs/dev/realtime/tts-text-buffering.md)."""

import asyncio
import threading
import time

import pytest

from fishaudio import AsyncFishAudio, FishAudio
from fishaudio.resources.realtime import AsyncTTSSession, SyncTTSSession

from .realtime_server import RealtimeServer

PAUSE = 0.8  # well over the SDK's 300 ms
FLUSH_WAIT = 5.0  # "<flushed>": the source waits until the server has the flush


def _recorder(flushed: threading.Event):
    def record_until_stop(conn):
        while (event := conn.recv()["event"]) != "stop":
            if event == "flush":
                flushed.set()
        conn.send({"event": "finish", "reason": "stop"})

    return record_until_stop


def _sent(server):
    return [
        "<flush>" if m["event"] == "flush" else m.get("text")
        for m in server.stop().received
        if m["event"] in ("text", "flush")
    ]


# (text items with "<pause>" or "<flushed>" between them, auto_flush, what the
# server receives). "<pause>" is a quiet source where no flush may come;
# "<flushed>" holds the source until the flush has arrived, not for a fixed time.
CASES = {
    "after a sentence": (
        ["One moment.", "<pause>", " ", "<flushed>", "Found it."],
        True,
        ["One moment.", "<flush>", " ", "Found it."],
    ),
    "not mid-sentence, not after a number": (
        [
            "Your flight leaves at nine",
            "<pause>",
            " forty. The fee is 3." + " " * 31,
            "<pause>",
            "5 dollars, step ٣.",
            "<pause>",
            "5",
        ],
        True,
        [
            "Your flight leaves at nine",
            " forty. The fee is 3." + " " * 31,
            "5 dollars, step ٣.",
            "5",
        ],
    ),
    "same text, split before a quote": (
        ["Ready? ", '"', "<pause>", 'Yes."'],
        True,
        ["Ready? ", '"', 'Yes."'],
    ),
    "not after a fullwidth number": (
        ["\uff13\uff0e", "<pause>", "\uff15"],
        True,
        ["\uff13\uff0e", "\uff15"],
    ),
    "turned off": (
        ["One moment.", "<pause>", "Found it."],
        False,
        ["One moment.", "Found it."],
    ),
}


@pytest.mark.parametrize("case", CASES)
def test_sync(case):
    items, auto_flush, expected = CASES[case]

    flushed = threading.Event()

    def source():
        for item in items:
            if item == "<pause>":
                time.sleep(PAUSE)
            elif item == "<flushed>":
                flushed.wait(FLUSH_WAIT)
            else:
                yield item

    server = RealtimeServer(_recorder(flushed))
    with FishAudio(api_key="test", base_url=server.url) as client:
        list(client.tts.stream_websocket(source(), auto_flush=auto_flush))
    assert _sent(server) == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("case", CASES)
async def test_async(case):
    items, auto_flush, expected = CASES[case]

    flushed = threading.Event()

    async def source():
        for item in items:
            if item == "<pause>":
                await asyncio.sleep(PAUSE)
            elif item == "<flushed>":
                await asyncio.to_thread(flushed.wait, FLUSH_WAIT)
            else:
                yield item

    server = RealtimeServer(_recorder(flushed))
    async with AsyncFishAudio(api_key="test", base_url=server.url) as client:
        async for _ in client.tts.stream_websocket(source(), auto_flush=auto_flush):
            pass
    assert await asyncio.to_thread(_sent, server) == expected


class _Socket:
    """Records what the session writes."""

    def __init__(self):
        self.sent = []

    def send_bytes(self, data):
        self.sent.append(data)


class _AsyncSocket(_Socket):
    async def send_bytes(self, data):
        self.sent.append(data)


def test_sync_no_write_once_the_stream_has_ended():
    # A write that waited behind an automatic flush finds the stream ended.
    session = SyncTTSSession(b"", [])
    ws = _Socket()
    session.record(None)
    assert session._write(ws, b"text") is False
    session._flush_after_pause(ws, session._pause)
    assert ws.sent == []


def test_sync_no_flush_for_a_pause_that_is_over():
    session = SyncTTSSession(b"", [])
    ws = _Socket()
    pause = session._pause
    session._cancel_flush()  # the next item arrived
    session._flush_after_pause(ws, pause)
    assert ws.sent == []


@pytest.mark.asyncio
async def test_async_no_write_once_the_stream_has_ended():
    session = AsyncTTSSession(lambda: None, b"", _empty())
    ws = _AsyncSocket()
    session.record(None)
    assert await session._write(ws, b"text") is False
    await session._flush(ws, session._pause)
    assert ws.sent == []


@pytest.mark.asyncio
async def test_async_no_flush_for_a_pause_that_is_over():
    session = AsyncTTSSession(lambda: None, b"", _empty())
    ws = _AsyncSocket()
    pause = session._pause
    session._cancel_flush()  # the next item arrived
    await session._flush(ws, pause)
    assert ws.sent == []


async def _empty():
    return
    yield
