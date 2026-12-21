"""Integration test for results.speaker_turns in realtime speech-to-text."""

import re

from fishaudio.types import ASRRealtimeConfig, ASRResults, TTSConfig

SPEAKER_A = "90e65eaaf50e4470b8e6d43ee6afd7d5"
SPEAKER_B = "933563129e564b19a115bedd57b7406a"
SAMPLE_RATE = 16000
CHUNK_BYTES = 1280  # 40 ms of 16-bit mono PCM at 16 kHz
TAG = re.compile(r"<\|(speaker:\d+)\|>")


def silence(seconds: float) -> bytes:
    return b"\x00\x00" * int(SAMPLE_RATE * seconds)


def speech(client, text: str, reference_id: str) -> bytes:
    return client.tts.convert(
        text=text,
        reference_id=reference_id,
        config=TTSConfig(format="pcm", sample_rate=SAMPLE_RATE),
    )


def chunks(audio: bytes):
    for start in range(0, len(audio), CHUNK_BYTES):
        yield audio[start : start + CHUNK_BYTES]


def test_speaker_turns_follow_the_speaker_tags(client):
    lines = [
        (SPEAKER_A, "Hi, thanks for calling. How can I help you today?"),
        (SPEAKER_B, "Hello, I would like to change my delivery address, please."),
        (SPEAKER_A, "Sure. What is the new address?"),
    ]
    audio = silence(0.8).join(speech(client, text, voice) for voice, text in lines)
    config = ASRRealtimeConfig(
        results=ASRResults(speaker_turns=True, ignore_timestamps=False, drafts=True)
    )
    started, texts = None, []
    for event in client.asr.stream_websocket(
        chunks(audio + silence(1.6)),
        model="transcribe-stream-2",
        turn_detection="vad",
        config=config,
    ):
        if event.type == "session_started":
            started = event.config
        elif event.type in ("draft", "committed"):
            texts.append(event)
    committed = [e for e in texts if e.type == "committed"]
    print("committed:", [(e.text, e.speaker_turns) for e in committed])

    assert started is not None
    assert started["results"]["speaker_turns"] is True
    assert committed and all(not e.degraded for e in committed)
    # `new` is true the first time a speaker number appears in any text of
    # the session, drafts included.
    seen = set()
    for event in texts:
        turns = event.speaker_turns
        assert [t.speaker for t in turns] == TAG.findall(event.text)
        for turn in turns:
            assert turn.new is (turn.speaker not in seen)
            seen.add(turn.speaker)
            assert turn.confidence is None or 0 <= turn.confidence <= 1
    for event in committed:
        segments = [" ".join(s.split()) for s in TAG.split(event.text)[2::2]]
        assert [t.text for t in event.speaker_turns] == segments
        assert all((t.start is None) == (t.end is None) for t in event.speaker_turns)
    assert any(t.start is not None for e in committed for t in e.speaker_turns)
