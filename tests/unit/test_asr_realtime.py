"""Tests for realtime speech-to-text (client.asr.stream_websocket).

The session tests run the real client against a scripted WebSocket server on a
local TCP socket (see realtime_server.py), so they cover the wire format, the
ordering of messages and how the connection is closed.
"""

import asyncio
import contextlib
import gc
import inspect
import itertools
import sys
import threading
import time
import warnings
from unittest.mock import patch

import httpx
import ormsgpack
import pytest
from httpx_ws import AsyncWebSocketSession, WebSocketNetworkError

from fishaudio import (
    APIError,
    ASRRealtimeError,
    AsyncFishAudio,
    AuthenticationError,
    FishAudio,
    WebSocketError,
)
from fishaudio.core._ws_utils import _socket
from fishaudio.core.client_wrapper import USER_AGENT
from fishaudio.resources import asr_realtime
from fishaudio.resources.asr import _realtime_config
from fishaudio.resources.asr_realtime import (
    ASRRealtimeStream,
    AsyncASRRealtimeStream,
    _AsyncLink,
    _guard,
    _in_turn,
    decode_event,
    encode_config,
    encode_message,
)
from fishaudio.types import (
    ASRAgentSpeakingEvent,
    ASRCommittedEvent,
    ASRCommittedSpeakerTurn,
    ASRConfiguredEvent,
    ASRConfigureEvent,
    ASRContext,
    ASRContextAddEvent,
    ASRContextItem,
    ASRDraftEvent,
    ASRDraftSpeakerTurn,
    ASREagerEndOfTurnEvent,
    ASREagerSpeakerTurn,
    ASRErrorEvent,
    ASRFinalizeEvent,
    ASRRealtimeConfig,
    ASRResults,
    ASRSessionDoneEvent,
    ASRSessionStartedEvent,
    ASRTurnDetection,
    DuplexAudioConfig,
)

from .realtime_server import SESSION_STARTED, ClientGone, RealtimeServer

CHUNK = b"\x01\x00" * 320  # 20 ms of 16 kHz audio

SPEECH_START = {"type": "speech_start", "seq": 1, "turn_index": 0, "audio_ms": 300}
DRAFT = {
    "type": "draft",
    "seq": 2,
    "turn_index": 0,
    "text": "what's the weather",
    "settled_text": "",
    "language_code": "en",
    "audio_ms": 1800,
}
COMMITTED = {
    "type": "committed",
    "seq": 3,
    "turn_index": 0,
    "text": "What's the weather like?",
    "language": "English",
    "language_code": "en",
    "audio_start_ms": 300,
    "audio_end_ms": 2880,
    "reason": "audio_done",
    "degraded": False,
    "user_turn": True,
    "turn_kind": "user",
}
# A two-speaker turn with results.speaker_turns, as the docs give each message.
# speaker:0 spoke in turn 0, so new is False; speaker:1 first appears in this
# draft (new is True) and is not new on the eager and committed after it.
# speaker:0 starts at 0.0; zero and nonzero confidences are mixed.
SPEAKER_TEXT = "<|speaker:0|> Hi. <|speaker:1|> Hello."
DRAFT_SPEAKERS = {
    "type": "draft",
    "seq": 2,
    "turn_index": 1,
    "text": SPEAKER_TEXT,
    "settled_text": "",
    "speaker_turns": [
        {"speaker": "speaker:0", "confidence": 0.0, "new": False},
        {"speaker": "speaker:1", "new": True},
    ],
}
EAGER_SPEAKERS = {
    "type": "eager_end_of_turn",
    "seq": 3,
    "turn_index": 1,
    "text": SPEAKER_TEXT,
    "speaker_turns": [
        {"speaker": "speaker:0", "text": "Hi.", "confidence": 0.0, "new": False},
        {"speaker": "speaker:1", "text": "Hello.", "new": False},
    ],
}
COMMITTED_SPEAKERS = {
    "type": "committed",
    "seq": 4,
    "turn_index": 1,
    "text": SPEAKER_TEXT,
    "speaker_turns": [
        {
            "speaker": "speaker:0",
            "text": "Hi.",
            "start": 0.0,
            "end": 0.62,
            "confidence": 0.0,
            "new": False,
        },
        {"speaker": "speaker:1", "text": "Hello.", "new": False},
    ],
}
SESSION_DONE = {
    "type": "session_done",
    "seq": 4,
    "stats": {"audio_ms": 40, "turns": 1, "request_id": "req_test"},
}


def error_message(error_type, *, recoverable, code=400):
    return {
        "type": "error",
        "seq": 1,
        "code": code,
        "error_type": error_type,
        "message": f"{error_type} happened",
        "request_id": "req_test",
        "recoverable": recoverable,
    }


def transcribe_script(conn):
    """A whole session: config, audio until audio_done, one committed turn."""
    conn.recv()
    assert conn.quiet_for(0.2), "audio was sent before session_started"
    conn.send(SESSION_STARTED)
    conn.send(SPEECH_START)
    conn.recv_until("audio_done")
    conn.send(DRAFT)
    conn.send(COMMITTED)
    conn.send(SESSION_DONE)
    conn.close(1000, "done")


def speaker_turns_script(conn):
    conn.recv()
    conn.send(SESSION_STARTED)
    conn.recv_until("audio_done")
    for message in (
        DRAFT_SPEAKERS,
        EAGER_SPEAKERS,
        COMMITTED_SPEAKERS,
        {**SESSION_DONE, "seq": 5},
    ):
        conn.send(message)
    conn.close(1000, "done")


def assert_speaker_turn_events(events):
    draft, eager, committed = (
        e for e in events if e.type in ("draft", "eager_end_of_turn", "committed")
    )
    assert isinstance(draft, ASRDraftEvent)
    assert isinstance(eager, ASREagerEndOfTurnEvent)
    assert isinstance(committed, ASRCommittedEvent)
    assert [type(t) for t in draft.speaker_turns] == [ASRDraftSpeakerTurn] * 2
    assert [t.text for t in eager.speaker_turns] == ["Hi.", "Hello."]
    assert isinstance(committed.speaker_turns[0], ASRCommittedSpeakerTurn)
    assert [t.new for t in draft.speaker_turns] == [False, True]
    assert [t.new for t in committed.speaker_turns] == [False, False]
    first = committed.speaker_turns[0]
    assert (first.start, first.end, first.confidence) == (0.0, 0.62, 0.0)
    assert first.start is not None and first.confidence is not None
    assert eager.speaker_turns[0].confidence == 0.0


def open_ended_script(conn):
    """Start a session, commit one turn, then keep it open until the client leaves."""
    conn.recv()
    conn.send(SESSION_STARTED)
    conn.send(COMMITTED)


def endless_audio():
    while True:
        yield CHUNK
        time.sleep(0.01)


async def aendless_audio():
    while True:
        yield CHUNK
        await asyncio.sleep(0.01)


async def aiter_chunks(*items):
    for item in items:
        yield item


@contextlib.contextmanager
def serving(script, **server_options):
    server = RealtimeServer(script, **server_options)
    client = FishAudio(api_key="test-key", base_url=server.url)
    try:
        yield server, client
    finally:
        client.close()
        server.close()


@contextlib.asynccontextmanager
async def aserving(script, **server_options):
    server = RealtimeServer(script, **server_options)
    client = AsyncFishAudio(api_key="test-key", base_url=server.url)
    try:
        yield server, client
    finally:
        await client.close()
        server.close()


def sender_threads():
    return [
        t for t in threading.enumerate() if t.name == "fishaudio-asr-realtime-sender"
    ]


def wait_for_no_sender_threads(timeout=2):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and sender_threads():
        time.sleep(0.01)
    return not sender_threads()


async def astop(server):
    """Wait for the server script without blocking the event loop."""
    return await asyncio.get_running_loop().run_in_executor(None, server.stop)


class TestEncoding:
    def test_config_defaults_send_only_the_audio_format(self):
        assert ormsgpack.unpackb(encode_config(ASRRealtimeConfig())) == {
            "type": "config",
            "audio": {"format": "pcm_s16le", "sample_rate": 16000, "channels": 1},
        }

    def test_config_with_every_option(self):
        config = ASRRealtimeConfig(
            sample_rate=48000,
            turn_detection=ASRTurnDetection(
                mode="vad", eager=False, silence_timeout_ms=900
            ),
            results=ASRResults(drafts=True, ignore_timestamps=False, diarize=False),
            context=ASRContext(
                history=[ASRContextItem(role="assistant", text="Hello.")],
                terms=["Fish Audio"],
            ),
            client_reference_id="call-42",
        )
        assert ormsgpack.unpackb(encode_config(config)) == {
            "type": "config",
            "audio": {"format": "pcm_s16le", "sample_rate": 48000, "channels": 1},
            "turn_detection": {
                "mode": "vad",
                "eager": False,
                "silence_timeout_ms": 900,
            },
            "results": {"drafts": True, "ignore_timestamps": False, "diarize": False},
            "context": {
                "history": [{"role": "assistant", "text": "Hello."}],
                "terms": ["Fish Audio"],
            },
            "client_reference_id": "call-42",
        }

    def test_config_rejects_unsupported_sample_rate(self):
        with pytest.raises(ValueError):
            ASRRealtimeConfig(sample_rate=11025)

    def test_direct_parameters_override_config_without_mutating_it(self):
        base = ASRRealtimeConfig(
            sample_rate=8000,
            turn_detection=ASRTurnDetection(mode="vad", silence_timeout_ms=900),
            context=ASRContext(terms=["old"]),
        )
        merged = _realtime_config(
            base,
            sample_rate=24000,
            turn_detection="auto",
            eager=True,
            drafts=True,
            diarize=False,
            terms=["Fish Audio"],
        )
        assert merged.sample_rate == 24000
        assert merged.turn_detection == ASRTurnDetection(
            mode="auto", eager=True, silence_timeout_ms=900
        )
        assert merged.results == ASRResults(drafts=True, diarize=False)
        assert merged.context == ASRContext(terms=["Fish Audio"])
        assert base.sample_rate == 8000
        assert base.turn_detection.mode == "vad"
        assert base.context.terms == ["old"]

    def test_omitted_parameters_keep_config(self):
        base = ASRRealtimeConfig(results=ASRResults(drafts=True))
        merged = _realtime_config(
            base,
            sample_rate=None,
            turn_detection=None,
            eager=None,
            drafts=None,
            diarize=None,
            terms=None,
        )
        assert merged == base

    def test_diarize_keeps_other_result_settings(self):
        base = ASRRealtimeConfig(results=ASRResults(drafts=True, diarize=True))
        merged = _realtime_config(
            base,
            sample_rate=None,
            turn_detection=None,
            eager=None,
            drafts=None,
            diarize=False,
            terms=None,
        )
        assert merged.results == ASRResults(drafts=True, diarize=False)
        assert base.results.diarize is True

    def test_text_format_is_sent_only_when_set(self):
        def results_sent(**kw):
            merged = _realtime_config(
                ASRRealtimeConfig(results=ASRResults(drafts=True)),
                sample_rate=None,
                turn_detection=None,
                eager=None,
                drafts=None,
                diarize=None,
                terms=None,
                **kw,
            )
            return ormsgpack.unpackb(encode_config(merged))["results"]

        # transcribe-stream-1 refuses the field, even null, so None must omit it.
        assert results_sent() == {"drafts": True}
        assert results_sent(text_format=None) == {"drafts": True}
        assert results_sent(text_format="spoken") == {
            "drafts": True,
            "text_format": "spoken",
        }

    def test_text_format_argument_is_validated_like_the_model_field(self):
        with pytest.raises(ValueError):
            _realtime_config(
                ASRRealtimeConfig(),
                sample_rate=None,
                turn_detection=None,
                eager=None,
                drafts=None,
                diarize=None,
                terms=None,
                text_format="Written",  # type: ignore[arg-type]
            )

    def test_stream_2_fields_are_sent_only_when_set_and_arguments_win(self):
        def sent(config=None, **kw):
            merged = _realtime_config(
                config or ASRRealtimeConfig(),
                sample_rate=None,
                turn_detection=None,
                eager=None,
                drafts=None,
                diarize=None,
                terms=None,
                **kw,
            )
            return ormsgpack.unpackb(encode_config(merged))

        # transcribe-stream-1 refuses results.primary_speaker even when false,
        # so None must leave the keys off the wire, not send null.
        for message in (sent(), sent(primary_speaker=None, language_hints=None)):
            assert "results" not in message
            assert "language_hints" not in message
        assert sent(primary_speaker=False)["results"] == {"primary_speaker": False}
        # language_hints is a top-level config field, not under results; the
        # codes are passed through for the server to judge.
        message = sent(language_hints=["zz", "en"])
        assert "results" not in message
        assert message["language_hints"] == ["zz", "en"]

        nested = ASRRealtimeConfig(
            results=ASRResults(text_format="written", primary_speaker=True),
            language_hints=["fr"],
        )
        before = nested.model_copy(deep=True)
        # None keeps what config says.
        message = sent(nested)
        assert message["results"] == {"text_format": "written", "primary_speaker": True}
        assert message["language_hints"] == ["fr"]
        # A direct argument wins, and the caller's config is left as it was.
        message = sent(
            nested, text_format="spoken", primary_speaker=False, language_hints=["en"]
        )
        assert message["results"] == {"text_format": "spoken", "primary_speaker": False}
        assert message["language_hints"] == ["en"]
        assert nested == before

    @pytest.mark.parametrize(
        "kw", [{"language_hints": "en"}, {"primary_speaker": "maybe"}]
    )
    def test_stream_2_field_arguments_are_validated_like_the_model_fields(self, kw):
        # A bare string would otherwise reach the server, which refuses it.
        with pytest.raises(ValueError):
            _realtime_config(
                ASRRealtimeConfig(),
                sample_rate=None,
                turn_detection=None,
                eager=None,
                drafts=None,
                diarize=None,
                terms=None,
                **kw,
            )

    def test_verbatim_and_diarization_mode_are_sent_only_when_set(self):
        def results_sent(config=None, **kw):
            merged = _realtime_config(
                config or ASRRealtimeConfig(),
                sample_rate=None,
                turn_detection=None,
                eager=None,
                drafts=None,
                diarize=None,
                terms=None,
                **kw,
            )
            return ormsgpack.unpackb(encode_config(merged)).get("results")

        # transcribe-stream-1 refuses both fields with any value, so None
        # leaves them off the wire, and a value that is set is always sent.
        assert results_sent(verbatim=None, diarization_mode=None) is None
        assert results_sent(verbatim=False) == {"verbatim": False}
        assert results_sent(verbatim=True) == {"verbatim": True}
        assert results_sent(diarization_mode="standard") == {
            "diarization_mode": "standard"
        }

        nested = ASRRealtimeConfig(
            results=ASRResults(verbatim=True, diarization_mode="standard")
        )
        before = nested.model_copy(deep=True)
        assert results_sent(nested) == {
            "verbatim": True,
            "diarization_mode": "standard",
        }
        assert results_sent(nested, verbatim=False, diarization_mode="pro") == {
            "verbatim": False,
            "diarization_mode": "pro",
        }
        assert nested == before

    @pytest.mark.parametrize("kw", [{"diarization_mode": "Pro"}, {"verbatim": "maybe"}])
    def test_invalid_verbatim_or_diarization_mode_fails_before_connecting(self, kw):
        # Nothing listens on this address: the error comes before a connection.
        client = FishAudio(api_key="test-key", base_url="http://127.0.0.1:9")
        with pytest.raises(ValueError):
            client.asr.stream_websocket(iter([CHUNK]), **kw)

    def test_configure_sends_verbatim_and_diarization_mode(self):
        event = ASRConfigureEvent(
            results=ASRResults(verbatim=False, diarization_mode="pro")
        )
        assert ormsgpack.unpackb(encode_message(event)) == {
            "type": "configure",
            "results": {"verbatim": False, "diarization_mode": "pro"},
        }

    def test_configure_sends_language_hints(self):
        # Top-level, as in config; [] is sent to clear the hint, None keeps it.
        for hints in (["ja"], []):
            event = ASRConfigureEvent(language_hints=hints)
            assert ormsgpack.unpackb(encode_message(event)) == {
                "type": "configure",
                "language_hints": hints,
            }
        assert ormsgpack.unpackb(encode_message(ASRConfigureEvent())) == {
            "type": "configure"
        }

    def test_configure_refuses_a_language_hint_that_is_not_a_list(self):
        with pytest.raises(ValueError):
            ASRConfigureEvent(language_hints="en")

    def test_audio_is_packed_as_msgpack_bin(self):
        packed = encode_message(b"\x01\x02\x03")
        assert ormsgpack.unpackb(packed) == {"type": "audio", "data": b"\x01\x02\x03"}
        # bin 8 marker + length: the server drops audio sent as str or array
        assert b"\xc4\x03\x01\x02\x03" in packed
        assert encode_message(bytearray(b"\x01\x02\x03")) == packed
        assert encode_message(memoryview(b"\x01\x02\x03")) == packed

    @pytest.mark.parametrize(
        ("message", "expected"),
        [
            (ASRFinalizeEvent(), {"type": "finalize"}),
            (
                ASRAgentSpeakingEvent(speaking=True),
                {"type": "agent_speaking", "speaking": True},
            ),
            (
                ASRContextAddEvent(
                    items=[ASRContextItem(role="assistant", text="Sure.")]
                ),
                {
                    "type": "context_add",
                    "items": [{"role": "assistant", "text": "Sure."}],
                    "reset_history": False,
                },
            ),
            (
                ASRConfigureEvent(context=ASRContext(terms=["Main Street"])),
                {"type": "configure", "context": {"terms": ["Main Street"]}},
            ),
            (
                ASRConfigureEvent(
                    results=ASRResults(diarize=False, speaker_turns=True)
                ),
                {
                    "type": "configure",
                    "results": {"diarize": False, "speaker_turns": True},
                },
            ),
            (
                ASRConfigureEvent(results=ASRResults(speaker_turns=False)),
                {"type": "configure", "results": {"speaker_turns": False}},
            ),
        ],
    )
    def test_control_messages(self, message, expected):
        assert ormsgpack.unpackb(encode_message(message)) == expected


class TestDecoding:
    def test_committed(self):
        event = decode_event(
            ormsgpack.packb(
                {
                    **COMMITTED,
                    "words": [{"text": "What's", "start_ms": 300, "end_ms": 620}],
                }
            )
        )
        assert isinstance(event, ASRCommittedEvent)
        assert event.text == "What's the weather like?"
        assert event.reason == "audio_done"
        assert event.user_turn is True
        assert event.turn_kind == "user"
        assert event.words[0].start_ms == 300
        assert (event.audio_start_ms, event.audio_end_ms) == (300, 2880)

    def test_committed_treats_missing_user_turn_as_true(self):
        event = decode_event(
            ormsgpack.packb({"type": "committed", "turn_index": 1, "text": ""})
        )
        assert event.user_turn is True
        assert event.words is None
        assert event.language_code is None

    def test_draft(self):
        event = decode_event(ormsgpack.packb(DRAFT))
        assert isinstance(event, ASRDraftEvent)
        assert (event.text, event.settled_text) == ("what's the weather", "")
        assert event.language is None

    def test_speaker_turns_on_draft_eager_and_committed(self):
        draft = decode_event(ormsgpack.packb(DRAFT_SPEAKERS))
        eager = decode_event(ormsgpack.packb(EAGER_SPEAKERS))
        committed = decode_event(ormsgpack.packb(COMMITTED_SPEAKERS))

        assert draft.speaker_turns == [
            ASRDraftSpeakerTurn(speaker="speaker:0", confidence=0.0, new=False),
            ASRDraftSpeakerTurn(speaker="speaker:1", new=True),
        ]
        assert eager.speaker_turns == [
            ASREagerSpeakerTurn(
                speaker="speaker:0", text="Hi.", confidence=0.0, new=False
            ),
            ASREagerSpeakerTurn(speaker="speaker:1", text="Hello.", new=False),
        ]
        assert committed.speaker_turns == [
            ASRCommittedSpeakerTurn(
                speaker="speaker:0",
                text="Hi.",
                start=0.0,
                end=0.62,
                confidence=0.0,
                new=False,
            ),
            ASRCommittedSpeakerTurn(speaker="speaker:1", text="Hello.", new=False),
        ]
        # The values as sent, not only equal models (a model-level change
        # would change both sides): nothing renamed, dropped or rescaled; a
        # zero start or confidence stays 0.0; new is kept as sent.
        for event, message in (
            (draft, DRAFT_SPEAKERS),
            (eager, EAGER_SPEAKERS),
            (committed, COMMITTED_SPEAKERS),
        ):
            sent = [t.model_dump(exclude_none=True) for t in event.speaker_turns]
            assert sent == message["speaker_turns"]
        assert [t.new for t in draft.speaker_turns] == [False, True]
        first = committed.speaker_turns[0]
        assert first.start is not None and first.confidence is not None
        # Nonzero, distinct timings and confidence arrive as sent.
        timed = {
            "speaker": "speaker:1",
            "text": "Hello.",
            "start": 1.125,
            "end": 1.875,
            "confidence": 0.753,
            "new": False,
        }
        # With the word it covers: seconds here, milliseconds on the word.
        word = {"text": "Hello.", "start_ms": 1125, "end_ms": 1875}
        event = decode_event(
            ormsgpack.packb(
                {**COMMITTED_SPEAKERS, "speaker_turns": [timed], "words": [word]}
            )
        )
        assert [t.model_dump(exclude_none=True) for t in event.speaker_turns] == [timed]
        turn, decoded_word = event.speaker_turns[0], event.words[0]
        assert (turn.start * 1000, turn.end * 1000) == (
            decoded_word.start_ms,
            decoded_word.end_ms,
        )
        # What the server leaves out stays unknown, not 0.
        second = committed.speaker_turns[1]
        assert (second.start, second.end, second.confidence) == (None, None, None)

    def test_speaker_turns_keep_fields_this_version_does_not_know(self):
        for message in (DRAFT_SPEAKERS, EAGER_SPEAKERS, COMMITTED_SPEAKERS):
            turns = [{**t, "future": 1} for t in message["speaker_turns"]]
            event = decode_event(ormsgpack.packb({**message, "speaker_turns": turns}))
            assert [t.future for t in event.speaker_turns] == [1, 1]

    def test_speaker_turns_absent_or_empty(self):
        for message in (
            DRAFT,
            COMMITTED,
            {"type": "eager_end_of_turn", "turn_index": 0, "text": "Hi."},
        ):
            assert decode_event(ormsgpack.packb(message)).speaker_turns is None
        # Text without speaker tags gives an empty list, which is not None.
        for message in (DRAFT, EAGER_SPEAKERS, COMMITTED):
            event = decode_event(ormsgpack.packb({**message, "speaker_turns": []}))
            assert event.speaker_turns == []

    @pytest.mark.parametrize(
        "message, entry",
        [
            (DRAFT_SPEAKERS, {"speaker": "speaker:2", "confidence": 0.42, "new": True}),
            (
                EAGER_SPEAKERS,
                {
                    "speaker": "speaker:2",
                    "text": "Bye.",
                    "confidence": 0.42,
                    "new": True,
                },
            ),
            (
                COMMITTED_SPEAKERS,
                {
                    "speaker": "speaker:2",
                    "text": "Bye.",
                    "start": 2.5,
                    "end": 2.75,
                    "confidence": 0.42,
                    "new": True,
                },
            ),
        ],
        ids=lambda value: value.get("type", ""),
    )
    def test_a_first_appearance_arrives_as_sent(self, message, entry):
        # new=True and a nonzero confidence on each of the three events.
        event = decode_event(ormsgpack.packb({**message, "speaker_turns": [entry]}))
        assert [t.model_dump(exclude_none=True) for t in event.speaker_turns] == [entry]
        assert event.speaker_turns[0].new is True

    def test_speaker_turns_setting_is_sent_only_when_set(self):
        def results_sent(results):
            config = ASRRealtimeConfig(results=results)
            return ormsgpack.unpackb(encode_config(config)).get("results")

        assert results_sent(ASRResults()) == {}
        # `is`, since 1 == True: the wire value must be a boolean.
        assert results_sent(ASRResults(speaker_turns=True))["speaker_turns"] is True
        assert results_sent(ASRResults(speaker_turns=False))["speaker_turns"] is False

    @pytest.mark.parametrize(
        "message",
        [
            SESSION_STARTED,
            SPEECH_START,
            {"type": "user_turn_taken", "seq": 3, "turn_index": 0, "audio_ms": 1280},
            DRAFT,
            {"type": "eager_end_of_turn", "seq": 5, "turn_index": 0, "text": "Hi."},
            {"type": "turn_resumed", "seq": 6, "turn_index": 0},
            {"type": "user_backchannel", "seq": 8, "turn_index": 1, "audio_ms": 3840},
            COMMITTED,
            {"type": "vad", "seq": 12, "audio_ms": 1100, "score": 0.93},
            {
                "type": "eot_prob",
                "seq": 13,
                "turn_index": 0,
                "audio_ms": 2200,
                "prob": 0.42,
            },
            {"type": "configured", "seq": 1, "ok": False, "config": {}, "message": "x"},
            {"type": "progress", "seq": 30, "audio_received_ms": 12000},
            error_message("invalid_request", recoverable=True),
            SESSION_DONE,
        ],
        ids=lambda message: message["type"],
    )
    def test_every_server_message_type_has_a_model(self, message):
        event = decode_event(ormsgpack.packb(message))
        assert event.type == message["type"]
        assert event.seq == message["seq"]

    def test_unknown_message_type_is_ignored(self):
        assert decode_event(ormsgpack.packb({"type": "from_the_future"})) is None

    def test_unknown_fields_are_kept(self):
        event = decode_event(ormsgpack.packb({**SPEECH_START, "confidence": 0.8}))
        assert event.confidence == 0.8


class TestSyncSession:
    def test_streams_audio_and_yields_typed_events(self):
        with serving(transcribe_script) as (server, client):
            events = list(
                client.asr.stream_websocket(
                    iter([CHUNK, b"", CHUNK]), sample_rate=16000, drafts=True
                )
            )
        conn = server.stop()

        assert [event.type for event in events] == [
            "session_started",
            "speech_start",
            "draft",
            "committed",
            "session_done",
        ]
        assert isinstance(events[0], ASRSessionStartedEvent)
        assert events[0].session_id == "s_test"
        assert events[3].text == "What's the weather like?"
        assert isinstance(events[4], ASRSessionDoneEvent)
        assert events[4].stats.turns == 1

        assert conn.path == "/v1/asr/realtime"
        assert conn.headers["authorization"] == "Bearer test-key"
        assert conn.headers["model"] == "transcribe-stream-2"
        assert conn.headers["user-agent"] == USER_AGENT
        assert conn.received == [
            {
                "type": "config",
                "audio": {"format": "pcm_s16le", "sample_rate": 16000, "channels": 1},
                "results": {"drafts": True},
            },
            {"type": "audio", "data": CHUNK},
            {"type": "audio", "data": CHUNK},
            {"type": "audio_done"},
        ]
        assert conn.close_code == 1000

    def test_control_messages_in_the_audio_stream_keep_their_position(self):
        with serving(transcribe_script) as (server, client):
            list(
                client.asr.stream_websocket(
                    iter([CHUNK, ASRFinalizeEvent(), CHUNK]), turn_detection="manual"
                )
            )
        conn = server.stop()
        assert conn.received[0]["turn_detection"] == {"mode": "manual"}
        assert [m["type"] for m in conn.received[1:]] == [
            "audio",
            "finalize",
            "audio",
            "audio_done",
        ]

    def test_control_methods_send_during_the_session(self):
        release = threading.Event()

        def audio():
            yield CHUNK
            release.wait(5)

        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            conn.send(COMMITTED)
            conn.recv_until("audio_done")
            conn.send(SESSION_DONE)
            conn.close(1000, "done")

        with serving(script) as (server, client):
            stream = client.asr.stream_websocket(audio())
            with pytest.raises(WebSocketError, match="not open"):
                stream.finalize()
            for event in stream:
                if event.type == "committed":
                    stream.agent_speaking(True)
                    stream.add_context([ASRContextItem(role="assistant", text="Hi.")])
                    stream.configure(
                        turn_detection=ASRTurnDetection(mode="vad"),
                        results=ASRResults(speaker_turns=False),
                        terms=["Fish Audio"],
                    )
                    # Left out, the setting is not sent; set, it is.
                    stream.configure(results=ASRResults(drafts=True))
                    stream.configure(results=ASRResults(speaker_turns=True))
                    stream.finalize()
                    stream.keepalive()
                    release.set()
            with pytest.raises(WebSocketError, match="not open"):
                stream.finalize()
        conn = server.stop()

        control = [m for m in conn.received[1:] if m["type"] != "audio"]
        assert control == [
            {"type": "agent_speaking", "speaking": True},
            {
                "type": "context_add",
                "items": [{"role": "assistant", "text": "Hi."}],
                "reset_history": False,
            },
            {
                "type": "configure",
                "turn_detection": {"mode": "vad"},
                "results": {"speaker_turns": False},
                "context": {"terms": ["Fish Audio"]},
            },
            {"type": "configure", "results": {"drafts": True}},
            {"type": "configure", "results": {"speaker_turns": True}},
            {"type": "finalize"},
            {"type": "keepalive"},
            {"type": "audio_done"},
        ]
        assert control[2]["results"]["speaker_turns"] is False
        assert control[4]["results"]["speaker_turns"] is True

    def test_configure_language_hints_and_the_configured_echo(self):
        release = threading.Event()
        plan = [["ja-JP"], ["zz"], []]

        def audio():
            yield CHUNK
            release.wait(5)

        def script(conn):
            # Answers as the API does: "ja-JP" is normalized to "ja", an
            # unsupported code is refused and the hint stays, [] clears it
            # and the echo then has no language_hints.
            conn.recv()
            conn.send(SESSION_STARTED)
            hints = None
            for seq in range(1, len(plan) + 1):
                sent = conn.recv_until("configure")[-1]["language_hints"]
                ok = sent != ["zz"]
                if ok:
                    hints = [h.split("-")[0] for h in sent] or None
                reply = {"type": "configured", "seq": seq, "ok": ok, "config": {}}
                if hints is not None:
                    reply["config"]["language_hints"] = hints
                if not ok:
                    reply["message"] = 'unsupported language_hints value "zz"'
                conn.send(reply)
            conn.recv_until("audio_done")
            conn.send(SESSION_DONE)
            conn.close(1000, "done")

        with serving(script) as (server, client):
            stream = client.asr.stream_websocket(audio())
            configured = []
            for event in stream:
                if event.type == "session_started":
                    stream.configure(language_hints=plan[0])
                elif event.type == "configured":
                    configured.append(event)
                    if len(configured) < len(plan):
                        stream.configure(language_hints=plan[len(configured)])
                    else:
                        release.set()
        conn = server.stop()

        sent = [m for m in conn.received if m["type"] == "configure"]
        assert sent == [{"type": "configure", "language_hints": h} for h in plan]
        assert all(isinstance(e, ASRConfiguredEvent) for e in configured)
        assert [e.ok for e in configured] == [True, False, True]
        assert configured[0].config["language_hints"] == ["ja"]
        assert configured[1].config["language_hints"] == ["ja"]
        assert configured[1].message == 'unsupported language_hints value "zz"'
        assert "language_hints" not in configured[2].config

    def test_unknown_messages_are_skipped(self):
        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            conn.send({"type": "from_the_future", "seq": 1})
            conn.recv_until("audio_done")
            conn.send(SESSION_DONE)
            conn.close(1000, "done")

        with serving(script) as (server, client):
            events = list(client.asr.stream_websocket(iter([CHUNK])))
        server.stop()
        assert [event.type for event in events] == ["session_started", "session_done"]

    def test_recoverable_error_is_an_event_and_the_session_continues(self):
        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            conn.send(error_message("invalid_request", recoverable=True))
            conn.recv_until("audio_done")
            conn.send(COMMITTED)
            conn.send(SESSION_DONE)
            conn.close(1000, "done")

        with serving(script) as (server, client):
            events = list(client.asr.stream_websocket(iter([CHUNK])))
        server.stop()
        assert [event.type for event in events] == [
            "session_started",
            "error",
            "committed",
            "session_done",
        ]
        assert isinstance(events[1], ASRErrorEvent)
        assert events[1].error_type == "invalid_request"

    def test_a_stream_2_field_refused_by_the_model_raises_its_error(self):
        # What transcribe-stream-1 answers to results.primary_speaker (live,
        # 2026-12-05); an unsupported language_hints code gets the same shape.
        refusal = {
            **error_message("invalid_config", recoverable=False),
            "message": "results.primary_speaker is not supported by this model",
        }

        def script(conn):
            conn.recv()
            conn.send(refusal)
            conn.close(4400, "invalid_config")

        with (
            serving(script) as (server, client),
            pytest.raises(ASRRealtimeError) as exc_info,
        ):
            list(
                client.asr.stream_websocket(
                    iter([CHUNK]),
                    model="transcribe-stream-1",
                    text_format="spoken",
                    primary_speaker=True,
                    language_hints=["en"],
                )
            )
        conn = server.stop()

        config = conn.received[0]
        assert config["results"] == {"text_format": "spoken", "primary_speaker": True}
        assert config["language_hints"] == ["en"]
        assert exc_info.value.error_type == "invalid_config"
        assert "results.primary_speaker is not supported by this model" in str(
            exc_info.value
        )

    def test_fatal_error_event_raises(self):
        def script(conn):
            conn.recv()
            conn.send(error_message("unsupported_audio", recoverable=False))
            conn.close(4400, "unsupported_audio")

        with (
            serving(script) as (server, client),
            pytest.raises(ASRRealtimeError) as exc_info,
        ):
            list(client.asr.stream_websocket(iter([CHUNK])))
        conn = server.stop()

        error = exc_info.value
        assert isinstance(error, WebSocketError)
        assert error.error_type == "unsupported_audio"
        assert error.code == 400
        assert error.request_id == "req_test"
        assert "unsupported_audio happened" in str(error)
        assert [m["type"] for m in conn.received] == ["config"]  # no audio was sent
        assert conn.close_code is not None  # the client closed its side

    def test_server_restarting_yields_the_error_then_raises_with_close_code(self):
        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            conn.send(error_message("server_restarting", recoverable=True, code=503))
            conn.close(1012, "restarting")

        events = []
        with (
            serving(script) as (server, client),
            pytest.raises(ASRRealtimeError) as exc_info,
        ):
            for event in client.asr.stream_websocket(endless_audio()):
                events.append(event)  # noqa: PERF402 - keeps events yielded before the error
        server.stop()

        assert [event.type for event in events] == ["session_started", "error"]
        assert exc_info.value.close_code == 1012
        assert exc_info.value.error_type == "server_restarting"

    def test_abnormal_close_without_error_event_raises_with_close_code(self):
        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            conn.close(1011, "boom")

        with (
            serving(script) as (server, client),
            pytest.raises(ASRRealtimeError) as exc_info,
        ):
            list(client.asr.stream_websocket(endless_audio()))
        server.stop()
        assert exc_info.value.close_code == 1011
        assert exc_info.value.error_type is None
        assert "boom" in str(exc_info.value)

    def test_dropped_connection_raises_websocket_error(self):
        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            conn.drop()

        with serving(script) as (server, client), pytest.raises(WebSocketError):
            list(client.asr.stream_websocket(endless_audio()))
        server.stop()

    def test_audio_failure_is_not_delayed_by_a_steady_stream_of_events(self):
        def audio():
            yield CHUNK
            raise RuntimeError("microphone unplugged")

        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            conn.recv()  # the one audio chunk
            with contextlib.suppress(OSError):  # the client leaves before the end
                for seq in range(200):  # an event every 10 ms for 2 s
                    conn.send({**DRAFT, "seq": seq})
                    time.sleep(0.01)

        with serving(script) as (server, client):
            started = time.monotonic()
            with pytest.raises(RuntimeError, match="microphone unplugged"):
                list(client.asr.stream_websocket(audio()))
            assert time.monotonic() - started < 1.0
            server.stop()

    def test_audio_failure_is_raised_when_the_server_closes_normally(self, monkeypatch):
        # The server must close only after the SDK has recorded the failure:
        # receiving the chunk does not prove that, so wait for the sender to end.
        sender_ended = threading.Event()
        send_audio = asr_realtime._send_audio

        def send_audio_then_signal(*args):
            try:
                send_audio(*args)
            finally:
                sender_ended.set()

        monkeypatch.setattr(asr_realtime, "_send_audio", send_audio_then_signal)

        def audio():
            yield CHUNK
            time.sleep(0.05)  # the failure comes well after the chunk was sent
            raise RuntimeError("microphone unplugged")

        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            conn.recv()  # the one audio chunk
            assert sender_ended.wait(5)
            conn.close(1000, "bye")

        with (
            serving(script) as (server, client),
            pytest.raises(RuntimeError, match="microphone unplugged"),
        ):
            list(client.asr.stream_websocket(audio()))
        server.stop()

    def test_connection_is_closed_once_session_done_is_returned(self):
        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            conn.recv_until("audio_done")
            conn.send(SESSION_DONE)

        with serving(script) as (server, client):
            stream = client.asr.stream_websocket(iter([CHUNK]))
            assert next(stream).type == "session_started"
            assert next(stream).type == "session_done"
            # No further next() or close(): the client must already be gone.
            conn = server.stop()
            assert list(stream) == []
        assert conn.close_code == 1000

    def test_close_does_not_hang_when_many_events_are_unread(self):
        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            for seq in range(800):  # more than httpx-ws's receive queue holds
                conn.send({**DRAFT, "seq": seq})

        with serving(script) as (server, client):
            stream = client.asr.stream_websocket(endless_audio())
            assert next(stream).type == "session_started"
            time.sleep(0.5)  # the consumer stops reading; the transport queue fills

            closer = threading.Thread(target=stream.close, daemon=True)
            closer.start()
            closer.join(3)
            assert not closer.is_alive(), "close() is stuck"
            server.stop()

    def test_connection_lost_while_sending_config_raises_websocket_error(self):
        """A network failure on the first frame is a WebSocketError, not httpx-ws's own."""

        class LostSession:
            response = None

            def send_bytes(self, data):
                raise WebSocketNetworkError

        @contextlib.contextmanager
        def connect():
            yield LostSession()

        stream = ASRRealtimeStream(connect, ASRRealtimeConfig(), endless_audio())
        with pytest.raises(WebSocketError) as exc_info:
            list(stream)
        assert not isinstance(exc_info.value, ASRRealtimeError)
        assert isinstance(exc_info.value.__cause__, WebSocketNetworkError)

    @pytest.mark.parametrize(
        ("status", "error_class"), [(401, AuthenticationError), (402, APIError)]
    )
    def test_refused_upgrade_raises_api_error(self, status, error_class):
        with (
            serving(lambda conn: None, reject_status=status) as (_server, client),
            pytest.raises(error_class) as exc_info,
        ):
            list(client.asr.stream_websocket(iter([CHUNK])))
        assert exc_info.value.status == status
        assert exc_info.value.headers["x-fish-trace-id"] == "trace-123"
        assert exc_info.value.headers["x-fish-error-code"] == "invalid_api_key"

    def test_leaving_the_loop_early_closes_the_connection(self):
        with serving(open_ended_script) as (server, client):
            for event in client.asr.stream_websocket(endless_audio()):
                if event.type == "committed":
                    break
            conn = server.stop()  # returns only once the client has gone
        assert conn.close_code == 1000

    def test_context_manager_closes_the_connection(self):
        with serving(open_ended_script) as (server, client):
            with client.asr.stream_websocket(endless_audio()) as stream:
                assert next(stream).type == "session_started"
            conn = server.stop()
            stream.close()  # safe to call again
            assert list(stream) == []
        assert conn.close_code == 1000

    def test_audio_stream_failure_is_raised_and_closes_the_connection(self):
        def audio():
            yield CHUNK
            raise RuntimeError("microphone unplugged")

        with serving(open_ended_script) as (server, client):
            with pytest.raises(RuntimeError, match="microphone unplugged"):
                list(client.asr.stream_websocket(audio()))
            conn = server.stop()
        assert conn.close_code == 1000
        assert [m["type"] for m in conn.received] == ["config", "audio"]

    def test_diarize_parameter_is_sent_in_config(self):
        with serving(transcribe_script) as (server, client):
            list(client.asr.stream_websocket(iter([CHUNK]), diarize=False))
        conn = server.stop()
        assert conn.received[0]["results"] == {"diarize": False}

    def test_speaker_turns_are_requested_and_typed(self):
        with serving(speaker_turns_script) as (server, client):
            events = list(
                client.asr.stream_websocket(
                    iter([CHUNK]),
                    config=ASRRealtimeConfig(results=ASRResults(speaker_turns=True)),
                )
            )
        conn = server.stop()
        assert conn.received[0]["results"] == {"speaker_turns": True}
        assert conn.received[0]["results"]["speaker_turns"] is True
        assert_speaker_turn_events(events)

    def test_early_exit_stops_the_sender_and_closes_the_audio_generator(self):
        closed = threading.Event()

        def audio():
            try:
                while True:
                    yield CHUNK
                    time.sleep(0.01)
            finally:
                closed.set()

        with serving(open_ended_script) as (server, client):
            with client.asr.stream_websocket(audio()) as stream:
                next(stream)
            server.stop()
        assert closed.wait(2)
        assert wait_for_no_sender_threads()

    def test_blocked_audio_stream_is_not_interrupted_but_stops_at_its_next_chunk(
        self,
    ):
        waiting = threading.Event()
        release = threading.Event()
        closed = threading.Event()

        def audio():
            try:
                yield CHUNK
                waiting.set()
                release.wait(10)  # a microphone read that blocks
                yield CHUNK
                yield CHUNK
            finally:
                closed.set()

        with serving(open_ended_script) as (server, client):
            stream = client.asr.stream_websocket(audio())
            for event in stream:
                if event.type == "committed":
                    break
            assert waiting.wait(2)
            stream.close()  # the generator is running in the sender thread
            conn = server.stop()

        # The SDK cannot interrupt the blocked read: the thread is still there.
        assert sender_threads()
        assert not closed.is_set()

        release.set()
        assert closed.wait(2)  # closed by the sender thread at the next chunk
        assert wait_for_no_sender_threads()
        assert [m["type"] for m in conn.received] == ["config", "audio"]

    def test_close_interrupts_a_blocked_write(self):
        """The server stops reading, so the sender blocks in a socket write while
        it holds the link. Closing must not wait for that write."""
        release = threading.Event()
        sent = []

        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            release.wait(10)  # read nothing: the client's socket buffer fills up

        def audio():
            while True:
                sent.append(time.monotonic())
                yield b"\x00" * (1 << 20)

        def sender_is_blocked():
            return bool(sent) and time.monotonic() - sent[-1] > 0.3

        with serving(script) as (server, client):
            stream = client.asr.stream_websocket(audio())
            try:
                assert next(stream).type == "session_started"
                deadline = time.monotonic() + 5
                while not sender_is_blocked() and time.monotonic() < deadline:
                    time.sleep(0.05)
                assert sender_is_blocked()

                closing = threading.Thread(target=stream.close, daemon=True)
                started = time.monotonic()
                closing.start()
                closing.join(3)
                assert not closing.is_alive(), "close() is stuck behind the write"
                assert time.monotonic() - started < 2
                assert wait_for_no_sender_threads()
                with pytest.raises(WebSocketError):
                    stream.finalize()
            finally:
                release.set()
            server.stop()

    def test_a_second_thread_cannot_read_while_one_is_reading(self):
        """Two threads never get the same event: Python refuses the second read."""
        finish = threading.Event()

        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            finish.wait(10)
            conn.send(SESSION_DONE)
            conn.close(1000, "done")

        with serving(script) as (server, client):
            stream = client.asr.stream_websocket(iter(()))
            assert next(stream).type == "session_started"
            first = []
            reader = threading.Thread(target=lambda: first.append(next(stream)))
            reader.start()
            try:
                time.sleep(0.1)  # the reader is now waiting for an event
                with pytest.raises(ValueError, match="already executing"):
                    next(stream)
            finally:
                finish.set()
                reader.join(5)
            assert [event.type for event in first] == ["session_done"]
            server.stop()

    def test_audio_stream_that_is_not_a_generator_is_not_closed(self):
        class Source:
            closed = False

            def __iter__(self):
                return iter([CHUNK])

            def close(self):
                self.closed = True

        source = Source()
        with serving(transcribe_script) as (server, client):
            list(client.asr.stream_websocket(source))
        server.stop()
        assert wait_for_no_sender_threads()
        assert source.closed is False

    def test_failing_generator_cleanup_does_not_reach_the_consumer(self):
        def audio():
            try:
                while True:
                    yield CHUNK
                    time.sleep(0.01)
            finally:
                raise RuntimeError("cleanup failed")

        with serving(open_ended_script) as (server, client):
            with client.asr.stream_websocket(audio()) as stream:
                next(stream)
            server.stop()
        assert wait_for_no_sender_threads()


class TestAsyncSession:
    async def test_streams_audio_and_yields_typed_events(self):
        async with aserving(transcribe_script) as (server, client):
            events = [
                event
                async for event in client.asr.stream_websocket(
                    aiter_chunks(CHUNK, b"", CHUNK), sample_rate=16000, drafts=True
                )
            ]
            conn = await astop(server)

        assert [event.type for event in events] == [
            "session_started",
            "speech_start",
            "draft",
            "committed",
            "session_done",
        ]
        assert events[3].text == "What's the weather like?"
        assert conn.path == "/v1/asr/realtime"
        assert conn.headers["authorization"] == "Bearer test-key"
        assert conn.headers["model"] == "transcribe-stream-2"
        assert conn.received == [
            {
                "type": "config",
                "audio": {"format": "pcm_s16le", "sample_rate": 16000, "channels": 1},
                "results": {"drafts": True},
            },
            {"type": "audio", "data": CHUNK},
            {"type": "audio", "data": CHUNK},
            {"type": "audio_done"},
        ]
        assert conn.close_code == 1000

    async def test_control_messages_in_the_audio_stream_keep_their_position(self):
        async with aserving(transcribe_script) as (server, client):
            async for _ in client.asr.stream_websocket(
                aiter_chunks(CHUNK, ASRFinalizeEvent(), CHUNK)
            ):
                pass
            conn = await astop(server)
        assert [m["type"] for m in conn.received[1:]] == [
            "audio",
            "finalize",
            "audio",
            "audio_done",
        ]

    async def test_control_methods_send_during_the_session(self):
        release = asyncio.Event()

        async def audio():
            yield CHUNK
            await asyncio.wait_for(release.wait(), 5)

        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            conn.send(COMMITTED)
            conn.recv_until("audio_done")
            conn.send(SESSION_DONE)
            conn.close(1000, "done")

        async with aserving(script) as (server, client):
            stream = client.asr.stream_websocket(audio())
            with pytest.raises(WebSocketError, match="not open"):
                await stream.finalize()
            async for event in stream:
                if event.type == "committed":
                    await stream.agent_speaking(True)
                    await stream.add_context(
                        [ASRContextItem(role="assistant", text="Hi.")]
                    )
                    # Left out, the setting is not sent; set, it is.
                    await stream.configure(results=ASRResults(drafts=True))
                    await stream.configure(results=ASRResults(speaker_turns=True))
                    await stream.configure(results=ASRResults(speaker_turns=False))
                    await stream.configure(language_hints=[])
                    await stream.finalize()
                    await stream.keepalive()
                    release.set()
            with pytest.raises(WebSocketError, match="not open"):
                await stream.finalize()
            conn = await astop(server)

        control = [m for m in conn.received[1:] if m["type"] != "audio"]
        assert control == [
            {"type": "agent_speaking", "speaking": True},
            {
                "type": "context_add",
                "items": [{"role": "assistant", "text": "Hi."}],
                "reset_history": False,
            },
            {"type": "configure", "results": {"drafts": True}},
            {"type": "configure", "results": {"speaker_turns": True}},
            {"type": "configure", "results": {"speaker_turns": False}},
            {"type": "configure", "language_hints": []},
            {"type": "finalize"},
            {"type": "keepalive"},
            {"type": "audio_done"},
        ]
        assert control[3]["results"]["speaker_turns"] is True
        assert control[4]["results"]["speaker_turns"] is False

    async def test_recoverable_error_is_an_event_and_the_session_continues(self):
        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            conn.send(error_message("invalid_request", recoverable=True))
            conn.recv_until("audio_done")
            conn.send(SESSION_DONE)
            conn.close(1000, "done")

        async with aserving(script) as (server, client):
            events = [
                event
                async for event in client.asr.stream_websocket(aiter_chunks(CHUNK))
            ]
            await astop(server)
        assert [event.type for event in events] == [
            "session_started",
            "error",
            "session_done",
        ]

    async def test_stream_2_arguments_reach_the_config_message(self):
        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            conn.recv_until("audio_done")
            conn.send(SESSION_DONE)
            conn.close(1000, "done")

        async with aserving(script) as (server, client):
            async for _ in client.asr.stream_websocket(
                aiter_chunks(CHUNK),
                model="transcribe-stream-2",
                text_format="spoken",
                primary_speaker=True,
                verbatim=False,
                diarization_mode="pro",
                language_hints=["en"],
            ):
                pass
            conn = await astop(server)
        config = conn.received[0]
        assert config["results"] == {
            "text_format": "spoken",
            "primary_speaker": True,
            "verbatim": False,
            "diarization_mode": "pro",
        }
        assert config["language_hints"] == ["en"]

    async def test_fatal_error_event_raises(self):
        def script(conn):
            conn.recv()
            conn.send(error_message("invalid_config", recoverable=False))
            conn.close(4400, "invalid_config")

        async with aserving(script) as (server, client):
            with pytest.raises(ASRRealtimeError) as exc_info:
                async for _ in client.asr.stream_websocket(aiter_chunks(CHUNK)):
                    pass
            conn = await astop(server)
        assert exc_info.value.error_type == "invalid_config"
        assert exc_info.value.code == 400
        assert [m["type"] for m in conn.received] == ["config"]
        assert conn.close_code is not None

    async def test_server_restarting_yields_the_error_then_raises_with_close_code(
        self,
    ):
        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            conn.send(error_message("server_restarting", recoverable=True, code=503))
            conn.close(1012, "restarting")

        events = []
        async with aserving(script) as (server, client):
            with pytest.raises(ASRRealtimeError) as exc_info:
                async for event in client.asr.stream_websocket(aendless_audio()):
                    events.append(event)
            await astop(server)
        assert [event.type for event in events] == ["session_started", "error"]
        assert exc_info.value.close_code == 1012
        assert exc_info.value.error_type == "server_restarting"

    async def test_dropped_connection_raises_websocket_error(self):
        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            conn.drop()

        async with aserving(script) as (server, client):
            with pytest.raises(WebSocketError):
                async for _ in client.asr.stream_websocket(aendless_audio()):
                    pass
            await astop(server)

    async def test_connection_lost_while_sending_config_raises_websocket_error(self):
        """A network failure on the first frame is a WebSocketError, not httpx-ws's own."""

        class LostSession:
            response = None

            async def send_bytes(self, data):
                raise WebSocketNetworkError

        @contextlib.asynccontextmanager
        async def connect():
            yield LostSession()

        stream = AsyncASRRealtimeStream(connect, ASRRealtimeConfig(), aendless_audio())
        with pytest.raises(WebSocketError) as exc_info:
            async for _ in stream:
                pass
        assert not isinstance(exc_info.value, ASRRealtimeError)
        assert isinstance(exc_info.value.__cause__, WebSocketNetworkError)

    @pytest.mark.parametrize(
        ("status", "error_class"), [(401, AuthenticationError), (402, APIError)]
    )
    async def test_refused_upgrade_raises_api_error(self, status, error_class):
        async with aserving(lambda conn: None, reject_status=status) as (_, client):
            with pytest.raises(error_class) as exc_info:
                async for _ in client.asr.stream_websocket(aiter_chunks(CHUNK)):
                    pass
        assert exc_info.value.status == status
        assert exc_info.value.headers["x-fish-trace-id"] == "trace-123"
        assert exc_info.value.headers["x-fish-error-code"] == "invalid_api_key"

    async def test_leaving_the_loop_early_closes_the_connection(self):
        async with aserving(open_ended_script) as (server, client):
            async for event in client.asr.stream_websocket(aendless_audio()):
                if event.type == "committed":
                    break
            conn = await astop(server)  # returns only once the client has gone
        assert conn.close_code == 1000

    async def test_context_manager_closes_the_connection(self):
        async with aserving(open_ended_script) as (server, client):
            async with client.asr.stream_websocket(aendless_audio()) as stream:
                assert (await stream.__anext__()).type == "session_started"
            conn = await astop(server)
            await stream.aclose()  # safe to call again
            assert [event async for event in stream] == []
        assert conn.close_code == 1000

    async def test_audio_stream_failure_is_raised_and_closes_the_connection(self):
        async def audio():
            yield CHUNK
            raise RuntimeError("microphone unplugged")

        async with aserving(open_ended_script) as (server, client):
            with pytest.raises(RuntimeError, match="microphone unplugged"):
                async for _ in client.asr.stream_websocket(audio()):
                    pass
            conn = await astop(server)
        assert conn.close_code == 1000
        assert [m["type"] for m in conn.received] == ["config", "audio"]

    async def test_diarize_parameter_is_sent_in_config(self):
        async with aserving(transcribe_script) as (server, client):
            async for _ in client.asr.stream_websocket(
                aiter_chunks(CHUNK), diarize=False
            ):
                pass
            conn = await astop(server)
        assert conn.received[0]["results"] == {"diarize": False}

    async def test_speaker_turns_are_requested_and_typed(self):
        async with aserving(speaker_turns_script) as (server, client):
            events = [
                event
                async for event in client.asr.stream_websocket(
                    aiter_chunks(CHUNK),
                    config=ASRRealtimeConfig(results=ASRResults(speaker_turns=True)),
                )
            ]
            conn = await astop(server)
        assert conn.received[0]["results"] == {"speaker_turns": True}
        assert conn.received[0]["results"]["speaker_turns"] is True
        assert_speaker_turn_events(events)

    async def test_closing_closes_the_audio_generator(self):
        closed = asyncio.Event()

        async def audio():
            try:
                while True:
                    yield CHUNK
                    await asyncio.sleep(0.01)
            finally:
                closed.set()

        async with aserving(open_ended_script) as (server, client):
            async with client.asr.stream_websocket(audio()) as stream:
                await stream.__anext__()
            assert closed.is_set()  # already closed when aclose() returns
            await astop(server)

    async def test_audio_failure_is_not_delayed_by_a_steady_stream_of_events(self):
        async def audio():
            yield CHUNK
            raise RuntimeError("microphone unplugged")

        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            conn.recv()
            with contextlib.suppress(OSError):  # the client leaves before the end
                for seq in range(200):
                    conn.send({**DRAFT, "seq": seq})
                    time.sleep(0.01)

        async with aserving(script) as (server, client):
            started = time.monotonic()
            with pytest.raises(RuntimeError, match="microphone unplugged"):
                async for _ in client.asr.stream_websocket(audio()):
                    pass
            assert time.monotonic() - started < 1.0
            await astop(server)

    async def test_audio_failure_is_raised_when_the_server_closes_normally(
        self, monkeypatch
    ):
        # As in the sync test: close only once the sender task has failed. The
        # task is done in the same event-loop step that sets the flag.
        sender_ended = threading.Event()
        asend_audio = asr_realtime._asend_audio

        async def asend_audio_then_signal(*args):
            try:
                await asend_audio(*args)
            finally:
                sender_ended.set()

        monkeypatch.setattr(asr_realtime, "_asend_audio", asend_audio_then_signal)

        async def audio():
            yield CHUNK
            await asyncio.sleep(0.05)  # the failure comes well after the chunk
            raise RuntimeError("microphone unplugged")

        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            conn.recv()  # the one audio chunk
            assert sender_ended.wait(5)
            conn.close(1000, "bye")

        async with aserving(script) as (server, client):
            with pytest.raises(RuntimeError, match="microphone unplugged"):
                async for _ in client.asr.stream_websocket(audio()):
                    pass
            await astop(server)

    async def test_audio_stream_cleanup_that_never_finishes_does_not_hang_the_session(
        self, monkeypatch
    ):
        monkeypatch.setattr(asr_realtime, "_SENDER_CLEANUP_SECONDS", 0.05)
        release = asyncio.Event()

        async def audio():
            try:
                while True:
                    yield CHUNK
                    await asyncio.sleep(0.01)
            finally:
                await release.wait()  # cleanup that does not finish

        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            conn.recv()  # the first audio chunk
            conn.close(1011, "boom")

        async def read_all(stream):
            async for _ in stream:
                pass

        async with aserving(script) as (server, client):
            stream = client.asr.stream_websocket(audio())
            with pytest.raises(ASRRealtimeError) as exc_info:
                await asyncio.wait_for(read_all(stream), 2)
            assert exc_info.value.close_code == 1011
            await astop(server)  # the connection was closed, not left open

            release.set()  # let the abandoned cleanup finish
            await asyncio.sleep(0.05)

    async def test_aclose_from_another_task_wakes_a_waiting_consumer(self):
        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            conn.wait_gone()  # no more events: the consumer blocks in __anext__

        async with aserving(script) as (server, client):
            stream = client.asr.stream_websocket(aendless_audio())

            async def consume():
                return [event.type async for event in stream]

            consumer = asyncio.create_task(consume())
            await asyncio.sleep(0.3)  # session_started received, now waiting
            await asyncio.wait_for(stream.aclose(), 2)

            assert await asyncio.wait_for(consumer, 2) == ["session_started"]
            await astop(server)

    async def test_cancelled_audio_stream_ends_the_session_with_an_error(self):
        async def audio():
            yield CHUNK
            cancelled = asyncio.get_running_loop().create_future()
            cancelled.cancel()
            await (
                cancelled
            )  # e.g. the capture task this iterator waits on was cancelled

        async def consume(stream):
            async for _ in stream:
                pass

        async with aserving(open_ended_script) as (server, client):
            stream = client.asr.stream_websocket(audio())
            with pytest.raises(WebSocketError, match="cancelled"):
                await asyncio.wait_for(consume(stream), 3)
            conn = await astop(server)
        assert conn.close_code == 1000

    async def test_slow_consumer_gets_backpressure_instead_of_unbounded_buffering(
        self,
    ):
        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            for seq in range(1, 601):
                conn.send({**DRAFT, "seq": seq})

        async with aserving(script) as (server, client):
            stream = client.asr.stream_websocket(aendless_audio())
            assert (await stream.__anext__()).type == "session_started"
            await asyncio.sleep(0.5)  # the consumer stops reading

            assert stream._events.maxsize == asr_realtime._EVENT_QUEUE_SIZE
            assert stream._events.qsize() == asr_realtime._EVENT_QUEUE_SIZE

            # The session task is waiting on the full queue: closing must still work.
            await asyncio.wait_for(stream.aclose(), 2)
            assert stream._task.done()
            await astop(server)

    async def test_events_and_final_error_are_delivered_through_a_full_queue(
        self, monkeypatch
    ):
        monkeypatch.setattr(asr_realtime, "_EVENT_QUEUE_SIZE", 2)

        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            for seq in range(1, 6):
                conn.send({**DRAFT, "seq": seq})
            conn.close(1011, "boom")

        events = []
        async with aserving(script) as (server, client):
            stream = client.asr.stream_websocket(aendless_audio())
            events.append(await stream.__anext__())
            await asyncio.sleep(0.3)  # let the queue fill up
            assert stream._events.qsize() == 2
            with pytest.raises(ASRRealtimeError) as exc_info:
                async for event in stream:
                    events.append(event)
            await astop(server)
        assert [event.seq for event in events] == [0, 1, 2, 3, 4, 5]
        assert exc_info.value.close_code == 1011

    async def test_leaving_the_loop_with_a_full_queue_closes_the_connection(
        self, monkeypatch
    ):
        monkeypatch.setattr(asr_realtime, "_EVENT_QUEUE_SIZE", 1)

        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            for seq in range(1, 6):
                conn.send({**DRAFT, "seq": seq})

        async with aserving(script) as (server, client):
            async for _ in client.asr.stream_websocket(aendless_audio()):
                await asyncio.sleep(0.2)  # the session task blocks on the queue
                break
            await astop(server)  # returns only once the client has gone

    async def test_cancelled_read_does_not_lose_the_event_it_had_taken(self):
        """A read cancelled after it took an event from the queue (for example by
        asyncio.wait_for) must hand that event to the next read."""

        async def read_cancelled_after(steps, marker):
            read = asyncio.ensure_future(stream.__anext__())
            await asyncio.sleep(0)  # the read is now waiting for an event
            stream._events.put_nowait(marker)
            for _ in range(steps):  # let the read get this far before cancelling
                await asyncio.sleep(0)
            read.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                return await read
            return await asyncio.wait_for(stream.__anext__(), 1)

        async with aserving(open_ended_script) as (server, client):
            async with client.asr.stream_websocket(aendless_audio()) as stream:
                assert (await stream.__anext__()).type == "session_started"
                assert (await stream.__anext__()).type == "committed"

                # Cancel at every point between "event queued" and "read returned".
                received = []
                for steps in range(8):
                    marker = ASRDraftEvent(turn_index=0, text="marker", seq=steps)
                    received.append(await read_cancelled_after(steps, marker))
            await astop(server)
        assert [event.seq for event in received] == list(range(8))

    async def test_reading_with_timeouts_delivers_every_event_in_order(self):
        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            conn.recv_until("audio_done")
            for seq in range(1, 61):
                conn.send({**DRAFT, "seq": seq})
                time.sleep(0.003)
            conn.send({**SESSION_DONE, "seq": 61})
            conn.close(1000, "done")

        seqs = []
        timeouts = 0
        async with aserving(script) as (server, client):
            stream = client.asr.stream_websocket(aiter_chunks(CHUNK))
            while True:
                try:
                    event = await asyncio.wait_for(stream.__anext__(), 0.002)
                except asyncio.TimeoutError:
                    timeouts += 1
                    continue
                except StopAsyncIteration:
                    break
                seqs.append(event.seq)
            await astop(server)
        assert seqs == list(range(62))
        assert timeouts > 0  # the reads really were interrupted

    async def test_closing_after_a_cancelled_read_leaves_no_pending_task(self):
        async with aserving(open_ended_script) as (server, client):
            stream = client.asr.stream_websocket(aendless_audio())
            assert (await stream.__anext__()).type == "session_started"
            assert (await stream.__anext__()).type == "committed"
            with pytest.raises(asyncio.TimeoutError):  # nothing more is coming
                await asyncio.wait_for(stream.__anext__(), 0.05)

            await stream.aclose()
            await stream.aclose()  # safe to call again
            await asyncio.sleep(0)  # let cancelled tasks finish
            pending = [
                task
                for task in asyncio.all_tasks()
                if task is not asyncio.current_task() and not task.done()
            ]
            assert pending == []
            assert [event async for event in stream] == []
            await astop(server)

    async def test_concurrent_reads_do_not_deliver_an_event_twice(self):
        async with aserving(open_ended_script) as (server, client):
            async with client.asr.stream_websocket(aendless_audio()) as stream:
                assert (await stream.__anext__()).type == "session_started"
                assert (await stream.__anext__()).type == "committed"

                first = asyncio.ensure_future(stream.__anext__())
                await asyncio.sleep(0)  # the first read is now waiting
                second = asyncio.ensure_future(stream.__anext__())
                await asyncio.sleep(0)
                stream._events.put_nowait(ASRDraftEvent(turn_index=0, text="once"))
                done, pending = await asyncio.wait({first, second}, timeout=0.5)
                for read in pending:
                    read.cancel()

                delivered = [r.result() for r in done if r.exception() is None]
                assert [event.text for event in delivered] == ["once"]
                assert first in done and first.exception() is None
                with pytest.raises(RuntimeError, match="already waiting"):
                    await second
                # The refused read took nothing and broke nothing.
                stream._events.put_nowait(ASRDraftEvent(turn_index=0, text="next"))
                assert (await asyncio.wait_for(stream.__anext__(), 1)).text == "next"
            await astop(server)

    async def test_cancelling_a_control_call_does_not_lose_the_write_it_began(self):
        """AnyIO's TLS stream yields between encrypting a record and writing
        it. A record lost there breaks the connection, so a cancel at that
        point ends the call at once and the message is still written."""

        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            conn.recv_until("finalize")
            conn.send(SESSION_DONE)
            conn.close(1000)

        async def audio():
            await asyncio.sleep(10)
            yield CHUNK

        async with aserving(script) as (server, client):
            stream = client.asr.stream_websocket(audio())
            assert (await stream.__anext__()).type == "session_started"
            transport = stream._link._ws.stream
            write = transport.write
            begun, go_on = asyncio.Event(), asyncio.Event()

            async def yielding_write(data):
                begun.set()
                await go_on.wait()
                await write(data)

            transport.write = yielding_write
            call = asyncio.create_task(stream.agent_speaking(True))
            await asyncio.wait_for(begun.wait(), 5)
            call.cancel()
            done, _ = await asyncio.wait({call}, timeout=1)
            assert done and call.cancelled()
            go_on.set()
            await stream.finalize()
            assert [event.type async for event in stream] == ["session_done"]
            conn = await astop(server)
        assert [m["type"] for m in conn.received[1:]] == ["agent_speaking", "finalize"]

    async def test_a_call_cancelled_before_its_turn_sends_nothing(self):
        """A retry must not arrive twice when the timeout came before the call's
        turn, and a call that was cancelled while it wrote keeps its turn until
        the write is over."""

        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            conn.recv_until("finalize")
            conn.send(SESSION_DONE)
            conn.close(1000)

        async def audio():
            await asyncio.sleep(10)
            yield CHUNK

        async with aserving(script) as (server, client):
            stream = client.asr.stream_websocket(audio())
            assert (await stream.__anext__()).type == "session_started"
            transport = stream._link._ws.stream
            write = transport.write
            begun, go_on = asyncio.Event(), asyncio.Event()

            async def yielding_write(data):
                begun.set()
                await go_on.wait()
                await write(data)

            transport.write = yielding_write
            writing = asyncio.create_task(stream.agent_speaking(True))
            await asyncio.wait_for(begun.wait(), 5)
            writing.cancel()
            for _ in range(3):
                with pytest.raises(asyncio.TimeoutError):
                    await asyncio.wait_for(stream.keepalive(), 0.05)
            go_on.set()
            await stream.finalize()
            assert [event.type async for event in stream] == ["session_done"]
            conn = await astop(server)
        assert [m["type"] for m in conn.received[1:]] == ["agent_speaking", "finalize"]

    async def test_a_call_whose_session_closes_before_its_turn_fails(self):
        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            time.sleep(1)  # nothing arrives: the write is held back

        async def audio():
            await asyncio.sleep(10)
            yield CHUNK

        async with aserving(script) as (_server, client):
            stream = client.asr.stream_websocket(audio())
            assert (await stream.__anext__()).type == "session_started"
            transport = stream._link._ws.stream
            write = transport.write
            begun, go_on = asyncio.Event(), asyncio.Event()

            async def yielding_write(data):
                begun.set()
                await go_on.wait()
                await write(data)

            transport.write = yielding_write
            writing = asyncio.create_task(stream.agent_speaking(True))
            await asyncio.wait_for(begun.wait(), 5)
            waiting = asyncio.create_task(stream.finalize())
            await asyncio.sleep(0.01)
            await asyncio.wait_for(stream.aclose(), 5)
            go_on.set()
            for call in (writing, waiting):
                with pytest.raises(WebSocketError, match="Failed to send"):
                    await asyncio.wait_for(call, 5)

    async def test_a_call_that_is_already_cancelled_sends_nothing(self):
        """As with a deadline that passed before the call: the line is free, but
        the cancel comes first."""

        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            conn.recv_until("finalize")
            conn.send(SESSION_DONE)
            conn.close(1000)

        async def audio():
            await asyncio.sleep(10)
            yield CHUNK

        async with aserving(script) as (server, client):
            stream = client.asr.stream_websocket(audio())
            assert (await stream.__anext__()).type == "session_started"

            async def too_late():
                asyncio.current_task().cancel()
                await stream.agent_speaking(True)

            with pytest.raises(asyncio.CancelledError):
                await asyncio.create_task(too_late())
            await stream.finalize()
            assert [event.type async for event in stream] == ["session_done"]
            conn = await astop(server)
        assert [m["type"] for m in conn.received[1:]] == ["finalize"]

    async def test_a_turn_cancelled_before_it_starts_passes_the_turn_on(self):
        """asyncio.run() ends by cancelling every task, also one that has not
        taken its first step; a send in a ``finally`` must not wait forever."""
        lock = asyncio.Lock()
        ran = []

        async def step():
            ran.append("step")

        before = asyncio.all_tasks()
        call = asyncio.create_task(_in_turn(lock, step))
        while not (turns := asyncio.all_tasks() - before - {call}):
            await asyncio.sleep(0)
        for turn in turns:
            turn.cancel()
        with pytest.raises(asyncio.CancelledError):
            await call
        assert ran == []
        await asyncio.wait_for(_in_turn(lock, step), 1)
        assert ran == ["step"]

    @pytest.mark.parametrize("api", ["asr", "duplex"])
    @pytest.mark.parametrize("lost", ["connecting", "reading"])
    async def test_aclose_ends_a_session_whose_cancel_was_lost(
        self, api, lost, monkeypatch
    ):
        """AnyIO can take the cancel for its own, for example while it
        connects. The session must end all the same, not run on with the
        caller's audio while aclose() waits for it."""
        waiting = asyncio.Event()

        async def lose_a_cancel():
            if waiting.is_set():  # only the first one is lost
                await asyncio.sleep(0.01)
                return
            waiting.set()
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.sleep(10)

        if lost == "connecting":
            module = sys.modules[f"fishaudio.resources.{api}"]
            connect = module.aconnect_ws

            @contextlib.asynccontextmanager
            async def aconnect_ws(*args, **kwargs):
                async with connect(*args, **kwargs) as ws:
                    await lose_a_cancel()
                    yield ws

            monkeypatch.setattr(module, "aconnect_ws", aconnect_ws)
        else:

            async def receive(ws, timeout=None):
                await lose_a_cancel()
                raise TimeoutError

            monkeypatch.setattr(AsyncWebSocketSession, "receive", receive)

        def script(conn):
            with pytest.raises(ClientGone):
                while True:
                    conn.recv()

        async def audio():
            while True:
                yield CHUNK
                await asyncio.sleep(0.01)

        async with aserving(script) as (server, client):
            if api == "asr":
                stream = client.asr.stream_websocket(audio())
            else:
                stream = client.duplex.converse(
                    audio(),
                    audio=DuplexAudioConfig(encoding="pcm_s16le", sample_rate=16000),
                )
            read = asyncio.create_task(stream.__anext__())
            await asyncio.wait_for(waiting.wait(), 5)
            try:
                await asyncio.wait_for(stream.aclose(), 3)
            finally:
                stream._task.cancel()  # do not leave it running if this fails
            with pytest.raises(StopAsyncIteration):
                await read
            conn = await astop(server)
        assert conn.close_code == 1000
        assert len(conn.received) == (0 if lost == "connecting" else 1)

    @pytest.mark.parametrize("api", ["asr", "duplex"])
    async def test_aclose_cancels_again_while_connecting(self, api, monkeypatch):
        """The first cancel is lost and the server never answers: aclose()
        cancels again, but not while the audio stream cleans up (Duplex closes
        it even if the session never opened)."""
        waiting = asyncio.Event()
        cleaned_up = False

        @contextlib.asynccontextmanager
        async def aconnect_ws(*args, **kwargs):
            waiting.set()
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.sleep(10)
            await asyncio.sleep(10)
            yield

        monkeypatch.setattr(
            sys.modules[f"fishaudio.resources.{api}"], "aconnect_ws", aconnect_ws
        )

        async def audio():
            nonlocal cleaned_up
            try:
                while True:
                    yield CHUNK
            finally:
                await asyncio.sleep(3 * asr_realtime._POLL_SECONDS)
                cleaned_up = True

        source = audio()
        await source.__anext__()  # started, so closing it runs its cleanup
        async with AsyncFishAudio(api_key="test-key") as client:
            if api == "asr":
                stream = client.asr.stream_websocket(source)
            else:
                stream = client.duplex.converse(
                    source,
                    audio=DuplexAudioConfig(encoding="pcm_s16le", sample_rate=16000),
                )
            read = asyncio.create_task(stream.__anext__())
            await asyncio.wait_for(waiting.wait(), 5)
            try:
                await asyncio.wait_for(stream.aclose(), 5)
            finally:
                stream._task.cancel()  # do not leave it running if this fails
            with pytest.raises(StopAsyncIteration):
                await read
        assert cleaned_up or api == "asr"
        await source.aclose()

    async def test_the_end_of_the_loop_ends_a_session_whose_cancel_was_lost(
        self, monkeypatch
    ):
        """asyncio.run() ends by cancelling every task once, then waits for them.
        A session that nobody closed must end all the same."""
        waiting = asyncio.Event()

        @contextlib.asynccontextmanager
        async def aconnect_ws(*args, **kwargs):
            waiting.set()
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.sleep(10)
            await asyncio.sleep(10)
            yield

        monkeypatch.setattr(
            sys.modules["fishaudio.resources.asr"], "aconnect_ws", aconnect_ws
        )

        async def audio():
            yield CHUNK

        before = asyncio.all_tasks()
        async with AsyncFishAudio(api_key="test-key") as client:
            stream = client.asr.stream_websocket(audio())
            read = asyncio.create_task(stream.__anext__())
            await asyncio.wait_for(waiting.wait(), 5)
            tasks = asyncio.all_tasks() - before
            for task in tasks:
                task.cancel()
            _, left = await asyncio.wait(tasks, timeout=3)
            for task in left:
                task.cancel()  # do not leave it running if this fails
            assert not left
            assert read.cancelled()

    @pytest.mark.parametrize(
        "order", list(itertools.permutations(["read", "session", "guard"]))
    )
    async def test_the_end_of_the_loop_lets_the_audio_stream_clean_up(
        self, monkeypatch, order
    ):
        """asyncio.run() cancels the read, whose aclose() is a cancel of its own,
        the session and its guard, in any order: together they must not cancel
        the session twice, which would cut the cleanup short."""
        waiting = asyncio.Event()
        cleaned_up = False

        @contextlib.asynccontextmanager
        async def aconnect_ws(*args, **kwargs):
            waiting.set()
            await asyncio.sleep(10)
            yield

        monkeypatch.setattr(
            sys.modules["fishaudio.resources.duplex"], "aconnect_ws", aconnect_ws
        )

        async def audio():
            nonlocal cleaned_up
            try:
                while True:
                    yield CHUNK
            finally:
                await asyncio.sleep(0.05)
                cleaned_up = True

        source = audio()
        await source.__anext__()  # started, so closing it runs its cleanup
        before = asyncio.all_tasks()
        async with AsyncFishAudio(api_key="test-key") as client:
            stream = client.duplex.converse(
                source,
                audio=DuplexAudioConfig(encoding="pcm_s16le", sample_rate=16000),
            )
            read = asyncio.create_task(stream.__anext__())
            await asyncio.wait_for(waiting.wait(), 5)
            tasks = asyncio.all_tasks() - before
            named = {"read": read, "guard": stream._task}
            (named["session"],) = tasks - {read, stream._task, stream._getter}
            for name in order:
                named[name].cancel()
            stream._getter.cancel()
            _, left = await asyncio.wait(tasks, timeout=3)
            assert not left
            assert read.cancelled()
        assert cleaned_up

    @pytest.mark.parametrize("end", ["aclose", "read", "drop"])
    async def test_an_audio_stream_that_never_cleans_up_holds_nothing_up(
        self, monkeypatch, end
    ):
        """The connection fails, and closing the source does not return."""
        cleaning, clean = asyncio.Event(), asyncio.Event()

        def aconnect_ws(*args, **kwargs):
            raise httpx.ConnectError("refused")

        monkeypatch.setattr(
            sys.modules["fishaudio.resources.duplex"], "aconnect_ws", aconnect_ws
        )

        async def audio():
            try:
                while True:
                    yield CHUNK
            finally:
                cleaning.set()
                await clean.wait()

        source = audio()
        await source.__anext__()  # started, so closing it runs its cleanup
        async with AsyncFishAudio(api_key="test-key") as client:
            stream = client.duplex.converse(
                source,
                audio=DuplexAudioConfig(encoding="pcm_s16le", sample_rate=16000),
            )
            read = asyncio.create_task(stream.__anext__())
            await asyncio.wait_for(cleaning.wait(), 5)
            session = stream._task
            if end == "aclose":
                await asyncio.wait_for(stream.aclose(), 3)
                with pytest.raises(StopAsyncIteration):
                    await read
            elif end == "drop":
                stream.__del__()
            _, left = await asyncio.wait({session}, timeout=3)
            assert not left
            if end == "read":
                with pytest.raises(httpx.ConnectError):
                    await read
            clean.set()
            await asyncio.wait({read})

    def test_the_end_of_the_loop_cuts_a_long_cleanup(self, monkeypatch):
        """Out of time, the source is told, and the rest of its cleanup runs."""
        steps = []

        @contextlib.asynccontextmanager
        async def aconnect_ws(*args, **kwargs):
            await asyncio.sleep(10)
            yield

        duplex = sys.modules["fishaudio.resources.duplex"]
        monkeypatch.setattr(duplex, "aconnect_ws", aconnect_ws)
        monkeypatch.setattr(duplex, "_SENDER_CLEANUP_SECONDS", 0.1)

        async def audio():
            try:
                while True:
                    yield CHUNK
            finally:
                try:
                    await asyncio.sleep(10)
                except asyncio.CancelledError:
                    steps.append("cut")
                    raise
                finally:
                    steps.append("done")

        async def main():
            source = audio()
            await source.__anext__()  # started, so closing it runs its cleanup
            stream = AsyncFishAudio(api_key="test-key").duplex.converse(
                source,
                audio=DuplexAudioConfig(encoding="pcm_s16le", sample_rate=16000),
            )
            read = asyncio.create_task(stream.__anext__())
            await asyncio.sleep(0.05)
            return stream, read

        started = time.monotonic()
        asyncio.run(main())
        assert time.monotonic() - started < 3
        assert steps == ["cut", "done"]

    def test_a_session_collected_after_its_loop_closes_the_source(self):
        closed = []

        async def audio():
            try:
                while True:
                    yield CHUNK
            finally:
                closed.append(True)

        source = audio()
        with contextlib.suppress(StopIteration):
            source.__anext__().send(None)
        stop = sys.modules["fishaudio.resources.duplex"]._astop_source(source)
        with contextlib.suppress(StopIteration):
            stop.send(None)
        assert closed

    async def test_the_guard_passes_a_second_cancel_on(self):
        link = _AsyncLink()
        link.stop_requested = True
        started, cancels = asyncio.Event(), []

        async def session():
            started.set()
            for _ in range(2):
                try:
                    await asyncio.sleep(10)
                except asyncio.CancelledError:
                    cancels.append(1)

        guard = asyncio.create_task(_guard(link, session))
        await started.wait()
        guard.cancel()
        while len(cancels) < 1:
            await asyncio.sleep(0)
        guard.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(guard, 3)
        assert len(cancels) == 2

    async def test_a_cancelled_guard_does_not_raise_what_ended_the_session(self):
        """A SystemExit in the session has already left the event loop: raised
        again it would end asyncio.run()'s cleanup of the caller's tasks."""

        class Exit(BaseException):
            pass

        link = _AsyncLink()
        link.stop_requested = True
        started = asyncio.Event()

        async def session():
            started.set()
            try:
                await asyncio.sleep(10)
            finally:
                raise Exit

        guard = asyncio.create_task(_guard(link, session))
        await started.wait()
        guard.cancel()
        with pytest.raises(asyncio.CancelledError):
            await guard

    async def test_aclose_before_the_session_starts_is_quiet(self):
        """No "coroutine was never awaited" for a session that never ran."""

        async def audio():
            yield CHUNK

        async with AsyncFishAudio(api_key="test-key") as client:
            stream = client.asr.stream_websocket(audio())
            read = asyncio.create_task(stream.__anext__())
            await asyncio.sleep(0)  # the read has made the session's task
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                await stream.aclose()  # before the task takes its first step
                with pytest.raises(StopAsyncIteration):
                    await read
                del stream, read
                gc.collect()
        assert not [w for w in caught if "never awaited" in str(w.message)]

    async def test_aclose_interrupts_a_blocked_write(self):
        release = threading.Event()
        sent = []

        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            release.wait(10)  # read nothing: the client's socket buffer fills up

        async def audio():
            while True:
                sent.append(time.monotonic())
                yield b"\x00" * (1 << 20)

        def sender_is_blocked():
            return bool(sent) and time.monotonic() - sent[-1] > 0.3

        async with aserving(script) as (server, client):
            stream = client.asr.stream_websocket(audio())
            try:
                assert (await stream.__anext__()).type == "session_started"
                deadline = time.monotonic() + 5
                while not sender_is_blocked() and time.monotonic() < deadline:
                    await asyncio.sleep(0.05)
                assert sender_is_blocked()
                await asyncio.wait_for(stream.aclose(), 2)
            finally:
                release.set()
            await astop(server)

    async def test_aclose_during_cleanup_is_bounded_by_a_stuck_write(self):
        """aclose() that lands while the session cleans up its audio source,
        with a control message stuck in a write to a peer that stopped
        reading: it still returns promptly and the connection is dropped."""
        announce, release = threading.Event(), threading.Event()
        cleanup_started = asyncio.Event()

        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            conn.recv()  # first chunk
            assert announce.wait(5)
            conn.send(SESSION_DONE)
            release.wait(10)  # stops reading

        async def audio():
            try:
                yield CHUNK
                await asyncio.sleep(10)
            finally:
                cleanup_started.set()
                await asyncio.sleep(0.2)  # a source that takes a moment to close

        async with aserving(script) as (server, client):
            stream = client.asr.stream_websocket(audio())
            sockets = []
            connect = stream._connect

            @contextlib.asynccontextmanager
            async def connect_and_keep_the_socket():
                async with connect() as ws:
                    sockets.append(_socket(ws))
                    yield ws

            stream._connect = connect_and_keep_the_socket
            closer = control = None
            try:
                assert (await stream.__anext__()).type == "session_started"
                control = asyncio.create_task(stream.configure(terms=["x" * 4_000_000]))
                await asyncio.sleep(0.2)
                assert not control.done()  # stuck: the peer is not reading
                announce.set()
                assert (await stream.__anext__()).type == "session_done"
                await cleanup_started.wait()
                closer = asyncio.ensure_future(stream.aclose())
                done, _ = await asyncio.wait({closer}, timeout=2)
                assert done, "aclose() waited for the peer to read again"
                assert closer.result() is None
                assert stream._task is not None and stream._task.done()
                assert sockets[0].fileno() == -1  # dropped while the peer is stalled
            finally:
                release.set()
                # Both return once the peer reads again, if they were stuck.
                await asyncio.gather(
                    *filter(None, [closer, control]), return_exceptions=True
                )
            await astop(server)


def closed_mid_turn_script(conn):
    """A normal close (1000) before session_done: the turn is not finished."""
    conn.recv()
    conn.send(SESSION_STARTED)
    conn.send(SPEECH_START)
    conn.send(DRAFT)
    conn.close(1000)


class TestCloseBeforeSessionDone:
    """The session's normal end is session_done; a close before it, even 1000,
    raises after the events that did arrive."""

    def test_sync(self):
        events = []
        with (
            serving(closed_mid_turn_script) as (_, client),
            pytest.raises(ASRRealtimeError, match="before session_done") as raised,
        ):
            for event in client.asr.stream_websocket(endless_audio()):
                events.append(event.type)
        assert events == ["session_started", "speech_start", "draft"]
        assert raised.value.close_code == 1000

    async def test_async(self):
        events = []
        async with aserving(closed_mid_turn_script) as (_, client):
            with pytest.raises(ASRRealtimeError, match="before session_done") as raised:
                async for event in client.asr.stream_websocket(aendless_audio()):
                    events.append(event.type)
        assert events == ["session_started", "speech_start", "draft"]
        assert raised.value.close_code == 1000

    async def test_async_aclose_while_the_close_is_being_handed_out(self):
        """aclose() from another task lands after the session ended with the
        close's error, but before the waiting read resumes: no error."""
        async with aserving(closed_mid_turn_script) as (_, client):
            stream = client.asr.stream_websocket(aendless_audio())
            while (await stream.__anext__()).type != "draft":
                pass
            next_item = stream._next_item

            async def closed_meanwhile():
                item = await next_item()
                await stream.aclose()
                return item

            with (
                patch.object(stream, "_next_item", closed_meanwhile),
                pytest.raises(StopAsyncIteration),
            ):
                await stream.__anext__()


def test_sync_close_from_another_thread_ends_the_loop():
    """A caller's deadline: close() from a timer thread while the loop is
    waiting for the server ends the loop promptly, without an error."""
    with serving(open_ended_script) as (server, client):
        stream = client.asr.stream_websocket(endless_audio())
        events, errors = [], []
        first = threading.Event()

        def consume():
            try:
                for event in stream:
                    events.append(event.type)
                    if event.type == "committed":
                        first.set()  # now the loop waits for the server
            except BaseException as e:  # noqa: BLE001
                errors.append(e)

        reader = threading.Thread(target=consume)
        reader.start()
        assert first.wait(5)
        started = time.monotonic()
        stream.close()  # from this thread, while the reader waits
        reader.join(2)
        assert not reader.is_alive(), "the loop kept running after close()"
        assert time.monotonic() - started < 1
        assert errors == []
        assert events == ["session_started", "committed"]
        stream.close()  # still safe to call again
        conn = server.stop()
    assert conn.close_code == 1000
    assert wait_for_no_sender_threads()


def test_sync_reader_meeting_a_close_in_progress_ends_without_an_error(monkeypatch):
    """close() from a timer while the reader is between events runs the
    session's cleanup; a read that comes during it waits and then ends."""
    drain = asr_realtime.drain_reader
    cleaning = threading.Event()

    def slow_drain(ws):
        cleaning.set()
        time.sleep(0.3)
        drain(ws)

    monkeypatch.setattr(asr_realtime, "drain_reader", slow_drain)
    with serving(open_ended_script) as (server, client):
        stream = client.asr.stream_websocket(endless_audio())
        assert next(stream).type == "session_started"
        closer = threading.Thread(target=stream.close)
        closer.start()
        assert cleaning.wait(5)  # close() is running the cleanup now
        assert list(stream) == []  # waits for it, then ends: no ValueError
        closer.join(5)
        server.stop()


def test_sync_server_close_after_close_was_requested_is_no_error(monkeypatch):
    """The caller's stop wins over what the server does afterwards."""
    monkeypatch.setattr(asr_realtime, "_POLL_SECONDS", 5)  # stay in receive
    server_may_close = threading.Event()

    def script(conn):
        open_ended_script(conn)
        server_may_close.wait(5)
        conn.close(1000)

    with serving(script) as (server, client):
        stream = client.asr.stream_websocket(endless_audio())
        errors = []
        committed = threading.Event()

        def consume():
            try:
                for event in stream:
                    if event.type == "committed":
                        committed.set()
            except BaseException as e:  # noqa: BLE001
                errors.append(e)

        reader = threading.Thread(target=consume)
        reader.start()
        assert committed.wait(5)
        closer = threading.Thread(target=stream.close)
        closer.start()
        deadline = time.monotonic() + 5
        while not stream._link.stop_requested:
            assert time.monotonic() < deadline
            time.sleep(0.01)
        server_may_close.set()  # the close arrives after the stop request
        closer.join(5)
        reader.join(5)
        assert not reader.is_alive()
        assert errors == []
        server.stop()


class _Stop(BaseException):
    pass


class _NoAudio:
    def __aiter__(self):
        raise StopAsyncIteration("capture setup failed")


async def _audio_then_stop():
    yield CHUNK
    raise _Stop


@pytest.mark.parametrize(
    ("source", "expected"),
    [(_audio_then_stop, _Stop), (_NoAudio, RuntimeError)],
    ids=["base-exception", "stop-async-iteration"],
)
async def test_async_session_that_did_not_finish_is_never_a_quiet_end(source, expected):
    """An audio source that ends the session task without its end marker (a
    BaseException), or whose StopAsyncIteration would end the loop: the
    reader raises instead of ending as if the session had completed."""
    async with aserving(open_ended_script) as (server, client):
        with pytest.raises(BaseException) as raised:
            async with client.asr.stream_websocket(source()) as stream:
                async for _ in stream:
                    pass
        await astop(server)
    # Newer httpx-ws wraps a BaseException in a BaseExceptionGroup.
    error = raised.value
    assert isinstance(error, expected) or any(
        isinstance(e, expected) for e in getattr(error, "exceptions", ())
    ), repr(error)


async def test_async_session_task_cancelled_by_someone_else_is_never_a_quiet_end():
    """The session task cancelled by anything but aclose() (here directly; in
    use, a hook cancelled during the handshake): the reader raises."""
    async with aserving(open_ended_script) as (server, client):
        async with client.asr.stream_websocket(aendless_audio()) as stream:
            await stream.__anext__()  # session_started
            stream._task.cancel()
            with pytest.raises(WebSocketError, match="before session_done"):
                while True:  # events already queued come first
                    await stream.__anext__()
        await astop(server)


class _PausingLock:
    """The stream's lock, paused in the reader's release until ``go``."""

    def __init__(self, lock, reader):
        self._lock, self._reader = lock, reader
        self.held, self.go = threading.Event(), threading.Event()

    def acquire(self, blocking=True):
        return self._lock.acquire(blocking)

    def release(self):
        if threading.current_thread() is self._reader and not self.held.is_set():
            self.held.set()
            assert self.go.wait(5)
        self._lock.release()


def test_sync_close_while_a_read_hands_out_an_event_closes_the_session():
    """close() finds a read running just as it hands out an event, and returns
    at once; that read then closes the session itself and delivers nothing."""
    with serving(open_ended_script) as (server, client):
        stream = client.asr.stream_websocket(endless_audio())
        result = []

        def read():
            try:
                result.append(next(stream))
            except BaseException as e:  # noqa: BLE001
                result.append(e)

        reader = threading.Thread(target=read)
        stream._lock = lock = _PausingLock(stream._lock, reader)
        reader.start()
        assert lock.held.wait(5)  # session_started is about to be handed out
        stream.close()  # the read holds the lock: returns at once
        lock.go.set()
        reader.join(5)
        assert isinstance(result[0], StopIteration), result
        assert server.stop().close_code == 1000
    assert wait_for_no_sender_threads()


def test_sync_close_from_inside_a_read_on_the_same_thread_does_not_raise():
    """close() from a callback that runs inside a read (an event hook, here
    the message decoder) ends the session at once, without an error."""
    with serving(open_ended_script) as (server, client):
        stream = client.asr.stream_websocket(endless_audio())
        decode = asr_realtime._Protocol.on_message

        def closing(self, message):
            stream.close()
            return decode(self, message)

        with patch.object(asr_realtime._Protocol, "on_message", closing):
            assert list(stream) == []
        assert server.stop().close_code == 1000
    assert wait_for_no_sender_threads()


# The default model, and the warning when another model serves the session.
# The fake server answers as the API does: transcribe-stream-2 when the model
# header names it exactly, transcribe-stream-1 for anything else.
MODEL_WARNING = "is served by 'transcribe-stream-1'"


def _model_warnings(caught):
    return [w for w in caught if "served by" in str(w.message)]


class TestDefaultModelAndOtherModelWarning:
    def test_the_default_model_is_stream_2(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            with serving(transcribe_script) as (server, client):
                events = list(client.asr.stream_websocket(iter([CHUNK])))
            conn = server.stop()

        assert conn.headers["model"] == "transcribe-stream-2"
        assert events[0].config["model"] == "transcribe-stream-2"
        assert _model_warnings(caught) == []

    def test_no_warning_for_the_legacy_name_of_stream_1(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            with serving(transcribe_script) as (server, client):
                events = list(
                    client.asr.stream_websocket(
                        iter([CHUNK]), model="transcribe-1-pro-realtime"
                    )
                )
            server.stop()

        assert events[0].config["model"] == "transcribe-stream-1"
        assert _model_warnings(caught) == []

    @pytest.mark.parametrize("model", ["transcribe-stream-1", "transcribe-stream-2"])
    def test_no_warning_when_served_by_the_model_asked_for(self, model):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            with serving(transcribe_script) as (server, client):
                events = list(client.asr.stream_websocket(iter([CHUNK]), model=model))
            server.stop()

        assert events[0].config["model"] == model
        assert _model_warnings(caught) == []

    def test_a_misspelled_model_warns_once_at_the_callers_line(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            with serving(transcribe_script) as (server, client):
                stream = client.asr.stream_websocket(
                    iter([CHUNK]), model="transcribe-steam-2"
                )
                line = inspect.currentframe().f_lineno + 1
                events = list(stream)
            conn = server.stop()

        assert conn.headers["model"] == "transcribe-steam-2"
        assert events[-1].type == "session_done"
        (warning,) = _model_warnings(caught)
        assert warning.category is UserWarning
        assert "'transcribe-steam-2'" in str(warning.message)
        assert MODEL_WARNING in str(warning.message)
        assert (warning.filename, warning.lineno) == (__file__, line)

    async def test_the_default_model_is_stream_2_async(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            async with aserving(transcribe_script) as (server, client):
                events = [
                    event
                    async for event in client.asr.stream_websocket(aiter_chunks(CHUNK))
                ]
                conn = await astop(server)

        assert conn.headers["model"] == "transcribe-stream-2"
        assert events[0].config["model"] == "transcribe-stream-2"
        assert _model_warnings(caught) == []

    async def test_a_misspelled_model_warns_once_at_the_callers_line_async(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            async with aserving(transcribe_script) as (server, client):
                stream = client.asr.stream_websocket(
                    aiter_chunks(CHUNK), model="transcribe-steam-2"
                )
                line = inspect.currentframe().f_lineno + 1
                events = [event async for event in stream]
                await astop(server)

        assert events[-1].type == "session_done"
        (warning,) = _model_warnings(caught)
        assert warning.category is UserWarning
        assert MODEL_WARNING in str(warning.message)
        assert (warning.filename, warning.lineno) == (__file__, line)

    def test_the_warning_as_an_error_ends_the_session_and_closes_it(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            with serving(transcribe_script) as (server, client):
                stream = client.asr.stream_websocket(
                    iter([CHUNK]), model="transcribe-steam-2"
                )
                with pytest.raises(UserWarning, match="transcribe-steam-2"):
                    list(stream)
            server.stop()
        assert wait_for_no_sender_threads()

    async def test_the_warning_as_an_error_stops_the_async_session(self):
        """The read fails, and no audio is sent behind it."""
        more_audio = asyncio.Event()

        async def audio():
            yield CHUNK
            await more_audio.wait()
            yield CHUNK

        def script(conn):
            conn.recv()
            conn.send(SESSION_STARTED)
            conn.wait_gone()

        with warnings.catch_warnings():
            warnings.simplefilter("error")
            async with aserving(script) as (server, client):
                stream = client.asr.stream_websocket(
                    audio(), model="transcribe-steam-2"
                )
                with pytest.raises(UserWarning, match="transcribe-steam-2"):
                    await stream.__anext__()
                # The caller keeps the stream; the session must be over anyway.
                more_audio.set()
                with pytest.raises(StopAsyncIteration):
                    await stream.__anext__()
                conn = await astop(server)

        # At most the chunk sent before the read failed; never the later one.
        assert len([m for m in conn.received if m["type"] == "audio"]) <= 1
