"""Audio streaming utility."""

import contextlib
import shutil
import subprocess
from collections.abc import Iterable

from fishaudio.exceptions import DependencyError

# How long a stopped player gets to exit after SIGTERM before it is killed.
_STOP_GRACE_SECONDS = 1.0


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
        Complete audio bytes, once mpv has exited at the end of playback

    If the loop is interrupted (Ctrl-C, an error from ``audio_stream``, or mpv
    exiting early), playback stops at once: mpv is terminated, killed if it
    has not exited within a second, and the original exception is raised.

    Raises:
        DependencyError: If mpv is not installed
        subprocess.CalledProcessError: If mpv exits with a nonzero status after
            all the audio was sent to it (it cannot decode it, or finds no
            audio device, say). The error's ``output`` is the complete audio
            bytes.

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

    # Launch mpv process. keep-open and idle are turned off here because a
    # user config that sets them keeps mpv running after the input ends, and
    # then playback never finishes.
    mpv_process = subprocess.Popen(
        [
            "mpv",
            "--no-cache",
            "--no-terminal",
            "--keep-open=no",
            "--idle=no",
            "--",
            "fd://0",
        ],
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

        # The input is complete: let mpv play what it has to the end.
        if mpv_process.stdin:
            with contextlib.suppress(OSError):
                mpv_process.stdin.close()
        returncode = mpv_process.wait()
    except BaseException:
        # Ctrl-C, an error from the source, a broken pipe: stop playback now
        # instead of waiting for mpv to play everything it already received.
        with contextlib.suppress(BaseException):
            _stop_player(mpv_process)
        raise

    audio = b"".join(chunks)
    if returncode:
        # The audio is complete, only its playback failed: hand it over.
        raise subprocess.CalledProcessError(returncode, mpv_process.args, output=audio)
    return audio


def _stop_player(process: subprocess.Popen[bytes]) -> None:
    """Stop the player now, reap it and close its stdin, without raising.

    This runs while another exception propagates, so nothing here may replace
    it: an interruption during cleanup (a second Ctrl-C, say) only cuts the
    grace period short. On Windows terminate() and kill() are the same call.
    """
    with contextlib.suppress(BaseException):
        process.terminate()
        process.wait(timeout=_STOP_GRACE_SECONDS)

    # The player ignored SIGTERM or the wait was interrupted. SIGKILL cannot
    # be ignored, so this wait is short; it reaps the process (no zombie).
    # Retry a few times in case another interruption lands here too. Each wait
    # is bounded, so cleanup cannot hang even if an interruption has left
    # Popen's internal wait lock held.
    for _ in range(5):
        with contextlib.suppress(BaseException):
            if process.poll() is None:
                process.kill()
                process.wait(timeout=_STOP_GRACE_SECONDS)
        if process.returncode is not None:
            break

    # Close stdin last and without flushing: data left in its buffer by an
    # interrupted write is dropped instead of being written into a pipe that
    # nobody may be reading (a process the player started can still hold it).
    # Closing the raw file first makes the buffered close skip its flush.
    if process.stdin:
        with contextlib.suppress(BaseException):
            getattr(process.stdin, "raw", process.stdin).close()
        with contextlib.suppress(BaseException):
            process.stdin.close()
