"""Tests for the Duplex API Converse (client.duplex.converse).

The rows of the Verification table in docs/dev/realtime/duplex-converse.md.
Each test is a method of TestSyncDuplex and of TestAsyncDuplex: the body is
shared, and a driver runs it against the sync or the async client (the async
one on an event loop in its own thread). The server is a scripted WebSocket
server on a local socket (realtime_server.py), so the wire format, the order
of frames and how the connection ends are the real ones. Fixtures are the
AsyncAPI examples and frames from a live session of 2026-12-14.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import contextlib
import logging
import threading
import time
from typing import Any, Callable, Optional

import pydantic
import pytest
import wsproto.events
from httpx_ws import AsyncWebSocketSession, WebSocketNetworkError, WebSocketSession
from wsproto.utilities import LocalProtocolError

from fishaudio import (
    AsyncFishAudio,
    AuthenticationError,
    DuplexAudioConfig,
    DuplexError,
    DuplexPlayback,
    DuplexTurns,
    DuplexVoice,
    FishAudio,
    PaymentRequiredError,
    PermissionError,
    RateLimitError,
    WebSocketConnectionError,
    WebSocketOptions,
)
from fishaudio.resources import duplex
from fishaudio.types import (
    DuplexAgentSpeechEvent,
    DuplexAudioEvent,
    DuplexErrorEvent,
    DuplexReplyDoneEvent,
    DuplexReplyInterruptedEvent,
    DuplexReplyProgressEvent,
    DuplexReplyStartedEvent,
    DuplexSessionEndingEvent,
    DuplexSessionStartedEvent,
    DuplexTurnBackchannelEvent,
    DuplexTurnCommittedEvent,
    DuplexTurnDroppedEvent,
    DuplexTurnEagerEvent,
    DuplexTurnInterimEvent,
    DuplexTurnResumedEvent,
    DuplexTurnSpeechEndedEvent,
    DuplexTurnSpeechStartedEvent,
    DuplexUnknownEvent,
)

from .realtime_server import RealtimeServer

PCM_24K = DuplexAudioConfig(encoding="pcm_s16le", sample_rate=24000)
CHUNK = b"\x01\x00" * 480  # 20 ms at 24 kHz

# AsyncAPI examples; agent.speech and the probe's limits from the live session.
SESSION_STARTED = {
    "seq": 0,
    "type": "session.started",
    "session_id": "20261116-090715-6462dd",
    "limits": {
        "max_session_s": 1800,
        "idle_s": 30,
        "max_text_bytes": 4096,
        "max_held_bytes": 8192,
        "max_held_s": 15,
        "max_message_bytes": 131072,
    },
    "text_rules": {
        "numbers": "written",
        "ack_in_t": False,
        "avoid": ["colon", "semicolon", "spaced_dash"],
    },
    "audio": {
        "encoding": "pcm_s16le",
        "sample_rate": 24000,
        "output_sample_rate": 24000,
    },
    "noise_cancellation": {"on": True, "delay_ms": 28},
}
AGENT = {"reply_id": None, "state": "idle", "heard_text": "", "basis": "aligned"}
EVENTS = [
    (DuplexAudioEvent, {"seq": 1, "type": "audio", "data": b"\x01\x00" * 2960}),
    (
        DuplexTurnEagerEvent,
        {
            "seq": 42,
            "type": "turn.eager",
            "eager_id": "e_01",
            "turn_id": "t_01",
            "text": "Can I get a burger meal",
            "language": "en",
            "audio_start_ms": None,
            "audio_end_ms": None,
            "agent": AGENT,
        },
    ),
    (DuplexTurnResumedEvent, {"seq": 45, "type": "turn.resumed", "eager_id": "e_01"}),
    (
        DuplexTurnCommittedEvent,
        {
            "seq": 49,
            "type": "turn.committed",
            "turn_id": "t_01",
            "text": "Can I get a burger meal",
            "language": "en",
            "audio_start_ms": None,
            "audio_end_ms": None,
            "kind": "turn",
            "approved_eager_id": "e_01",
            "lead_ms": 280,
            "agent": {
                "reply_id": "r-1-9f3a",
                "state": "pending",
                "heard_text": "",
                "basis": "aligned",
            },
        },
    ),
    (
        DuplexTurnDroppedEvent,
        {
            "seq": 50,
            "type": "turn.dropped",
            "turn_id": "t_02",
            "reason": "echo",
            "agent": AGENT,
        },
    ),
    (
        DuplexTurnBackchannelEvent,
        {"seq": 51, "type": "turn.backchannel", "text": "mm-hm", "at_ms": 5120},
    ),
    (
        DuplexTurnInterimEvent,
        {
            "seq": 52,
            "type": "turn.interim",
            "turn_id": "t_03",
            "text": "and a",
            "language": "en",
        },
    ),
    (
        DuplexTurnSpeechStartedEvent,
        {
            "seq": 53,
            "type": "turn.speech_started",
            "turn_id": "t_03",
            "at_ms": 6000,
            "audio_start_ms": None,
        },
    ),
    (
        DuplexTurnSpeechEndedEvent,
        {"seq": 54, "type": "turn.speech_ended", "turn_id": "t_03"},
    ),
    (
        DuplexReplyStartedEvent,
        {"seq": 55, "type": "reply.started", "reply_id": "r-1-9f3a", "at_ms": 3700},
    ),
    (
        DuplexReplyProgressEvent,
        {
            "seq": 56,
            "type": "reply.progress",
            "reply_id": "r-1-9f3a",
            "spoken_chars": 12,
            "basis": "aligned",
        },
    ),
    (
        DuplexReplyInterruptedEvent,
        {
            "seq": 57,
            "type": "reply.interrupted",
            "reply_id": "r-1-9f3a",
            "by": "caller",
            "heard_text": "Got it, adding a burger meal.",
            "basis": "aligned",
            "final": True,
        },
    ),
    (
        DuplexReplyDoneEvent,
        {
            "seq": 88,
            "type": "reply.done",
            "reply_id": "r-1-9f3a",
            "status": "interrupted",
            "reason": None,
            "by": "caller",
            "heard_text": "Got it, adding a burger meal.",
            "unheard_text": " What drink would you like with that?",
            "heard_chars": 30,
            "basis": "aligned",
            "audio_end_ms": 4120,
        },
    ),
    (
        DuplexAgentSpeechEvent,
        {
            "seq": 89,
            "type": "agent.speech",
            "kind": "own",
            "start_ms": 372,
            "end_ms": 1115,
        },
    ),
    (DuplexSessionEndingEvent, {"seq": 90, "type": "session.ending", "in_s": 120}),
    (
        DuplexErrorEvent,
        {
            "seq": 91,
            "type": "error",
            "code": "invalid_message",
            "message": "unknown key in reply.text",
            "recoverable": True,
            "lane": "caller",
        },
    ),
]
REPLY_STARTED = EVENTS[9][1]


def started(**changes: Any) -> dict[str, Any]:
    return {**SESSION_STARTED, **changes}


def error_event(code: str, *, recoverable: bool, seq: int = 7) -> dict[str, Any]:
    return {
        "seq": seq,
        "type": "error",
        "code": code,
        "message": f"{code} happened",
        "recoverable": recoverable,
    }


def begin(conn: Any, message: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Read session.start and answer it."""
    first = conn.recv()
    assert first["type"] == "session.start"
    conn.send(message or SESSION_STARTED)
    return first


def recv_type(conn: Any, message_type: str) -> dict[str, Any]:
    """The next message of a type; audio before it is read and kept."""
    return conn.recv_until(message_type)[-1]


# Audio sources: one plan of steps, as a generator or an async generator.


class Wait:
    """Yield empty chunks (skipped by the SDK) until the event is set."""

    def __init__(self, event: Optional[threading.Event] = None) -> None:
        self.event = event or threading.Event()


class Forever:
    """Yield the chunk every ``every`` seconds, for ever."""

    def __init__(self, chunk: bytes, every: float = 0.01) -> None:
        self.chunk, self.every = chunk, every


class Source:
    def __init__(self, *steps: Any) -> None:
        self.steps = steps
        self.first_read_at: Optional[float] = None
        self.last_read_at: Optional[float] = None
        self.stops = 0  # how often the SDK told it to stop

    def _plan(self) -> Any:
        for step in self.steps:
            if isinstance(step, (bytes, bytearray)):
                yield "chunk", step
            elif isinstance(step, BaseException):
                yield "raise", step
            elif isinstance(step, Wait):
                while not step.event.is_set():
                    yield "chunk", b""
                    yield "sleep", 0.01
            elif isinstance(step, Forever):
                while True:
                    yield "chunk", step.chunk
                    if step.every:
                        yield "sleep", step.every

    def sync(self) -> Any:
        def generate() -> Any:
            self.first_read_at = time.monotonic()
            try:
                for kind, value in self._plan():
                    if kind == "chunk":
                        self.last_read_at = time.monotonic()
                        yield value
                    elif kind == "sleep":
                        time.sleep(value)
                    else:
                        raise value
            except GeneratorExit:
                self.stops += 1
                raise

        return generate()

    def aiter(self) -> Any:
        async def generate() -> Any:
            self.first_read_at = time.monotonic()
            try:
                for kind, value in self._plan():
                    if kind == "chunk":
                        self.last_read_at = time.monotonic()
                        yield value
                    elif kind == "sleep":
                        await asyncio.sleep(value)
                    else:
                        raise value
            except (GeneratorExit, asyncio.CancelledError):
                # A task that is cancelled while it waits on the source stops
                # it with CancelledError; one that waits on a send closes it.
                self.stops += 1
                raise

        return generate()


# Drivers: the same test body against the sync and the async client.


class _Pending:
    """A read running in the background; ``outcome()`` is "event", "end",
    "cancelled", or the exception it raised."""

    def __init__(self, future: concurrent.futures.Future[Any]) -> None:
        self.future = future

    def outcome(self, timeout: float = 5) -> Any:
        try:
            kind, _ = self.future.result(timeout)
        except concurrent.futures.CancelledError:
            return "cancelled"
        except Exception as e:  # noqa: BLE001 - the outcome under test
            return e
        return kind


class SyncDriver:
    STOPPED = "end"  # what a read gives when another thread closes the stream

    def __init__(self) -> None:
        self._pool = concurrent.futures.ThreadPoolExecutor(4)

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False)

    def client(self, url: str) -> Any:
        return FishAudio(api_key="test-key", base_url=url)

    def close_client(self, client: Any) -> None:
        client.close()

    def converse(self, client: Any, source: Source, **kwargs: Any) -> Any:
        return client.duplex.converse(source.sync(), **kwargs)

    def begun(self, source: Source) -> Any:
        """The source as a generator that has already yielded its first chunk."""
        generator = source.sync()
        next(generator)
        return generator

    def converse_iterable(self, client: Any, audio_stream: Any, **kwargs: Any) -> Any:
        return client.duplex.converse(audio_stream, **kwargs)

    def next(self, stream: Any) -> Any:
        return next(stream)

    def call(self, stream: Any, name: str, *args: Any, **kwargs: Any) -> Any:
        return getattr(stream, name)(*args, **kwargs)

    def close(self, stream: Any) -> None:
        stream.close()

    def start_read(self, stream: Any) -> _Pending:
        def read() -> Any:
            try:
                return "event", next(stream)
            except StopIteration:
                return "end", None

        return _Pending(self._pool.submit(read))

    def stop(self, stream: Any, pending: Optional[_Pending]) -> None:
        """Cancel: close() from another thread than the reader's."""
        stream.close()

    def bare_break(self, stream: Any) -> list[Any]:
        seen = []
        for event in stream:
            seen.append(event)
            break
        return seen

    def break_out(self, stream: Any) -> list[Any]:
        seen = []
        with stream:
            for event in stream:
                seen.append(event)
                break
        return seen

    def close_concurrently(self, stream: Any, senders: int) -> list[Any]:
        """close() from three threads while ``senders`` threads send; returns
        how each sender ended."""
        stop_sending = threading.Event()

        def send() -> Any:
            while not stop_sending.is_set():
                try:
                    stream.reply_text("r1", "Hello. ")
                except DuplexError as e:
                    return e
            return None

        sending = [self._pool.submit(send) for _ in range(senders)]
        # The closers get threads of their own and start together.
        together = threading.Barrier(3)

        def close() -> None:
            together.wait(5)
            stream.close()

        try:
            time.sleep(0.05)
            with concurrent.futures.ThreadPoolExecutor(3) as pool:
                closers = [pool.submit(close) for _ in range(3)]
                for closer in closers:
                    closer.result(5)  # returns, and raises what close() raised
            stream.close()
        finally:
            stop_sending.set()
        return [f.result(5) for f in sending]

    def tasks_left(self) -> int:
        return 0


class AsyncDriver:
    STOPPED = "cancelled"  # what a read gives when its task is cancelled

    def __init__(self) -> None:
        self.loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        self._thread.start()

    def shutdown(self) -> None:
        self.loop.call_soon_threadsafe(self.loop.stop)
        self._thread.join(5)
        self.loop.close()

    def run(self, coroutine: Any, timeout: float = 10) -> Any:
        return asyncio.run_coroutine_threadsafe(coroutine, self.loop).result(timeout)

    def client(self, url: str) -> Any:
        async def make() -> Any:
            return AsyncFishAudio(api_key="test-key", base_url=url)

        return self.run(make())

    def close_client(self, client: Any) -> None:
        self.run(client.close())

    def converse(self, client: Any, source: Source, **kwargs: Any) -> Any:
        return client.duplex.converse(source.aiter(), **kwargs)

    def begun(self, source: Source) -> Any:
        generator = source.aiter()
        self.run(generator.__anext__())
        return generator

    def converse_iterable(self, client: Any, audio_stream: Any, **kwargs: Any) -> Any:
        return client.duplex.converse(audio_stream, **kwargs)

    async def _read(self, stream: Any) -> Any:
        try:
            return "event", await stream.__anext__()
        except StopAsyncIteration:
            return "end", None

    def next(self, stream: Any) -> Any:
        kind, event = self.run(self._read(stream))
        if kind == "end":
            raise StopIteration
        return event

    def call(self, stream: Any, name: str, *args: Any, **kwargs: Any) -> Any:
        return self.run(getattr(stream, name)(*args, **kwargs))

    def close(self, stream: Any) -> None:
        self.run(stream.aclose())

    def start_read(self, stream: Any) -> _Pending:
        return _Pending(asyncio.run_coroutine_threadsafe(self._read(stream), self.loop))

    def stop(self, stream: Any, pending: Optional[_Pending]) -> None:
        """Cancel the task that reads."""
        assert pending is not None
        pending.future.cancel()

    def bare_break(self, stream: Any) -> list[Any]:
        async def loop() -> list[Any]:
            seen = []
            async for event in stream:
                seen.append(event)
                break
            return seen

        return self.run(loop())

    def break_out(self, stream: Any) -> list[Any]:
        async def loop() -> list[Any]:
            seen = []
            async with stream:
                async for event in stream:
                    seen.append(event)
                    break
            return seen

        return self.run(loop())

    def close_concurrently(self, stream: Any, senders: int) -> list[Any]:
        async def run() -> list[Any]:
            async def send() -> Any:
                while True:
                    try:
                        await stream.reply_text("r1", "Hello. ")
                    except DuplexError as e:
                        return e
                    await asyncio.sleep(0)

            sending = [asyncio.create_task(send()) for _ in range(senders)]
            await asyncio.sleep(0.05)
            await asyncio.gather(stream.aclose(), stream.aclose(), stream.aclose())
            await stream.aclose()
            return await asyncio.wait_for(asyncio.gather(*sending), 5)

        return self.run(run())

    def tasks_left(self) -> int:
        async def count() -> int:
            return len(
                [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
            )

        return self.run(count())


def _session_threads() -> set[threading.Thread]:
    """The SDK's threads of a session, and httpx-ws's (named on Python 3.10+)."""
    return {
        t
        for t in threading.enumerate()
        if t.name.startswith(("fishaudio-duplex", "fishaudio-ws-close-frame"))
        or "_background_" in t.name
    }


@contextlib.contextmanager
def failing_writes(
    method: str, error: type[Exception], when: Callable[[Any], bool]
) -> Any:
    """Patch ``method`` of both WebSocket session classes to raise ``error``
    for the first write that ``when`` picks; other writes go through."""
    failed = threading.Event()
    with pytest.MonkeyPatch.context() as patch:
        for session in (WebSocketSession, AsyncWebSocketSession):
            original = getattr(session, method)

            def write(ws, data, *args, _original=original, **kwargs):
                if not failed.is_set() and when(data):
                    failed.set()
                    raise error("write failed")
                return _original(ws, data, *args, **kwargs)

            patch.setattr(session, method, write)
        yield


def is_audio(data: Any) -> bool:
    return isinstance(data, bytes) and data.startswith(b"\x82\xa4type\xa5audio")


def sender_threads() -> list[threading.Thread]:
    return [t for t in threading.enumerate() if t.name == "fishaudio-duplex-sender"]


def wait_until(condition: Callable[[], bool], timeout: float = 5) -> bool:
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.01)
    return True


def test_transcribed_session_start_bytes_are_unchanged():
    assert duplex._encode_session_start(duplex._SessionStart(audio=PCM_24K)) == (
        b"\x82\xa4type\xadsession.start\xa5audio\x82\xa8encoding\xa9pcm_s16le"
        b"\xabsample_rate\xcd]\xc0"
    )
    turns = DuplexTurns(
        eager=True, backchannel=False, interim=True, speech_started=True
    )
    settings = duplex._SessionStart(audio=PCM_24K, turns=turns)
    assert duplex._encode_session_start(settings) == (
        b"\x83\xa4type\xadsession.start\xa5audio\x82\xa8encoding\xa9pcm_s16le"
        b"\xabsample_rate\xcd]\xc0\xa5turns\x84\xa5eager\xc3\xabbackchannel\xc2"
        b"\xa7interim\xc3\xaespeech_started\xc3"
    )


class _DuplexTests:
    driver_class: Any

    @pytest.fixture(autouse=True)
    def _drive(self):
        self.d = self.driver_class()
        before = _session_threads()
        try:
            yield
            self.assert_nothing_left(before)
        finally:
            self.d.shutdown()

    def assert_nothing_left(self, before: set[threading.Thread]) -> None:
        assert wait_until(lambda: not (_session_threads() - before)), (
            _session_threads() - before
        )
        assert wait_until(lambda: self.d.tasks_left() == 0)

    @contextlib.contextmanager
    def serving(self, script: Callable[[Any], None], **server_options: Any) -> Any:
        server = RealtimeServer(script, **server_options)
        client = self.d.client(server.url)
        try:
            yield server, client
        finally:
            self.d.close_client(client)
            server.close()

    def converse(self, client: Any, source: Source, **kwargs: Any) -> Any:
        kwargs.setdefault("audio", PCM_24K)
        return self.d.converse(client, source, **kwargs)

    def read_all(self, stream: Any) -> tuple[list[Any], Optional[BaseException]]:
        """Every event to the end, and the error that ended it (None: normal)."""
        events = []
        while True:
            try:
                events.append(self.d.next(stream))
            except StopIteration:
                return events, None
            except Exception as e:  # noqa: BLE001 - the outcome under test
                return events, e

    # Opening a session

    def test_session_start_is_the_first_frame_with_only_given_fields(self):
        def script(conn):
            begin(conn)
            conn.close(1000)

        with self.serving(script) as (server, client):
            stream = self.converse(
                client,
                Source(Wait()),
                audio=DuplexAudioConfig(encoding="mulaw", sample_rate=8000),
                voice=DuplexVoice(reference_id="1c8ce946e6c847e6a3b32a88cce2a1e4"),
                turns=DuplexTurns(),  # nothing to send: left out
                playback=DuplexPlayback(delay_ms=260),
                own_speech="quiet",
                ws_options=WebSocketOptions(
                    additional_headers={"Model": "s1", "traceparent": "00-ab-cd-01"}
                ),
            )
            assert self.read_all(stream)[1] is None
            conn = server.stop()
        assert conn.received[0] == {
            "type": "session.start",
            "audio": {"encoding": "mulaw", "sample_rate": 8000},
            "voice": {"reference_id": "1c8ce946e6c847e6a3b32a88cce2a1e4"},
            "own_speech": "quiet",
            "playback": {"delay_ms": 260},
        }
        assert conn.path == "/v1/duplex/converse"
        assert "model" not in conn.headers
        assert conn.headers["traceparent"] == "00-ab-cd-01"
        assert conn.headers["authorization"] == "Bearer test-key"

        every = {
            "audio": {
                "encoding": "pcm_s16le",
                "sample_rate": 16000,
                "output_sample_rate": 24000,
                "noise_cancellation": True,
            },
            "voice": {"reference_id": "v"},
            "language": "de",
            "keyterms": ["Fish Audio", "小鱼"],
            "turns": {
                "eager": True,
                "backchannel": False,
                "interim": True,
                "speech_started": True,
            },
            "own_speech": "natural",
            "backchannel": {"strength": 7},
            "playback": {"delay_ms": 0},
            "session_ending": True,
        }
        with self.serving(script) as (server, client):
            stream = self.converse(client, Source(Wait()), **every)
            assert self.read_all(stream)[1] is None
            conn = server.stop()
        assert conn.received[0] == {"type": "session.start", **every}

    @pytest.mark.parametrize("keyterms", [None, [], ()])
    def test_session_start_omits_empty_keyterms(self, keyterms):
        def script(conn):
            begin(conn)
            conn.close(1000)

        with self.serving(script) as (server, client):
            stream = self.converse(client, Source(Wait()), keyterms=keyterms)
            assert self.read_all(stream)[1] is None
            assert "keyterms" not in server.stop().received[0]

    def test_set_keyterms_replaces_and_clears(self):
        def script(conn):
            begin(conn)
            recv_type(conn, "session.keyterms")
            recv_type(conn, "session.keyterms")
            conn.close(1000)

        with self.serving(script) as (server, client):
            stream = self.converse(
                client, Source(Wait()), keyterms=("Fish Audio",), silence_fill=False
            )
            self.d.next(stream)
            self.d.call(stream, "set_keyterms", ("小鱼", "New York"))
            self.d.call(stream, "set_keyterms", [])
            assert self.read_all(stream)[1] is None
            conn = server.stop()
        assert conn.received[0]["keyterms"] == ["Fish Audio"]
        assert conn.received[1:] == [
            {"type": "session.keyterms", "keyterms": ["小鱼", "New York"]},
            {"type": "session.keyterms", "keyterms": []},
        ]

    def test_keyterms_rejects_a_single_string(self):
        with self.serving(lambda conn: None) as (_, client):
            with pytest.raises(TypeError, match="keyterms"):
                self.converse(client, Source(Wait()), keyterms="Fish Audio")
            stream = self.converse(client, Source(Wait()))
            with pytest.raises(TypeError, match="keyterms"):
                self.d.call(stream, "set_keyterms", "Fish Audio")

    def test_session_start_sends_transcription_and_eagerness(self):
        def script(conn):
            begin(conn)
            conn.close(1000)

        for turns in [
            {"transcription": False, "eagerness": "low", "eager": True},
            {"eager": True},
        ]:
            with self.serving(script) as (server, client):
                stream = self.converse(client, Source(Wait()), turns=turns)
                assert self.read_all(stream)[1] is None
                conn = server.stop()
            assert conn.received[0]["turns"] == turns

    def test_missing_audio_format_is_refused_before_connecting(self):
        with self.serving(lambda conn: None) as (server, client):
            with pytest.raises(TypeError):
                client.duplex.converse(Source().sync())
            with pytest.raises(pydantic.ValidationError):
                DuplexAudioConfig(encoding="pcm_s16le")  # type: ignore[call-arg]
            with pytest.raises(pydantic.ValidationError):
                client.duplex.converse(Source().sync(), audio={"sample_rate": 16000})
            with pytest.raises(pydantic.ValidationError):
                client.duplex.converse(Source().sync(), audio=PCM_24K, language="xx")
            time.sleep(0.1)
            assert server.connection is None

    def test_no_audio_before_session_started(self):
        sent_started = []

        def script(conn):
            conn.recv()
            assert conn.quiet_for(0.3), "audio before session.started"
            sent_started.append(time.monotonic())
            conn.send(SESSION_STARTED)
            recv_type(conn, "audio")
            conn.close(1000)

        source = Source(CHUNK, Wait())
        with self.serving(script) as (server, client):
            stream = self.converse(client, source, silence_fill=False)
            assert self.read_all(stream)[1] is None
            server.stop()
        assert source.first_read_at is not None
        assert source.first_read_at >= sent_started[0]

    def test_session_started_timeout(self, monkeypatch):
        assert duplex._STARTED_TIMEOUT_SECONDS == 30
        monkeypatch.setattr(duplex, "_STARTED_TIMEOUT_SECONDS", 0.3)

        def script(conn):
            conn.recv()  # and never answer

        source = Source(Wait())
        with self.serving(script) as (server, client):
            stream = self.converse(client, source)
            started_at = time.monotonic()
            events, error = self.read_all(stream)
            assert 0.25 <= time.monotonic() - started_at < 3
            conn = server.stop()
        assert events == []
        assert isinstance(error, DuplexError)
        assert error.code is None and error.close_code is None
        assert "session.started" in error.message
        assert conn.close_code == 1000
        assert source.first_read_at is None  # never read

    # Sending

    def test_audio_is_bin_one_map_per_chunk(self):
        big = bytes(range(256)) * 40

        def script(conn):
            begin(conn)
            conn.wait_gone()

        with self.serving(script) as (server, client):
            stream = self.converse(
                client,
                Source(CHUNK, b"", big, bytearray(b"\x02\x00")),
                silence_fill=False,
            )
            assert self.read_all(stream)[1] is None
            conn = server.stop()
        audio = conn.received[1:]
        assert audio == [
            {"type": "audio", "data": CHUNK},
            {"type": "audio", "data": big},
            {"type": "audio", "data": b"\x02\x00"},
        ]
        assert all(type(m["data"]) is bytes for m in audio)  # msgpack bin, not str

    def test_for_only_on_the_first_frame_of_a_reply_id(self):
        def script(conn):
            begin(conn)
            for _ in range(5):
                recv_type(conn, "reply.text")
            conn.close(1000)

        with self.serving(script) as (server, client):
            stream = self.converse(client, Source(Wait()), silence_fill=False)
            self.d.next(stream)
            with pytest.raises(DuplexError):  # refused locally: not the first frame
                self.d.call(stream, "reply_text", "r1", "x" * 4097, for_="e_01")
            self.d.call(stream, "reply_text", "r1", "Got it, ", for_="e_01")
            self.d.call(stream, "reply_text", "r1", "a burger. ", for_="e_01")
            self.d.call(stream, "reply_text", "r2", "Sure.", for_="t_02", last=True)
            # A different for, or one where the first frame had none: refused.
            with pytest.raises(DuplexError, match="nothing was sent"):
                self.d.call(stream, "reply_text", "r1", "x", for_="t_09")
            with pytest.raises(DuplexError, match="nothing was sent"):
                self.d.call(stream, "reply_text", "r3", "Hm.")
                self.d.call(stream, "reply_text", "r3", "x", for_="t_03")
            self.d.call(stream, "reply_text", "r1", "", for_="e_01", last=True)
            assert self.read_all(stream)[1] is None
            conn = server.stop()
        replies = [m for m in conn.received if m["type"] == "reply.text"]
        assert replies == [
            {"type": "reply.text", "reply_id": "r1", "text": "Got it, ", "for": "e_01"},
            {"type": "reply.text", "reply_id": "r1", "text": "a burger. "},
            {
                "type": "reply.text",
                "reply_id": "r2",
                "text": "Sure.",
                "for": "t_02",
                "last": True,
            },
            {"type": "reply.text", "reply_id": "r3", "text": "Hm."},
            {"type": "reply.text", "reply_id": "r1", "text": "", "last": True},
        ]

    def test_flush_and_last_only_when_true(self):
        def script(conn):
            begin(conn)
            for _ in range(4):
                recv_type(conn, "reply.text")
            conn.close(1000)

        with self.serving(script) as (server, client):
            stream = self.converse(client, Source(Wait()), silence_fill=False)
            self.d.next(stream)
            self.d.call(stream, "reply_text", "r1", "a", flush=False, last=False)
            self.d.call(stream, "reply_text", "r1", "b", flush=True)
            self.d.call(stream, "reply_text", "r1", "", last=True)
            self.d.call(stream, "reply_text", "r2", "c", flush=True, last=True)
            assert self.read_all(stream)[1] is None
            conn = server.stop()
        assert [m for m in conn.received if m["type"] == "reply.text"] == [
            {"type": "reply.text", "reply_id": "r1", "text": "a"},
            {"type": "reply.text", "reply_id": "r1", "text": "b", "flush": True},
            {"type": "reply.text", "reply_id": "r1", "text": "", "last": True},
            {
                "type": "reply.text",
                "reply_id": "r2",
                "text": "c",
                "flush": True,
                "last": True,
            },
        ]

    def test_oversize_reply_text_is_refused_and_the_session_goes_on(self):
        def script_with(message):
            def script(conn):
                begin(conn, message)
                recv_type(conn, "reply.text")
                conn.send(REPLY_STARTED)
                conn.close(1000)

            return script

        limits = {**SESSION_STARTED["limits"], "max_text_bytes": 10}
        no_limits: dict[str, Any] = {}
        for message, too_long, longest in [
            (started(limits=limits), "x" * 11, "é" * 5),  # é is 2 bytes in UTF-8
            (started(limits=no_limits), "é" * 2049, "é" * 2048),
        ]:
            with self.serving(script_with(message)) as (server, client):
                stream = self.converse(client, Source(Wait()), silence_fill=False)
                self.d.next(stream)
                with pytest.raises(DuplexError, match="max_text_bytes"):
                    self.d.call(stream, "reply_text", "r1", too_long)
                self.d.call(stream, "reply_text", "r1", longest)
                events, error = self.read_all(stream)
                conn = server.stop()
            assert error is None
            assert [e.type for e in events] == ["reply.started"]
            assert [m["text"] for m in conn.received if m["type"] == "reply.text"] == [
                longest
            ]

    def test_oversize_audio_chunk_ends_the_session(self):
        limits = {**SESSION_STARTED["limits"], "max_message_bytes": 1000}

        def script(conn):
            begin(conn, started(limits=limits))
            conn.wait_gone()

        # 990 bytes of audio fit in 1,000; its encoded frame (about 1,010) does not.
        source = Source(CHUNK[:900], b"\x01" * 990, Wait())
        with self.serving(script) as (server, client):
            stream = self.converse(client, source, silence_fill=False)
            events, error = self.read_all(stream)
            conn = server.stop()
        assert [e.type for e in events] == ["session.started"]
        assert isinstance(error, DuplexError)
        assert error.code is None and error.close_code is None
        assert error.session_id == SESSION_STARTED["session_id"]
        assert "max_message_bytes" in error.message
        assert conn.close_code == 1000
        assert [m["data"] for m in conn.received[1:]] == [CHUNK[:900]]
        assert wait_until(lambda: source.stops == 1)

        # No limit from the server: 131,072 bytes per message.
        def no_limit(conn):
            begin(conn, started(limits={}))
            conn.wait_gone()

        fits, too_big = b"\x01" * 131_000, b"\x01" * 131_072
        with self.serving(no_limit) as (server, client):
            stream = self.converse(client, Source(fits, too_big), silence_fill=False)
            _, error = self.read_all(stream)
            conn = server.stop()
        assert isinstance(error, DuplexError) and "131072" in error.message
        assert [m["data"] for m in conn.received[1:]] == [fits]

    def test_senders_raise_when_the_session_is_not_open(self):
        senders = [
            ("reply_text", ("r1", "Hi")),
            ("cancel_reply", ("r1",)),
            ("set_keyterms", ([],)),
            ("pause_listening", ()),
            ("resume_listening", ()),
        ]

        def script(conn):
            begin(conn)
            conn.close(1000)

        with self.serving(script) as (server, client):
            stream = self.converse(client, Source(Wait()))
            for name, args in senders:  # before session.started
                with pytest.raises(DuplexError, match="not open"):
                    self.d.call(stream, name, *args)
            assert self.read_all(stream)[1] is None
            for name, args in senders:  # after the end
                with pytest.raises(DuplexError, match="not open"):
                    self.d.call(stream, name, *args)
            conn = server.stop()
        assert [m["type"] for m in conn.received if m["type"] != "audio"] == [
            "session.start"
        ]

    # Events

    def test_every_server_event_decodes_into_its_type(self):
        def script(conn):
            begin(conn)
            for _, message in EVENTS:
                conn.send(message)
            conn.close(1000)

        with self.serving(script) as (server, client):
            stream = self.converse(client, Source(Wait()), silence_fill=False)
            events, error = self.read_all(stream)
            server.stop()
        assert error is None
        expected = [(DuplexSessionStartedEvent, SESSION_STARTED), *EVENTS]
        assert len(expected) == 17
        assert len(events) == len(expected)
        for event, (event_type, message) in zip(events, expected):
            assert type(event) is event_type
            assert event.model_dump(exclude_unset=True) == message
            assert event.model_extra == {}, event.type  # every field is declared
            for value in vars(event).values():
                if isinstance(value, pydantic.BaseModel):
                    assert value.model_extra == {}, event.type

    def test_audio_only_turn_events_decode(self):
        eager = {
            "seq": 42,
            "type": "turn.eager",
            "eager_id": "e_01",
            "turn_id": "t_01",
            "text": None,
            "language": None,
            "audio_start_ms": 1920,
            "audio_end_ms": 10720,
            "agent": AGENT,
        }
        committed = {
            "seq": 49,
            "type": "turn.committed",
            "turn_id": "t_01",
            "text": None,
            "language": None,
            "audio_start_ms": 1920,
            "audio_end_ms": 11200,
            "kind": "turn",
            "approved_eager_id": "e_01",
            "lead_ms": 480,
            "agent": {
                "reply_id": "r-1-9f3a",
                "state": "pending",
                "heard_text": "",
                "basis": "aligned",
            },
        }

        def script(conn):
            begin(conn)
            conn.send(
                {
                    "seq": 41,
                    "type": "turn.speech_started",
                    "turn_id": "t_01",
                    "at_ms": 2000,
                    "audio_start_ms": 1920,
                }
            )
            conn.send(eager)
            conn.send(committed)
            conn.send(
                {"seq": 51, "type": "turn.backchannel", "text": None, "at_ms": 12000}
            )
            conn.close(1000)

        with self.serving(script) as (server, client):
            stream = self.converse(
                client,
                Source(Wait()),
                turns=DuplexTurns(
                    transcription=False,
                    eager=True,
                    backchannel=True,
                    speech_started=True,
                ),
                silence_fill=False,
            )
            events, error = self.read_all(stream)
            server.stop()
        assert error is None
        _, speech, early, final, backchannel = events
        assert speech.audio_start_ms == 1920
        assert backchannel.text is None
        for turn, end in [(early, 10720), (final, 11200)]:
            assert turn.text is None and turn.language is None
            assert (turn.audio_start_ms, turn.audio_end_ms) == (1920, end)
        for event in (speech, early, final):
            assert event.model_extra == {}

    def test_omitted_and_null_fields_are_none(self):
        committed = {
            k: v
            for k, v in EVENTS[3][1].items()
            if k
            not in (
                "lead_ms",
                "approved_eager_id",
                "language",
                "audio_start_ms",
                "audio_end_ms",
            )
        }
        committed["agent"] = {"state": "idle", "heard_text": "", "basis": "aligned"}
        done = {
            k: v
            for k, v in EVENTS[12][1].items()
            if k not in ("reason", "by", "audio_end_ms")
        }
        nulls = {
            **EVENTS[3][1],
            "seq": 60,
            "text": None,
            "lead_ms": None,
            "approved_eager_id": None,
            "language": None,
        }
        done_nulls = {
            **EVENTS[12][1],
            "seq": 61,
            "reason": None,
            "by": None,
            "audio_end_ms": None,
        }
        error = error_event("invalid_message", recoverable=True)
        bare = started(
            limits={},
            text_rules={},
            audio={},
            noise_cancellation={},
        )

        def script(conn):
            begin(conn, bare)
            for message in (committed, done, nulls, done_nulls, error):
                conn.send(message)
            conn.close(1000)

        with self.serving(script) as (server, client):
            stream = self.converse(client, Source(Wait()), silence_fill=False)
            events, failure = self.read_all(stream)
            server.stop()
        assert failure is None
        first, c1, d1, c2, d2, e = events
        assert (
            first.limits.max_text_bytes is None
            and first.limits.max_message_bytes is None
        )
        assert (
            first.text_rules.ack_in_t is None and first.audio.output_sample_rate is None
        )
        assert first.noise_cancellation.on is None
        for c in (c1, c2):
            assert (c.lead_ms, c.approved_eager_id, c.language) == (None, None, None)
            assert c.audio_start_ms is None and c.audio_end_ms is None
        assert c2.text is None
        assert c1.agent.reply_id is None
        for d in (d1, d2):
            assert (d.reason, d.by, d.audio_end_ms) == (None, None, None)
        assert e.lane is None

    def test_unknown_event_type_is_yielded_as_unknown(self):
        future = {"seq": 1, "type": "turn.future", "x": 1, "nested": {"y": [2]}}

        def script(conn):
            begin(conn)
            conn.send(REPLY_STARTED)
            conn.send(future)
            conn.send(EVENTS[13][1])
            conn.close(1000)

        with self.serving(script) as (server, client):
            stream = self.converse(client, Source(Wait()), silence_fill=False)
            events, error = self.read_all(stream)
            server.stop()
        assert error is None
        assert [e.type for e in events] == [
            "session.started",
            "reply.started",
            "unknown",
            "agent.speech",
        ]
        assert type(events[2]) is DuplexUnknownEvent
        assert events[2].wire_type == "turn.future"
        assert events[2].raw == future

    def test_text_and_non_map_frames_are_skipped(self):
        import ormsgpack

        def script(conn):
            begin(conn)
            conn.send_text('{"type": "reply.started"}')
            conn.send_raw(b"\xc1")  # not MessagePack
            conn.send_raw(ormsgpack.packb([1, 2]))  # not a map
            conn.send_raw(ormsgpack.packb({"type": 5}))  # type not a string
            conn.send_raw(ormsgpack.packb({"seq": 2}))  # no type
            conn.send(REPLY_STARTED)
            conn.close(1000)

        with self.serving(script) as (server, client):
            stream = self.converse(client, Source(Wait()), silence_fill=False)
            events, error = self.read_all(stream)
            server.stop()
        assert error is None
        assert [e.type for e in events] == ["session.started", "reply.started"]

    def test_unknown_fields(self):
        message = {
            **EVENTS[1][1],
            "confidence": 0.9,
            "agent": {**AGENT, "mood": "calm"},
        }

        def script(conn):
            begin(conn, started(region="eu"))
            conn.send(message)
            conn.close(1000)

        with self.serving(script) as (server, client):
            stream = self.converse(client, Source(Wait()), silence_fill=False)
            events, error = self.read_all(stream)
            server.stop()
        assert error is None
        assert events[0].model_extra == {"region": "eu"}
        assert events[1].model_extra == {"confidence": 0.9}
        assert events[1].agent.model_extra == {"mood": "calm"}

    def test_malformed_known_event(self):
        for message in [
            {
                "seq": 3,
                "type": "reply.started",
                "reply_id": 5,
                "at_ms": 10,
            },  # wrong type
            {"seq": 3, "type": "reply.started", "reply_id": "r1"},  # at_ms missing
        ]:

            def script(conn, message=message):
                begin(conn)
                conn.send(message)
                conn.wait_gone()

            with self.serving(script) as (server, client):
                stream = self.converse(client, Source(Wait()), silence_fill=False)
                events, error = self.read_all(stream)
                conn = server.stop()
            assert [e.type for e in events] == ["session.started"]
            assert isinstance(error, DuplexError), message
            assert error.code is None and error.close_code is None
            assert "reply.started" in error.message
            assert conn.close_code == 1000

    # Errors

    def test_recoverable_error_is_yielded(self):
        def script(conn):
            begin(conn)
            conn.send(error_event("invalid_message", recoverable=True))
            conn.send(REPLY_STARTED)
            conn.close(1000)

        with self.serving(script) as (server, client):
            stream = self.converse(client, Source(Wait()), silence_fill=False)
            events, error = self.read_all(stream)
            server.stop()
        assert error is None
        assert [e.type for e in events] == ["session.started", "error", "reply.started"]
        assert events[1].code == "invalid_message" and events[1].recoverable is True

    def test_fatal_error_then_close_gives_duplex_error(self, monkeypatch):
        # At the start: the server refuses session.start.
        def refused(conn):
            conn.recv()
            conn.send(error_event("invalid_session_start", recoverable=False, seq=0))
            conn.close(4400, "invalid_session_start")

        with self.serving(refused) as (server, client):
            events, error = self.read_all(self.converse(client, Source(Wait())))
            server.stop()
        assert events == []
        assert isinstance(error, DuplexError)
        assert (error.code, error.recoverable, error.close_code, error.session_id) == (
            "invalid_session_start",
            False,
            4400,
            None,
        )
        assert error.message == "invalid_session_start happened"
        assert error.trace_id == "trace-123"

        # Mid-session: events before the close are still delivered.
        def mid(conn):
            begin(conn)
            conn.send(REPLY_STARTED)
            conn.send(error_event("asr_failed", recoverable=False))
            conn.send(EVENTS[13][1])
            conn.close(4500)

        with self.serving(mid) as (server, client):
            events, error = self.read_all(self.converse(client, Source(Wait())))
            server.stop()
        assert [e.type for e in events] == [
            "session.started",
            "reply.started",
            "agent.speech",
        ]
        assert isinstance(error, DuplexError)
        assert (error.code, error.close_code, error.session_id) == (
            "asr_failed",
            4500,
            SESSION_STARTED["session_id"],
        )

        # A fatal event wins over a normal close.
        def fatal_then_1000(conn):
            begin(conn)
            conn.send(error_event("internal", recoverable=False))
            conn.close(1000)

        with self.serving(fatal_then_1000) as (server, client):
            _, error = self.read_all(self.converse(client, Source(Wait())))
            server.stop()
        assert isinstance(error, DuplexError)
        assert (error.code, error.recoverable, error.close_code) == (
            "internal",
            False,
            1000,
        )

        # The server does not close: the 5 s wait runs out (shortened here).
        assert duplex._FATAL_WAIT_SECONDS == 5
        monkeypatch.setattr(duplex, "_FATAL_WAIT_SECONDS", 0.5)

        def silent(conn):
            begin(conn)
            conn.send(error_event("internal", recoverable=False))
            time.sleep(0.2)
            conn.send(REPLY_STARTED)  # within the wait: delivered
            conn.wait_gone()

        with self.serving(silent) as (server, client):
            started_at = time.monotonic()
            events, error = self.read_all(self.converse(client, Source(Wait())))
            assert 0.45 <= time.monotonic() - started_at < 3
            conn = server.stop()
        assert [e.type for e in events] == ["session.started", "reply.started"]
        assert isinstance(error, DuplexError)
        assert (error.code, error.close_code) == ("internal", None)
        assert conn.close_code == 1000

    def test_recoverable_error_before_close_is_not_the_cause(self):
        def script(conn):
            begin(conn)
            conn.send(error_event("invalid_message", recoverable=True))
            conn.close(4002)

        with self.serving(script) as (server, client):
            events, error = self.read_all(self.converse(client, Source(Wait())))
            server.stop()
        assert [e.type for e in events] == ["session.started", "error"]
        assert isinstance(error, DuplexError)
        assert (error.close_code, error.code, error.recoverable) == (4002, None, None)
        assert error.message == "the connection closed unexpectedly (code 4002)"

    def test_close_before_session_started_is_an_error(self, monkeypatch):
        for code in (1000, 4400):

            def script(conn, code=code):
                conn.recv()
                conn.close(code)

            with self.serving(script) as (server, client):
                events, error = self.read_all(self.converse(client, Source(Wait())))
                server.stop()
            assert events == []
            assert isinstance(error, DuplexError), code
            assert (error.close_code, error.code) == (code, None)

        # A fatal event before it gives its code and message.
        def refused(conn):
            conn.recv()
            conn.send(error_event("invalid_session_start", recoverable=False, seq=0))
            conn.close(1000)

        with self.serving(refused) as (server, client):
            _, error = self.read_all(self.converse(client, Source(Wait())))
            server.stop()
        assert (error.code, error.message, error.close_code) == (
            "invalid_session_start",
            "invalid_session_start happened",
            1000,
        )

        # A fatal event just before the startup deadline, the close after it:
        # the server's error, not the timeout.
        monkeypatch.setattr(duplex, "_STARTED_TIMEOUT_SECONDS", 0.3)

        def late_refusal(conn):
            conn.recv()
            time.sleep(0.2)
            conn.send(error_event("invalid_session_start", recoverable=False, seq=0))
            time.sleep(0.3)
            conn.close(4400)

        with self.serving(late_refusal) as (server, client):
            _, error = self.read_all(self.converse(client, Source(Wait())))
            server.stop()
        assert (error.code, error.close_code) == ("invalid_session_start", 4400)

        # The caller's own close or cancel before it: no error.
        got_start = threading.Event()

        def waiting(conn):
            conn.recv()
            got_start.set()
            conn.wait_gone()

        with self.serving(waiting) as (server, client):
            stream = self.converse(client, Source(Wait()))
            pending = self.d.start_read(stream)
            assert got_start.wait(5)
            self.d.stop(stream, pending)
            assert pending.outcome() == self.d.STOPPED
            assert self.read_all(stream) == ([], None)
            server.stop()

    def test_listed_values_are_checked_only_in_python(self):
        with self.serving(lambda conn: None) as (server, client):
            for bad in [
                {"audio": {"encoding": "opus", "sample_rate": 16000}},
                {"audio": {"encoding": "mulaw", "sample_rate": 11025}},
                {"audio": PCM_24K, "language": "xx"},
                {"audio": PCM_24K, "own_speech": "loud"},
            ]:
                with pytest.raises(pydantic.ValidationError):
                    client.duplex.converse(Source().sync(), **bad)
            with pytest.raises(pydantic.ValidationError) as exc:
                client.duplex.converse(
                    Source().sync(), audio=PCM_24K, turns={"eagerness": "medium"}
                )
            assert exc.value.errors()[0]["type"] == "literal_error"
            time.sleep(0.1)
            assert server.connection is None

    def test_close_codes(self):
        def closing(code, reason="", before=None):
            def script(conn):
                begin(conn)
                if before:
                    conn.send(before)
                conn.close(code, reason)

            return script

        with self.serving(closing(1000)) as (server, client):
            events, error = self.read_all(self.converse(client, Source(Wait())))
            server.stop()
        assert error is None and [e.type for e in events] == ["session.started"]

        for code in (1002, 4400, 1009, 1012, 4002, 4408, 4409, 4413, 4429, 4500, 4321):
            with self.serving(closing(code, "why")) as (server, client):
                _, error = self.read_all(self.converse(client, Source(Wait())))
                server.stop()
            assert isinstance(error, DuplexError), code
            assert (error.close_code, error.code, error.recoverable) == (
                code,
                None,
                None,
            )
            assert error.message == "why"

        with self.serving(closing(4408)) as (server, client):
            _, error = self.read_all(self.converse(client, Source(Wait())))
            server.stop()
        assert error.message == "the connection closed unexpectedly (code 4408)"

        # A later message, even one of an unknown type, makes an earlier
        # recoverable error no longer the last word.
        def error_then_unknown(conn):
            begin(conn)
            conn.send(error_event("invalid_message", recoverable=True))
            conn.send({"seq": 8, "type": "turn.future"})
            conn.close(4408)

        with self.serving(error_then_unknown) as (server, client):
            _, error = self.read_all(self.converse(client, Source(Wait())))
            server.stop()
        assert (error.close_code, error.code) == (4408, None)
        assert error.message == "the connection closed unexpectedly (code 4408)"

        restarting = error_event("server_restarting", recoverable=True)
        with self.serving(closing(1012, "", restarting)) as (server, client):
            events, error = self.read_all(self.converse(client, Source(Wait())))
            server.stop()
        assert events[-1].type == "error"
        assert (error.close_code, error.code, error.recoverable) == (1012, None, None)

    def test_connection_lost(self):
        def dropped(conn):
            begin(conn)
            conn.drop()

        with self.serving(dropped) as (server, client):
            _, error = self.read_all(self.converse(client, Source(Wait())))
            server.stop()
        assert isinstance(error, WebSocketConnectionError)
        assert not isinstance(error, DuplexError)

        def fatal_then_dropped(conn):
            begin(conn)
            conn.send(error_event("internal", recoverable=False))
            time.sleep(0.05)
            conn.drop()

        with self.serving(fatal_then_dropped) as (server, client):
            _, error = self.read_all(self.converse(client, Source(Wait())))
            server.stop()
        assert isinstance(error, DuplexError)
        assert (error.code, error.close_code) == ("internal", None)

        # A write fails and the server says nothing more.
        def silent(conn):
            begin(conn)
            conn.wait_gone()

        def failing(original):
            def send_bytes(ws, data, *args, **kwargs):
                if b"reply.text" in data:
                    raise WebSocketNetworkError()
                return original(ws, data, *args, **kwargs)

            return send_bytes

        with pytest.MonkeyPatch.context() as patch:
            for session in (WebSocketSession, AsyncWebSocketSession):
                patch.setattr(session, "send_bytes", failing(session.send_bytes))
            with self.serving(silent) as (server, client):
                stream = self.converse(client, Source(Wait()), silence_fill=False)
                self.d.next(stream)
                with pytest.raises(DuplexError, match="not open"):
                    self.d.call(stream, "reply_text", "r1", "Hi")
                started_at = time.monotonic()
                _, error = self.read_all(stream)
                assert time.monotonic() - started_at < 3
                server.stop()
        assert isinstance(error, WebSocketConnectionError)

    def test_refused_handshake_uses_status_classes(self):
        for status, error_class in [
            (401, AuthenticationError),
            (402, PaymentRequiredError),
            (403, PermissionError),
            (429, RateLimitError),
        ]:
            with self.serving(
                lambda conn: None,
                reject_status=status,
                reject_headers=[(b"retry-after", b"7")],
            ) as (server, client):
                _, error = self.read_all(self.converse(client, Source(Wait())))
                server.close()
            assert type(error) is error_class, status
            assert error.status == status
            if status == 429:
                assert error.retry_after == 7

    # How a session ends

    def test_end_of_source_closes_normally(self, monkeypatch):
        # The wait for the server's close is 5 s; shortened here.
        assert duplex._SOURCE_END_WAIT_SECONDS == 5
        monkeypatch.setattr(duplex, "_SOURCE_END_WAIT_SECONDS", 0.5)

        def script(conn):
            begin(conn)
            conn.hold_close()
            recv_type(conn, "audio")
            recv_type(conn, "audio")
            conn.read_close_frame()
            conn.send_after_close(REPLY_STARTED)
            conn.send_after_close(ping=True)  # gets no pong, and ends nothing
            conn.send_after_close(EVENTS[13][1])
            conn.close(1000)

        with self.serving(script) as (server, client):
            stream = self.converse(client, Source(CHUNK, CHUNK), silence_fill=False)
            events, error = self.read_all(stream)
            conn = server.stop()
        assert error is None
        assert [e.type for e in events] == [
            "session.started",
            "reply.started",
            "agent.speech",
        ]
        assert conn.close_code == 1000

        # A consumer slower than the wait for the server's close still gets
        # what arrived in time, and how the server closed.
        def answers_with_4500(conn):
            begin(conn)
            conn.hold_close()
            recv_type(conn, "audio")
            conn.read_close_frame()
            conn.send_after_close(REPLY_STARTED)
            conn.close(4500, "why")

        with self.serving(answers_with_4500) as (server, client):
            stream = self.converse(client, Source(CHUNK), silence_fill=False)
            self.d.next(stream)
            time.sleep(1)  # twice the (shortened) wait for the server's close
            events, error = self.read_all(stream)
            server.stop()
        assert [e.type for e in events] == ["reply.started"]
        assert isinstance(error, DuplexError) and error.close_code == 4500

        # A server that never answers the close: the end is still normal.
        release = threading.Event()

        def unanswered(conn):
            begin(conn)
            conn.read_close_frame()
            time.sleep(0.2)
            conn.send_after_close(REPLY_STARTED)  # within the wait: delivered
            release.wait(10)

        try:
            with self.serving(unanswered) as (server, client):
                stream = self.converse(client, Source(CHUNK), silence_fill=False)
                started_at = time.monotonic()
                events, error = self.read_all(stream)
                assert 0.45 <= time.monotonic() - started_at < 3
        finally:
            release.set()
        assert error is None
        assert [e.type for e in events] == ["session.started", "reply.started"]

    def test_close_drops_unread_events(self):
        def script(conn):
            begin(conn)
            for _ in range(20):
                conn.send(REPLY_STARTED)
            conn.wait_gone()

        with self.serving(script) as (server, client):
            stream = self.converse(client, Source(Wait()), silence_fill=False)
            self.d.next(stream)
            time.sleep(0.1)  # the 20 events are here, unread
            self.d.close(stream)
            assert self.read_all(stream) == ([], None)
            conn = server.stop()
        assert conn.close_code == 1000

        # A server that never answers (nor reads): close() returns within 1 s.
        release = threading.Event()

        def deaf(conn):
            begin(conn)
            release.wait(10)

        try:
            with self.serving(deaf) as (server, client):
                stream = self.converse(client, Source(Wait()), silence_fill=False)
                self.d.next(stream)
                started_at = time.monotonic()
                self.d.close(stream)
                assert time.monotonic() - started_at < 1
        finally:
            release.set()

        # A read that waits in another thread or task ends without an error.
        def quiet(conn):
            begin(conn)
            conn.wait_gone()

        with self.serving(quiet) as (server, client):
            stream = self.converse(client, Source(Wait()), silence_fill=False)
            self.d.next(stream)
            pending = self.d.start_read(stream)
            time.sleep(0.1)
            # A second reader while one waits is refused, as for a generator.
            with pytest.raises(ValueError):
                self.d.next(stream)
            self.d.close(stream)
            with pytest.raises(DuplexError, match="not open"):
                self.d.call(stream, "reply_text", "r1", "Hi")
            assert pending.outcome() == "end"
            conn = server.stop()
        assert not [m for m in conn.received if m["type"] == "reply.text"]

    def test_leaving_the_loop_closes(self):
        # A bare break, without with: the stream stays open.
        def two_events(conn):
            begin(conn)
            conn.send(EVENTS[13][1])
            conn.wait_gone()

        with self.serving(two_events) as (server, client):
            stream = self.converse(client, Source(Wait()))
            assert [e.type for e in self.d.bare_break(stream)] == ["session.started"]
            assert self.d.next(stream).type == "agent.speech"
            self.d.call(stream, "reply_text", "r1", "Hi")
            self.d.close(stream)
            server.stop()

        def script(conn):
            begin(conn)
            conn.wait_gone()

        source = Source(Forever(CHUNK))
        with self.serving(script) as (server, client):
            stream = self.converse(client, source)  # the caller keeps it
            seen = self.d.break_out(stream)  # inside with / async with
            conn = server.stop()  # returns once the client has gone
            assert wait_until(lambda: source.stops == 1)
            with pytest.raises(DuplexError, match="not open"):
                self.d.call(stream, "reply_text", "r1", "Hi")
        assert [e.type for e in seen] == ["session.started"]
        assert conn.close_code == 1000

    def test_close_concurrently_and_twice(self):
        def script(conn):
            begin(conn)
            conn.wait_gone()

        with self.serving(script) as (server, client):
            stream = self.converse(client, Source(Forever(CHUNK)))
            self.d.next(stream)
            endings = self.d.close_concurrently(stream, senders=2)
            self.d.close(stream)  # and after the end
            conn = server.stop()
        assert all(isinstance(e, DuplexError) for e in endings), endings
        assert conn.close_code == 1000
        replies = [m for m in conn.received if m["type"] == "reply.text"]
        assert replies  # the senders were running when close() came
        assert all(m["text"] == "Hello. " for m in replies)  # whole frames

    def test_close_returns_when_the_server_stops_reading(self):
        release = threading.Event()

        # Waiting for session.started from a server that reads nothing more.
        def no_answer(conn):
            release.wait(10)

        # The audio writes fill the socket: the server stopped reading.
        def stops_reading(conn):
            begin(conn)
            release.wait(10)

        try:
            with self.serving(no_answer) as (_server, client):
                stream = self.converse(client, Source(Wait()))
                pending = self.d.start_read(stream)
                time.sleep(0.2)
                started_at = time.monotonic()
                self.d.stop(stream, pending)
                assert pending.outcome(3) == self.d.STOPPED
                assert time.monotonic() - started_at < 2

            source = Source(Forever(b"\x00" * 100_000, every=0))
            with self.serving(stops_reading) as (_server, client):
                stream = self.converse(client, source)
                self.d.next(stream)
                assert wait_until(
                    lambda: (
                        source.last_read_at is not None
                        and time.monotonic() - source.last_read_at > 0.3
                    )
                ), "the audio writes did not block"
                started_at = time.monotonic()
                self.d.close(stream)
                assert time.monotonic() - started_at < 2
        finally:
            release.set()

    def test_cancel_at_each_stage(self):
        stopped = self.d.STOPPED

        # Before connect: closed before the first read, nothing connects.
        with self.serving(lambda conn: None) as (server, client):
            stream = self.converse(client, Source(Wait()))
            self.d.close(stream)
            assert self.read_all(stream) == ([], None)
            time.sleep(0.1)
            assert server.connection is None

        # During the handshake.
        accept = threading.Event()
        with self.serving(lambda conn: None, accept_when=accept) as (server, client):
            stream = self.converse(client, Source(Wait()))
            pending = self.d.start_read(stream)
            assert wait_until(
                lambda: server.connection is not None and server.connection.path
            )
            self.d.stop(stream, pending)
            accept.set()
            assert pending.outcome() == stopped
            assert self.read_all(stream) == ([], None)
            conn = server.stop()
        assert conn.received == []  # session.start was never sent

        # Waiting for session.started, at the first write, mid-stream.
        got_start = threading.Event()

        def waiting(conn):
            conn.recv()
            got_start.set()
            conn.wait_gone()

        def first_write(conn):
            begin(conn)
            conn.wait_gone()

        def streaming(conn):
            begin(conn)
            for _ in range(3):
                conn.send(EVENTS[13][1])
            conn.wait_gone()

        for script, reads in [(waiting, 0), (first_write, 1), (streaming, 4)]:
            with self.serving(script) as (server, client):
                source = Source(Forever(CHUNK))
                stream = self.converse(client, source)
                for _ in range(reads):
                    self.d.next(stream)
                pending = self.d.start_read(stream)
                if script is waiting:
                    assert got_start.wait(5)
                time.sleep(0.1)  # the read is waiting
                self.d.stop(stream, pending)
                assert pending.outcome() == stopped
                assert self.read_all(stream) == ([], None)
                conn = server.stop()
            assert conn.close_code == 1000

        # After a normal end it changes nothing.
        def ends(conn):
            begin(conn)
            conn.close(1000)

        with self.serving(ends) as (server, client):
            stream = self.converse(client, Source(Wait()))
            assert self.read_all(stream)[1] is None
            pending = self.d.start_read(stream)
            assert pending.outcome() == "end"
            self.d.stop(stream, pending)
            assert self.read_all(stream) == ([], None)
            server.stop()

    def test_source_that_fails_never_ends_or_blocks(self):
        def script(conn):
            begin(conn)
            conn.wait_gone()

        # Its error ends the session, as it was raised.
        boom = RuntimeError("microphone unplugged")
        with self.serving(script) as (server, client):
            _, error = self.read_all(self.converse(client, Source(CHUNK, boom)))
            conn = server.stop()
        assert error is boom
        assert conn.close_code == 1000

        # Never ending: stopped exactly once when the session is closed.
        source = Source(Forever(CHUNK))
        with self.serving(script) as (server, client):
            stream = self.converse(client, source)
            self.d.next(stream)
            time.sleep(0.1)
            self.d.close(stream)
            self.d.close(stream)
            server.stop()
        assert wait_until(lambda: source.stops == 1)
        time.sleep(0.1)
        assert source.stops == 1

        # Empty chunks without a pause keep nothing else from running.
        source = Source(Forever(b"", every=0))
        with self.serving(script) as (server, client):
            stream = self.converse(client, source)
            self.d.next(stream)
            time.sleep(0.1)
            started_at = time.monotonic()
            self.d.close(stream)
            assert time.monotonic() - started_at < 2
            server.stop()
        assert wait_until(lambda: source.stops == 1)

        # A session that never started still stops a source already begun.
        source = Source(CHUNK, Wait())
        with self.serving(lambda conn: None, reject_status=401) as (server, client):
            begun = self.d.begun(source)
            _, error = self.read_all(
                self.d.converse_iterable(client, begun, audio=PCM_24K)
            )
            server.close()
        assert isinstance(error, AuthenticationError)
        assert wait_until(lambda: source.stops == 1)

    # Writes that fail, and sources that end, while the session ends

    def test_a_failed_session_start_write(self):
        def closes(conn):
            conn.close(4401, "invalid key")

        def silent(conn):
            conn.wait_gone()

        # The connection is already closing: the server's close decides.
        with (
            failing_writes(
                "send_bytes", LocalProtocolError, lambda data: b"session.start" in data
            ),
            self.serving(closes) as (server, client),
        ):
            _, error = self.read_all(self.converse(client, Source(Wait())))
            server.stop()
        assert isinstance(error, DuplexError) and error.close_code == 4401

        # The connection is gone.
        with (
            failing_writes(
                "send_bytes",
                WebSocketNetworkError,
                lambda data: b"session.start" in data,
            ),
            self.serving(silent) as (server, client),
        ):
            _, error = self.read_all(self.converse(client, Source(Wait())))
            conn = server.stop()
        assert isinstance(error, WebSocketConnectionError)
        assert conn.received == []

    def test_a_failed_audio_or_fill_write_ends_the_session(self):
        def script(conn):
            begin(conn)
            conn.wait_gone()

        for source, silence_fill in [
            (Source(Wait()), True),  # the silence fill's write fails
            (Source(Forever(CHUNK)), False),  # the audio source's
        ]:
            with (
                failing_writes("send_bytes", WebSocketNetworkError, is_audio),
                self.serving(script) as (server, client),
            ):
                stream = self.converse(client, source, silence_fill=silence_fill)
                _, error = self.read_all(stream)
                server.stop()
            assert isinstance(error, WebSocketConnectionError)

    def test_a_failed_close_frame_write_still_ends_normally(self, caplog):
        caplog.set_level(logging.DEBUG, logger=duplex.logger.name)
        logged = threading.Event()

        def script(conn):
            begin(conn)
            recv_type(conn, "audio")
            logged.wait(10)
            conn.close(1000)

        with (
            failing_writes(
                "send",
                WebSocketNetworkError,
                lambda event: isinstance(event, wsproto.events.CloseConnection),
            ),
            self.serving(script) as (server, client),
        ):
            stream = self.converse(client, Source(CHUNK), silence_fill=False)
            self.d.next(stream)
            assert wait_until(lambda: "Close frame was not sent" in caplog.text)
            logged.set()
            events, error = self.read_all(stream)
            server.stop()
        assert (events, error) == ([], None)

    def test_a_source_that_ends_after_a_fatal_error(self):
        end, finished, go = threading.Event(), threading.Event(), threading.Event()

        def script(conn):
            begin(conn)
            recv_type(conn, "audio")  # the sender has taken the first chunk
            conn.send(error_event("internal", recoverable=False))
            go.wait(10)
            conn.close(4500)

        # One chunk, then nothing until it ends: no chunk tells the sender
        # that the session is over, only the end of the source does.
        def source() -> Any:
            yield CHUNK
            end.wait(10)
            finished.set()

        async def asource() -> Any:
            yield CHUNK
            while not end.is_set():
                await asyncio.sleep(0.01)
            finished.set()

        audio = source() if self.driver_class is SyncDriver else asource()
        with self.serving(script) as (server, client):
            stream = self.d.converse_iterable(
                client, audio, audio=PCM_24K, silence_fill=False
            )
            self.d.next(stream)
            pending = self.d.start_read(stream)
            assert wait_until(lambda: stream._link.ending)
            end.set()  # the session no longer takes the end of the source
            assert finished.wait(5)
            go.set()
            error = pending.outcome()
            server.stop()
        assert isinstance(error, DuplexError) and error.code == "internal"

    def test_a_failed_source_wins_over_a_normal_close(self, monkeypatch):
        # Room to read the server's close before the source's error is raised.
        monkeypatch.setattr(duplex, "_DRAIN_SECONDS", 5)
        fail, go = threading.Event(), threading.Event()
        boom = RuntimeError("microphone unplugged")

        def script(conn):
            begin(conn)
            go.wait(10)
            conn.close(1000)

        with self.serving(script) as (server, client):
            stream = self.converse(client, Source(Wait(fail), boom))
            self.d.next(stream)
            fail.set()
            assert wait_until(lambda: stream._link.ending and not sender_threads())
            go.set()
            _, error = self.read_all(stream)
            server.stop()
        assert error is boom

    def test_events_waiting_past_the_close_wait_are_delivered(self, monkeypatch):
        # No wait for the server's close: what it sent before is still read.
        monkeypatch.setattr(duplex, "_SOURCE_END_WAIT_SECONDS", 0)
        sent, end = threading.Event(), threading.Event()
        # Sync: httpx-ws's queue (256) is the buffer, and a ping after the
        # events shows they are all in it. Async: more than the SDK's queue
        # (256) holds, so once it is full the session waits to queue one and
        # httpx-ws holds the next: both are read after the wait has passed.
        count = 300 if self.driver_class is AsyncDriver else 200

        def script(conn):
            begin(conn)
            conn.send_repeated(REPLY_STARTED, count)
            if count <= 256:
                conn.wait_until_read()
            sent.set()
            conn.wait_gone()

        with self.serving(script) as (server, client):
            stream = self.converse(client, Source(Wait(end)), silence_fill=False)
            self.d.next(stream)
            assert sent.wait(5)
            if count > 256:
                assert wait_until(lambda: stream._events.full())
            end.set()
            assert wait_until(lambda: stream._link.close_sent_at is not None)
            events, error = self.read_all(stream)
            server.stop()
        assert error is None
        assert len(events) == count
        assert {e.type for e in events} == {"reply.started"}

    def test_cancel_reply_sends_reply_cancel(self):
        def script(conn):
            begin(conn)
            recv_type(conn, "reply.cancel")
            conn.close(1000)

        with self.serving(script) as (server, client):
            stream = self.converse(client, Source(Wait()), silence_fill=False)
            self.d.next(stream)
            self.d.call(stream, "cancel_reply", "r-1")
            assert self.read_all(stream) == ([], None)
            conn = server.stop()
        assert {"type": "reply.cancel", "reply_id": "r-1"} in conn.received

    # Silence fill

    def fill_frames(
        self,
        audio: DuplexAudioConfig,
        message: dict[str, Any],
        seconds: float,
        source: Optional[Source] = None,
    ):
        """The audio the server receives, by default from a source that sends
        nothing: (seconds since session.started was sent, data) per frame."""
        frames: list[tuple[float, bytes]] = []
        done = threading.Event()

        def script(conn):
            begin(conn, message)
            sent = time.monotonic()
            while time.monotonic() - sent < seconds:
                if conn.quiet_for(0.02):
                    continue
                m = conn.recv()
                frames.append((time.monotonic() - sent, m["data"]))
            done.set()
            conn.close(1000)

        with self.serving(script) as (server, client):
            stream = self.converse(client, source or Source(Wait()), audio=audio)
            assert self.read_all(stream)[1] is None
            server.stop()
        assert done.is_set()
        return frames

    def test_silence_fill_after_200_ms_lag(self):
        # pcm_s16le asked at 16 kHz, served at 24 kHz: 48 bytes per ms.
        frames = self.fill_frames(
            DuplexAudioConfig(encoding="pcm_s16le", sample_rate=16000),
            SESSION_STARTED,
            0.8,
        )
        assert frames
        assert frames[0][0] >= 0.18
        for _, data in frames:
            assert data == bytes(len(data))
            assert len(data) % 960 == 0 and 960 <= len(data) <= 4800
        total_ms = sum(len(d) for _, d in frames) / 48
        # Within about 200 ms of real time: not more, and not much less.
        assert total_ms <= frames[-1][0] * 1000 - 180
        assert total_ms >= frames[-1][0] * 1000 - 450

        # A source that keeps up with real time gets no silence.
        frames = self.fill_frames(
            PCM_24K, SESSION_STARTED, 0.5, Source(Forever(CHUNK, every=0.005))
        )
        assert frames
        assert all(data == CHUNK for _, data in frames)

        mulaw = started(
            audio={"encoding": "mulaw", "sample_rate": 8000, "output_sample_rate": 8000}
        )
        frames = self.fill_frames(
            DuplexAudioConfig(encoding="mulaw", sample_rate=8000), mulaw, 0.6
        )
        assert frames
        for _, data in frames:
            assert data == b"\xff" * len(data)
            assert len(data) % 160 == 0 and 160 <= len(data) <= 800

    def test_silence_fill_off(self):
        def script(conn):
            begin(conn)
            assert conn.quiet_for(0.6), "a frame was sent"
            conn.close(1000)

        with self.serving(script) as (server, client):
            stream = self.converse(client, Source(Wait()), silence_fill=False)
            assert self.read_all(stream)[1] is None
            server.stop()

    def test_silence_fill_suspended_while_paused_and_rebased_on_resume(self):
        filling, resumed_while_listening, paused, resumed = (
            threading.Event() for _ in range(4)
        )
        gate = threading.Event()
        while_paused: list[bytes] = []
        after_resume: list[tuple[float, int]] = []

        def script(conn):
            begin(conn)
            recv_type(conn, "audio")
            filling.set()
            # A resume while listening changes nothing: the fill goes on
            # without the 200 ms gap a new baseline would make.
            recv_type(conn, "listen.resume")
            assert not conn.quiet_for(0.15), "a resume while listening rebased"
            resumed_while_listening.set()
            recv_type(conn, "listen.pause")
            # Paused: no silence, but the caller's audio is still forwarded.
            at = time.monotonic()
            while time.monotonic() - at < 0.5:
                if not conn.quiet_for(0.02):
                    while_paused.append(conn.recv()["data"])
            paused.set()
            recv_type(conn, "listen.resume")
            at = time.monotonic()
            while time.monotonic() - at < 0.5:
                if not conn.quiet_for(0.02):
                    after_resume.append(
                        (time.monotonic() - at, len(conn.recv()["data"]))
                    )
            resumed.set()
            conn.close(1000)

        with self.serving(script) as (server, client):
            stream = self.converse(client, Source(Wait(gate), CHUNK, Wait()))
            self.d.next(stream)
            assert filling.wait(5)
            self.d.call(stream, "resume_listening")
            assert resumed_while_listening.wait(5)
            self.d.call(stream, "pause_listening")
            gate.set()  # the source yields one chunk while paused
            assert paused.wait(5)
            self.d.call(stream, "resume_listening")
            assert resumed.wait(5)
            assert self.read_all(stream)[1] is None
            server.stop()
        assert while_paused == [CHUNK]
        assert after_resume
        # A new baseline at the resume: nothing is owed for the pause.
        assert after_resume[0][0] >= 0.18
        assert (
            sum(size for _, size in after_resume) / 48
            <= after_resume[-1][0] * 1000 - 180
        )

    def test_nothing_left_running(self):
        before = _session_threads()

        def ends_normally(conn):
            begin(conn)
            conn.close(1000)

        def fails(conn):
            begin(conn)
            conn.send(error_event("internal", recoverable=False))
            conn.close(4500)

        def stays(conn):
            begin(conn)
            conn.wait_gone()

        for script, close in [(ends_normally, False), (fails, False), (stays, True)]:
            with self.serving(script) as (server, client):
                stream = self.converse(client, Source(Forever(CHUNK)))
                if close:
                    self.d.next(stream)
                    self.d.close(stream)
                self.read_all(stream)
                server.stop()
            self.assert_nothing_left(before)


class TestSyncDuplex(_DuplexTests):
    driver_class = SyncDriver

    def test_close_from_another_thread_while_a_read_ends(self):
        """close() lands while a read is taking a frame: the frame is not
        delivered, and an error the read meets is none."""

        def script(conn):
            begin(conn)
            conn.send(REPLY_STARTED)
            conn.wait_gone()

        original = WebSocketSession.receive
        for meets_an_error in (False, True):
            reading: dict[str, Any] = {}

            def receive(ws, *args, _error=meets_an_error, _reading=reading, **kwargs):
                message = original(ws, *args, **kwargs)
                stream = _reading.get("stream")
                if stream is not None and isinstance(
                    message, wsproto.events.BytesMessage
                ):
                    closer = threading.Thread(target=stream.close)
                    closer.start()
                    closer.join(5)
                    if _error:
                        raise WebSocketNetworkError()
                return message

            with pytest.MonkeyPatch.context() as patch:
                patch.setattr(WebSocketSession, "receive", receive)
                with self.serving(script) as (server, client):
                    stream = self.converse(client, Source(Wait()))
                    self.d.next(stream)
                    reading["stream"] = stream
                    assert self.read_all(stream) == ([], None)
                    conn = server.stop()
            assert conn.close_code == 1000


class TestAsyncDuplex(_DuplexTests):
    driver_class = AsyncDriver

    def test_a_source_whose_close_fails(self, caplog):
        caplog.set_level(logging.DEBUG)
        closing = threading.Event()

        async def source() -> Any:
            try:
                while True:
                    yield CHUNK
                    await asyncio.sleep(0.01)
            finally:
                closing.set()
                raise RuntimeError("cleanup failed")

        def script(conn):
            begin(conn)
            conn.send(error_event("internal", recoverable=False))
            closing.wait(10)
            conn.close(4500)

        with self.serving(script) as (server, client):
            stream = self.d.converse_iterable(
                client, source(), audio=PCM_24K, silence_fill=False
            )
            _, error = self.read_all(stream)
            server.stop()
        assert isinstance(error, DuplexError) and error.code == "internal"
        assert "Closing the audio stream failed" in caplog.text

    def test_aclose_while_a_slow_source_cleans_up(self, monkeypatch):
        monkeypatch.setattr(duplex, "_SENDER_CLEANUP_SECONDS", 5)
        cleaning, done = threading.Event(), threading.Event()

        async def source() -> Any:
            try:
                yield CHUNK
                while True:
                    await asyncio.sleep(0.01)
            finally:
                cleaning.set()
                while not done.is_set():
                    await asyncio.sleep(0.01)

        def script(conn):
            begin(conn)
            recv_type(conn, "audio")
            conn.close(1000)

        try:
            with self.serving(script) as (server, client):
                stream = self.d.converse_iterable(
                    client, source(), audio=PCM_24K, silence_fill=False
                )
                self.d.next(stream)
                assert cleaning.wait(5)  # the session ended and waits for it
                started_at = time.monotonic()
                self.d.close(stream)
                assert time.monotonic() - started_at < 2
                assert self.read_all(stream) == ([], None)
                done.set()
                server.stop()
        finally:
            done.set()

    def test_aclose_while_the_close_frame_is_written(self, monkeypatch):
        monkeypatch.setattr(duplex, "_CLOSE_WRITE_SECONDS", 5)
        closing, done = threading.Event(), threading.Event()
        original = AsyncWebSocketSession.close

        async def close(ws, *args, **kwargs):
            if not closing.is_set():  # the session's close frame
                closing.set()
                while not done.is_set():
                    await asyncio.sleep(0.01)
            return await original(ws, *args, **kwargs)

        monkeypatch.setattr(AsyncWebSocketSession, "close", close)

        def script(conn):
            begin(conn)
            conn.close(1000)

        try:
            with self.serving(script) as (server, client):
                stream = self.converse(client, Source(Wait()), silence_fill=False)
                self.d.next(stream)
                assert closing.wait(5)
                started_at = time.monotonic()
                self.d.close(stream)
                assert time.monotonic() - started_at < 2
                done.set()
                server.stop()
        finally:
            done.set()

    def test_a_cancelled_call_whose_write_began_counts_as_sent(self):
        """The message goes out whole (a lost TLS record breaks the
        connection), so the session's own state follows it."""

        def script(conn):
            begin(conn)
            recv_type(conn, "reply.cancel")
            conn.close(1000)

        async def cancel_while_writing(stream: Any) -> None:
            transport = stream._link._ws.stream
            write = transport.write
            begun, go_on = asyncio.Event(), asyncio.Event()

            async def yielding_write(data: bytes) -> None:
                begun.set()
                await go_on.wait()
                await write(data)

            transport.write = yielding_write
            wire = stream._link.wire
            for call, paused in (
                (stream.pause_listening(), True),
                (stream.reply_text("r1", "Hi", for_="u1"), True),
                (stream.resume_listening(), False),
            ):
                begun.clear()
                go_on.clear()
                task = asyncio.ensure_future(call)
                await asyncio.wait_for(begun.wait(), 5)
                task.cancel()
                done, _ = await asyncio.wait({task}, timeout=1)
                assert done and task.cancelled()
                with pytest.raises(asyncio.TimeoutError):  # not its turn: not sent
                    await asyncio.wait_for(stream.cancel_reply("r0"), 0.05)
                go_on.set()
                await asyncio.sleep(0.05)
                assert wire.paused is paused
            await stream.reply_text("r1", "there", for_="u1")
            await stream.cancel_reply("r1")

        with self.serving(script) as (server, client):
            stream = self.converse(client, Source(Wait()), silence_fill=False)
            self.d.next(stream)
            self.d.run(cancel_while_writing(stream))
            assert self.read_all(stream)[1] is None
            conn = server.stop()
        pause, first, resume, second, _ = conn.received[1:]
        assert pause == {"type": "listen.pause"}
        assert resume == {"type": "listen.resume"}
        assert (first["text"], first["for"]) == ("Hi", "u1")
        assert second["text"] == "there" and "for" not in second

    def test_sends_waiting_for_the_lock_when_the_session_ends(self):
        """A send and the end of the source wait while another send writes;
        a fatal error ends the session meanwhile: neither writes."""
        writing, release = threading.Event(), threading.Event()
        waiting, go, end = threading.Event(), threading.Event(), threading.Event()
        original = AsyncWebSocketSession.send_bytes

        async def send_bytes(ws, data, *args, **kwargs):
            if b"reply.text" in data:
                writing.set()
                while not release.is_set():
                    await asyncio.sleep(0.01)
            return await original(ws, data, *args, **kwargs)

        def script(conn):
            begin(conn)
            waiting.wait(10)
            # Read after the source has ended: the session is already waiting
            # for the server's close when the fatal error comes.
            conn.send(REPLY_STARTED)
            conn.send(error_event("internal", recoverable=False))
            go.wait(10)
            conn.close(4500)

        async def contend(stream: Any) -> Any:
            first = asyncio.ensure_future(stream.reply_text("r1", "Hi"))
            while not writing.is_set():
                await asyncio.sleep(0.01)
            second = asyncio.ensure_future(stream.cancel_reply("r1"))
            await asyncio.sleep(0)  # it now waits for the lock
            return first, second

        async def outcomes(first: Any, second: Any) -> Any:
            return await asyncio.gather(first, second, return_exceptions=True)

        try:
            with pytest.MonkeyPatch.context() as patch:
                patch.setattr(AsyncWebSocketSession, "send_bytes", send_bytes)
                with self.serving(script) as (server, client):
                    source = Source(Wait(end))
                    stream = self.converse(client, source, silence_fill=False)
                    self.d.next(stream)
                    first, second = self.d.run(contend(stream))
                    end.set()  # the end of the source waits for the lock too
                    assert wait_until(lambda: stream._link.close_sent_at is not None)
                    waiting.set()
                    assert wait_until(lambda: stream._link.ending)
                    release.set()
                    sent, refused = self.d.run(outcomes(first, second))
                    go.set()
                    _, error = self.read_all(stream)
                    conn = server.stop()
        finally:
            release.set()
        assert sent is None
        assert isinstance(refused, DuplexError) and "not open" in refused.message
        assert isinstance(error, DuplexError) and error.code == "internal"
        assert "reply.cancel" not in [m["type"] for m in conn.received]
