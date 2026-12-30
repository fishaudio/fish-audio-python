"""Audio streaming utility."""

import contextlib
import errno
import shutil
import subprocess
import sys
import warnings
from collections.abc import Iterable

from fishaudio.exceptions import (
    DependencyError,
    PlaybackError,
    _also_catchable_as,
)
from fishaudio.types.shared import _stacklevel_outside_package

# How long a stopped player gets to exit after SIGTERM before it is killed.
_STOP_GRACE_SECONDS = 1.0

_AUDIO_KEPT = "The complete audio is in this error's `audio`."


def _is_installed(command: str) -> bool:
    """Check if a command is available in PATH."""
    return shutil.which(command) is not None


def _playback_error(message: str, cause: OSError, audio: bytes) -> PlaybackError:
    """The error for a failed start of mpv or a failed write to it.

    COMPAT(1.9): stream() used to raise ``cause`` itself, so the error is also
    of its class and has its ``errno``: ``except OSError as e`` followed by
    ``if e.errno != errno.EPIPE: raise`` keeps working.
    """
    failure = _also_catchable_as(PlaybackError(message, audio=audio), cause)
    if isinstance(failure, OSError):
        failure.errno = cause.errno
    return failure


def _warn_still_receiving(what: str) -> None:
    """Say now that nothing plays: the error follows only when the source ends.

    If the warning itself raises (an "error" filter, a closed sys.stderr), it is
    dropped, so that PlaybackError still comes with the audio.
    """
    with contextlib.suppress(Exception):
        warnings.warn(
            f"mpv {what}; still receiving the audio. PlaybackError follows when"
            " the stream ends.",
            UserWarning,
            stacklevel=_stacklevel_outside_package(),
        )


def stream(audio_stream: Iterable[bytes]) -> bytes:
    """
    Stream audio in real-time while playing it with mpv.

    This function plays the audio as it's being generated and
    simultaneously captures it to return the complete audio buffer.

    If the loop is interrupted (Ctrl-C or an error from ``audio_stream``),
    playback stops at once: mpv is terminated, killed if it has not exited
    within a second, and the original exception is raised.

    The complete audio is always handed over: returned after playback, or in
    ``PlaybackError.audio`` if mpv fails. If mpv cannot be
    started, or has stopped when the next audio is sent to it, a ``UserWarning``
    says so, and the error is raised once ``audio_stream`` has ended.

    Args:
        audio_stream: Audio byte chunks, such as ``client.tts.stream(...)``

    Returns:
        Complete audio bytes, once mpv has exited at the end of playback

    Raises:
        DependencyError: If mpv is not installed
        PlaybackError: If mpv cannot be started, exits before it was sent all
            the audio, or exits with a nonzero status after that (it cannot
            decode the audio, or finds no audio device, say). ``audio`` has
            the complete audio. An exit status is ignored when there was no
            audio to play.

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

        Keep the audio when mpv is installed but fails:

        ```python
        from fishaudio import FishAudio, PlaybackError, stream

        client = FishAudio(api_key="...")

        with client.tts.stream(text="Hello world") as audio_stream:
            try:
                audio = stream(audio_stream)
            except PlaybackError as e:
                print(e)
                audio = e.audio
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
    try:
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
    except (TimeoutError, InterruptedError):
        # The caller's, from a signal handler (a deadline, say): starting a
        # program does not fail with ETIMEDOUT, and Python retries EINTR itself.
        raise
    except OSError as error:
        _warn_still_receiving("could not be started")
        raise _playback_error(
            f"mpv could not be started: {error}. {_AUDIO_KEPT}",
            error,
            b"".join(chunk for chunk in audio_stream if chunk),
        ) from error

    # Stream chunks to mpv while accumulating
    chunks: list[bytes] = []
    try:
        chunks_left = iter(audio_stream)
        for chunk in chunks_left:
            if chunk and mpv_process.stdin:
                chunks.append(chunk)
                try:
                    mpv_process.stdin.write(chunk)
                    mpv_process.stdin.flush()
                except OSError as error:
                    # Any other error is the caller's (a TimeoutError from a
                    # signal handler, say). On Windows, writing to a pipe that
                    # the child has closed fails with EINVAL, which CPython's
                    # own communicate() ignores for the same reason:
                    # https://bugs.python.org/issue19612
                    if not isinstance(error, BrokenPipeError) and not (
                        sys.platform == "win32" and error.errno == errno.EINVAL
                    ):
                        raise
                    _warn_still_receiving("stopped")
                    # mpv closes its end by exiting. If it does not, stop it
                    # here: _stop_player() would swallow a Ctrl-C.
                    try:
                        status = mpv_process.wait(timeout=_STOP_GRACE_SECONDS)
                        reason = f" (exit status {status})"
                    except subprocess.TimeoutExpired:
                        mpv_process.kill()
                        mpv_process.wait()
                        reason = ""
                    chunks.extend(rest for rest in chunks_left if rest)
                    raise _playback_error(
                        f"mpv stopped taking audio before the end{reason}."
                        f" {_AUDIO_KEPT}",
                        error,
                        b"".join(chunks),
                    ) from error

        # The input is complete: let mpv play what it has to the end.
        if mpv_process.stdin:
            with contextlib.suppress(OSError):
                mpv_process.stdin.close()
        returncode = mpv_process.wait()
    except BaseException:
        # Ctrl-C, an error from the source, mpv gone early: stop playback now
        # instead of waiting for mpv to play everything it already received.
        with contextlib.suppress(BaseException):
            _stop_player(mpv_process)
        raise

    audio = b"".join(chunks)
    # Without any audio there was nothing to play, whatever mpv says about it.
    if returncode and audio:
        raise PlaybackError(
            f"mpv failed to play the audio (exit status {returncode}). {_AUDIO_KEPT}",
            audio=audio,
        ) from subprocess.CalledProcessError(returncode, mpv_process.args)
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
