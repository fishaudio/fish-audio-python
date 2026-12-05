"""Automatic flush when the text source pauses after a sentence (docs/dev/realtime/tts-text-buffering.md)."""

import asyncio
import time

import pytest

from fishaudio import AsyncFishAudio, FishAudio

from .realtime_server import RealtimeServer

PAUSE = 0.8  # well over the SDK's 300 ms


def _record_until_stop(conn):
    while conn.recv()["event"] != "stop":
        pass
    conn.send({"event": "finish", "reason": "stop"})


def _sent(server):
    return [
        "<flush>" if m["event"] == "flush" else m.get("text")
        for m in server.stop().received
        if m["event"] in ("text", "flush")
    ]


# (text items with "<pause>" between them, auto_flush, what the server receives)
CASES = {
    "after a sentence": (
        ["One moment.", "<pause>", " ", "<pause>", "Found it."],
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

    def source():
        for item in items:
            if item == "<pause>":
                time.sleep(PAUSE)
            else:
                yield item

    server = RealtimeServer(_record_until_stop)
    with FishAudio(api_key="test", base_url=server.url) as client:
        list(client.tts.stream_websocket(source(), auto_flush=auto_flush))
    assert _sent(server) == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("case", CASES)
async def test_async(case):
    items, auto_flush, expected = CASES[case]

    async def source():
        for item in items:
            if item == "<pause>":
                await asyncio.sleep(PAUSE)
            else:
                yield item

    server = RealtimeServer(_record_until_stop)
    async with AsyncFishAudio(api_key="test", base_url=server.url) as client:
        async for _ in client.tts.stream_websocket(source(), auto_flush=auto_flush):
            pass
    assert await asyncio.to_thread(_sent, server) == expected
