"""A deadline the caller sets with a signal ends a sync realtime session.

The sessions poll with a timeout of their own. A ``TimeoutError`` that a signal
handler raises during a poll is the caller's, and must not be taken for it.
"""

from __future__ import annotations

import signal
import threading
from typing import TYPE_CHECKING, Any

import pytest

from fishaudio import DuplexAudioConfig, FishAudio

from .realtime_server import SESSION_STARTED, Connection, RealtimeServer
from .test_duplex import SESSION_STARTED as DUPLEX_SESSION_STARTED

if TYPE_CHECKING:
    from collections.abc import Iterator

# When a session that misses the deadline is cut off, so that the test ends.
RESCUE_SECONDS = 3

STARTED = {"tts": None, "asr": SESSION_STARTED, "duplex": DUPLEX_SESSION_STARTED}


def _open(client: FishAudio, path: str, waiting: Iterator[Any]) -> Any:
    if path == "tts":
        return client.tts.stream_websocket(waiting)
    if path == "asr":
        return client.asr.stream_websocket(waiting)
    return client.duplex.converse(
        waiting, audio=DuplexAudioConfig(encoding="pcm_s16le", sample_rate=24000)
    )


@pytest.mark.skipif(not hasattr(signal, "setitimer"), reason="needs POSIX signals")
@pytest.mark.parametrize("path", ["tts", "asr", "duplex"])
def test_a_timeout_error_from_a_signal_handler_reaches_the_caller(path: str) -> None:
    error = TimeoutError("caller deadline")
    release = threading.Event()

    def waiting() -> Iterator[Any]:
        release.wait(2 * RESCUE_SECONDS)
        yield from ()

    def script(conn: Connection) -> None:
        conn.recv()
        if STARTED[path] is not None:
            conn.send(STARTED[path])
        # From here on the server is silent and the caller waits for an event.
        signal.setitimer(signal.ITIMER_REAL, 0.4)
        conn.wait_gone()

    def on_alarm(signum: int, frame: Any) -> None:
        raise error

    server = RealtimeServer(script)
    rescue = threading.Timer(RESCUE_SECONDS, lambda: server.connection.drop())  # type: ignore[union-attr]
    before = signal.signal(signal.SIGALRM, on_alarm)
    try:
        rescue.start()
        with (
            FishAudio(api_key="test-key", base_url=server.url) as client,
            pytest.raises(TimeoutError) as raised,
        ):
            for _ in _open(client, path, waiting()):
                pass
        assert raised.value is error
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)
        rescue.cancel()
        release.set()
        server.close()
    # Ended by the client, with a close frame.
    assert server.stop().close_code == 1000
