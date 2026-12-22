"""Importing the legacy ``fish_audio_sdk`` package warns and points to
``fishaudio``; importing ``fishaudio`` does not warn."""

import subprocess
import sys

import pytest

MESSAGE = (
    "fish_audio_sdk is deprecated: use the fishaudio package, which the same "
    "fish-audio-sdk install provides (from fishaudio import FishAudio). "
    "Migration guide: https://docs.fish.audio/archive/python-sdk-legacy/migration-guide"
)


def _stderr_of(tmp_path, code: str) -> str:
    """Run ``code`` as a script under Python's default warning filters."""
    script = tmp_path / "app.py"
    script.write_text(code)
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        text=True,
        check=True,
        env={"PYTHONWARNINGS": ""},
    )
    return done.stderr


@pytest.mark.skipif(sys.version_info < (3, 10), reason="needs 3.10")
def test_legacy_import_warns_once_at_the_callers_line(tmp_path):
    stderr = _stderr_of(
        tmp_path, "import fish_audio_sdk\nfrom fish_audio_sdk import Session\n"
    )

    assert stderr.count(f"FutureWarning: {MESSAGE}") == 1
    assert f"{tmp_path / 'app.py'}:1: FutureWarning" in stderr


def test_new_package_import_does_not_warn(tmp_path):
    assert _stderr_of(tmp_path, "import fishaudio\nimport fishaudio.types\n") == ""
