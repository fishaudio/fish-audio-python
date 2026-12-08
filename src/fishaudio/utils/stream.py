"""Audio streaming utility."""

import contextlib
import shutil
import subprocess
from collections.abc import Iterable

from fishaudio.exceptions import DependencyError


def _is_installed(command: str) -> bool:
    """Check if a command is available in PATH."""
    return shutil.which(command) is not None


def stream(audio_stream: Iterable[bytes]) -> bytes:
    """
    Stream audio in real-time while playing it with mpv.

    This function plays the audio as it's being generated and
    simultaneously captures it to return the complete audio buffer.

    Args:
        audio_stream: Audio byte chunks, such as ``client.tts.stream(...)``

    Returns:
        Complete audio bytes after streaming finishes

    Raises:
        DependencyError: If mpv is not installed

    Examples:
        ```python
        from fishaudio import FishAudio, stream

        client = FishAudio(api_key="...")

        # Stream and play in real-time, get complete audio. The with block
        # closes the response even if playback fails (mpv missing, say).
        with client.tts.stream(text="Hello world") as audio_stream:
            complete_audio = stream(audio_stream)

        # Save the captured audio
        with open("output.mp3", "wb") as f:
            f.write(complete_audio)
        ```
    """
    if not _is_installed("mpv"):
        raise DependencyError(
            "mpv",
            "brew install mpv  # macOS\n"
            "sudo apt install mpv  # Linux\n"
            "https://mpv.io/installation/  # Windows",
        )

    # Launch mpv process
    mpv_process = subprocess.Popen(
        ["mpv", "--no-cache", "--no-terminal", "--", "fd://0"],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    # Stream chunks to mpv while accumulating
    chunks: list[bytes] = []
    try:
        for chunk in audio_stream:
            if chunk and mpv_process.stdin:
                mpv_process.stdin.write(chunk)
                mpv_process.stdin.flush()
                chunks.append(chunk)
    finally:
        # Cleanup: always reap mpv even if closing stdin fails (e.g. BrokenPipeError
        # when mpv exited early), and do not mask an exception from the try block.
        if mpv_process.stdin:
            with contextlib.suppress(OSError):
                mpv_process.stdin.close()
        mpv_process.wait()

    return b"".join(chunks)
