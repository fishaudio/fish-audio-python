"""A credential in a response (signed URL, token, secret) is masked when the
model is printed or logged, and kept for the caller."""

import copy
import json
import logging
import pickle

from fishaudio.core.models import HIDDEN
from fishaudio.types.agents import (
    AgentBackgroundSoundPreview,
    AgentSessionListenToken,
    AgentSessionRecording,
    AgentSessionToken,
    AgentToolSigningSecret,
)

URL = "https://r2.test/a.ogg?X-Amz-Signature=secret1"


def test_a_signed_url_is_masked_when_printed_and_kept_for_the_caller(caplog):
    body = {"url": URL, "expires_at": "2026-01-01T00:10:00Z"}
    preview = AgentBackgroundSoundPreview.model_validate(body)

    for text in (repr(preview), str(preview), f"{preview}", f"{preview!r}"):
        assert "secret1" not in text
        assert f"url='{HIDDEN}'" in text
        assert "2026-01-01T00:10:00Z" in text
    with caplog.at_level(logging.INFO):
        logging.getLogger("app").info("preview %s %r", preview, preview)
    assert "secret1" not in caplog.text

    assert preview.url == URL
    assert preview.to_dict() == body
    assert preview.model_dump() == body
    assert json.loads(preview.model_dump_json()) == body
    assert copy.deepcopy(preview).url == URL
    assert pickle.loads(pickle.dumps(preview)).url == URL


def test_credentials_deep_in_a_response_are_masked():
    track = {"role": "agent", "status": "complete"}
    recording = AgentSessionRecording.model_validate(
        {
            "session_id": "s",
            "status": "complete",
            "tracks": [{**track, "url": URL}, {**track, "url": None}],
            "transfers": [
                {
                    "transfer_id": "t",
                    "status": "complete",
                    "tracks": [{**track, "url": URL}],
                }
            ],
        }
    )
    text = repr(recording)
    assert "secret1" not in text
    assert text.count(HIDDEN) == 2
    assert "url=None" in text
    assert recording.transfers[0].tracks[0].url == URL  # ty: ignore[not-subscriptable]


def test_tokens_and_secrets_are_masked_and_the_rest_is_shown():
    session = AgentSessionToken.model_validate(
        {
            "session_id": "s",
            "expires_at": "x",
            "max_duration_seconds": 60,
            "transport": "livekit",
            "livekit_url": "wss://lk.test",
            "token": "eyJ.secret2",
            "new_field": 1,
        }
    )
    secret = AgentToolSigningSecret.model_validate({"secret": "whsec_secret3"})

    assert "secret2" not in repr(session)
    assert "livekit_url='wss://lk.test'" in repr(session)
    assert "new_field=1" in repr(session)
    assert "secret3" not in repr(secret)
    assert (session.token, secret.secret) == ("eyJ.secret2", "whsec_secret3")


def test_a_listen_token_is_masked():
    listen = AgentSessionListenToken.model_validate(
        {
            "session_id": "s",
            "expires_at": "x",
            "transport": "livekit",
            "livekit_url": "wss://lk.test",
            "token": "eyJ.secret4",
        }
    )

    for text in (repr(listen), str(listen)):
        assert "secret4" not in text
        assert f"token='{HIDDEN}'" in text
        assert "livekit_url='wss://lk.test'" in text
    assert listen.token == "eyJ.secret4"
