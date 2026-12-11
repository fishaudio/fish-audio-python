"""A credential in a response (signed URL, token, secret, header values) is masked when the
model is printed or logged, and kept for the caller."""

import copy
import json
import logging
import pickle

from fishaudio.core.models import HIDDEN
from fishaudio.types.agents import (
    AgentBackgroundSoundPreview,
    AgentLLMCustomConfigRedacted,
    AgentSessionListenToken,
    AgentSessionRecording,
    AgentSessionToken,
    AgentToolSigningSecret,
    AgentToolTestResult,
    ToolHeader,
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


def test_header_values_are_masked_and_their_names_shown(caplog):
    llm = AgentLLMCustomConfigRedacted.model_validate(
        {
            "base_url": "https://llm.test/v1",
            "model": "m",
            "api_key": None,
            "headers": {"x-vercel-protection-bypass": "bypass-secret5"},
        }
    )
    header = ToolHeader.model_validate(
        {"name": "x-tenant", "kind": "custom", "value": "tenant-secret6"}
    )
    written_only = ToolHeader.model_validate(
        {"name": "Authorization", "kind": "authorization_bearer", "has_secret": True}
    )
    result = AgentToolTestResult.model_validate(
        {
            "status_code": 200,
            "latency_ms": 5,
            "response_headers": {"set-cookie": "sid=secret7"},
        }
    )

    for model in (llm, header, result):
        for text in (repr(model), str(model)):
            assert "secret" not in text.replace("has_secret", "")
    assert f"headers={{'x-vercel-protection-bypass': '{HIDDEN}'}}" in repr(llm)
    assert f"value='{HIDDEN}'" in repr(header)
    assert "name='x-tenant'" in repr(header)
    assert "value=None" in repr(written_only)
    assert f"response_headers={{'set-cookie': '{HIDDEN}'}}" in repr(result)
    with caplog.at_level(logging.INFO):
        logging.getLogger("app").info("%s %r %s", llm, header, result)
    assert "secret5" not in caplog.text and "secret7" not in caplog.text

    assert llm.headers == {"x-vercel-protection-bypass": "bypass-secret5"}
    assert header.value == "tenant-secret6"
    assert result.response_headers == {"set-cookie": "sid=secret7"}
    assert llm.to_dict()["headers"] == {"x-vercel-protection-bypass": "bypass-secret5"}
    assert json.loads(result.model_dump_json())["response_headers"] == {
        "set-cookie": "sid=secret7"
    }


def test_a_token_sent_as_an_object_is_hidden_whole():
    session = AgentSessionListenToken.model_validate(
        {
            "session_id": "s",
            "expires_at": "x",
            "livekit_url": "wss://lk.test",
            "token": {"secret9": 1},
        }
    )

    assert "secret9" not in repr(session)
    assert f"token='{HIDDEN}'" in repr(session)
