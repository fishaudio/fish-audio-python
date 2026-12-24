"""What the message of a lost connection on a write says to do.

When the connection breaks or times out after a write may have reached the
API, ``send()`` adds one sentence to the error's message. The sentence depends
on the kind of write, as tested against the live API: a second ``POST`` of a
create makes a second object, a second ``PATCH`` of an update changes nothing
more, a second ``DELETE`` answers 404, and so on. Every write operation of the
SDK has its tag in ``LOST``; one without a tag, and any write sent with
``client.request()``, gets ``OTHER``, which says only to check.

The tags of the campaign, do-not-call and batch session delete writes come
from what the API reference says of a second request; they are not yet
tested against the live API.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

Kind = Literal["create", "update", "delete", "billed", "keyed", "other"]


@dataclass(frozen=True)
class Lost:
    """The kind of a write, for the message of a lost connection."""

    kind: Kind
    noun: str = ""
    """For ``create``: the object, such as ``voice``. For ``billed``:
    ``audio`` (text to speech) or ``transcript`` (speech to text)."""
    plural: str = ""
    """For ``create``: the objects, such as ``voices``."""


def create(noun: str, plural: str) -> Lost:
    """A create: each send makes a new object with a new id."""
    return Lost("create", noun, plural)


def billed(what: Literal["audio", "transcript"]) -> Lost:
    """Text to speech (``audio``) or speech to text (``transcript``): safe to
    send again, but a resend may be billed twice."""
    return Lost("billed", what)


UPDATE = Lost("update")
"""The same request twice gives the same result."""
DELETE = Lost("delete")
"""A second send answers 404."""
KEYED = Lost("keyed")
"""The API acts once per idempotency key for 24 hours. Only with the caller's own key;
with a key the SDK made, as ``OTHER``."""
OTHER = Lost("other")
"""Anything else: check before sending again."""


LOST: Mapping[tuple[str, str], Lost] = {
    # Text to speech and speech to text.
    ("POST", "/v1/tts"): billed("audio"),
    ("POST", "/v1/tts/stream/with-timestamp"): billed("audio"),
    ("POST", "/v1/asr"): billed("transcript"),
    # A token minted again is a second token; one whose answer was lost is
    # never seen and expires unused, but it cannot be listed to check.
    ("POST", "/v1/auth/tokens"): OTHER,
    # Voices.
    ("POST", "/model"): create("voice", "voices"),
    ("PATCH", "/model/{voice_id}"): UPDATE,
    ("DELETE", "/model/{voice_id}"): DELETE,
    # Agents.
    ("POST", "/v1/agent/agents"): create("agent", "agents"),
    ("PATCH", "/v1/agent/agents/{agent_id}"): UPDATE,
    ("DELETE", "/v1/agent/agents/{agent_id}"): DELETE,
    ("POST", "/v1/agent/agents/{agent_id}/clone"): OTHER,
    ("POST", "/v1/agent/agents/{agent_id}/llm/custom/test"): OTHER,
    ("POST", "/v1/agent/agents/{agent_id}/publish"): OTHER,
    ("PATCH", "/v1/agent/agents/{agent_id}/config"): UPDATE,
    ("PUT", "/v1/agent/agents/{agent_id}/data-retention"): UPDATE,
    ("PATCH", "/v1/agent/agents/{agent_id}/versions/{version_number}"): UPDATE,
    ("POST", "/v1/agent/agents/{agent_id}/versions/{version_number}/rollback"): (OTHER),
    ("POST", "/v1/agent/phone-calls"): KEYED,
    ("POST", "/v1/agent/campaigns"): KEYED,
    # Not safe to send again: an outcome sent without its id is a new one each
    # time, so the repeat loses what was sorted into the first.
    ("PATCH", "/v1/agent/campaigns/{campaign_id}"): OTHER,
    ("DELETE", "/v1/agent/campaigns/{campaign_id}"): DELETE,
    ("POST", "/v1/agent/campaigns/{campaign_id}/start"): UPDATE,
    ("POST", "/v1/agent/campaigns/{campaign_id}/pause"): OTHER,
    ("POST", "/v1/agent/campaigns/{campaign_id}/resume"): OTHER,
    ("POST", "/v1/agent/campaigns/{campaign_id}/stop"): OTHER,
    # It may have started, and charged. The same outcomes are charged once, but
    # the repeat charges again when the outcomes changed in between.
    ("POST", "/v1/agent/campaigns/{campaign_id}/outcomes/rejudge"): OTHER,
    ("POST", "/v1/agent/campaigns/{campaign_id}/contacts"): UPDATE,
    # A contact on a call is removed when the call ends, and a removed contact
    # stays listed: a second send may not answer 404.
    ("DELETE", "/v1/agent/campaigns/{campaign_id}/contacts/{contact_id}"): OTHER,
    ("DELETE", "/v1/agent/campaigns/{campaign_id}/contacts"): OTHER,
    ("POST", "/v1/agent/do-not-call"): UPDATE,
    # Not safe to send again: a number put back on the list in between would
    # come off it again.
    ("POST", "/v1/agent/do-not-call/remove"): OTHER,
    ("DELETE", "/v1/agent/do-not-call/{entry_id}"): DELETE,
    ("POST", "/v1/agent/sessions"): OTHER,
    ("POST", "/v1/agent/sessions/delete"): UPDATE,
    ("POST", "/v1/agent/sessions/{session_id}/end"): OTHER,
    ("POST", "/v1/agent/sessions/{session_id}/listen"): OTHER,
    ("POST", "/v1/agent/sessions/{session_id}/analysis/rerun"): OTHER,
    # A second folder of the same name answers 409: no second object.
    ("POST", "/v1/agent/knowledge-folders"): OTHER,
    ("PATCH", "/v1/agent/knowledge-folders/{folder_id}"): UPDATE,
    ("DELETE", "/v1/agent/knowledge-folders/{folder_id}"): DELETE,
    ("POST", "/v1/agent/knowledge-sources"): create(
        "knowledge source", "knowledge sources"
    ),
    # A second send leaves the same source. On an active schedule the same
    # refresh_frequency again leaves next_refresh_at unchanged (tested against
    # the live API). Setting it also resumes a schedule paused after five failed
    # reads (next_refresh_at null), per the API reference: a repeat finds it
    # already resumed.
    ("PATCH", "/v1/agent/knowledge-sources/{source_id}"): UPDATE,
    ("DELETE", "/v1/agent/knowledge-sources/{source_id}"): DELETE,
    # Refresh is not safe to repeat blindly: each one reads the page again, and a
    # page that changed in between becomes a new revision, which configs that
    # follow the newest revision pick up.
    ("POST", "/v1/agent/knowledge-sources/{source_id}/refresh"): OTHER,
    ("POST", "/v1/agent/tools"): create("tool", "tools"),
    ("PATCH", "/v1/agent/tools/{tool_id}"): UPDATE,
    ("DELETE", "/v1/agent/tools/{tool_id}"): DELETE,
    ("POST", "/v1/agent/tools/{tool_id}/test"): OTHER,
    ("DELETE", "/v1/agent/tools/{tool_id}/signing-secret"): OTHER,
    ("POST", "/v1/agent/tools/{tool_id}/signing-secret/rotate"): OTHER,
    ("DELETE", "/v1/agent/tools/{tool_id}/signing-secret/previous"): OTHER,
    ("POST", "/v1/agent/tests"): create("test", "tests"),
    ("PATCH", "/v1/agent/tests/{test_id}"): UPDATE,
    ("DELETE", "/v1/agent/tests/{test_id}"): DELETE,
    ("PUT", "/v1/agent/agents/{agent_id}/tests/{test_id}"): UPDATE,
    # A second detach answers 204, not 404.
    ("DELETE", "/v1/agent/agents/{agent_id}/tests/{test_id}"): OTHER,
    ("POST", "/v1/agent/agents/{agent_id}/tests/run"): OTHER,
    ("PATCH", "/v1/agent/agents/{agent_id}/test-batches/{batch_id}"): OTHER,
    ("POST", "/v1/agent/agents/{agent_id}/test-batches/{batch_id}/cancel"): OTHER,
    # A second folder of the same name answers 409: no second object.
    ("POST", "/v1/agent/test-folders"): OTHER,
    ("PATCH", "/v1/agent/test-folders/{folder_id}"): UPDATE,
    ("DELETE", "/v1/agent/test-folders/{folder_id}"): DELETE,
    ("PATCH", "/v1/agent/test-settings"): OTHER,
    ("POST", "/v1/agent/background-sounds"): create(
        "background sound", "background sounds"
    ),
    ("DELETE", "/v1/agent/background-sounds/{asset_id}"): DELETE,
    ("POST", "/v1/agent/disclosure-clips"): create(
        "disclosure clip", "disclosure clips"
    ),
    ("DELETE", "/v1/agent/disclosure-clips/{asset_id}"): DELETE,
    ("POST", "/v1/agent/integration-connections"): OTHER,
    ("PATCH", "/v1/agent/integration-connections/{connection_id}"): OTHER,
    ("DELETE", "/v1/agent/integration-connections/{connection_id}"): OTHER,
    ("PUT", "/v1/agent/integration-connections/{connection_id}/agents/{agent_id}"): (
        OTHER
    ),
    (
        "DELETE",
        "/v1/agent/integration-connections/{connection_id}/agents/{agent_id}",
    ): OTHER,
    ("PUT", "/v1/agent/integration-connections/{connection_id}/credentials"): OTHER,
    ("POST", "/v1/agent/phone-numbers"): OTHER,
    ("PATCH", "/v1/agent/phone-numbers/{phone_number_id}"): OTHER,
    ("DELETE", "/v1/agent/phone-numbers/{phone_number_id}"): OTHER,
    ("PUT", "/v1/agent/phone-numbers/{phone_number_id}/sip-config"): OTHER,
    ("POST", "/v1/agent/whatsapp-accounts"): OTHER,
    ("DELETE", "/v1/agent/whatsapp-accounts/{account_id}"): OTHER,
}
"""The tag of every write operation of the SDK, by method and path template."""


def tag(method: str, template: str) -> Lost:
    """The tag of the operation ``method template``; ``OTHER`` for one
    without a tag."""
    return LOST.get((method.upper(), template), OTHER)


def note(lost: Lost, operation: str, keyed: bool) -> str:
    """The sentence for a lost connection on a write.

    Args:
        lost: The kind of the write
        operation: Its method and path template, such as
            ``POST /v1/agent/agents/{agent_id}/publish``
        keyed: Whether the caller gave the idempotency key (for ``KEYED``)
    """
    if lost.kind == "create":
        return (
            f"The API may have created the {lost.noun}: list your "
            f"{lost.plural} before you create it again, or you may get two."
        )
    if lost.kind == "update":
        return "The API may have applied the change; sending it again is safe."
    if lost.kind == "delete":
        return (
            "It may already be deleted; sending it again is safe, and returns "
            "404 if it was."
        )
    if lost.kind == "billed" and lost.noun == "audio":
        return (
            "The API may have generated the audio; sending "
            "it again is safe, but may bill it twice."
        )
    if lost.kind == "billed" and lost.noun == "transcript":
        return (
            "The API may have transcribed the audio; sending "
            "it again is safe, but may bill it twice."
        )
    if lost.kind == "keyed" and keyed:
        if operation == "POST /v1/agent/campaigns":
            return (
                "Send it again with the same idempotency key and body within 24 hours: "
                "the API returns the campaign already created."
            )
        return (
            "Send it again with the same idempotency key within 24 hours: "
            "the API places the call once per key in that time."
        )
    return f"The API may have processed {operation}: check before you send it again."


def operation_of(method: str, template: str) -> str:
    """``METHOD template``, without a query or fragment, as error messages
    name an operation."""
    return f"{method.upper()} {template.split('#', 1)[0].split('?', 1)[0]}"
