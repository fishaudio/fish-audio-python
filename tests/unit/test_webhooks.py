"""The verifier against the vectors shared with fish-audio-typescript."""

import hashlib
import json
import time
from pathlib import Path

import pytest

from fishaudio import webhooks

VECTORS = Path(__file__).with_name("webhook_vectors.json")
# tests/webhook-vectors.test.ts in fish-audio-typescript pins the same value.
# Change the file and the value in both repositories.
VECTORS_SHA256 = "174122ea5bab8103165caf06015a816b324c14588a373e94882f6c867b22f85c"

ERRORS = {
    "signature": webhooks.WebhookSignatureError,
    "payload": webhooks.WebhookPayloadError,
    "usage": (TypeError, ValueError),
}


def test_vectors_are_the_shared_ones():
    assert hashlib.sha256(VECTORS.read_bytes()).hexdigest() == VECTORS_SHA256


@pytest.mark.parametrize(
    "vector",
    json.loads(VECTORS.read_text(encoding="utf-8"))["vectors"],
    ids=lambda vector: vector["name"],
)
def test_vector(vector, monkeypatch):
    monkeypatch.setattr(time, "time", lambda: vector["now"])
    body, expect = vector["body"], vector["expect"]
    raw = body.encode() if isinstance(body, str) else body
    call = getattr(webhooks, vector["call"])

    if "error" in expect:
        with pytest.raises(ERRORS[expect["error"]]):
            call(raw, vector["headers"], secret=vector["secret"])
        return
    result = call(raw, vector["headers"], secret=vector["secret"])
    if vector["call"] == "unwrap":
        result = {"kind": result.kind, "payload": result.payload}
    else:
        result = {"body": result}
    assert result == expect


def test_parsed_body_error_names_the_fix():
    with pytest.raises(TypeError, match=r"not dict.*await request\.body\(\)"):
        webhooks.unwrap({"event": "call.ended"}, {}, secret="secret")
