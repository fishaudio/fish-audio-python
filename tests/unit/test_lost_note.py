"""The sentence a lost connection on a write adds to its message: one per
kind of write (``fishaudio.core._lost``), and a tag for every write."""

from __future__ import annotations

import ast
from collections import Counter
from pathlib import Path
from typing import Any, Callable

import httpx
import pytest

from fishaudio import AsyncFishAudio, FishAudio
from fishaudio.core import RequestOptions
from fishaudio.core._lost import LOST, OTHER, Lost, note, tag
from fishaudio.exceptions import APIConnectionError

RESOURCES = Path(__file__).parents[2] / "src" / "fishaudio" / "resources"
WRITES = {"POST", "PATCH", "PUT", "DELETE"}
LOST_TEXT = "Connection failed: gone"

CREATE_VOICE = (
    "The API may have created the voice: list your voices before you create "
    "it again, or you may get two."
)
UPDATE = "The API may have applied the change; sending it again is safe."
DELETE = (
    "It may already be deleted; sending it again is safe, and returns 404 if it was."
)
AUDIO = (
    "The API may have generated the audio; sending "
    "it again is safe, but may bill it twice."
)
TRANSCRIPT = (
    "The API may have transcribed the audio; sending "
    "it again is safe, but may bill it twice."
)
KEYED = (
    "Send it again with the same idempotency key within 24 hours: "
    "the API places the call once per key in that time."
)

ONCE = RequestOptions(max_retries=0)
CALL = {"agent_id": "a", "phone_number_id": "p", "to_number": "+14155550123"}


def _writes() -> list[tuple[str, str, str, str]]:
    """Every write of ``fishaudio.resources``: file, method of its client,
    HTTP method and path template, read from each ``send`` call."""
    found = []
    for file in sorted(RESOURCES.rglob("*.py")):
        tree = ast.parse(file.read_text())
        constants = {
            target.id: node.value.value
            for node in tree.body
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
            for target in node.targets
            if isinstance(target, ast.Name)
        }
        for cls in (n for n in tree.body if isinstance(n, ast.ClassDef)):
            for fn in cls.body:
                if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                for call in ast.walk(fn):
                    if not (
                        isinstance(call, ast.Call)
                        and isinstance(call.func, ast.Attribute)
                        and call.func.attr == "send"
                        and ast.unparse(call.func.value) == "self._client"
                    ):
                        continue
                    method, path = call.args[0], call.args[1]
                    # A method or path the scan cannot read would hide a write.
                    assert isinstance(method, ast.Constant), ast.unparse(call)
                    if isinstance(path, ast.Name):
                        path = ast.Constant(constants[path.id])
                    assert isinstance(path, ast.Constant), ast.unparse(call)
                    if method.value in WRITES:
                        found.append(
                            (
                                file.name,
                                f"{cls.name}.{fn.name}",
                                method.value,
                                path.value,
                            )
                        )
    return found


def test_every_write_has_its_own_tag() -> None:
    """A new write without a tag in ``LOST`` fails here; at run time it would
    get ``OTHER``, never a sentence that says it is safe to send again."""
    writes = _writes()
    untagged = [w for w in writes if (w[2], w[3]) not in LOST]
    assert untagged == []
    # No tag for an operation the SDK no longer has.
    assert {(w[2], w[3]) for w in writes} == set(LOST)
    sync = sorted(w[1:] for w in writes if not w[1].startswith("Async"))
    async_ = sorted(
        (name[len("Async") :], *rest)
        for name, *rest in (w[1:] for w in writes if w[1].startswith("Async"))
    )
    assert sync == async_
    assert len(sync) == 80


def test_the_tags_match_the_tested_table() -> None:
    """Count each write once across the sync and async clients."""
    kinds = Counter(lost.kind for lost in LOST.values())
    assert kinds == {
        "billed": 3,
        "keyed": 2,
        "create": 7,
        "update": 15,
        "delete": 11,
        "other": 41,
    }


def test_the_campaign_and_do_not_call_tags() -> None:
    """Each new write by name, so that two swapped tags fail too."""
    c = "/v1/agent/campaigns/{campaign_id}"
    assert {k: v.kind for k, v in LOST.items() if "campaigns" in k[1]} == {
        ("POST", "/v1/agent/campaigns"): "keyed",
        ("PATCH", c): "other",
        ("DELETE", c): "delete",
        ("POST", f"{c}/start"): "update",
        ("POST", f"{c}/pause"): "other",
        ("POST", f"{c}/resume"): "other",
        ("POST", f"{c}/stop"): "other",
        ("POST", f"{c}/outcomes/rejudge"): "other",
        ("POST", f"{c}/contacts"): "update",
        ("DELETE", f"{c}/contacts"): "other",
        ("DELETE", f"{c}/contacts/{{contact_id}}"): "other",
    }
    assert {k: v.kind for k, v in LOST.items() if "do-not-call" in k[1]} == {
        ("POST", "/v1/agent/do-not-call"): "update",
        ("POST", "/v1/agent/do-not-call/remove"): "other",
        ("DELETE", "/v1/agent/do-not-call/{entry_id}"): "delete",
    }
    assert LOST[("POST", "/v1/agent/sessions/delete")].kind == "update"


def test_the_data_retention_and_refresh_tags() -> None:
    """Both sent twice against the live API. Repeating the data retention update
    keeps the same setting, though ``rescheduled_sessions`` can differ: the first
    call may shorten sessions, a repeat finds none left. Refresh is not safe to
    repeat blindly: each one reads the page again, and a page that changed in
    between becomes a new revision, which configs that follow the newest
    revision pick up."""
    assert LOST[("PUT", "/v1/agent/agents/{agent_id}/data-retention")].kind == "update"
    assert LOST[("POST", "/v1/agent/knowledge-sources/{source_id}/refresh")] is OTHER


def test_an_operation_without_a_tag_gets_other() -> None:
    assert tag("POST", "/v1/not-yet") is OTHER
    assert note(tag("DELETE", "/v1/not-yet/{id}"), "DELETE /v1/not-yet/{id}", True) == (
        "The API may have processed DELETE /v1/not-yet/{id}: check before you "
        "send it again."
    )
    # An unknown kind never says it is safe.
    assert "safe" not in note(Lost("other"), "POST /x", keyed=True)


def _clients(
    sent: list[httpx.Request],
) -> tuple[FishAudio, AsyncFishAudio]:
    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        raise httpx.ReadError("gone")

    transport = httpx.MockTransport(answer)
    return (
        FishAudio(
            api_key="k",
            httpx_client=httpx.Client(transport=transport, base_url="https://x"),
        ),
        AsyncFishAudio(
            api_key="k",
            httpx_client=httpx.AsyncClient(transport=transport, base_url="https://x"),
        ),
    )


async def _run(result: Any) -> Any:
    if hasattr(result, "__await__"):
        result = await result
    if hasattr(result, "__aiter__"):
        return [chunk async for chunk in result]
    if hasattr(result, "__iter__") and not isinstance(result, (bytes, dict)):
        return list(result)
    return result


CASES: dict[str, tuple[Callable[[Any], Any], str]] = {
    "create": (
        lambda c: c.voices.create(title="T", voices=[b"RIFF"]),
        CREATE_VOICE,
    ),
    "create (agents)": (
        lambda c: c.agents.tools.create(name="t"),
        (
            "The API may have created the tool: list your tools before you create "
            "it again, or you may get two."
        ),
    ),
    "update": (lambda c: c.voices.update("v", title="T"), UPDATE),
    "update (PUT)": (lambda c: c.agents.tests.attach("a", "t"), UPDATE),
    "delete": (lambda c: c.voices.delete("v"), DELETE),
    "billed audio": (lambda c: c.tts.convert(text="hi"), AUDIO),
    "billed audio (stream)": (lambda c: c.tts.stream(text="hi"), AUDIO),
    "billed transcript": (lambda c: c.asr.transcribe(audio=b"RIFF"), TRANSCRIPT),
    "keyed": (
        lambda c: c.agents.calls.create(
            **CALL, idempotency_key="k1", request_options=ONCE
        ),
        KEYED,
    ),
    "keyed campaign": (
        lambda c: c.agents.campaigns.create(
            name="Reminder",
            agent_id="a",
            phone_number_ids=["p"],
            calling_hours={"timezone": "UTC"},
            idempotency_key="k1",
            request_options=ONCE,
        ),
        (
            "Send it again with the same idempotency key and body within 24 hours: "
            "the API returns the campaign already created."
        ),
    ),
    "keyed by a header": (
        lambda c: c.agents.calls.create(
            **CALL,
            request_options=RequestOptions(
                additional_headers={"idempotency-key": "k1"}, max_retries=0
            ),
        ),
        KEYED,
    ),
    "keyed without the caller's key": (
        lambda c: c.agents.calls.create(**CALL, request_options=ONCE),
        (
            "The API may have processed POST /v1/agent/phone-calls: check before "
            "you send it again."
        ),
    ),
    "other": (
        lambda c: c.agents.publish("a1"),
        (
            "The API may have processed POST /v1/agent/agents/{agent_id}/publish: "
            "check before you send it again."
        ),
    ),
    "other (auth.tokens.create: a token cannot be listed)": (
        lambda c: c.auth.tokens.create(scopes=["stt:write"]),
        "The API may have processed POST /v1/auth/tokens: check before you send it again.",
    ),
    "other (a folder create answers 409 on a resend)": (
        lambda c: c.agents.knowledge.folders.create(name="f"),
        (
            "The API may have processed POST /v1/agent/knowledge-folders: check "
            "before you send it again."
        ),
    ),
    "other (a campaign update can make its outcomes new again)": (
        lambda c: c.agents.campaigns.update(
            "c", outcomes={"others": [{"name": "Booked"}]}
        ),
        (
            "The API may have processed PATCH /v1/agent/campaigns/{campaign_id}: "
            "check before you send it again."
        ),
    ),
    "other (a rejudge may have started, and charged)": (
        lambda c: c.agents.campaigns.rejudge_outcomes("c"),
        (
            "The API may have processed POST "
            "/v1/agent/campaigns/{campaign_id}/outcomes/rejudge: check before you "
            "send it again."
        ),
    ),
    "other (client.request on a create)": (
        lambda c: c.request("POST", "/v1/agent/agents", body={"name": "n"}),
        (
            "The API may have processed POST /v1/agent/agents: check before you "
            "send it again."
        ),
    ),
}


@pytest.mark.filterwarnings("ignore:No speech-to-text model")
@pytest.mark.parametrize("case", CASES)
async def test_the_sentence_of_each_kind_of_write(case: str) -> None:
    call, sentence = CASES[case]
    sent: list[httpx.Request] = []
    for client in _clients(sent):
        with pytest.raises(APIConnectionError) as caught:
            await _run(call(client))
        assert str(caught.value) == f"{LOST_TEXT}. {sentence}"
    assert sent


async def test_a_break_in_a_streamed_body_gets_the_sentence_of_its_write() -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        def body():
            yield b"ID3"
            raise httpx.ReadError("gone")

        return httpx.Response(200, content=body())

    client = FishAudio(
        api_key="k",
        httpx_client=httpx.Client(
            transport=httpx.MockTransport(answer), base_url="https://x"
        ),
    )
    with pytest.raises(APIConnectionError) as caught:
        list(client.tts.stream(text="hi"))
    assert str(caught.value) == f"{LOST_TEXT}. {AUDIO}"


@pytest.mark.parametrize("status", [307, 303])
def test_a_break_after_a_redirect_keeps_the_sentence_of_its_write(status: int) -> None:
    """An httpx_client of the caller's that follows redirects: the note of
    the first request still applies to the body of the last, also when a 303
    turns the POST into a GET."""

    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/tts":
            return httpx.Response(status, headers={"location": "https://x/elsewhere"})

        def body():
            yield b"ID3"
            raise httpx.ReadError("gone")

        return httpx.Response(200, content=body())

    client = FishAudio(
        api_key="k",
        httpx_client=httpx.Client(
            transport=httpx.MockTransport(answer),
            base_url="https://x",
            follow_redirects=True,
        ),
    )
    with pytest.raises(APIConnectionError) as caught:
        list(client.tts.stream(text="hi"))
    assert str(caught.value) == f"{LOST_TEXT}. {AUDIO}"
