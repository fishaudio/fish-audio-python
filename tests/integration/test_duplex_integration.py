"""Live test of the Duplex API Converse: about 5 s of session time."""

import threading
import time

from fishaudio import DuplexAudioConfig


def test_duplex_round_trip(client):
    hang_up = threading.Event()

    def caller():
        # A caller who says nothing: the SDK fills the silence.
        while not hang_up.is_set():
            yield b""
            time.sleep(0.02)

    stream = client.duplex.converse(
        caller(),
        audio=DuplexAudioConfig(encoding="pcm_s16le", sample_rate=16000),
        own_speech="quiet",
    )
    deadline = time.monotonic() + 30
    seen = []
    audio_bytes = 0
    done = None
    with stream:
        for event in stream:
            seen.append(event.type)
            if event.type == "session.started":
                assert event.session_id
                assert event.limits.max_message_bytes == 131072
                assert event.audio.output_sample_rate == 16000
                stream.reply_text("r1", "Hello there. ")
                stream.reply_text("r1", "", last=True)
            elif event.type == "audio":
                audio_bytes += len(event.data)
            elif event.type == "reply.done":
                done = event
                hang_up.set()  # the source ends: a normal close
            if time.monotonic() > deadline:
                hang_up.set()
                break

    assert "reply.started" in seen
    assert audio_bytes > 0
    assert done is not None, seen
    assert done.status == "completed"
    assert done.heard_text == "Hello there. "
