"""The text source of tts.stream_websocket is checked when the method is called.

A source that cannot be read raises TypeError at the call, before a connection
is opened, with a message that says what to pass. A single str is one text on
both sides, not one message per character.
"""

from __future__ import annotations

import asyncio
import inspect
import socket
import time
from typing import Any

import pydantic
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


def _used_generator(is_async: bool, how: str) -> Any:
    """A generator that has finished: read to its end, or closed before or after
    its first item, as a call that ends early closes it."""
    if not is_async:
        source = _sync_items()
        if how == "read":
            list(source)
        elif how == "closed":
            next(source)
        source.close()
        return source

    async def use() -> Any:
        source = _async_items()
        if how == "read":
            async for _ in source:
                pass
        elif how == "closed":
            await source.__anext__()
        await source.aclose()
        return source

    return asyncio.run(use())


class _GivesGenerator:
    """An iterable of the caller's own that hands out one generator it keeps."""

    def __init__(self, source: Any) -> None:
        self._source = source

    def __iter__(self) -> Any:
        return self._source

    def __aiter__(self) -> Any:
        return self._source


@pytest.mark.parametrize("wrapped", [False, True])
@pytest.mark.parametrize("how", ["read", "closed", "closed unread"])
@pytest.mark.parametrize("is_async", [False, True])
def test_a_generator_that_has_finished_is_refused(is_async, how, wrapped):
    """It would be silence: the server answers no text with a normal finish."""
    source = _used_generator(is_async, how)
    with pytest.raises(RuntimeError, match="create a new generator for each call"):
        _texts_sent(_GivesGenerator(source) if wrapped else source, is_async)


def test_a_second_call_with_the_generator_of_a_call_left_early_is_refused():
    def items():
        while True:
            yield "Hello"

    def script(conn: Any) -> None:
        conn.recv()
        conn.send({"event": "audio", "audio": b"a"})
        conn.wait_gone()

    source = items()
    server = RealtimeServer(script)
    try:
        with FishAudio(api_key="k", base_url=server.url) as client:
            stream = client.tts.stream_websocket(source)
            next(stream)
            stream.close()
            deadline = time.monotonic() + 5  # the sender's thread closes it
            while inspect.getgeneratorstate(source) != inspect.GEN_CLOSED:
                assert time.monotonic() < deadline
                time.sleep(0.01)
    finally:
        server.close()
    with pytest.raises(RuntimeError, match="create a new generator for each call"):
        _texts_sent(source, False)


async def _no_async_items():
    for item in ():
        yield item


@pytest.mark.parametrize(
    ("source", "is_async"),
    [
        ([], False),
        (iter([]), False),
        ((item for item in ()), False),
        (_no_async_items(), True),
    ],
    ids=["list", "iterator", "generator", "async generator"],
)
def test_a_source_that_is_only_empty_still_ends_without_an_error(source, is_async):
    assert _texts_sent(source, is_async) == []


def test_a_generator_that_has_been_started_is_read_from_where_it_is():
    source = (item for item in ["one", "two"])
    next(source)
    assert _texts_sent(source, False) == ["two"]


async def _async_iter(items):
    for item in items:
        yield item


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize(
    ("item", "says"),
    [
        (None, "text_stream yielded None, but each item must be a str. LLM streams"),
        (3, "text_stream yielded int, but each item must be a str."),
    ],
)
def test_an_item_that_is_not_text_says_what_to_change(item, says, is_async):
    """The class and the fields of pydantic's error stay; only the message is ours."""
    items = ["Hello", item]
    with pytest.raises(pydantic.ValidationError) as caught:
        _texts_sent(_async_iter(items) if is_async else items, is_async)
    error = caught.value
    assert says in str(error)
    assert ("`if text: yield text`" in str(error)) == (item is None)
    assert error.title == "TextEvent"
    [detail] = error.errors()
    assert (detail["type"], detail["loc"]) == ("string_type", ("text",))
    assert detail["input"] is item


def test_bytes_that_are_not_utf8_keep_the_pydantic_message():
    with pytest.raises(pydantic.ValidationError, match="unicode"):
        _texts_sent([b"\xff"], False)
