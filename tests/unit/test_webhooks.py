"""The verifier against the vectors shared with fish-audio-typescript."""

import hashlib
import hmac
import json
import time
from pathlib import Path

import pytest
from pydantic import TypeAdapter
from typing_extensions import get_type_hints

from fishaudio import webhooks
from fishaudio.core.models import APIModel
from fishaudio.resources.agents.sessions import AgentsSessionsClient
from fishaudio.types.agents import (
    AgentSessionLlmFallback,
    CallAnalyzedEvent,
    CallEndedEvent,
    CallInboundEvent,
    CallLlmFallbackEvent,
    InboundCall,
    PhoneCallDialFinishedEvent,
    SessionCampaign,
    WebhookAnalysis,
    WebhookSession,
)

VECTORS = Path(__file__).with_name("webhook_vectors.json")
# tests/webhook-vectors.test.ts in fish-audio-typescript pins the same value.
# Change the file and the value in both repositories.
VECTORS_SHA256 = "d26fa0ebde358ea0767f37306f8060e9853b743779293ca21ecf7292208f945b"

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
        result = {"kind": result.kind, "payload": result.payload.to_dict()}
    else:
        result = {"body": result}
    assert result == expect


MODELS = {
    "call.ended": CallEndedEvent,
    "call.analyzed": CallAnalyzedEvent,
    "phone_call.dial_finished": PhoneCallDialFinishedEvent,
    "call.llm_fallback": CallLlmFallbackEvent,
    "call.inbound": CallInboundEvent,
}


@pytest.mark.parametrize("kind", MODELS)
def test_each_event_is_its_model(kind):
    raw = json.dumps({"event": kind, "event_id": "evt_1"}).encode()
    event = webhooks.unwrap(raw, signed(raw), secret="secret")
    assert type(event.payload) is MODELS[kind]
    assert event.payload.event == kind


def test_nested_fields_are_models_too():
    session = {
        "session_id": "sess_1",
        "agent_id": "agent_1",
        "campaign": {"id": "c", "contact_id": "p", "attempt": 2, "callback": True},
    }
    bodies = {
        "call.ended": {"event": "call.ended", "session": session},
        "call.analyzed": {
            "event": "call.analyzed",
            "session": session,
            "analysis": {"summary": "Asked about opening hours."},
        },
        "call.llm_fallback": {
            "event": "call.llm_fallback",
            "session": session,
            "fallback": {
                "occurred_at": "2026-07-23T12:02:05.310000+00:00",
                "turn_id": 2,
                "from": {"model": None, "custom": {"model": "my-model"}},
                "to": {"model": "google/gemini-3.5-flash-lite", "custom": None},
                "reason": "error",
            },
        },
        "call.inbound": {"event": "call.inbound", "call": {"caller_number": "+1555"}},
    }
    for kind, body in bodies.items():
        raw = json.dumps(body).encode()
        payload = webhooks.unwrap(raw, signed(raw), secret="secret").payload
        assert payload.to_dict() == body
        if "session" in body:
            assert isinstance(payload.session, WebhookSession)
            assert payload.session.session_id == "sess_1"
            assert isinstance(payload.session.campaign, SessionCampaign)
            assert payload.session.campaign.contact_id == "p"
        if kind == "call.analyzed":
            assert isinstance(payload.analysis, WebhookAnalysis)
            assert payload.analysis.summary == "Asked about opening hours."
        if kind == "call.llm_fallback":
            assert isinstance(payload.fallback, AgentSessionLlmFallback)
            assert payload.fallback.from_.custom.model == "my-model"  # ty: ignore[possibly-missing-attribute]
            assert payload.fallback.reason == "error"
        if kind == "call.inbound":
            assert isinstance(payload.call, InboundCall)
            assert payload.call.caller_number == "+1555"


def test_the_inbound_answer_takes_what_a_session_takes():
    """Its type is hand-written, and the contract gives these fields the types of
    session creation, which are generated: a change there shows up here."""
    answer = get_type_hints(webhooks.InboundCallResponse)
    session = get_type_hints(AgentsSessionsClient.create)
    shared = {"overrides", "end_user_id", "metadata", "llm_extra_body"}
    assert set(answer) == {"dynamic_variables", *shared}
    assert {name: answer[name] for name in shared} == {
        name: session[name] for name in shared
    }
    assert webhooks.InboundCallResponse.__required_keys__ == frozenset()


@pytest.mark.parametrize(
    "answer",
    [
        {},
        {"dynamic_variables": {"name": "Ada", "orders": 2, "vip": True}},
        {
            "dynamic_variables": {"name": "Ada"},
            "overrides": {
                "prompt": {"first_message": "Welcome back, {{name}}."},
                "voice": {"voice_id": "v", "speaking_language": "ja"},
            },
            "end_user_id": "customer-42",
            "metadata": {"tier": "pro", "tags": ["a", {"b": None}]},
            "llm_extra_body": {"seed": 1},
        },
        {
            "overrides": None,
            "end_user_id": None,
            "metadata": None,
            "llm_extra_body": None,
        },
    ],
    ids=["empty", "variables", "all", "null"],
)
def test_a_framework_sends_the_inbound_answer_as_it_is(answer):
    """FastAPI builds the response from the return type of the handler, with
    pydantic, and drops a field the type does not have."""
    adapter = TypeAdapter(webhooks.InboundCallResponse)
    sent = adapter.dump_json(adapter.validate_python(answer))
    assert json.loads(sent) == answer


def test_an_event_without_a_model_arrives_as_it_was_sent():
    body = {"event": "sms.received", "message": {"text": "Hi"}}
    raw = json.dumps(body).encode()
    event = webhooks.unwrap(raw, signed(raw), secret="secret")
    assert event.kind == "sms.received"
    assert type(event.payload) is APIModel
    assert event.payload.message == {"text": "Hi"}
    assert event.payload.to_dict() == body


def test_a_new_field_and_a_new_value_are_kept():
    body = {
        "event": "call.ended",
        "event_id": "evt_1",
        "ended_reason": "a_reason_from_next_year",
        "new_field": [1, 2],
    }
    raw = json.dumps(body).encode()
    event = webhooks.unwrap(raw, signed(raw), secret="secret")
    assert isinstance(event.payload, CallEndedEvent)
    assert event.payload.ended_reason == "a_reason_from_next_year"
    assert event.payload.new_field == [1, 2]
    assert event.payload.to_dict() == body


def test_parsed_body_error_names_the_fix():
    with pytest.raises(TypeError, match=r"not dict.*await request\.body\(\)"):
        webhooks.unwrap({"event": "call.ended"}, {}, secret="secret")


def signed(raw):
    t = str(int(time.time()))
    mac = hmac.new(b"secret", t.encode() + b"." + raw, hashlib.sha256).hexdigest()
    return {"X-Fish-Webhook-Signature": f"t={t},v1={mac}"}


def test_raw_body_as_text():
    """AWS Lambda gives the raw body as a str."""
    raw = '{"name": "Zoë ☕"}'
    headers = signed(raw.encode())
    assert webhooks.verify(raw, headers, secret="secret") == {"name": "Zoë ☕"}


def test_secrets_as_a_tuple():
    headers = signed(b"{}")
    assert webhooks.verify(b"{}", headers, secret=("new", "secret")) == {}
    with pytest.raises(ValueError, match="one in the list"):
        webhooks.verify(b"{}", headers, secret=("secret", " "))


def test_signed_body_that_is_not_utf8_is_a_payload_error():
    with pytest.raises(webhooks.WebhookPayloadError):
        webhooks.verify(b"\xff", signed(b"\xff"), secret="secret")
