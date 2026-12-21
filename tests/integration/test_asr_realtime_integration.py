"""Integration tests for realtime speech-to-text options of transcribe-stream-2."""

import re

from fishaudio.types import TTSConfig

SPEAKER_A = "90e65eaaf50e4470b8e6d43ee6afd7d5"
SPEAKER_B = "933563129e564b19a115bedd57b7406a"
SAMPLE_RATE = 16000
CHUNK_BYTES = 1280  # 40 ms of 16-bit mono PCM at 16 kHz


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


def transcribe(client, audio: bytes, **options):
    """Return the session_started config and the committed texts."""
    started, committed = None, []
    for event in client.asr.stream_websocket(
        chunks(audio), model="transcribe-stream-2", turn_detection="vad", **options
    ):
        if event.type == "session_started":
            started = event.config
        elif event.type == "committed":
            committed.append(event.text)
    assert started is not None
    return started, committed


def test_diarization_mode_pro_tells_two_speakers_apart(client):
    lines = [
        (SPEAKER_A, "Hi, thanks for calling. How can I help you today?"),
        (SPEAKER_B, "Hello, I would like to change my delivery address, please."),
        (SPEAKER_A, "Sure. What is the new address?"),
        (SPEAKER_B, "It is twelve Oak Street, in Boston."),
    ]
    audio = silence(0.8).join(speech(client, text, voice) for voice, text in lines)
    started, committed = transcribe(
        client, audio + silence(1.6), diarization_mode="pro"
    )
    print("pro:", started["results"].get("diarization_mode"), committed)

    assert started["results"]["diarization_mode"] == "pro"

    segments = [
        segment
        for text in committed
        for segment in re.findall(r"<\|speaker:(\d+)\|>([^<]*)", text)
    ]

    def speaker_of(word):
        return next((n for n, text in segments if word in text.lower()), None)

    # A's two lines share one label, B's two lines another; which number
    # each voice gets is up to the server.
    a, b = speaker_of("calling"), speaker_of("delivery")
    assert a is not None and b is not None and a != b
    assert speaker_of("new address") == a
    assert speaker_of("oak") == b


def test_verbatim_false_removes_fillers(client):
    text = (
        "Um, so, uh, I I think we should, uh, we should go to the, the store, "
        "you know, um, tomorrow morning."
    )
    audio = speech(client, text, SPEAKER_B) + silence(1.6)
    filler = re.compile(r"\b(um|uh)\b", re.IGNORECASE)

    default_started, default = transcribe(client, audio)
    started, clean = transcribe(client, audio, verbatim=False)
    print("default:", default)
    print("verbatim:", started["results"].get("verbatim"), clean)

    assert default_started["results"]["verbatim"] is True
    assert filler.search(" ".join(default))
    assert started["results"]["verbatim"] is False
    assert "store" in " ".join(clean).lower()
    assert "tomorrow" in " ".join(clean).lower()
    assert not filler.search(" ".join(clean))
