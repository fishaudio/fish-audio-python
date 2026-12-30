"""Tests for utility functions."""

import importlib
import signal
import subprocess
import sys
import threading
import time
from unittest.mock import Mock, patch

import pytest

from fishaudio.exceptions import DependencyError
from fishaudio.utils import play, save, stream

# fishaudio.utils re-exports the functions, which shadows the module names, so
# reach the modules explicitly to reach their private helpers.
play_module = importlib.import_module("fishaudio.utils.play")
stream_module = importlib.import_module("fishaudio.utils.stream")


class TestSave:
    """Test save() function."""

    def test_save_bytes(self, tmp_path):
        """Test saving bytes to file."""
        audio = b"fake audio data"
        output_file = tmp_path / "output.mp3"

        save(audio, str(output_file))

        assert output_file.read_bytes() == audio

    def test_save_iterator(self, tmp_path):
        """Test saving iterator to file."""
        audio = iter([b"chunk1", b"chunk2", b"chunk3"])
        output_file = tmp_path / "output.mp3"

        save(audio, str(output_file))

        # Should consolidate chunks
        assert output_file.read_bytes() == b"chunk1chunk2chunk3"


class TestPlay:
    """Test play() function."""

    @patch("subprocess.run")
    @patch("shutil.which", return_value="/usr/bin/ffplay")
    def test_play_with_ffmpeg(self, _mock_which, mock_run):
        """Test playing audio with ffplay."""
        mock_run.return_value = Mock(returncode=0)

        play(b"fake audio", use_ffmpeg=True)

        mock_run.assert_called_once_with(
            ["ffplay", "-autoexit", "-", "-nodisp"],
            input=b"fake audio",
            capture_output=True,
            check=True,
        )

    def test_play_ffmpeg_not_installed(self):
        """Test error when ffplay not installed."""
        with patch("shutil.which", return_value=None):
            with pytest.raises(DependencyError) as exc_info:
                play(b"audio", use_ffmpeg=True)

            assert "ffplay" in str(exc_info.value)

    def test_play_sounddevice_mode(self):
        """Test using sounddevice for playback."""
        mock_sd = Mock()
        mock_sf = Mock()
        mock_sf.read.return_value = ([0.1, 0.2], 44100)

        with patch.dict("sys.modules", {"sounddevice": mock_sd, "soundfile": mock_sf}):
            play(b"audio", use_ffmpeg=False)

            mock_sf.read.assert_called_once()
            mock_sd.play.assert_called_once()
            mock_sd.wait.assert_called_once()

    def test_play_sounddevice_not_installed(self):
        """Test error when sounddevice not installed."""
        with patch.dict("sys.modules", {"sounddevice": None, "soundfile": None}):
            with pytest.raises(DependencyError) as exc_info:
                play(b"audio", use_ffmpeg=False)

            message = str(exc_info.value)
            assert "sounddevice" in message
            assert "fish-audio-sdk[utils]" in message
            # `fishaudio` on PyPI is an unrelated package; the hint must not name it.
            assert "fishaudio[utils]" not in message

    def test_play_notebook_not_installed(self):
        """Test error when IPython not available."""
        # Temporarily modify sys.modules to simulate missing IPython
        import sys

        original_modules = sys.modules.copy()
        try:
            # Remove IPython from modules if present
            sys.modules.pop("IPython", None)
            sys.modules.pop("IPython.display", None)

            with patch.dict("sys.modules", {"IPython": None, "IPython.display": None}):
                with pytest.raises(DependencyError) as exc_info:
                    play(b"audio", notebook=True)

                assert "IPython" in str(exc_info.value)
        finally:
            # Restore original modules
            sys.modules.update(original_modules)


class TestStream:
    """Test stream() function."""

    @patch("subprocess.Popen")
    @patch("shutil.which", return_value="/usr/bin/mpv")
    def test_stream_audio(self, mock_which, mock_popen):
        """Test streaming audio with mpv."""
        # Mock mpv process
        mock_process = Mock()
        mock_process.stdin = Mock()
        mock_process.wait.return_value = 0
        mock_popen.return_value = mock_process

        # Stream chunks
        audio_chunks = iter([b"chunk1", b"chunk2", b"chunk3"])
        result = stream(audio_chunks)

        # Should launch mpv
        mock_popen.assert_called_once()
        call_args = mock_popen.call_args
        assert "mpv" in call_args[0][0][0]

        # Should write chunks
        assert mock_process.stdin.write.call_count == 3

        # Should return complete audio
        assert result == b"chunk1chunk2chunk3"

        # Should cleanup
        mock_process.stdin.close.assert_called_once()
        mock_process.wait.assert_called_once()

    def test_stream_mpv_not_installed(self):
        """Test error when mpv not installed."""
        with patch("shutil.which", return_value=None):
            with pytest.raises(DependencyError) as exc_info:
                stream(iter([b"audio"]))

            assert "mpv" in str(exc_info.value)

    @patch("subprocess.Popen")
    @patch("shutil.which", return_value="/usr/bin/mpv")
    def test_stream_reaps_mpv_and_preserves_error_when_stdin_close_raises(
        self, _mock_which, mock_popen
    ):
        """Closing a broken mpv pipe must still wait() and not mask the stream error."""
        mock_process = Mock()
        mock_process.stdin = Mock()
        mock_process.stdin.close.side_effect = BrokenPipeError("mpv exited early")
        mock_popen.return_value = mock_process

        def failing_stream():
            yield b"chunk1"
            raise RuntimeError("upstream stream interrupted")

        with pytest.raises(RuntimeError, match="upstream stream interrupted"):
            stream(failing_stream())

        mock_process.stdin.close.assert_called_once()
        mock_process.wait.assert_called_once()

    @patch("subprocess.Popen")
    @patch("shutil.which", return_value="/usr/bin/mpv")
    def test_stream_reaps_mpv_when_write_and_close_both_raise_broken_pipe(
        self, _mock_which, mock_popen
    ):
        """When mpv exits mid-stream, wait() is still called to reap the process."""
        mock_process = Mock()
        mock_process.stdin = Mock()
        mock_process.stdin.write.side_effect = BrokenPipeError("pipe closed")
        mock_process.stdin.close.side_effect = BrokenPipeError("pipe closed")
        mock_popen.return_value = mock_process

        with pytest.raises(BrokenPipeError, match="pipe closed"):
            stream(iter([b"chunk1"]))

        mock_process.stdin.close.assert_called_once()
        mock_process.wait.assert_called_once()

    @patch("shutil.which", return_value="/usr/bin/mpv")
    def test_stream_reaps_a_real_player_that_exits_early(self, _mock_which):
        """A real child that exits without reading: the pipe breaks, and it is reaped.

        Small chunks stay in the pipe's write buffer when flushing fails, so
        closing stdin raises BrokenPipeError again. Without the fix that skipped
        wait() and left the child a zombie.
        """
        started = []
        real_popen = subprocess.Popen

        def popen_exiting_child(_args, **kwargs):
            process = real_popen([sys.executable, "-c", "pass"], **kwargs)
            started.append(process)
            return process

        def chunks():
            for _ in range(1000):
                time.sleep(0.01)
                yield b"x" * 100

        popen = patch("subprocess.Popen", side_effect=popen_exiting_child)
        with popen, pytest.raises(BrokenPipeError):
            stream(chunks())

        assert started[0].returncode == 0


# Stand-ins for mpv. Each reports "ready" on stdout once it is set up, so a
# test never races the child's startup.
_PLAYS_THEN_EXITS = (
    "import sys, time\n"
    "print('ready', flush=True)\n"
    "data = sys.stdin.buffer.read()\n"
    "time.sleep(0.3)\n"
    "sys.exit(0 if len(data) == 3000 else 1)\n"
)
_KEEPS_PLAYING = (
    "import sys, time\n"
    "print('ready', flush=True)\n"
    "sys.stdin.buffer.read()\n"
    "time.sleep(60)\n"
)
_IGNORES_SIGTERM = (
    "import signal, sys, time\n"
    "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
    "print('ready', flush=True)\n"
    "sys.stdin.buffer.read()\n"
    "time.sleep(60)\n"
)
_NEVER_READS = "import time\nprint('ready', flush=True)\ntime.sleep(60)\n"
_EXITS_AT_ONCE = "print('ready', flush=True)\n"
# Starts a helper that inherits stdin and never reads it. The helper notices
# the player's death (its own pipe from the player closes) and then lingers
# 3 s more, holding the stdin pipe open after the player is gone.
_STARTS_A_HELPER = (
    "import os, subprocess, sys, time\n"
    "r, w = os.pipe()\n"
    "subprocess.Popen([sys.executable, '-c',"
    " 'import os, sys, time; os.read(int(sys.argv[1]), 1); time.sleep(3)', str(r)],"
    " stdin=sys.stdin, stdout=subprocess.DEVNULL, pass_fds=(r,))\n"
    "os.close(r)\n"
    "print('ready', flush=True)\n"
    "time.sleep(60)\n"
)

# The grace period is 1 s; leave room for slow CI machines.
_PROMPT = 5.0

posix_only = pytest.mark.skipif(
    sys.platform == "win32", reason="needs SIGTERM and pthread_kill"
)


@pytest.fixture
def fake_mpv():
    """Patch Popen so stream() starts a real Python child running ``code``."""
    started: list[subprocess.Popen] = []
    real_popen = subprocess.Popen

    def install(code: str):
        def popen(args, **kwargs):
            # The options that stop a user config from keeping mpv open.
            assert "--keep-open=no" in args
            assert "--idle=no" in args
            kwargs["stdout"] = subprocess.PIPE
            process = real_popen([sys.executable, "-c", code], **kwargs)
            started.append(process)
            return process

        return patch("subprocess.Popen", side_effect=popen)

    def wait_ready() -> subprocess.Popen:
        process = started[0]
        assert process.stdout is not None
        # strip(): a Windows child writes "\r\n" to its binary stdout pipe.
        assert process.stdout.readline().strip() == b"ready"
        return process

    install.started = started
    install.wait_ready = wait_ready
    yield install
    for process in started:
        if process.poll() is None:
            process.kill()
            process.wait()
        if process.stdout:
            process.stdout.close()


def _ctrl_c_after(seconds: float) -> threading.Timer:
    """Deliver SIGINT to the main thread later, as a Ctrl-C would."""
    main = threading.main_thread().ident
    assert main is not None
    timer = threading.Timer(seconds, signal.pthread_kill, (main, signal.SIGINT))
    timer.start()
    return timer


@patch("shutil.which", return_value="/usr/bin/mpv")
class TestStreamStopsPlayer:
    """stream() plays to the end on success and stops the player on any error."""

    def test_normal_end_waits_for_the_player_to_finish(self, _which, fake_mpv):
        def chunks():
            fake_mpv.wait_ready()
            for _ in range(3):
                yield b"x" * 1000

        start = time.monotonic()
        with fake_mpv(_PLAYS_THEN_EXITS):
            result = stream(chunks())

        assert result == b"x" * 3000
        # Waited for the child to exit on its own after EOF, with all the bytes.
        assert fake_mpv.started[0].returncode == 0
        assert time.monotonic() - start >= 0.3

    def test_player_failure_after_reading_all_audio_is_reported(self, _which, fake_mpv):
        # A decoder may reject the audio only at EOF, with no broken pipe.
        code = "import sys; sys.stdin.buffer.read(); sys.exit(2)"
        with fake_mpv(code), pytest.raises(subprocess.CalledProcessError) as exc_info:
            stream([b"invalid ", b"audio"])

        assert exc_info.value.returncode == fake_mpv.started[0].returncode == 2
        # Only the playback failed: the caller still gets the audio.
        assert exc_info.value.output == b"invalid audio"

    @pytest.mark.parametrize(
        "error", [RuntimeError("source failed"), KeyboardInterrupt("ctrl-c")]
    )
    def test_error_from_source_stops_the_player(self, _which, fake_mpv, error):
        def chunks():
            fake_mpv.wait_ready()
            yield b"x" * 100
            raise error

        start = time.monotonic()
        with fake_mpv(_KEEPS_PLAYING), pytest.raises(type(error)) as exc_info:
            stream(chunks())

        assert time.monotonic() - start < _PROMPT
        assert exc_info.value is error
        assert exc_info.value.__context__ is None
        # Reaped: returncode is set only once wait() has collected the child.
        assert fake_mpv.started[0].returncode is not None

    @posix_only
    def test_player_that_ignores_sigterm_is_killed(self, _which, fake_mpv):
        def chunks():
            fake_mpv.wait_ready()
            yield b"x" * 100
            raise RuntimeError("source failed")

        start = time.monotonic()
        with fake_mpv(_IGNORES_SIGTERM), pytest.raises(RuntimeError, match="source"):
            stream(chunks())

        assert time.monotonic() - start < _PROMPT
        assert fake_mpv.started[0].returncode == -signal.SIGKILL

    @posix_only
    def test_ctrl_c_while_waiting_for_the_end_stops_the_player(self, _which, fake_mpv):
        timers = []

        def chunks():
            fake_mpv.wait_ready()
            yield b"x" * 100
            # Runs when stream() asks for the next chunk, just before it
            # closes stdin and waits for the player.
            timers.append(_ctrl_c_after(0.3))

        start = time.monotonic()
        with fake_mpv(_KEEPS_PLAYING), pytest.raises(KeyboardInterrupt):
            try:
                stream(chunks())
            finally:
                timers[0].join()

        assert time.monotonic() - start < _PROMPT
        assert fake_mpv.started[0].returncode == -signal.SIGTERM

    @posix_only
    def test_ctrl_c_while_blocked_on_a_full_pipe_stops_the_player(
        self, _which, fake_mpv
    ):
        """Ctrl-C while a write is blocked because the player reads nothing."""

        timers = []

        def chunks():
            fake_mpv.wait_ready()
            # Armed once the player is up; the first writes fill the pipe.
            timers.append(_ctrl_c_after(0.3))
            while True:
                yield b"x" * 1_000_000

        start = time.monotonic()
        with fake_mpv(_NEVER_READS), pytest.raises(KeyboardInterrupt):
            try:
                stream(chunks())
            finally:
                timers[0].join()

        assert time.monotonic() - start < _PROMPT
        assert fake_mpv.started[0].returncode == -signal.SIGTERM

    @posix_only
    def test_ctrl_c_does_not_block_on_a_pipe_a_helper_still_holds(
        self, _which, fake_mpv
    ):
        """Data left in stdin's buffer is dropped, not flushed.

        Here the player started a helper that inherited its stdin and never
        reads it, so the pipe stays open after the player is gone. Flushing
        the buffer on close would block until the helper exits.
        """

        timers = []

        def chunks():
            fake_mpv.wait_ready()
            # Armed once the player is up; the first writes fill the pipe.
            timers.append(_ctrl_c_after(0.3))
            while True:
                # Small chunks stay in stdin's buffer when the write is cut off.
                yield b"x" * 512

        start = time.monotonic()
        with fake_mpv(_STARTS_A_HELPER), pytest.raises(KeyboardInterrupt):
            try:
                stream(chunks())
            finally:
                timers[0].join()

        # Flushing into the held pipe would have blocked until the helper left.
        assert time.monotonic() - start < 2.0
        assert fake_mpv.started[0].returncode == -signal.SIGTERM

    @posix_only
    def test_second_ctrl_c_during_cleanup_keeps_the_original_error(
        self, _which, fake_mpv, monkeypatch
    ):
        """A second Ctrl-C only skips the grace period; it does not replace the error."""
        # A long grace period, so ending well before it shows the Ctrl-C cut it.
        monkeypatch.setattr(stream_module, "_STOP_GRACE_SECONDS", 10.0)
        timers = []
        raised_at = []

        def chunks():
            fake_mpv.wait_ready()
            yield b"x" * 100
            timers.append(_ctrl_c_after(0.3))
            raised_at.append(time.monotonic())
            raise RuntimeError("source failed")

        with fake_mpv(_IGNORES_SIGTERM), pytest.raises(RuntimeError) as exc_info:
            try:
                stream(chunks())
            finally:
                timers[0].join()

        assert time.monotonic() - raised_at[0] < _PROMPT
        assert str(exc_info.value) == "source failed"
        assert fake_mpv.started[0].returncode == -signal.SIGKILL

    @posix_only
    def test_exception_from_a_signal_handler_during_cleanup_keeps_the_error(
        self, _which, fake_mpv
    ):
        """Any exception raised during cleanup is dropped, not only Ctrl-C."""

        def leave(_signum, _frame):
            raise SystemExit("from a signal handler")

        def chunks():
            fake_mpv.wait_ready()
            yield b"x" * 100
            signal.setitimer(signal.ITIMER_REAL, 0.3)
            raise RuntimeError("source failed")

        previous = signal.signal(signal.SIGALRM, leave)
        try:
            with (
                fake_mpv(_IGNORES_SIGTERM),
                pytest.raises(RuntimeError, match="source failed"),
            ):
                stream(chunks())
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, previous)

        assert fake_mpv.started[0].returncode == -signal.SIGKILL

    def test_player_already_dead_is_reaped_and_error_kept(self, _which, fake_mpv):
        def chunks():
            process = fake_mpv.wait_ready()
            assert process.stdout is not None
            # End of the child's stdout: it has exited but is not reaped yet.
            assert process.stdout.read() == b""
            yield b""  # skipped by stream(); nothing is written to the dead child
            raise RuntimeError("source failed")

        with fake_mpv(_EXITS_AT_ONCE), pytest.raises(RuntimeError, match="source"):
            stream(chunks())

        assert fake_mpv.started[0].returncode == 0

    @patch("subprocess.Popen")
    def test_no_stdin_still_stops_the_player(self, mock_popen, _which):
        process = Mock(stdin=None)
        process.wait.side_effect = [subprocess.TimeoutExpired("mpv", 1.0), 0]
        process.poll.return_value = None
        mock_popen.return_value = process

        def chunks():
            yield b"x"
            raise RuntimeError("source failed")

        with pytest.raises(RuntimeError, match="source failed"):
            stream(chunks())

        process.terminate.assert_called_once()
        process.kill.assert_called_once()


class TestIsInstalled:
    """Test the PATH lookup behind play() and stream()."""

    @pytest.mark.parametrize("module", [play_module, stream_module])
    def test_missing_command_returns_false(self, module):
        """A missing binary is reported as absent, not raised."""
        assert module._is_installed("fishaudio-definitely-not-a-real-binary") is False

    @pytest.mark.parametrize("module", [play_module, stream_module])
    @patch("subprocess.run", side_effect=AssertionError("must not shell out"))
    @patch("shutil.which", return_value=None)
    def test_uses_shutil_not_a_which_subprocess(self, mock_which, _mock_run, module):
        """The lookup must not shell out.

        Shelling out to ``which`` raises FileNotFoundError on Windows, where no
        such binary exists. That escapes the handler, so play() and stream()
        died with WinError 2 instead of raising DependencyError, on the very
        platform whose install instructions those errors document.
        """
        assert module._is_installed("mpv") is False
        mock_which.assert_called_once_with("mpv")

    @pytest.mark.parametrize(
        ("module", "command"), [(play_module, "ffplay"), (stream_module, "mpv")]
    )
    @patch(
        "subprocess.run",
        side_effect=FileNotFoundError(2, "The system cannot find the file specified"),
    )
    @patch("shutil.which", return_value=None)
    def test_windows_without_which_still_raises_dependency_error(
        self, _mock_which, _mock_run, module, command
    ):
        """Simulate Windows: no `which` binary on PATH, and the tool absent."""
        with pytest.raises(DependencyError) as exc_info:
            if module is play_module:
                play(b"audio", use_ffmpeg=True)
            else:
                stream(iter([b"audio"]))

        assert command in str(exc_info.value)
