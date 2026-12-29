"""What a realtime text-to-speech call promises when the server or the connection
misbehaves, in both packages, sync and async: they share one session.

- A message that breaks the protocol ends the call; it is never skipped.
- After a write of the caller's text has failed, the audio that had arrived comes
  first, then the error.
- The text source is not touched once the server has rejected the start.

The connection is a script in memory: what arrives, and when a write fails, is
decided by the test and not by the network.
"""

from __future__ import annotations

import asyncio
import queue
import sys
import threading
from typing import TYPE_CHECKING, Any, Callable, Optional

import httpx_ws
import ormsgpack
import pytest
from wsproto.utilities import LocalProtocolError

from fishaudio import AsyncFishAudio, FishAudio
from fishaudio.exceptions import WebSocketConnectionError, WebSocketError
from fishaudio.resources import realtime

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator

    from typing_extensions import Self

LEGACY = sys.version_info >= (3, 10)  # its schemas do not import on Python 3.9
if LEGACY:
    import fish_audio_sdk

# Far above what a call needs, below what a CI job would notice as a hang.
DEADLINE = 5

AUDIO_A = {"event": "audio", "audio": b"a"}
AUDIO_B = {"event": "audio", "audio": b"b"}
FINISH = {"event": "finish", "reason": "stop"}
FINISH_ERROR = {"event": "finish", "reason": "error"}

every_client = pytest.mark.parametrize(
    ("package", "is_async"),
    [
        pytest.param(package, is_async, id=f"{package}-{kind}")
        for package in (["fishaudio", "legacy"] if LEGACY else ["fishaudio"])
        for kind, is_async in (("sync", False), ("async", True))
    ],
)
legacy_clients = pytest.mark.parametrize(
    "is_async",
    [pytest.param(False, id="sync"), pytest.param(True, id="async")],
)
needs_legacy = pytest.mark.skipif(not LEGACY, reason="does not import on Python 3.9")


class _Wire:
    """An open connection. ``on_write`` sees each message before it is sent and
    can raise, as a write does, or let a message or a read error arrive."""

    def __init__(self, on_write: Callable[[_Wire, dict[str, Any]], Any]) -> None:
        self.on_write = on_write
        self.arrived: Any = None  # a queue, made where it is read
        self.written: list[dict[str, Any]] = []

    def arrive(self, *messages: Any) -> None:
        for message in messages:
            self.arrived.put_nowait(message)

    @staticmethod
    def _read(message: Any) -> bytes:
        if isinstance(message, BaseException):
            raise message
        return ormsgpack.packb(message)


class _SyncWire(_Wire):
    def __enter__(self) -> Self:
        self.arrived = queue.Queue()
        return self

    def __exit__(self, *args: object) -> None:
        pass

    def send_bytes(self, data: bytes) -> None:
        message = ormsgpack.unpackb(data)
        self.on_write(self, message)
        self.written.append(message)

    def receive_bytes(self, timeout: Optional[float] = None) -> bytes:
        return self._read(self.arrived.get(timeout=timeout))


class _AsyncWire(_Wire):
    async def __aenter__(self) -> Self:
        self.arrived = asyncio.Queue()
        return self

    async def __aexit__(self, *args: object) -> None:
        pass

    async def send_bytes(self, data: bytes) -> None:
        message = ormsgpack.unpackb(data)
        waits = self.on_write(self, message)
        if waits is not None:
            await waits
        self.written.append(message)

    async def receive_bytes(self) -> bytes:
        return self._read(await self.arrived.get())

    async def close(self) -> None:
        pass


async def _each(items: Any) -> AsyncIterator[Any]:
    for item in items:
        yield item


def _call(
    monkeypatch: pytest.MonkeyPatch,
    package: str,
    is_async: bool,
    on_write: Callable[[Any, dict[str, Any]], Any],
    source: Any,
    rest: Optional[list[Any]] = None,
    auto_flush: bool = False,
) -> tuple[list[bytes], Optional[BaseException]]:
    """The audio a call gives and the error it ends with. Fails if it hangs.
    ``rest`` gets the items the caller can still read from ``source``."""
    module = {
        "fishaudio": "fishaudio.resources.tts",
        "legacy": "fish_audio_sdk.websocket",
    }[package]
    wire = (_AsyncWire if is_async else _SyncWire)(on_write)
    monkeypatch.setattr(
        f"{module}.{'aconnect_ws' if is_async else 'connect_ws'}",
        lambda *args, **kwargs: wire,
    )
    received: list[bytes] = []

    def sync_call() -> None:
        if package == "fishaudio":
            with FishAudio(api_key="k") as client:
                received.extend(
                    client.tts.stream_websocket(source, auto_flush=auto_flush)
                )
        else:
            with fish_audio_sdk.WebSocketSession("k") as session:
                request = fish_audio_sdk.TTSRequest(text="")
                received.extend(session.tts(request, source))

    async def async_call() -> None:
        if package == "fishaudio":
            async with AsyncFishAudio(api_key="k") as client:
                async for chunk in client.tts.stream_websocket(
                    source, auto_flush=auto_flush
                ):
                    received.append(chunk)
        else:
            async with fish_audio_sdk.AsyncWebSocketSession("k") as session:
                request = fish_audio_sdk.TTSRequest(text="")
                async for chunk in session.tts(request, source):
                    received.append(chunk)

    async def async_ending() -> Optional[BaseException]:
        try:
            await asyncio.wait_for(async_call(), DEADLINE)
        except asyncio.TimeoutError:
            pytest.fail(f"the call did not end within {DEADLINE} s")
        except Exception as e:  # noqa: BLE001 - checked by the test
            return e
        finally:
            if rest is not None:  # here: asyncio.run() closes every generator
                rest.extend([item async for item in source])
        return None

    if is_async:
        error = asyncio.run(async_ending())
        return received, error

    ended: list[Optional[BaseException]] = []

    def target() -> None:
        try:
            sync_call()
        except BaseException as e:  # noqa: BLE001 - checked by the test
            ended.append(e)
        else:
            ended.append(None)

    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    thread.join(DEADLINE)
    if not ended:
        wire.arrive(FINISH)  # let the thread go
        pytest.fail(f"the call did not end within {DEADLINE} s")
    if rest is not None:
        rest.extend(source)
    return received, ended[0]


def _is_the_packages_error(package: str, error: Any) -> bool:
    """The class of the package itself and no other: of two ``except`` clauses,
    the one for httpx-ws's errors must not catch it."""
    if package == "legacy":
        return type(error) is fish_audio_sdk.WebSocketErr
    return isinstance(error, WebSocketError)


# A message that breaks the protocol


@every_client
@pytest.mark.parametrize(
    "message",
    [
        [],
        {},
        {"event": None},
        {"event": ""},
        {"event": "audio"},
        {"event": "audio", "audio": None},
        {"event": "audio", "audio": "text"},
        {"event": "finish"},
        {"event": "finish", "reason": None},
        {"event": "finish", "reason": "later"},
    ],
    ids=str,
)
def test_a_message_that_breaks_the_protocol_ends_the_call(
    monkeypatch, package, is_async, message
):
    """Skipped, it would shorten the recording without an error, or leave the
    call waiting for a finish that has already come."""

    def on_write(wire: Any, sent: dict[str, Any]) -> None:
        if sent["event"] == "stop":
            wire.arrive(AUDIO_A, message, AUDIO_B, FINISH)

    source = ["Hello"]
    received, error = _call(
        monkeypatch, package, is_async, on_write, _each(source) if is_async else source
    )
    assert received == [b"a"]
    assert _is_the_packages_error(package, error), repr(error)


@every_client
def test_an_event_the_sdk_does_not_know_is_skipped(monkeypatch, package, is_async):
    """The API can add events without breaking a released SDK."""

    def on_write(wire: Any, sent: dict[str, Any]) -> None:
        if sent["event"] == "stop":
            wire.arrive(AUDIO_A, {"event": "new", "reason": "x"}, AUDIO_B, FINISH)

    source = ["Hello"]
    received, error = _call(
        monkeypatch, package, is_async, on_write, _each(source) if is_async else source
    )
    assert (received, error) == ([b"a", b"b"], None)


# A write that fails


def _texts() -> Iterator[str]:
    yield from ("one", "two", "three")


async def _async_texts() -> AsyncIterator[str]:
    for item in _texts():
        yield item


def _fail_on_two(failure: Exception, *arrived: Any) -> Callable[[Any, Any], None]:
    def on_write(wire: Any, sent: dict[str, Any]) -> None:
        if sent.get("text") == "two":
            wire.arrive(*arrived)
            raise failure

    return on_write


lost_writes = pytest.mark.parametrize(
    "failure",
    [httpx_ws.WebSocketNetworkError, LocalProtocolError],
    ids=["failed", "refused"],
)


@every_client
@lost_writes
@pytest.mark.parametrize(
    "then",
    [None, httpx_ws.WebSocketNetworkError, FINISH, FINISH_ERROR],
    ids=["silence", "read error", "finish", "finish error"],
)
def test_after_a_failed_write_the_audio_comes_first_and_then_the_error(
    monkeypatch, package, is_async, failure, then
):
    """Whatever is read after the audio, and also when nothing is. Not even the
    server's finish makes it a success: the text was not all sent."""
    failed = failure("the write")
    arrived = [AUDIO_A, AUDIO_B]
    if then is not None:
        arrived.append(then() if isinstance(then, type) else then)
    received, error = _call(
        monkeypatch,
        package,
        is_async,
        _fail_on_two(failed, *arrived),
        _async_texts() if is_async else _texts(),
    )
    assert received == [b"a", b"b"]
    if package == "fishaudio":
        assert isinstance(error, WebSocketError), repr(error)
        assert isinstance(error, WebSocketConnectionError) is (then is not FINISH_ERROR)
    elif isinstance(then, type) or (
        then is FINISH and failure is httpx_ws.WebSocketNetworkError
    ):
        # httpx-ws's own error, as this package has always passed it on.
        assert type(error) is httpx_ws.WebSocketNetworkError
    else:
        assert type(error) is fish_audio_sdk.WebSocketErr


@needs_legacy
@legacy_clients
@lost_writes
def test_a_legacy_retry_can_go_on_from_the_item_after_the_failed_one(
    monkeypatch, is_async, failure
):
    """This package has never closed the caller's generator when the connection
    was lost, so a caller can pass the rest of it to the next call."""
    source: Any = _async_texts() if is_async else _texts()
    on_write = _fail_on_two(failure("the write"))
    rest: list[Any] = []
    _, error = _call(monkeypatch, "legacy", is_async, on_write, source, rest)
    assert error is not None
    assert rest == ["three"]


@needs_legacy
def test_a_loss_the_legacy_sync_reader_sees_leaves_the_generator_open_too(monkeypatch):
    """The pull that was running brings one more item, which is dropped."""
    pulling, ended = threading.Event(), threading.Event()
    sent = _sender_ended(monkeypatch)

    def text() -> Iterator[str]:
        yield "one"
        pulling.set()
        assert ended.wait(DEADLINE)
        yield "two"
        yield "three"

    def on_write(wire: Any, message: dict[str, Any]) -> None:
        if message.get("text") == "one":
            threading.Thread(target=lose, args=(wire,), daemon=True).start()

    def lose(wire: Any) -> None:
        assert pulling.wait(DEADLINE)
        wire.arrive(httpx_ws.WebSocketNetworkError())

    source = text()
    _, error = _call(monkeypatch, "legacy", False, on_write, source)
    assert type(error) is httpx_ws.WebSocketNetworkError
    ended.set()
    assert sent.wait(DEADLINE)
    assert list(source) == ["three"]


@pytest.mark.parametrize("is_async", [False, True], ids=["sync", "async"])
def test_fishaudio_closes_the_generator_after_a_failed_write(monkeypatch, is_async):
    source: Any = _async_texts() if is_async else _texts()
    sent = _sender_ended(monkeypatch)
    failure = httpx_ws.WebSocketNetworkError()
    rest: Optional[list[Any]] = [] if is_async else None
    _call(monkeypatch, "fishaudio", is_async, _fail_on_two(failure), source, rest)
    if is_async:
        assert rest == []
    else:
        assert sent.wait(DEADLINE)
        assert source.gi_frame is None


def _give(then: Any) -> Any:
    """The next item of a source, or the exception it raises instead."""
    if isinstance(then, Exception):
        raise then
    return then


def test_a_cleanup_that_raises_cancelled_error_does_not_hide_the_lost_connection(
    monkeypatch,
):
    """fishaudio closes the generator after a failed write. Awaiting a task it
    has cancelled is common there, and must not become the call's error."""

    async def text() -> AsyncIterator[str]:
        producer = asyncio.create_task(asyncio.sleep(DEADLINE))
        try:
            yield "one"
            yield "two"
        finally:
            producer.cancel()
            await producer

    on_write = _fail_on_two(httpx_ws.WebSocketNetworkError(), AUDIO_A, AUDIO_B)
    received, error = _call(monkeypatch, "fishaudio", True, on_write, text())
    assert received == [b"a", b"b"]
    assert isinstance(error, WebSocketConnectionError), repr(error)


@pytest.mark.parametrize("is_async", [False, True], ids=["sync", "async"])
@lost_writes
@pytest.mark.parametrize(
    "then", ["after", ValueError("late")], ids=["an item", "an exception"]
)
def test_a_flush_that_fails_ends_the_call_at_once(monkeypatch, is_async, failure, then):
    """Only fishaudio flushes by itself, while the source is being read: what the
    source gives after that is neither sent nor raised. A flush that is refused
    leaves the reason to the reader, here the server's own error."""
    monkeypatch.setattr(realtime, "_AUTO_FLUSH_SECONDS", 0)
    session = realtime.AsyncTTSSession if is_async else realtime.SyncTTSSession
    record = session.record
    ended = threading.Event()
    seen: list[str] = []

    def recorded(self: Any, error: Any) -> None:
        record(self, error)
        ended.set()

    monkeypatch.setattr(session, "record", recorded)

    def on_write(wire: Any, sent: dict[str, Any]) -> None:
        seen.append(sent["event"])
        if sent["event"] == "flush":
            if failure is LocalProtocolError:
                wire.arrive(FINISH_ERROR)
            raise failure("the flush")

    def text() -> Iterator[str]:
        yield "Yes."
        assert ended.wait(DEADLINE)
        yield _give(then)

    async def atext() -> AsyncIterator[str]:
        yield "Yes."
        while not ended.is_set():
            await asyncio.sleep(0)
        yield _give(then)

    source = atext() if is_async else text()
    _, error = _call(
        monkeypatch, "fishaudio", is_async, on_write, source, auto_flush=True
    )
    assert seen == ["start", "text", "flush"]
    assert isinstance(error, WebSocketError), repr(error)
    lost = failure is httpx_ws.WebSocketNetworkError
    assert isinstance(error, WebSocketConnectionError) is lost


# A start the server rejects


def _sender_ended(monkeypatch: pytest.MonkeyPatch) -> threading.Event:
    """Set once the sync sender thread has nothing left to do."""
    ended = threading.Event()
    send = realtime.SyncTTSSession.send

    def watched(self: Any, ws: Any) -> None:
        try:
            send(self, ws)
        finally:
            ended.set()

    monkeypatch.setattr(realtime.SyncTTSSession, "send", watched)
    return ended


@every_client
def test_a_rejected_start_leaves_the_text_source_alone(monkeypatch, package, is_async):
    """Asking a source for its iterator can already take an item from it. The
    rejection arrives while the start is still being written."""
    touched: list[str] = []
    released = threading.Event()
    sent = _sender_ended(monkeypatch)

    class Source:
        def __iter__(self) -> Iterator[str]:
            touched.append("iter")
            return iter(["for the next call"])

        def __aiter__(self) -> AsyncIterator[str]:
            touched.append("aiter")
            return _each(["for the next call"])

    def on_write(wire: Any, message: dict[str, Any]) -> Any:
        assert message["event"] == "start"
        wire.arrive(FINISH_ERROR)
        if is_async:
            # One turn of the loop: the receiver reads the rejection, and the
            # sender goes on before the session has had time to cancel it.
            return asyncio.sleep(0)
        assert released.wait(DEADLINE)  # until the caller has the error
        return None

    received, error = _call(monkeypatch, package, is_async, on_write, Source())
    released.set()
    assert is_async or sent.wait(DEADLINE)
    assert received == []
    assert _is_the_packages_error(package, error), repr(error)
    assert touched == []
