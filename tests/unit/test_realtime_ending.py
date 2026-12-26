"""How an async speech-to-text or Duplex session ends when it is stopped.

One table: where the session is x how it is stopped x how long the audio
source's cleanup takes. The connection is a stub, so each case is at a known
step and a cancel can be lost on purpose, as AnyIO can lose one. The clock is
virtual, so each case also says how long the end takes, exactly.
"""

import asyncio
import contextlib
import functools
import gc
import itertools
import logging
import selectors
import sys
import warnings
import weakref
from collections import deque
from types import SimpleNamespace
from typing import Any, Callable, Optional

import httpx
import ormsgpack
import pytest
from httpx_ws import WebSocketDisconnect
from wsproto.events import BytesMessage

from fishaudio import AsyncFishAudio
from fishaudio.exceptions import WebSocketError
from fishaudio.resources import asr_realtime, duplex
from fishaudio.resources.realtime import AsyncTTSAudioStream
from fishaudio.types import DuplexAudioConfig

from .realtime_server import SESSION_STARTED as ASR_STARTED
from .test_duplex import SESSION_STARTED as DUPLEX_STARTED
from .test_duplex import error_event

CHUNK = b"\x01\x00" * 480
APIS = ["asr", "duplex"]
FOREVER = 60  # longer than any test waits
BOUND = 10  # a case that takes this long hangs
# How long the source's cleanup takes: within the limit of 1 s, though longer than
# two polls (a repeated cancel would cut it), and beyond it.
CLEANUP = {"at once": 0, "quick": 0.6, "long": 3, "endless": FOREVER}
LIMIT = asr_realtime._SENDER_CLEANUP_SECONDS
POLL = asr_realtime._POLL_SECONDS


class VirtualTime(selectors.SelectSelector):
    """The selector and the clock of a loop that never waits: when nothing is left
    to run, its time jumps to the next timer."""

    now = 0.0

    def select(self, timeout: Optional[float] = None) -> Any:
        assert timeout is not None, "every task waits, and no timer will wake one"
        self.now += max(timeout, 0)
        return super().select(0)


def virtual_loop() -> asyncio.AbstractEventLoop:
    clock = VirtualTime()
    loop = asyncio.SelectorEventLoop(clock)
    loop.time = lambda: clock.now  # type: ignore[method-assign]
    return loop


def on_virtual_time(test: Callable[..., Any]) -> Callable[..., Any]:
    """Run an async test on a loop of its own, and end it as asyncio.run() does."""

    @functools.wraps(test)
    def run(*args: Any, **kwargs: Any) -> None:
        loop = virtual_loop()
        try:
            loop.run_until_complete(test(*args, **kwargs))
        finally:
            left = asyncio.all_tasks(loop)
            for task in left:
                task.cancel()
            if left:
                loop.run_until_complete(asyncio.wait(left))
            loop.run_until_complete(loop.shutdown_asyncgens())
            loop.close()

    return run


class Connection:
    """A stub of ``aconnect_ws``. ``at`` is where the session is to be stopped."""

    def __init__(self, api: str, at: str) -> None:
        self.api, self.at = api, at
        self.reached = asyncio.Event()
        self.sent: list[dict[str, Any]] = []
        self.closes = 0
        self.left = False
        self.messages: deque[dict[str, Any]] = deque()
        self.flood: Optional[dict[str, Any]] = None  # sent without an end
        if at not in ("connected", "lost while reading"):
            self.messages.append(ASR_STARTED if api == "asr" else DUPLEX_STARTED)

    async def lose_a_cancel(self) -> None:
        self.reached.set()
        with contextlib.suppress(asyncio.CancelledError):
            await asyncio.sleep(FOREVER)

    @contextlib.asynccontextmanager
    async def connect(self, *args: Any, **kwargs: Any) -> Any:
        if self.at == "refused":
            raise httpx.ConnectError("refused")
        if self.at == "exit":
            raise SystemExit
        if self.at == "connecting":
            self.reached.set()
            await asyncio.sleep(FOREVER)
        if self.at.startswith("lost, then"):
            await self.lose_a_cancel()
            if self.at == "lost, then no answer":
                await asyncio.sleep(FOREVER)
        try:
            yield self
        finally:
            self.left = True

    async def send_bytes(self, data: bytes) -> None:
        self.sent.append(ormsgpack.unpackb(data))

    async def receive(self, timeout: Optional[float] = None) -> BytesMessage:
        return BytesMessage(data=await self.receive_bytes(timeout))

    async def receive_bytes(self, timeout: Optional[float] = None) -> bytes:
        if self.at != "over at once":
            await asyncio.sleep(0)
        if self.messages:
            return ormsgpack.packb(self.messages.popleft())
        if self.flood is not None:
            return ormsgpack.packb(self.flood)
        if self.at == "lost while reading" and not self.reached.is_set():
            await self.lose_a_cancel()
            raise TimeoutError
        if self.at == "connected":
            self.reached.set()
        if self.at in ("closing", "ended", "over at once"):
            raise WebSocketDisconnect(1011, "internal")
        await asyncio.sleep(FOREVER if timeout is None else timeout)
        raise TimeoutError

    async def close(self, *args: Any, **kwargs: Any) -> None:
        self.closes += 1
        if self.at == "closing":
            self.reached.set()
            await asyncio.sleep(FOREVER)


class Source:
    """An audio source and what its cleanup did: "cleanup", "cut", "done"."""

    def __init__(self, cleanup: str) -> None:
        self.cleanup = cleanup
        self.steps: list[str] = []
        self.reading, self.cleaning = asyncio.Event(), asyncio.Event()
        self.audio = self._audio()

    async def _audio(self) -> Any:
        try:
            yield CHUNK
            self.reading.set()
            await asyncio.sleep(FOREVER)
        finally:
            self.steps.append("cleanup")
            self.cleaning.set()
            try:
                if CLEANUP[self.cleanup]:
                    await asyncio.sleep(CLEANUP[self.cleanup])
            except asyncio.CancelledError:
                self.steps.append("cut")
                raise
            finally:
                self.steps.append("done")


class Case:
    """A session with a started source, brought to the step ``at``."""

    def __init__(self, monkeypatch: Any, api: str, at: str, cleanup: str) -> None:
        clock = SimpleNamespace(monotonic=asyncio.get_running_loop().time)
        for module in (asr_realtime, duplex):
            monkeypatch.setattr(module, "time", clock)
        self.api, self.at = api, at
        self.connection = Connection(api, at)
        self.source = Source(cleanup)
        monkeypatch.setattr(
            sys.modules[f"fishaudio.resources.{api}"],
            "aconnect_ws",
            self.connection.connect,
        )
        self.before = asyncio.all_tasks()
        self.read: Any = None

    def open(self, audio: Any = None) -> Any:
        audio = audio or self.source.audio
        client = AsyncFishAudio(api_key="test-key")
        if self.api == "asr":
            return client.asr.stream_websocket(audio)
        return client.duplex.converse(
            audio,
            audio=DuplexAudioConfig(encoding="pcm_s16le", sample_rate=24000),
            silence_fill=False,
        )

    async def start(self, *, to_be_dropped: bool = False) -> None:
        await self.source.audio.__anext__()  # started, so closing it runs its cleanup
        self.stream = self.open()

        async def read() -> None:
            async with self.stream:
                async for _ in self.stream:
                    pass

        if to_be_dropped:  # a pending read holds the stream, so begin one and leave
            begun = self.stream.__anext__()
            begun.send(None)
            begun.close()
        else:
            self.read = asyncio.create_task(read())
        if self.at == "sending":
            reached = self.source.reading
        elif self.at == "refused":
            reached = self.source.cleaning
        else:
            reached = self.connection.reached
        await asyncio.wait_for(reached.wait(), BOUND)

    @property
    def tasks(self) -> set[Any]:
        return asyncio.all_tasks() - self.before

    def named(self) -> dict[str, Any]:
        stream = self.stream
        named = {"read": self.read, "supervisor": stream._task}
        for task in self.tasks - {self.read, stream._task}:
            named[task.get_coro().__name__] = task
        return named

    async def stop(self, how: str, order: tuple[str, ...] = ()) -> float:
        """Stop the session, and return how long it took to end."""
        now = asyncio.get_running_loop().time
        began = now()
        session = self.stream._task
        ends = {task for task in (self.read, session) if task is not None}
        if how == "aclose":
            await asyncio.wait_for(self.stream.aclose(), BOUND)
            took = now() - began
            assert session.done()
            await asyncio.wait(ends, timeout=0.1)
            return took
        if how == "drop":
            del self.stream
            gc.collect()
        elif how == "read":
            self.read.cancel()
        else:  # the end of asyncio.run(): each task there is, once, in any order
            named = self.named()
            ends = set(named.values())
            for name in order:
                named.pop(name).cancel()
            for task in named.values():
                task.cancel()
        _, running = await asyncio.wait(ends, timeout=BOUND)
        assert not running
        return now() - began


def seconds(expected: float) -> Any:
    return pytest.approx(expected, abs=0.02)  # the loop's timers round up


@pytest.mark.parametrize("api", APIS)
@pytest.mark.parametrize("cleanup", ["quick", "long", "endless"])
@pytest.mark.parametrize("how", ["aclose", "drop", "read", "end of the loop"])
@pytest.mark.parametrize(
    "at",
    [
        "connecting",
        "lost, then no answer",
        "lost, then open",
        "connected",
        "lost while reading",
        "sending",
        "closing",
        "refused",
    ],
)
@on_virtual_time
async def test_a_stop_ends_the_session(monkeypatch, caplog, api, at, how, cleanup):
    if api == "asr" and at == "refused":
        pytest.skip("over at once: speech to text leaves the source to the caller")
    if at == "sending" and how == "end of the loop":
        pytest.skip("in test_the_end_of_the_loop_while_sending")
    caplog.set_level(logging.DEBUG, "fishaudio")
    case = Case(monkeypatch, api, at, cleanup)
    await case.start(to_be_dropped=how == "drop")
    took = await case.stop(how)
    source, connection = case.source, case.connection

    # A cancel that was lost before the connection opened is repeated at the next
    # poll. Then only the cleanup is waited for, and never past the limit.
    expected = POLL if at == "lost, then no answer" else 0
    if at == "closing":
        pass  # the cleanup's time was up, or it had finished, before the stop
    elif at == "refused" and how == "end of the loop":
        pass  # the loop cancels the cleanup itself
    elif api == "duplex" or at == "sending":
        expected += min(CLEANUP[cleanup], LIMIT)
    assert took == seconds(expected)

    if how == "aclose":
        assert case.read.exception() is None  # the loop just ends
    elif how != "drop":
        assert case.read.cancelled()

    # No audio without a sender, and nothing at all after a lost cancel.
    assert not [m for m in connection.sent if m["type"] == "audio"]
    if at.startswith("lost, then"):
        assert connection.sent == []
    if at not in ("connecting", "lost, then no answer", "refused"):
        assert connection.left
    # A connection that was open got its close frame, for which there is a limit.
    assert connection.closes == connection.left

    # The source.
    if at in ("sending", "closing"):
        # The sender has it: cancelled once, and waited for within the limit.
        if how == "end of the loop":  # which cancels the sender again
            assert source.steps[-1] == "done"
        elif cleanup == "quick":
            assert source.steps == ["cleanup", "done"]
        else:
            assert source.steps == ["cleanup"]
    elif api == "asr":
        assert source.steps == []  # the caller can use it again
    elif at == "refused" and how == "end of the loop":
        assert source.steps == ["cleanup", "cut", "done"]  # the loop cancels it
    elif cleanup == "quick":
        assert source.steps == ["cleanup", "done"]
    else:
        assert source.steps == ["cleanup", "cut", "done"]

    # Nothing else runs on: only a sender whose cleanup is out of time.
    assert len(case.tasks) == (source.steps == ["cleanup"])
    # One owner for the source: nobody else tried to close it.
    assert "Closing the audio stream failed" not in caplog.text


@pytest.mark.parametrize("cleanup", ["quick", "endless"])
@pytest.mark.parametrize(
    "order", list(itertools.permutations(["read", "supervisor", "_run_session"]))
)
@on_virtual_time
async def test_the_end_of_the_loop_in_any_order(monkeypatch, caplog, order, cleanup):
    """The tasks are in a set, so asyncio.run() cancels them in any order."""
    case = Case(monkeypatch, "duplex", "connecting", cleanup)
    await case.start()
    took = await case.stop("end of the loop", order)
    assert took == seconds(min(CLEANUP[cleanup], LIMIT))
    cut = [] if cleanup == "quick" else ["cut"]
    assert case.source.steps == ["cleanup", *cut, "done"]
    assert not case.tasks


def sending_cells() -> Any:
    """The loop's cancel starts the cleanup inside the source's own await, in the
    sender. The session cancels the sender as well. If it runs before the sender,
    the two cancels are one, and nothing cuts a long cleanup; if it runs after, its
    cancel cuts a quick one. So the order decides which cell fails, each time."""
    for order in itertools.permutations(["supervisor", "_run_session", "_asend_audio"]):
        one_cancel = order.index("_run_session") < order.index("_asend_audio")
        for cleanup in ("quick", "long", "endless"):
            fails = one_cancel == (cleanup != "quick")
            reason = "not cut at the limit" if one_cancel else "cut before the limit"
            marks = [pytest.mark.xfail(strict=True, reason=f"{reason}, as in 1.23.1")]
            yield pytest.param(order, cleanup, marks=marks if fails else [])


@pytest.mark.parametrize("api", APIS)
@pytest.mark.parametrize(("order", "cleanup"), sending_cells())
@on_virtual_time
async def test_the_end_of_the_loop_while_sending(monkeypatch, api, cleanup, order):
    """Wanted: a quick cleanup completes, and any other is cut by the limit."""
    case = Case(monkeypatch, api, "sending", cleanup)
    await case.start()
    took = await case.stop("end of the loop", order)
    cut = [] if cleanup == "quick" else ["cut"]
    assert case.source.steps == ["cleanup", *cut, "done"]
    assert took <= LIMIT + 0.02


def test_asyncio_run_ends_and_cuts_a_long_cleanup(monkeypatch, caplog):
    """With asyncio.run() itself: it closes the generators last, which would log
    "already running" for one whose cleanup was left behind."""
    cases = []

    async def main():
        case = Case(monkeypatch, "duplex", "connecting", "endless")
        cases.append(case)
        await case.start()

    with caplog.at_level(logging.ERROR):
        asyncio.run(asyncio.wait_for(main(), BOUND))
    assert cases[0].source.steps == ["cleanup", "cut", "done"]
    assert not caplog.records


@pytest.mark.parametrize("cleanup", ["long", "endless"])
@on_virtual_time
async def test_a_failed_connection_waits_for_the_cleanup_with_a_limit(
    monkeypatch, cleanup
):
    """Nobody asked to stop: the error comes, and the cleanup goes on by itself."""
    case = Case(monkeypatch, "duplex", "refused", cleanup)
    await case.start()
    now = asyncio.get_running_loop().time
    began = now()
    with pytest.raises(httpx.ConnectError):
        await asyncio.wait_for(case.read, BOUND)
    assert now() - began == seconds(LIMIT)
    assert case.source.steps == ["cleanup"]
    (left,) = case.tasks
    await asyncio.wait({left})
    assert now() - began == seconds(CLEANUP[cleanup])
    assert case.source.steps == ["cleanup", "done"]


@on_virtual_time
async def test_a_second_aclose_does_not_cut_the_cleanup(monkeypatch):
    case = Case(monkeypatch, "duplex", "connecting", "quick")
    await case.start()
    first = asyncio.create_task(case.stream.aclose())
    await asyncio.wait_for(case.source.cleaning.wait(), BOUND)
    assert await case.stop("aclose") == seconds(CLEANUP["quick"])
    await first
    assert case.source.steps == ["cleanup", "done"]


@pytest.mark.parametrize("api", APIS)
@pytest.mark.parametrize("at", ["connecting", "sending"])
@pytest.mark.parametrize("task", ["supervisor", "_run_session"])
@on_virtual_time
async def test_a_cancel_of_one_task_alone_is_never_a_quiet_end(
    monkeypatch, api, at, task
):
    case = Case(monkeypatch, api, at, "quick")
    await case.start()
    case.named()[task].cancel()
    with pytest.raises(WebSocketError):
        await asyncio.wait_for(case.read, BOUND)


@pytest.mark.parametrize("api", APIS)
@pytest.mark.parametrize("how", ["drop", "end of the loop"])
@pytest.mark.parametrize("lost", [False, True])
@on_virtual_time
async def test_a_full_queue_does_not_hold_the_end_up(monkeypatch, api, how, lost):
    """``lost``: the last message comes together with the cancel, which AnyIO
    then drops, and there is no room for it."""
    case = Case(monkeypatch, api, "sending", "quick")
    connection = case.connection
    connection.flood = (
        {"type": "speech_start", "seq": 1, "turn_index": 0, "audio_ms": 300}
        if api == "asr"
        else error_event("invalid_message", recoverable=True)
    )
    await case.source.audio.__anext__()
    stream = case.stream = case.open()
    await stream.__anext__()
    events = stream._events
    if lost:
        receive = connection.receive_bytes

        async def receive_bytes(timeout=None):
            if events.full():  # with the last put done: it waits for a message
                await connection.lose_a_cancel()
            return await receive(timeout)

        connection.receive_bytes = receive_bytes
        await asyncio.wait_for(connection.reached.wait(), BOUND)
    else:
        while not events.full():
            await asyncio.sleep(0)
    session = stream._task
    del stream
    if how == "drop":
        del case.stream
        gc.collect()
    else:
        for task in case.tasks:
            task.cancel()
    await asyncio.wait({session}, timeout=BOUND)
    assert session.cancelled()
    assert connection.left


@pytest.mark.parametrize("where", ["session", "source"])
def test_a_system_exit_does_not_break_the_cleanup_of_other_tasks(monkeypatch, where):
    """It leaves the event loop once. Raised again by the supervisor, it would end
    asyncio.run()'s wait for the caller's other tasks."""
    cleaned = []

    async def other():
        try:
            await asyncio.sleep(FOREVER)
        finally:
            await asyncio.sleep(0.2)  # longer than the loop runs if it is cut short
            cleaned.append(True)

    async def exits():
        yield CHUNK
        raise SystemExit

    async def main():
        case = Case(
            monkeypatch,
            "duplex",
            "exit" if where == "session" else "sending",
            "quick",
        )
        if where == "source":
            case.source.audio = exits()
        task = asyncio.create_task(other())
        await asyncio.sleep(0)
        await case.start()
        await task

    with pytest.raises(SystemExit):
        asyncio.run(main())
    assert cleaned


@pytest.mark.parametrize("api", APIS)
@pytest.mark.parametrize(
    "at", ["connecting", "connected", "sending", "closing", "refused"]
)
@pytest.mark.filterwarnings("error")
def test_a_stream_collected_after_its_loop_was_closed(monkeypatch, api, at):
    """Without asyncio.run() nothing ends the tasks: collecting them must not
    raise, and the SDK must not keep them, and so the loop, for ever. (Python
    itself logs that a pending task was destroyed.)"""
    if api == "asr" and at == "refused":
        pytest.skip("over at once")
    raised = []
    monkeypatch.setattr(sys, "unraisablehook", lambda u: raised.append(u.exc_value))
    loop = virtual_loop()

    async def main():
        # While sending, Python closes the source where it waits, so a source
        # that awaits in its cleanup raises by itself.
        cleanup = "at once" if at == "sending" else "endless"
        case = Case(monkeypatch, api, at, cleanup)
        await case.start(to_be_dropped=True)
        return case

    case = loop.run_until_complete(main())
    loop.close()
    kept = weakref.ref(loop)
    del case, loop
    monkeypatch.undo()
    monkeypatch.setattr(sys, "unraisablehook", lambda u: raised.append(u.exc_value))
    gc.collect()
    assert not raised
    assert kept() is None


@pytest.mark.parametrize("api", APIS)
@on_virtual_time
async def test_aclose_before_the_session_has_run_is_quiet(monkeypatch, api):
    case = Case(monkeypatch, api, "connecting", "quick")
    stream = case.open()
    read = asyncio.create_task(stream.__anext__())
    await asyncio.sleep(0)  # the read has made the session's task
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        await stream.aclose()  # before that task takes its first step
        with pytest.raises(StopAsyncIteration):
            await read
        del stream, read
        gc.collect()
    assert not case.connection.reached.is_set() and case.connection.sent == []


@pytest.mark.parametrize("api", APIS)
@on_virtual_time
async def test_a_dropped_stream_is_collected_and_its_connection_closed(
    monkeypatch, api
):
    case = Case(monkeypatch, api, "sending", "quick")
    await case.source.audio.__anext__()
    stream = case.open()
    await stream.__anext__()
    await asyncio.wait_for(case.source.reading.wait(), BOUND)
    session = stream._task
    del stream
    gc.collect()
    await asyncio.wait({session}, timeout=BOUND)
    assert session.cancelled()
    assert case.connection.left
    assert case.source.steps == ["cleanup", "done"]


@pytest.mark.parametrize("api", APIS)
@pytest.mark.parametrize("first", ["closed", "open"])
@pytest.mark.parametrize("ended", ["with an error", "by aclose()"])
def test_aclose_of_an_ended_session_in_another_loop(monkeypatch, api, first, ended):
    """For example one asyncio.run() to read and a second one to close."""
    loop = asyncio.new_event_loop()

    async def main():
        failed = ended == "with an error"
        case = Case(monkeypatch, api, "refused" if failed else "connecting", "at once")
        if failed:
            case.stream = case.open()
            with pytest.raises(httpx.ConnectError):
                await case.stream.__anext__()
        else:
            await case.start()
            await case.stop("aclose")
        return case.stream

    stream = loop.run_until_complete(main())
    if first == "closed":
        loop.close()

    async def close():
        closing = asyncio.ensure_future(stream.aclose())
        await asyncio.sleep(0)
        assert closing.done()  # in its first step: it waited for nothing
        await closing

    try:
        asyncio.run(close())
    finally:
        loop.close()


def test_the_limit_for_the_cleanup_is_the_documented_one():
    """1 s, in docs/dev/realtime/duplex-converse.md. The cases above read it."""
    assert asr_realtime._SENDER_CLEANUP_SECONDS == 1.0
    assert duplex._SENDER_CLEANUP_SECONDS == 1.0


@pytest.mark.parametrize("api", APIS)
@on_virtual_time
async def test_a_session_that_ends_by_itself_leaves_no_task(monkeypatch, api):
    case = Case(monkeypatch, api, "refused", "at once")
    stream = case.open()
    with pytest.raises(httpx.ConnectError):
        await stream.__anext__()
    assert not case.tasks


@pytest.mark.parametrize("api", APIS)
@pytest.mark.parametrize("how", ["aclose", "drop"])
@pytest.mark.parametrize("steps", range(30))
@on_virtual_time
async def test_nothing_is_sent_after_a_stop(monkeypatch, api, how, steps):
    """At each step of the event loop, from the first read until audio flows: also
    a message whose turn has come, but which has not begun. And the sender does
    not take that for the end of the session: its one cancel would then come when
    it is cleaning up the source."""
    case = Case(monkeypatch, api, "sending", "at once")
    cleaned = []

    async def audio():
        try:
            while True:
                yield CHUNK
                await asyncio.sleep(0)
        finally:
            cleaned.append("begun")
            await asyncio.sleep(CLEANUP["quick"])
            cleaned.append("done")

    case.source.audio = audio()
    case.stream = case.open()
    begun = case.stream.__anext__()
    begun.send(None)
    begun.close()
    for _ in range(steps):
        await asyncio.sleep(0)
    if steps == 29:
        assert "audio" in [m["type"] for m in case.connection.sent]
    session = case.stream._task
    sent = len(case.connection.sent)
    if how == "aclose":
        await case.stream.aclose()
    else:
        del case.stream
        gc.collect()
        await asyncio.wait({session}, timeout=BOUND)
    assert session.done()
    assert len(case.connection.sent) == sent
    assert cleaned in ([], ["begun", "done"])


@pytest.mark.parametrize("steps", range(1, 20))
def test_asyncio_run_ends_at_any_step_of_a_failed_connection(monkeypatch, steps):
    """Its cancel can come before the cleanup's task has taken a step. The source
    then has no owner yet, and Python itself would close it without a limit."""
    source: Any = None
    loop = virtual_loop()

    async def main():
        nonlocal source
        case = Case(monkeypatch, "duplex", "refused", "endless")
        source = case.source
        await source.audio.__anext__()
        stream = case.open()

        async def read():
            async with stream:
                await stream.__anext__()

        case.read = asyncio.create_task(read())
        for _ in range(steps):
            await asyncio.sleep(0)
        return case

    try:
        case = loop.run_until_complete(main())
        tasks = asyncio.all_tasks(loop)
        for task in tasks:
            task.cancel()
        loop.run_until_complete(asyncio.gather(*tasks, return_exceptions=True))
        loop.run_until_complete(loop.shutdown_asyncgens())
        assert loop.time() <= LIMIT + 0.02
        assert source.steps == ["cleanup", "cut", "done"]
        del case
    finally:
        loop.close()


@pytest.mark.parametrize("api", APIS)
@pytest.mark.parametrize("first", ["closed", "open"])
@pytest.mark.parametrize("cancelled_read", [False, True])
def test_an_ended_session_is_read_to_its_end_without_waiting(
    monkeypatch, api, first, cancelled_read
):
    """So also from another event loop, or with no time left (asyncio.timeout(0))."""
    if api == "duplex" and cancelled_read:
        pytest.skip("a cancelled read ends a Duplex session")
    loop = virtual_loop()

    async def main():
        case = Case(monkeypatch, api, "ended", "at once")
        connection, stream = case.connection, case.open()
        arrive = asyncio.Event()
        receive = connection.receive_bytes

        async def receive_bytes(timeout=None):
            if not connection.messages:
                await arrive.wait()
            return await receive(timeout)

        connection.receive_bytes = receive_bytes
        await stream.__anext__()
        if cancelled_read:
            with pytest.raises(asyncio.TimeoutError):
                await asyncio.wait_for(stream.__anext__(), 0.1)
        connection.messages.append(
            {"type": "speech_start", "seq": 1, "turn_index": 0, "audio_ms": 300}
            if api == "asr"
            else error_event("invalid_message", recoverable=True)
        )
        arrive.set()
        await asyncio.wait({stream._task}, timeout=BOUND)
        return stream

    stream = loop.run_until_complete(main())
    if first == "closed":
        loop.close()

    async def read():
        with pytest.raises(StopIteration):  # it returned, in its first step
            stream.__anext__().send(None)
        with pytest.raises(WebSocketError) as raised:
            stream.__anext__().send(None)
        assert raised.value.close_code == 1011
        with pytest.raises(StopAsyncIteration):
            stream.__anext__().send(None)

    try:
        asyncio.run(read())
    finally:
        loop.close()


@pytest.mark.parametrize("api", APIS)
@pytest.mark.parametrize("ended", [False, True])
@on_virtual_time
async def test_a_closed_stream_keeps_no_events(monkeypatch, api, ended):
    """``ended``: with an error nobody read, whose frames hold the queue too."""
    case = Case(monkeypatch, api, "ended" if ended else "sending", "at once")
    stream = case.open()
    await stream.__anext__()
    if ended:
        await asyncio.wait({stream._task}, timeout=BOUND)
    events = weakref.ref(stream._events)
    await stream.aclose()
    await asyncio.sleep(0)
    gc.collect()
    assert events() is None


@pytest.mark.parametrize("api", APIS)
@on_virtual_time
async def test_an_ended_stream_does_not_keep_the_frames_of_its_reader(monkeypatch, api):
    """The error it raised has them in its traceback."""
    case = Case(monkeypatch, api, "ended", "at once")
    stream = case.open()

    class Local:
        pass

    async def read():
        local = Local()
        with contextlib.suppress(WebSocketError):
            async for _ in stream:
                pass
        return weakref.ref(local)

    local = await read()
    gc.collect()
    assert local() is None


@pytest.mark.parametrize("api", APIS)
@pytest.mark.parametrize("at", ["connecting", "sending"])
@pytest.mark.parametrize("where", ["its cleanup", "its body"])
@on_virtual_time
async def test_a_source_that_closes_its_own_session(monkeypatch, api, at, where):
    """The end waits for the source, so the source must not wait for the end."""
    if at == "connecting" and (api == "asr" or where == "its body"):
        pytest.skip("no task runs the source")
    case = Case(monkeypatch, api, at, "at once")
    steps = []

    async def audio():
        try:
            yield CHUNK
            case.source.reading.set()
            if where == "its body":
                await case.stream.aclose()
                steps.append("closed")
            yield CHUNK
            await asyncio.sleep(FOREVER)
        finally:
            if where == "its cleanup":
                await case.stream.aclose()
                steps.append("closed")

    case.source.audio = audio()
    await case.start()
    now = asyncio.get_running_loop().time
    began = now()
    if where == "its cleanup":
        await asyncio.wait_for(case.stream.aclose(), BOUND)
    await asyncio.wait_for(case.read, BOUND)
    assert now() - began == seconds(0)
    assert steps == ["closed"]
    if where == "its body":  # closed before it yields the next chunk
        assert not [m for m in case.connection.sent if m["type"] == "audio"]
    assert not case.tasks


@on_virtual_time
async def test_a_source_whose_sender_never_ran_is_closed(monkeypatch):
    """The session is over in the step that makes the sender, which is cancelled
    before its first: the source is still the supervisor's."""
    case = Case(monkeypatch, "duplex", "over at once", "quick")
    await case.source.audio.__anext__()
    stream = case.open()
    await stream.__anext__()
    with pytest.raises(WebSocketError):
        await asyncio.wait_for(stream.__anext__(), BOUND)
    assert case.source.steps == ["cleanup", "done"]


@pytest.mark.parametrize("api", APIS)
@pytest.mark.parametrize("at", ["connecting", "connected", "sending", "closing"])
@on_virtual_time
async def test_the_source_is_closed_once(monkeypatch, api, at):
    class Spy(AsyncTTSAudioStream):
        """Of the kind the SDK closes. A generator cannot count its closes."""

        def __init__(self) -> None:
            self.closes = 0

        def __aiter__(self) -> Any:
            return self

        async def __anext__(self) -> bytes:
            case.source.reading.set()
            await asyncio.sleep(FOREVER)
            return CHUNK

        async def aclose(self) -> None:
            self.closes += 1

    case = Case(monkeypatch, api, at, "at once")
    await case.source.audio.__anext__()
    source = Spy()
    case.stream = case.open(source)
    case.read = asyncio.create_task(case.stream.__anext__())
    await asyncio.wait_for(
        (case.source.reading if at == "sending" else case.connection.reached).wait(),
        BOUND,
    )
    await asyncio.wait_for(case.stream.aclose(), BOUND)
    await asyncio.gather(case.read, return_exceptions=True)
    untaken = api == "asr" and at in ("connecting", "connected")
    assert source.closes == (0 if untaken else 1)
