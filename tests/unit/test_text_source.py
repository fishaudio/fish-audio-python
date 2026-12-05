"""The text source of tts.stream_websocket is checked when the method is called.

A source that cannot be read raises TypeError at the call, before a connection
is opened, with a message that says what to pass. A single str is one text on
both sides, not one message per character.
"""

from __future__ import annotations

import asyncio
import socket
from typing import Any

import pytest

from fishaudio import AsyncFishAudio, FishAudio, TextEvent

from .realtime_server import RealtimeServer


def _closed_port_url() -> str:
    """Nothing listens here: a source checked too late fails to connect instead."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    return f"http://127.0.0.1:{port}"


def _sync_items():
    yield "Hello"


async def _async_items():
    yield "Hello"


class TestRefusedBeforeConnecting:
    @pytest.mark.parametrize(
        "source",
        [["Hello"], ("Hello",), _sync_items(), iter(["Hello"])],
        ids=["list", "tuple", "generator", "iterator"],
    )
    def test_async_refuses_a_sync_iterable(self, source):
        client = AsyncFishAudio(api_key="k", base_url=_closed_port_url())
        with pytest.raises(TypeError) as caught:
            client.tts.stream_websocket(source)
        message = str(caught.value)
        assert "async iterable" in message
        assert "FishAudio" in message
        assert type(source).__name__ in message
        asyncio.run(client.close())

    def test_async_refuses_what_is_not_iterable(self):
        client = AsyncFishAudio(api_key="k", base_url=_closed_port_url())
        with pytest.raises(TypeError, match="got int") as caught:
            client.tts.stream_websocket(42)
        assert "It is a sync iterable" not in str(caught.value)
        asyncio.run(client.close())

    def test_sync_refuses_an_async_iterable(self):
        client = FishAudio(api_key="k", base_url=_closed_port_url())
        source = _async_items()
        with pytest.raises(TypeError, match="AsyncFishAudio"):
            client.tts.stream_websocket(source)
        client.close()
        asyncio.run(source.aclose())

    def test_sync_refuses_what_is_not_iterable(self):
        client = FishAudio(api_key="k", base_url=_closed_port_url())
        with pytest.raises(TypeError, match="got int"):
            client.tts.stream_websocket(42)
        client.close()


def _record_texts(texts: list[Any]):
    def script(conn: Any) -> None:
        while True:
            message = conn.recv()
            if message.get("event") == "stop":
                break
            if message.get("event") == "text":
                texts.append(message["text"])
        conn.send({"event": "finish", "reason": "stop"})

    return script


def _texts_sent(source: Any, is_async: bool) -> list[Any]:
    texts: list[Any] = []
    server = RealtimeServer(_record_texts(texts))
    try:
        if is_async:

            async def run() -> None:
                client = AsyncFishAudio(api_key="k", base_url=server.url)
                async for _ in client.tts.stream_websocket(source):
                    pass
                await client.close()

            asyncio.run(run())
        else:
            with FishAudio(api_key="k", base_url=server.url) as client:
                for _ in client.tts.stream_websocket(source):
                    pass
        server.stop()
    finally:
        server.close()
    return texts


@pytest.mark.parametrize("is_async", [False, True])
class TestOneItem:
    def test_a_str_is_sent_as_one_text(self, is_async):
        assert _texts_sent("Hello world.", is_async) == ["Hello world."]

    def test_a_text_event_is_sent_as_one_text(self, is_async):
        assert _texts_sent(TextEvent(text="Hello world."), is_async) == ["Hello world."]


def test_an_async_iterable_is_still_read_item_by_item():
    async def items():
        yield "Hello "
        yield "world."

    assert _texts_sent(items(), True) == ["Hello ", "world."]


def test_a_list_is_still_read_item_by_item():
    assert _texts_sent(["Hello ", "world."], False) == ["Hello ", "world."]
