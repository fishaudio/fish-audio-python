"""Audio playback utility."""

import io
import shutil
import subprocess
from collections.abc import Iterable
from typing import Union

from fishaudio.exceptions import DependencyError


def _is_installed(command: str) -> bool:
    """Check if a command is available in PATH."""
    return shutil.which(command) is not None


def play(
    audio: Union[bytes, Iterable[bytes]],
    notebook: bool = False,
    use_ffmpeg: bool = True,
) -> None:
    """
    Play audio using various playback methods.

    Args:
        audio: Audio bytes or iterable of bytes
        notebook: Use Jupyter notebook playback (IPython.display.Audio).
            ``use_ffmpeg`` is then ignored: neither ffplay nor sounddevice
            is used.
        use_ffmpeg: Outside notebook mode, play with ffplay (the default). If ffplay is not
            installed, DependencyError is raised; there is no fallback.
            Playback falls back to sounddevice only when ffplay exits with a
            non-zero status (an ffplay that reports a problem but exits with
            0 counts as played). False plays with sounddevice (the
            ``[utils]`` extra).

    ``notebook`` and ``use_ffmpeg`` can also be given by position, in this
    order, as in the ``play`` of the ElevenLabs Python SDK:
    ``play(audio, False, False)``.

    Raises:
        DependencyError: If IPython is not installed (``notebook=True``, which
            is checked first), if ffplay is not installed (``use_ffmpeg=True``), or
            sounddevice or soundfile cannot be imported when sounddevice is used.
            Any ImportError from importing them (a missing package, or
            a missing native binding) is raised as DependencyError, with the
            original error chained to it. Other errors from importing them
            (an OSError for a missing PortAudio library, say) are raised as
            they are.

    Examples:
        ```python
        from fishaudio import FishAudio, play

        client = FishAudio(api_key="...")
        audio = client.tts.convert(text="Hello world")

        # Play directly
        play(audio)

        # In Jupyter notebook
        play(audio, notebook=True)

        # Play with sounddevice instead of ffplay
        play(audio, use_ffmpeg=False)
        ```
    """
    # Consolidate iterator to bytes
    if not isinstance(audio, bytes):
        audio = b"".join(audio)

    # Notebook mode
    if notebook:
        try:
            from IPython.display import Audio, display  # ty: ignore[import-not-found]

            display(Audio(audio, rate=44100, autoplay=True))
            return
        except ImportError:
            raise DependencyError("IPython", "pip install ipython")

    # FFmpeg mode (default)
    if use_ffmpeg:
        if not _is_installed("ffplay"):
            raise DependencyError(
                "ffplay",
                "brew install ffmpeg  # macOS\n"
                "sudo apt install ffmpeg  # Linux\n"
                "https://ffmpeg.org/download.html  # Windows",
            )

        try:
            subprocess.run(
                ["ffplay", "-autoexit", "-", "-nodisp"],
                input=audio,
                capture_output=True,
                check=True,
            )
            return
        except subprocess.CalledProcessError:
            # Fall through to sounddevice if ffplay fails
            pass

    # Sounddevice fallback
    try:
        import sounddevice as sd
        import soundfile as sf
    except ImportError:
        raise DependencyError(
            "sounddevice and soundfile",
            "pip install 'fish-audio-sdk[utils]'  # or\npip install sounddevice soundfile",
        )

    # Load and play audio
    data, samplerate = sf.read(io.BytesIO(audio))
    sd.play(data, samplerate)
    sd.wait()  # Wait until playback finishes
