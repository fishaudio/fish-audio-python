"""What every method of ``client.agents`` relies on, on the generated methods."""

import io
import json
import pickle
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path

import httpx
import pytest

from fishaudio import (
    OMIT,
    APIConnectionError,
    APIError,
    APITimeoutError,
    AsyncFishAudio,
    BadRequestError,
    BatchTimeoutError,
    ConflictError,
    FishAudio,
    NotFoundError,
    PaymentRequiredError,
    RateLimitError,
    RequestOptions,
    ServerError,
    UnprocessableEntityError,
)
from fishaudio.core import APIModel
from fishaudio.core.client_wrapper import _shown_location
from fishaudio.core.models import json_object
from fishaudio.types.agents import (
    AgentBackgroundSoundPreview,
    AgentDataRetention,
    AgentDataRetentionPolicy,
    AgentDataRetentionUpdateResult,
    AgentDisclosureClip,
    AgentKnowledgeSourceSnapshot,
    AgentSession,
    AgentSessionEngineRef,
    AgentSessionEngineRefusal,
    AgentSessionInitWebhookIgnored,
    AgentSessionMessageItem,
    AgentSessionOverridesParam,
    Campaign,
    CampaignAttemptCount,
    CampaignCallResultCount,
    CampaignContact,
    CampaignContactAnalysis,
    CampaignContactOutcome,
    CampaignContactSummary,
    CampaignHourCount,
    CampaignNextCall,
    CampaignNotAnsweredCount,
    CampaignOutcome,
    CampaignOutcomeCount,
    CampaignOutcomeCounts,
    CampaignOutcomesOutdated,
    CampaignReport,
    KnowledgeSource,
    KnowledgeSourceSummary,
)


class API:
    """Answers each request with the next of ``answers``: a status, a (status,
    body) or (status, body, headers) tuple, a response, or an exception."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        request.read()
        return self.answer(request)

    async def async_call(self, request: httpx.Request) -> httpx.Response:
        await request.aread()
        return self.answer(request)

    def answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, httpx.Response):
            return answer
        status, body, headers = (
            (*answer, {})[:3] if isinstance(answer, tuple) else (answer, None, {})
        )
        return httpx.Response(status, json=body, headers=headers)

    def client(self, base_url: str = "https://api.test") -> FishAudio:
        return FishAudio(
            api_key="key",
            httpx_client=httpx.Client(
                base_url=base_url, transport=httpx.MockTransport(self)
            ),
        )

    def async_client(self, base_url: str = "https://api.test") -> AsyncFishAudio:
        return AsyncFishAudio(
            api_key="key",
            httpx_client=httpx.AsyncClient(
                base_url=base_url,
                transport=httpx.MockTransport(self.async_call),
            ),
        )


@pytest.fixture(autouse=True)
def waits(monkeypatch):
    """The waits before a resend, which take no time here."""
    seconds: list[float] = []

    async def sleep(delay):
        seconds.append(delay)

    monkeypatch.setattr("fishaudio.core.client_wrapper.time.sleep", seconds.append)
    monkeypatch.setattr("fishaudio.core.client_wrapper.anyio.sleep", sleep)
    return seconds


NO_RESEND = RequestOptions(max_retries=0)
CALL = {"agent_id": "a", "phone_number_id": "p", "to_number": "+14155550123"}
CAMPAIGN = {
    "name": "Renewals",
    "agent_id": "a",
    "phone_number_ids": ["p"],
    "calling_hours": {"timezone": "America/New_York"},
}
REPORT = {
    "called": 3,
    "answered": 2,
    "call_results": [{"result": "conversation", "calls": 2}],
    "calls_by_attempt": [{"attempt": 1, "calls": 3, "conversations": 2}],
    "calls_by_hour": [{"hour": 9, "calls": 3, "conversations": 2}],
    "analysis_fields": [{"name": "budget", "type": "number", "description": "USD"}],
    "outcomes": {
        "funnels": [{"steps": [{"id": "o1", "name": "Booked", "contacts": 1}]}],
        "others": [{"id": "o2", "name": "Not interested", "contacts": 1}],
        "other": 0,
        "do_not_call": 0,
        "outdated": {"calls": 2, "rate_usd": "0.01", "amount_usd": "0.02"},
    },
    "not_answered": [{"called": True, "status": "pending", "contacts": 1}],
}
QUEUED = (201, {"session_id": "s", "status": "queued"})
IN_FLIGHT = (409, {"reason": "idempotency_key_conflict", "message": "in flight"})


class TestResending:
    def test_a_write_is_sent_once(self, waits):
        api = API(503)
        with pytest.raises(ServerError):
            api.client().agents.sessions.create(
                agent_id="a", request_options=RequestOptions(max_retries=5)
            )
        assert len(api.requests) == 1
        assert waits == []

    def test_a_read_is_resent_and_waits_as_told(self, waits):
        api = API(
            (429, {"retry_after": 9}, {"Retry-After": "3"}),
            httpx.ConnectError("refused"),
            (200, {"session_id": "s"}),
        )
        assert api.client().agents.sessions.get("s").session_id == "s"
        assert waits[0] == 3
        assert 0.75 <= waits[1] <= 1

    def test_a_long_retry_after_is_left_to_the_caller(self, waits):
        api = API((503, None, {"Retry-After": "61"}))
        with pytest.raises(ServerError) as error:
            api.client().agents.sessions.get("s")
        assert error.value.retry_after == 61
        assert waits == []

    def test_a_retry_after_too_big_for_a_float_is_not_a_wait(self, waits):
        api = API((503, {"retry_after": 2}, {"Retry-After": "9" * 400}), (200, {}))
        api.client().agents.sessions.get("s")
        assert waits == [2]

    def test_retry_after_can_be_a_date(self, waits):
        date = format_datetime(
            datetime.now(timezone.utc) + timedelta(seconds=30), usegmt=True
        )
        api = API((503, None, {"Retry-After": date}), (200, {}))
        api.client().agents.sessions.get("s")
        assert 25 < waits[0] <= 30

    def test_the_attempts_are_limited(self):
        api = API(500, 500, 500, 500)
        with pytest.raises(ServerError):
            api.client().agents.sessions.get("s")
        assert len(api.requests) == 3

        api = API(500, 500)
        with pytest.raises(ServerError):
            api.client().agents.sessions.get(
                "s", request_options=RequestOptions(max_retries=0)
            )
        assert len(api.requests) == 1

    def test_a_dial_keeps_its_key(self):
        api = API(503, IN_FLIGHT, QUEUED, QUEUED)
        client = api.client()
        assert client.agents.calls.create(**CALL).status == "queued"
        client.agents.calls.create(**CALL)
        first, second, third, other = (
            request.headers["Idempotency-Key"] for request in api.requests
        )
        assert first == second == third != other

    def test_a_campaign_create_is_sent_again_with_its_key_and_body(self):
        created = (201, {"id": "c"})
        api = API(httpx.ReadError("lost"), IN_FLIGHT, created)
        client = api.client()
        client.agents.campaigns.create(**CAMPAIGN)
        assert len(api.requests) == 3
        keys = {r.headers["Idempotency-Key"] for r in api.requests}
        bodies = {r.content for r in api.requests}
        assert len(keys) == 1 and keys != {""}
        assert len(bodies) == 1
        assert json.loads(api.requests[0].content)["name"] == "Renewals"

    async def test_an_async_campaign_create_is_sent_again(self):
        api = API(httpx.ReadError("lost"), (201, {"id": "c"}))
        await api.async_client().agents.campaigns.create(
            **CAMPAIGN, idempotency_key="mine"
        )
        assert [r.headers["Idempotency-Key"] for r in api.requests] == ["mine"] * 2

    @pytest.mark.parametrize(
        "write",
        [
            lambda a: a.do_not_call.add(phone_numbers=["+15555550123"]),
            lambda a: a.do_not_call.remove(phone_numbers=["+15555550123"]),
            lambda a: a.campaigns.contacts.delete("c", "p"),
        ],
        ids=["do_not_call.add", "do_not_call.remove", "campaigns.contacts.delete"],
    )
    def test_other_new_writes_are_sent_once(self, write):
        api = API(httpx.ReadError("lost"), (200, {}))
        with pytest.raises(APIConnectionError):
            write(api.client().agents)
        assert len(api.requests) == 1

    async def test_an_async_dial_keeps_the_callers_key(self):
        api = API(IN_FLIGHT, QUEUED)
        await api.async_client().agents.calls.create(**CALL, idempotency_key="mine")
        assert [r.headers["Idempotency-Key"] for r in api.requests] == ["mine"] * 2

    def test_a_key_of_a_supplied_client_is_used(self):
        api = API(QUEUED, QUEUED, QUEUED)
        client = FishAudio(
            api_key="key",
            httpx_client=httpx.Client(
                headers={"Idempotency-Key": "job-1"},
                transport=httpx.MockTransport(api),
            ),
        )
        client.agents.calls.create(**CALL)
        client.agents.calls.create(**CALL)
        client.agents.calls.create(**CALL, idempotency_key="mine")
        keys = [r.headers.get_list("Idempotency-Key") for r in api.requests]
        assert keys == [["job-1"], ["job-1"], ["mine"]]

    @pytest.mark.parametrize(
        ("answer", "error"),
        [
            ((409, {"reason": "draft_changed"}), ConflictError),
            ((422, {"reason": "idempotency_key_reuse"}), UnprocessableEntityError),
            (httpx.ReadTimeout("slow"), APITimeoutError),
        ],
    )
    def test_a_dial_is_not_resent_after(self, answer, error):
        api = API(answer)
        with pytest.raises(error):
            api.client().agents.calls.create(**CALL)
        assert len(api.requests) == 1

    def test_a_blank_key_is_refused(self):
        api = API()
        with pytest.raises(ValueError, match="idempotency_key"):
            api.client().agents.calls.create(**CALL, idempotency_key=" ")

    def test_a_lost_write_says_that_it_may_have_been_done(self):
        lost, refused = httpx.ReadTimeout("slow"), httpx.ConnectError("refused")
        api = API(lost, refused, lost, refused, refused, refused)
        agents = api.client().agents
        with pytest.raises(APITimeoutError) as timed_out:
            agents.delete("a")
        assert str(timed_out.value) == (
            "Request timed out: slow. It may already be deleted; sending it "
            "again is safe, and returns 404 if it was."
        )
        for call in (
            lambda: agents.delete("a"),
            lambda: agents.sessions.get("s"),
            lambda: agents.calls.create(**CALL),
        ):
            with pytest.raises(APIConnectionError) as error:
                call()
            assert "again" not in str(error.value)


class TestASuppliedClient:
    async def test_it_gets_the_base_url_and_stays_open(self):
        api = API((200, {}), (200, {}))
        http = httpx.Client(transport=httpx.MockTransport(api))
        with FishAudio(
            api_key="key", base_url="https://b.test/v", httpx_client=http
        ) as c:
            c.request("GET", "/model")
        async_http = httpx.AsyncClient(transport=httpx.MockTransport(api.async_call))
        async with AsyncFishAudio(api_key="key", httpx_client=async_http) as c:
            await c.request("GET", "/model")
        assert [str(r.url) for r in api.requests] == [
            "https://b.test/v/model",
            "https://api.fish.audio/model",
        ]
        assert not http.is_closed
        assert not async_http.is_closed


class TestSending:
    def test_none_is_null_and_what_is_not_given_is_not_sent(self):
        api = API((200, {}))
        api.client().agents.config.update(
            "a",
            webhooks={"post_call": None},
            voice=None,
            request_options=RequestOptions(additional_body_params={"new": 1}),
        )
        assert json.loads(api.requests[0].content) == {
            "webhooks": {"post_call": None},
            "voice": None,
            "new": 1,
        }

    def test_a_custom_llm_response_timeout_is_sent_only_when_given(self):
        api = API((200, {}), (200, {}))
        custom = {"base_url": "https://llm.test/v1", "model": "m"}
        config = api.client().agents.config
        config.update("a", llm={"custom": {**custom, "response_timeout_ms": 5000}})
        config.update("a", llm={"custom": custom})

        sent = [json.loads(r.content)["llm"]["custom"] for r in api.requests]
        assert sent == [{**custom, "response_timeout_ms": 5000}, custom]

    @pytest.mark.parametrize(
        "source",
        [
            lambda path: path,
            lambda path: path.open("rb"),
            lambda path: (path.name, path.read_bytes()),
        ],
        ids=["path", "open file", "name and content"],
    )
    def test_an_upload(self, tmp_path: Path, source):
        path = tmp_path / "hours.md"
        path.write_text("Open 9-5")
        api = API((201, {}))
        api.client().agents.knowledge.sources.create(source=source(path), name="Hours")
        request = api.requests[0]
        assert request.headers["Content-Type"].startswith("multipart/form-data")
        assert b'name="source"; filename="hours.md"' in request.content
        assert b"Content-Type: text/markdown" in request.content
        assert b"Open 9-5" in request.content
        assert b'name="name"\r\n\r\nHours' in request.content
        assert b"folder_id" not in request.content

    def test_a_form_is_labelled_multipart_whatever_the_client_says(self):
        api = API((201, {}))
        FishAudio(
            api_key="key",
            httpx_client=httpx.Client(
                headers={"Content-Type": "application/json"},
                transport=httpx.MockTransport(api),
            ),
        ).agents.knowledge.sources.create(source=("hours.md", b"Hi"))
        request = api.requests[0]
        boundary = request.headers["Content-Type"].split("boundary=")[1]
        assert request.headers["Content-Type"].startswith("multipart/form-data")
        assert request.content.startswith(f"--{boundary}".encode())

    @pytest.mark.parametrize("source", [b"FAQ", io.BytesIO(b"FAQ")])
    def test_a_file_without_a_name_is_refused(self, source):
        api = API()
        with pytest.raises(TypeError, match=r'\("faq.md", content\)'):
            api.client().agents.knowledge.sources.create(source=source)
        assert not api.requests

    @pytest.mark.parametrize("agent_id", ["", " ", "..", None])
    def test_an_empty_id_is_refused(self, agent_id):
        with pytest.raises(ValueError, match="agent_id"):
            API().client().agents.delete(agent_id)

    def test_a_form_without_its_file_is_still_multipart(self):
        api = API(200)
        api.client().request(
            "PATCH", "/x", form={"name": "Hours"}, files={"source": None}
        )
        request = api.requests[0]
        assert request.headers["Content-Type"].startswith("multipart/form-data")
        assert b'name="name"\r\n\r\nHours' in request.content

    def test_a_form_without_any_part_is_still_multipart(self):
        api = API(200)
        api.client().request("PATCH", "/x", form={"name": None}, files={"f": None})
        request = api.requests[0]
        boundary = request.headers["Content-Type"].split("boundary=")[1]
        assert request.headers["Content-Type"].startswith("multipart/form-data")
        assert request.content == f"--{boundary}--\r\n".encode()

    def test_omit_as_a_body_sends_none(self):
        api = API(200)
        api.client().request("POST", "/x", body=OMIT)
        assert api.requests[0].content == b""

    def test_a_path_as_text_is_not_uploaded_as_content(self):
        with pytest.raises(TypeError, match="Path"):
            API().client().request("POST", "/x", files={"source": "README.md"})

    def test_an_id_stays_one_path_segment(self):
        api = API(204)
        assert api.client().agents.delete("a/b?c") is None
        assert api.requests[0].url.raw_path == b"/v1/agent/agents/a%2Fb%3Fc"

    @pytest.mark.parametrize(
        "path", ["https://evil.test/x", "//evil.test/x", "x", "/x?y=1"]
    )
    def test_a_raw_request_takes_only_a_path(self, path):
        with pytest.raises(ValueError, match="path"):
            API().client().request("GET", path)

    @pytest.mark.parametrize("key", ["sec\r\nret", "sec\u2026ret"])
    def test_a_key_that_cannot_be_sent_is_not_shown(self, key):
        api = API()
        options = RequestOptions(additional_headers={"Authorization": f"Bearer {key}"})
        for call in (
            lambda: FishAudio(api_key=key),
            lambda: api.client().request("GET", "/model", request_options=options),
        ):
            with pytest.raises(ValueError, match="line break") as error:
                call()
            assert "sec" not in str(error.value)
            assert error.value.__cause__ is error.value.__context__ is None
        assert not api.requests


class TestReceiving:
    def test_what_the_sdk_does_not_know_survives(self):
        body = {
            "session_id": "s",
            "status": "paused",  # a new value
            "mood": {"score": 1},  # a new field
            "agent_name": 5,  # another type
            "duration_seconds": "12",
            "metadata": {"tags": []},
            "turns": [{"new": 1}, None],  # an item that is no object
            "items": [
                {"type": "message", "role": "user", "content": "Hi"},
                {"type": "hologram", "size": 3},  # a new kind
            ],
        }  # and required fields are missing
        session = API((200, body)).client().agents.sessions.get("s")

        assert session.status == "paused"
        assert session.mood == {"score": 1}  # ty: ignore[unresolved-attribute]
        assert session.agent_name == 5
        assert session.duration_seconds == "12"
        assert session.agent_id is None
        turn, nothing = session.turns or []
        assert (turn.new, nothing) == (1, None)  # ty: ignore[unresolved-attribute]
        message, unknown = session.items or []
        assert isinstance(message, AgentSessionMessageItem)
        assert isinstance(unknown, APIModel)
        assert unknown.to_dict() == {"type": "hologram", "size": 3}

        session.metadata["tags"].append("changed here")  # ty: ignore
        assert session.to_dict() == body

    @pytest.mark.parametrize("timeout", [5000, None], ids=["set", "default"])
    def test_a_custom_llm_response_timeout_is_read(self, timeout):
        custom = {"base_url": "https://llm.test/v1", "model": "m"}
        body = {"llm": {"custom": {**custom, "response_timeout_ms": timeout}}}
        config = API((200, body)).client().agents.config.get("a")

        assert config.llm.custom is not None
        assert config.llm.custom.response_timeout_ms == timeout

    def test_a_background_sound_preview_is_its_own_type(self):
        body = {
            "url": "https://r2.test/clip.ogg?sig=1",
            "expires_at": "2026-01-01T00:10:00Z",
        }
        preview = API((200, body)).client().agents.background_sounds.get_preview("c")

        assert isinstance(preview, AgentBackgroundSoundPreview)
        assert (preview.url, preview.expires_at) == (body["url"], body["expires_at"])

    def test_a_disclosure_clip_list_gives_its_clips(self):
        clip = {
            "_id": "clip_1",
            "name": "disclosure.mp3",
            "duration_seconds": 4.2,
            "size_bytes": 67200,
            "created_at": "2026-12-11T06:00:00Z",
        }
        body = {"disclosure_clips": [clip], "total": 1}
        clips = list(API((200, body)).client().agents.disclosure_clips.list())

        assert [type(c) for c in clips] == [AgentDisclosureClip]
        assert (clips[0].id, clips[0].duration_seconds) == ("clip_1", 4.2)
        assert clips[0].to_dict() == clip

    def test_campaign_export_returns_the_csv(self):
        csv = "name,status\nZoë,pending\n"
        response = httpx.Response(
            200, content=csv.encode(), headers={"Content-Type": "text/csv"}
        )
        campaigns = API(503, response, 404).client().agents.campaigns

        assert campaigns.export("c") == csv
        with pytest.raises(APIError) as error:
            campaigns.export("c")
        assert error.value.status == 404

    @pytest.mark.parametrize("is_async", [False, True], ids=["sync", "async"])
    async def test_a_campaign_report_is_read_again_and_parsed_whole(self, is_async):
        api = API(503, (200, REPORT))
        client = api.async_client() if is_async else api.client()
        report = client.agents.campaigns.get_report("c/1")
        if is_async:
            report = await report

        assert [(r.method, r.url.raw_path, r.content) for r in api.requests] == [
            ("GET", b"/v1/agent/campaigns/c%2F1/report", b"")
        ] * 2
        assert type(report) is CampaignReport
        assert report.to_dict() == REPORT
        assert (report.called, report.answered) == (3, 2)
        assert report.call_results[0].result == "conversation"
        assert report.calls_by_attempt[0].conversations == 2
        assert report.calls_by_hour[0].hour == 9
        assert report.analysis_fields[0].name == "budget"
        assert report.outcomes.funnels[0].steps[0].name == "Booked"
        assert report.outcomes.others[0].contacts == 1
        assert (report.outcomes.other, report.outcomes.do_not_call) == (0, 0)
        assert type(report.outcomes.outdated) is CampaignOutcomesOutdated
        assert report.outcomes.outdated.amount_usd == "0.02"
        assert report.not_answered[0].called is True

    @pytest.mark.parametrize("is_async", [False, True], ids=["sync", "async"])
    async def test_a_rejudge_posts_no_body_and_returns_the_charge(self, is_async):
        api = API((200, REPORT["outcomes"]["outdated"]))
        client = api.async_client() if is_async else api.client()
        charged = client.agents.campaigns.rejudge_outcomes("c")
        if is_async:
            charged = await charged

        (request,) = api.requests
        assert request.method == "POST"
        assert request.url.path == "/v1/agent/campaigns/c/outcomes/rejudge"
        assert request.content == b""
        assert "Idempotency-Key" not in request.headers
        assert type(charged) is CampaignOutcomesOutdated
        assert (charged.calls, charged.rate_usd, charged.amount_usd) == (
            2,
            "0.01",
            "0.02",
        )

    @pytest.mark.parametrize("is_async", [False, True], ids=["sync", "async"])
    @pytest.mark.parametrize(
        ("status", "reason", "error"),
        [
            (402, "insufficient_credit", PaymentRequiredError),
            (404, "campaign_not_found", NotFoundError),
            (409, "outcomes_changed", ConflictError),
            (503, "billing_maintenance", ServerError),
        ],
    )
    async def test_a_refused_rejudge_is_sent_once(
        self, status, reason, error, is_async
    ):
        body = {"status": status, "reason": reason, "message": "No."}
        api = API((status, body), (200, {}))
        client = api.async_client() if is_async else api.client()
        with pytest.raises(error) as caught:
            call = client.agents.campaigns.rejudge_outcomes(
                "c", request_options=RequestOptions(max_retries=5)
            )
            if is_async:
                await call
        assert caught.value.reason == reason
        assert len(api.requests) == 1

    def test_a_report_of_no_campaign_is_a_404(self):
        body = {"status": 404, "reason": "campaign_not_found", "message": "No."}
        with pytest.raises(NotFoundError) as error:
            API((404, body)).client().agents.campaigns.get_report("c")
        assert error.value.reason == "campaign_not_found"

    def test_export_and_contacts_filter_by_outcome(self):
        api = API(httpx.Response(200, text="a\n"), (200, {"contacts": []}))
        campaigns = api.client().agents.campaigns
        filters = {"status": "reached", "outcome": "o", "funnel_step": "f"}
        campaigns.export("c", **filters)
        campaigns.contacts.list("c", **filters)
        assert [dict(r.url.params) for r in api.requests] == [filters] * 2

    def test_a_contact_has_its_outcome_fields_and_analysis_as_models(self):
        contact = {
            "id": "p",
            "outcome": {"id": "o1", "name": "Booked"},
            "fields": {"budget": 10.5, "vip": None},
            "analysis": {"session_id": "s", "summary": "Fine.", "data": []},
        }
        api = API((200, contact), (200, {"contacts": [contact]}))
        contacts = api.client().agents.campaigns.contacts
        whole, listed = contacts.get("c", "p"), contacts.list("c").items[0]
        for one in (whole, listed):
            assert type(one.outcome) is CampaignContactOutcome
            assert (one.outcome.id, one.outcome.name) == ("o1", "Booked")
            assert one.fields == {"budget": 10.5, "vip": None}
        assert type(whole.analysis) is CampaignContactAnalysis
        assert whole.analysis.summary == "Fine."

    def test_a_session_says_what_was_left_out_and_why_it_did_not_run(self):
        ignored = {"path": "overrides.voice", "reason": "invalid", "message": None}
        refusal = {
            "from": {"engine": "live3"},
            "reason": "unsupported_language",
            "detail": "it",
        }
        body = {"init_webhook_ignored": [ignored], "engine_refusal": refusal}
        session = API((200, body)).client().agents.sessions.get("s")
        assert type(session.init_webhook_ignored[0]) is AgentSessionInitWebhookIgnored
        assert session.init_webhook_ignored[0].path == "overrides.voice"
        assert type(session.engine_refusal) is AgentSessionEngineRefusal
        assert type(session.engine_refusal.from_) is AgentSessionEngineRef
        assert session.engine_refusal.detail == "it"

    def test_outcomes_go_back_with_their_ids(self):
        """The guide's way to change them: an outcome without its id is a new one."""
        held = {
            "funnels": [{"steps": [{"id": "o1", "name": "Booked", "prompt": ""}]}],
            "others": [{"id": "o2", "name": "Not interested", "prompt": "No."}],
        }
        api = API((200, {"id": "c", "outcomes": held}), (200, {"id": "c"}))
        campaigns = api.client().agents.campaigns
        outcomes = campaigns.get("c").outcomes.to_dict()
        assert outcomes == held
        outcomes["others"].append({"name": "Call later"})
        campaigns.update("c", outcomes=outcomes, contact_fields=["budget"])
        assert json.loads(api.requests[1].content) == {
            "outcomes": {
                "funnels": held["funnels"],
                "others": [*held["others"], {"name": "Call later"}],
            },
            "contact_fields": ["budget"],
        }

    def test_the_released_session_overrides_are_still_typed_and_sent(self):
        flat = {
            "first_message": "Hi",
            "first_message_prompt": "Say hi",
            "first_message_start": "wait_for_caller",
            "first_message_max_wait_ms": 1500,
            "first_message_interruptible": False,
            "system_prompt": "Be brief.",
            "voice_id": "v",
            "language": "ja",
        }
        # The sections are new; without them this is what 1.22.1 already did.
        overrides = {**flat, "voice": {"speaking_language": "ja"}}
        assert set(overrides) <= set(AgentSessionOverridesParam.__annotations__)
        api = API((200, {}))
        api.client().agents.sessions.create(agent_id="a", overrides=overrides)
        assert json.loads(api.requests[0].content)["overrides"] == overrides

    def test_an_error_takes_any_body(self):
        body = {"reason": 1, "errors": [None, {"field": 1}], "retry_after": 10**400}
        with pytest.raises(ServerError) as error:
            API((503, body)).client().agents.sessions.create(agent_id="a")
        assert error.value.data == body
        assert (error.value.reason, error.value.errors) == (None, [])

    def test_a_page_that_is_no_json_is_an_api_error(self):
        client = FishAudio(
            api_key="key",
            httpx_client=httpx.Client(
                base_url="https://api.test",
                transport=httpx.MockTransport(
                    lambda _: httpx.Response(200, text="<html>Sign in</html>")
                ),
            ),
        )
        with pytest.raises(APIError) as error:
            client.agents.sessions.get("s")
        assert error.value.body == "<html>Sign in</html>"

    async def test_an_unexpected_answer_names_the_operation(self):
        # The operation's path as the API reference writes it: without the
        # base URL's own path and the ids, as in the Go and TypeScript SDKs.
        page = "<p>Sign in</p>"
        api = API(
            httpx.Response(200, html=page),
            httpx.Response(200, html=page),
            httpx.Response(200, html=page),
            (200, {"error": "x"}),
        )
        base = "https://api.test/py"
        with pytest.raises(APIError) as error:
            api.client(base).agents.get("a b")
        assert str(error.value) == (
            "HTTP 200: GET /v1/agent/agents/{agent_id} answered 200 with a body "
            "that is not a JSON object."
        )
        assert (error.value.status, error.value.body) == (200, page)
        with pytest.raises(APIError) as error:
            await api.async_client(base).agents.get("a b")
        assert str(error.value) == (
            "HTTP 200: GET /v1/agent/agents/{agent_id} answered 200 with a body "
            "that is not a JSON object."
        )
        with pytest.raises(APIError) as error:
            api.client(base).agents.delete("a")
        assert str(error.value) == (
            "HTTP 200: DELETE /v1/agent/agents/{agent_id} answered 200 with a body "
            "that is not JSON."
        )
        with pytest.raises(APIError) as error:
            api.client(base).agents.sessions.list()
        assert str(error.value) == (
            'HTTP 200: GET /v1/agent/sessions answered 200 with no list in "sessions".'
        )
        assert [r.url.raw_path for r in api.requests] == [
            b"/py/v1/agent/agents/a%20b",
            b"/py/v1/agent/agents/a%20b",
            b"/py/v1/agent/agents/a",
            b"/py/v1/agent/sessions",
        ]

    @pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
    async def test_a_redirect_names_the_operation_and_where_it_goes(self, status):
        moved = (status, {"moved": True}, {"Location": "https://other.test/v1"})
        api = API(moved, moved, moved)
        message = (
            f"HTTP {status}: GET /v1/agent/agents/{{agent_id}} is redirected to "
            "https://other.test/v1, which the SDK does not follow. Check base_url."
        )
        for call in (
            lambda: api.client("https://api.test/py").agents.get("a"),
            lambda: api.async_client().agents.get("a"),
        ):
            with pytest.raises(APIError) as error:
                result = call()
                if hasattr(result, "__await__"):
                    await result
            assert str(error.value) == message
            assert type(error.value) is APIError
            assert (error.value.status, error.value.data) == (status, {"moved": True})
        with pytest.raises(APIError) as error:
            api.client().request("POST", "/v1/anything")
        assert str(error.value) == message.replace(
            "GET /v1/agent/agents/{agent_id}", "POST /v1/anything"
        )

    # Where a redirect points, as the TypeScript SDK shows it: resolved
    # against the request's URL, without credentials, query or fragment.
    REDIRECTS = (
        (
            "https://user:pw@cdn.test/a/b?X-Amz-Signature=sig123#access_token=tok1",
            "https://cdn.test/a/b",
        ),
        ("/moved?token=tok456", "https://api.test/moved"),
        ("../login", "https://api.test/v1/login"),
        ("//cdn.test/x", "https://cdn.test/x"),
        ("https://cdn.test//files/a", "https://cdn.test//files/a"),
        ("/a%0Ab%09c%1B%5B31m%3Fq%23f", "https://api.test/a%0Ab%09c%1B%5B31m%3Fq%23f"),
        ("https://cdn.test//[/x", "https://cdn.test//[/x"),
        ("/" + "a" * 400, "https://api.test/" + "a" * (299 - 17) + "…"),
    )

    @pytest.mark.parametrize(
        ("location", "shown"),
        REDIRECTS,
        ids=[
            "credentials",
            "query",
            "dot-dot",
            "no-scheme",
            "double-slash",
            "encoded",
            "bracket",
            "long",
        ],
    )
    async def test_a_redirect_shows_where_it_goes_without_credentials(
        self, location, shown
    ):
        moved = (307, {"moved": True}, {"Location": location})
        api = API(moved, moved)
        message = (
            f"HTTP 307: GET /v1/x/y is redirected to {shown}, which the SDK "
            "does not follow. Check base_url."
        )
        with pytest.raises(APIError) as error:
            api.client().request("GET", "/v1/x/y#note")
        assert str(error.value) == message
        assert type(error.value) is APIError
        assert (error.value.status, error.value.data) == (307, {"moved": True})
        assert error.value.headers["location"] == location
        with pytest.raises(APIError) as error:
            await api.async_client().request("GET", "/v1/x/y#note")
        assert str(error.value) == message
        for secret in ("pw", "sig123", "tok1", "tok456", "note"):
            assert secret not in message

    @pytest.mark.parametrize(
        ("location", "shown"),
        [
            ("http:alice:pw@cdn.test/p", "an address that is not a URL"),
            ("data:text/plain,tok789", "a data: address"),
            ("javascript:alert(1)", "a javascript: address"),
            ("::", "an address that is not a URL"),
            ("x" * 400 + ":y", "a " + "x" * 297 + "…"),
        ],
        ids=["no-host", "data", "javascript", "no-url", "long-scheme"],
    )
    def test_a_location_httpx_cannot_follow_is_shown_without_credentials(
        self, location, shown
    ):
        # httpx itself raises on these before the SDK sees the response.
        assert _shown_location(location, httpx.URL("https://api.test/v1/x/y")) == (
            shown
        )

    def test_a_response_the_sdk_did_not_send_is_named_by_its_request(self):
        request = httpx.Request("GET", "https://h.test/p/q?secret=1")
        with pytest.raises(APIError) as error:
            json_object(httpx.Response(200, text="x", request=request))
        assert str(error.value) == (
            "HTTP 200: GET /p/q answered 200 with a body that is not a JSON object."
        )
        with pytest.raises(APIError) as error:
            json_object(httpx.Response(200, text="x"))
        assert str(error.value) == (
            "HTTP 200: The API answered 200 with a body that is not a JSON object."
        )

    def test_a_followed_redirect_keeps_the_operation(self):
        api = API(
            (302, None, {"Location": "/elsewhere"}),
            httpx.Response(200, html="<p>Sign in</p>"),
        )
        client = FishAudio(
            api_key="key",
            httpx_client=httpx.Client(
                base_url="https://api.test",
                transport=httpx.MockTransport(api),
                follow_redirects=True,
            ),
        )
        with pytest.raises(APIError) as error:
            client.agents.get("a")
        assert str(error.value).startswith(
            "HTTP 200: GET /v1/agent/agents/{agent_id} answered 200"
        )

    def test_a_client_that_follows_redirects_still_follows_them(self):
        api = API((302, None, {"Location": "/v1/y"}), (200, {"ok": True}))
        client = FishAudio(
            api_key="key",
            httpx_client=httpx.Client(
                base_url="https://api.test",
                transport=httpx.MockTransport(api),
                follow_redirects=True,
            ),
        )
        assert client.request("GET", "/v1/x").json() == {"ok": True}

    def test_the_operation_has_no_query_or_fragment(self):
        moved = (307, None, {"Location": "https://other.test/"})
        api = API(moved, moved)
        with pytest.raises(APIError) as error:
            api.client().request("GET", "/download#note")
        assert str(error.value).startswith("HTTP 307: GET /download is redirected")
        with pytest.raises(APIError) as error:
            api.client()._client_wrapper.request("GET", "/v1/x?a=secret")
        assert str(error.value).startswith("HTTP 307: GET /v1/x is redirected")

    def test_the_operation_needs_no_argument_of_request(self):
        # A subclass that overrides request() with its signature of before
        # still works, and the caller's request extensions stay as they are.
        from fishaudio.core import ClientWrapper

        seen = []

        class Recording(ClientWrapper):
            def request(self, method, path, *, request_options=None, **kwargs):
                seen.append(kwargs)
                return super().request(
                    method, path, request_options=request_options, **kwargs
                )

        api = API(httpx.Response(200, html="<p>Sign in</p>"), (200, {}))
        wrapper = Recording(
            api_key="key",
            httpx_client=httpx.Client(
                base_url="https://api.test", transport=httpx.MockTransport(api)
            ),
        )
        with pytest.raises(APIError) as error:
            json_object(wrapper.send("GET", "/v1/a/{id}", path_params={"id": "x"}))
        assert str(error.value).startswith("HTTP 200: GET /v1/a/{id} answered")
        assert "operation" not in seen[0]
        wrapper.request("GET", "/v1/b", extensions={"mine": 1})
        assert set(api.requests[1].extensions) == {"mine", "timeout"}

    def test_a_redirect_without_a_location_keeps_the_status_phrase(self):
        with pytest.raises(APIError) as error:
            API((307, None)).client().agents.get("a")
        assert str(error.value) == "HTTP 307: Temporary Redirect"

    async def test_a_delete_answered_by_a_sign_in_page_is_an_api_error(self):
        page = "<p>Sign in</p>"
        api = API(
            httpx.Response(200, html=page),
            httpx.Response(200, html=page),
            httpx.Response(204),
            (200, {"ok": True}),
        )
        with pytest.raises(APIError) as error:
            api.client().agents.delete("a")
        assert (error.value.status, error.value.body) == (200, page)
        with pytest.raises(APIError):
            await api.async_client().agents.delete("a")
        assert api.client().agents.delete("a") is None
        assert api.client().agents.delete("a") is None

    async def test_a_cut_body_keeps_the_status_and_frees_the_connection(self):
        streams = []

        class Cut(httpx.SyncByteStream, httpx.AsyncByteStream):
            closed = False

            def __init__(self):
                streams.append(self)

            def __iter__(self):
                yield b'{"message":'
                raise httpx.ReadError("cut")

            async def __aiter__(self):
                yield b'{"message":'
                raise httpx.ReadError("cut")

            def close(self):
                self.closed = True

            async def aclose(self):
                self.closed = True

        headers = [(b"Retry-After", b"90"), (b"X-Request-Id", b"r1"), (b"X", b"\xff")]
        api = API(
            httpx.Response(429, headers=headers, stream=Cut()),
            httpx.Response(429, headers=headers, stream=Cut()),
            httpx.Response(200, stream=Cut()),
        )
        with pytest.raises(RateLimitError) as error:
            api.client().agents.sessions.get("s")
        assert (error.value.retry_after, error.value.request_id) == (90, "r1")
        with pytest.raises(RateLimitError):
            await api.async_client().agents.sessions.get("s")
        with pytest.raises(APIConnectionError):
            api.client().agents.sessions.get("s", request_options=NO_RESEND)
        assert len(api.requests) == 3
        assert all(stream.closed for stream in streams)

    def test_the_fields_of_an_error(self):
        body = {
            "status": 422,
            "message": "Validation failed",
            "errors": [
                {"field": "to_number", "in": "body", "code": "bad", "message": "No"}
            ],
        }
        with pytest.raises(UnprocessableEntityError) as caught:
            API((422, body)).client().agents.calls.create(**CALL)
        (error,) = caught.value.errors
        assert (error.field, error.in_, error.code, error.message) == (
            "to_number",
            "body",
            "bad",
            "No",
        )
        assert caught.value.data == body
        assert caught.value.reason is None


POLICY = {
    "zero_data_retention": False,
    "default_hours": None,
    "min_hours": 0,
    "max_hours": 8784,
}
RETENTION = {"agent_id": "a", "hours": None, "effective_hours": None, "policy": POLICY}
WEB_SOURCE = {
    "knowledge_source_id": "s",
    "source_url": "https://example.com",
    "last_fetched_at": "2026-12-21T03:10:14.786008Z",
    "refresh_frequency": "daily",
    "next_refresh_at": None,
    "refresh_error": None,
}


def _form_fields(request: httpx.Request) -> dict[str, str]:
    """The fields of a multipart form, by name; a file part fails."""
    boundary = request.headers["Content-Type"].split("boundary=")[1].encode()
    fields = {}
    for part in request.content.split(b"--" + boundary)[1:-1]:
        head, _, value = part.strip(b"\r\n").partition(b"\r\n\r\n")
        assert b"filename=" not in head
        name = head.split(b'name="')[1].split(b'"')[0].decode()
        fields[name] = value.decode()
    return fields


class TestDataRetention:
    @pytest.mark.parametrize("is_async", [False, True])
    async def test_get_is_a_read_and_keeps_unset_hours_as_none(self, is_async):
        api = API(503, (200, RETENTION))
        client = api.async_client() if is_async else api.client()
        retention = client.agents.data_retention.get("a")
        if is_async:
            retention = await retention
        assert [(r.method, r.url.path) for r in api.requests] == [
            ("GET", "/v1/agent/agents/a/data-retention")
        ] * 2
        assert retention.hours is None
        assert retention.effective_hours is None
        assert retention.policy.default_hours is None
        assert retention.policy.max_hours == 8784

    @pytest.mark.parametrize("hours", [None, 0, 24])
    def test_update_sends_hours_even_when_none(self, hours):
        api = API((200, {**RETENTION, "hours": hours, "rescheduled_sessions": 0}))
        result = api.client().agents.data_retention.update("a", hours=hours)
        request = api.requests[0]
        assert (request.method, request.url.path) == (
            "PUT",
            "/v1/agent/agents/a/data-retention",
        )
        sent = json.loads(request.content)
        assert sent == {"hours": hours}
        assert type(sent["hours"]) is type(hours)
        assert result.hours == hours
        assert result.rescheduled_sessions == 0

    @pytest.mark.parametrize("is_async", [False, True])
    async def test_update_is_sent_once(self, is_async):
        api = API(503, (200, {**RETENTION, "hours": 24, "rescheduled_sessions": 0}))
        client = api.async_client() if is_async else api.client()
        options = RequestOptions(max_retries=5)
        with pytest.raises(ServerError):
            call = client.agents.data_retention.update(
                "a", hours=24, request_options=options
            )
            if is_async:
                await call
        assert [(r.method, r.url.path) for r in api.requests] == [
            ("PUT", "/v1/agent/agents/a/data-retention")
        ]

    def test_hours_outside_the_policy_is_a_422(self):
        body = {
            "status": 422,
            "message": "Data retention must be between 0 and 8784 hours",
        }
        with pytest.raises(UnprocessableEntityError, match="between 0 and 8784"):
            API((422, body)).client().agents.data_retention.update("a", hours=10**9)

    async def test_async(self):
        api = API((200, RETENTION))
        retention = await api.async_client().agents.data_retention.get("a")
        assert retention.agent_id == "a"

    @pytest.mark.parametrize("hours", [None, 0])
    async def test_async_update_sends_none_and_zero_as_they_are(self, hours):
        api = API((200, {**RETENTION, "hours": hours, "rescheduled_sessions": 0}))
        result = await api.async_client().agents.data_retention.update("a", hours=hours)
        sent = json.loads(api.requests[0].content)
        assert sent == {"hours": hours}
        assert type(sent["hours"]) is type(hours)
        assert type(result) is AgentDataRetentionUpdateResult
        assert result.hours == hours


RETENTION_RESULT = {**RETENTION, "hours": 24, "rescheduled_sessions": 0}
NEW_OPERATIONS = [
    ("get", RETENTION, AgentDataRetention),
    ("update", RETENTION_RESULT, AgentDataRetentionUpdateResult),
    ("create_from_url", WEB_SOURCE, KnowledgeSource),
    ("refresh", WEB_SOURCE, KnowledgeSource),
]


def _call_new_operation(client, operation):
    if operation == "get":
        return client.agents.data_retention.get("a")
    if operation == "update":
        return client.agents.data_retention.update("a", hours=24)
    if operation == "create_from_url":
        return client.agents.knowledge.sources.create_from_url(url="https://e.com")
    return client.agents.knowledge.sources.refresh("s")


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize(("operation", "answer", "model"), NEW_OPERATIONS)
async def test_each_new_operation_returns_its_own_model(
    is_async, operation, answer, model
):
    api = API((200, answer))
    client = api.async_client() if is_async else api.client()
    result = _call_new_operation(client, operation)
    if is_async:
        result = await result
    assert type(result) is model


class TestAWebPageSource:
    def test_create_from_a_url_sends_a_multipart_form_without_a_file(self):
        api = API((201, WEB_SOURCE))
        source = api.client().agents.knowledge.sources.create_from_url(
            url="https://example.com", refresh_frequency="daily"
        )
        request = api.requests[0]
        assert request.headers["Content-Type"].startswith("multipart/form-data")
        assert b'name="url"\r\n\r\nhttps://example.com' in request.content
        assert b'name="refresh_frequency"\r\n\r\ndaily' in request.content
        assert b"filename=" not in request.content
        assert b'name="source"' not in request.content
        assert source.source_url == "https://example.com"
        assert source.refresh_frequency == "daily"
        assert source.next_refresh_at is None

    async def test_async_create_from_a_url_sends_no_file(self):
        api = API((201, WEB_SOURCE))
        source = await api.async_client().agents.knowledge.sources.create_from_url(
            url="https://example.com", refresh_frequency="daily"
        )
        request = api.requests[0]
        assert request.headers["Content-Type"].startswith("multipart/form-data")
        assert b'name="url"\r\n\r\nhttps://example.com' in request.content
        assert b'name="refresh_frequency"\r\n\r\ndaily' in request.content
        assert b"filename=" not in request.content
        assert b'name="source"' not in request.content
        assert type(source) is KnowledgeSource
        assert source.source_url == "https://example.com"

    def test_create_from_a_url_sends_only_its_fields(self):
        api = API((201, WEB_SOURCE))
        api.client().agents.knowledge.sources.create_from_url(
            url="https://example.com", refresh_frequency="daily"
        )
        assert _form_fields(api.requests[0]) == {
            "url": "https://example.com",
            "refresh_frequency": "daily",
        }

    def test_create_from_a_url_is_sent_once(self):
        api = API(503)
        with pytest.raises(ServerError):
            api.client().agents.knowledge.sources.create_from_url(
                url="https://example.com",
                request_options=RequestOptions(max_retries=5),
            )
        assert len(api.requests) == 1

    async def test_async_create_from_a_url_is_sent_once(self):
        api = API(503)
        with pytest.raises(ServerError):
            await api.async_client().agents.knowledge.sources.create_from_url(
                url="https://example.com",
                request_options=RequestOptions(max_retries=5),
            )
        assert len(api.requests) == 1

    @pytest.mark.parametrize("is_async", [False, True])
    @pytest.mark.parametrize(
        ("arguments", "error", "message"),
        [
            # (1) the URL is missing, empty or blank
            ({"url": OMIT}, ValueError, "url is required and cannot be blank"),
            ({"url": ""}, ValueError, "url is required and cannot be blank"),
            ({"url": " \t\n"}, ValueError, "url is required and cannot be blank"),
            # (2) a file in a field of the URL method
            (
                {"url": b"https://example.com"},
                TypeError,
                "create_from_url takes no file in url; to upload a file use create",
            ),
            (
                {"url": "https://example.com", "name": io.BytesIO(b"x")},
                TypeError,
                "takes no file in name",
            ),
            (
                {"url": "https://example.com", "description": ("a.md", b"x")},
                TypeError,
                "takes no file in description",
            ),
            (
                {"url": "https://example.com", "name": Path("faq.md")},
                TypeError,
                "takes no file in name",
            ),
            (
                {"url": "https://example.com", "name": [b"a", b"b"]},
                TypeError,
                "takes no file in name",
            ),
        ],
    )
    async def test_create_from_a_url_refuses_before_sending(
        self, is_async, arguments, error, message
    ):
        api = API((201, WEB_SOURCE))
        with pytest.raises(error, match=message):
            if is_async:
                sources = api.async_client().agents.knowledge.sources
                await sources.create_from_url(**arguments)
            else:
                api.client().agents.knowledge.sources.create_from_url(**arguments)
        assert api.requests == []

    @pytest.mark.parametrize("is_async", [False, True])
    async def test_create_from_a_url_sends_additional_body_fields_as_given(
        self, is_async
    ):
        # As on every other method: a caller who overrides fields owns the result.
        api = API((201, WEB_SOURCE))
        client = api.async_client() if is_async else api.client()
        options = RequestOptions(additional_body_params={"url": " ", "source": "x"})
        call = client.agents.knowledge.sources.create_from_url(
            url="https://example.com", request_options=options
        )
        if is_async:
            await call
        assert _form_fields(api.requests[0]) == {"url": " ", "source": "x"}

    @pytest.mark.parametrize("is_async", [False, True])
    @pytest.mark.parametrize(
        ("method", "arguments", "missing"),
        [
            ("create_from_url", {}, "'url'"),
            ("create_from_url", {"url": "u", "source": b"x"}, "'source'"),
        ],
    )
    async def test_create_from_a_url_signature(
        self, is_async, method, arguments, missing
    ):
        api = API((201, WEB_SOURCE))
        client = api.async_client() if is_async else api.client()
        with pytest.raises(TypeError, match=missing):
            call = getattr(client.agents.knowledge.sources, method)(**arguments)
            if is_async:
                await call
        assert api.requests == []

    @pytest.mark.parametrize("is_async", [False, True])
    async def test_retention_update_needs_hours(self, is_async):
        api = API((200, RETENTION))
        client = api.async_client() if is_async else api.client()
        with pytest.raises(TypeError, match="'hours'"):
            call = client.agents.data_retention.update("a")  # type: ignore[call-arg]
            if is_async:
                await call
        assert api.requests == []

    def test_create_still_needs_a_file(self):
        api = API((201, WEB_SOURCE))
        with pytest.raises(TypeError, match="'source'"):
            api.client().agents.knowledge.sources.create(name="n")  # type: ignore[call-arg]
        assert api.requests == []

    async def test_async_create_still_needs_a_file(self):
        api = API((201, WEB_SOURCE))
        with pytest.raises(TypeError, match="'source'"):
            await api.async_client().agents.knowledge.sources.create(name="n")  # type: ignore[call-arg]
        assert api.requests == []

    def test_update_sets_the_refresh_frequency_without_a_file(self):
        api = API((200, WEB_SOURCE))
        api.client().agents.knowledge.sources.update("s", refresh_frequency="weekly")
        request = api.requests[0]
        assert (request.method, request.url.path) == (
            "PATCH",
            "/v1/agent/knowledge-sources/s",
        )
        assert request.headers["Content-Type"].startswith("multipart/form-data")
        assert b'name="refresh_frequency"\r\n\r\nweekly' in request.content
        assert b"filename=" not in request.content
        assert b'name="source"' not in request.content

    async def test_async_update_sets_the_refresh_frequency_without_a_file(self):
        api = API((200, WEB_SOURCE))
        sources = api.async_client().agents.knowledge.sources
        await sources.update("s", refresh_frequency="weekly")
        request = api.requests[0]
        assert (request.method, request.url.path) == (
            "PATCH",
            "/v1/agent/knowledge-sources/s",
        )
        assert request.headers["Content-Type"].startswith("multipart/form-data")
        assert b'name="refresh_frequency"\r\n\r\nweekly' in request.content
        assert b"filename=" not in request.content
        assert b'name="source"' not in request.content

    def test_refresh_posts_nothing_and_is_sent_once(self):
        api = API((200, WEB_SOURCE), 503)
        sources = api.client().agents.knowledge.sources
        assert sources.refresh("s").last_fetched_at == WEB_SOURCE["last_fetched_at"]
        request = api.requests[0]
        assert (request.method, request.url.path) == (
            "POST",
            "/v1/agent/knowledge-sources/s/refresh",
        )
        assert request.content == b""
        with pytest.raises(ServerError):
            sources.refresh("s", request_options=RequestOptions(max_retries=5))
        assert len(api.requests) == 2

    async def test_async_refresh_posts_nothing(self):
        api = API((200, WEB_SOURCE))
        source = await api.async_client().agents.knowledge.sources.refresh("s")
        request = api.requests[0]
        assert (request.method, request.url.path, request.content) == (
            "POST",
            "/v1/agent/knowledge-sources/s/refresh",
            b"",
        )
        assert type(source) is KnowledgeSource
        assert source.last_fetched_at == WEB_SOURCE["last_fetched_at"]

    @pytest.mark.parametrize("is_async", [False, True])
    async def test_refresh_is_not_sent_again_after_a_503(self, is_async):
        api = API(503, (200, WEB_SOURCE))
        client = api.async_client() if is_async else api.client()
        options = RequestOptions(max_retries=5)
        with pytest.raises(ServerError):
            call = client.agents.knowledge.sources.refresh("s", request_options=options)
            if is_async:
                await call
        assert len(api.requests) == 1

    def test_refreshing_a_file_source_is_a_400(self):
        body = {
            "status": 400,
            "message": "Only a knowledge source imported from a web page can be refreshed.",
        }
        with pytest.raises(BadRequestError, match="imported from a web page"):
            API((400, body)).client().agents.knowledge.sources.refresh("s")


@pytest.mark.parametrize(
    ("model", "fields"),
    [
        (CampaignNextCall, {"reason", "timezone"}),
        (CampaignReport, set(REPORT)),
        (CampaignOutcomesOutdated, {"calls", "rate_usd", "amount_usd"}),
        (
            CampaignContact,
            {"resolved_timezone", "outcome", "fields", "analysis"},
        ),
        (CampaignContactSummary, {"resolved_timezone", "outcome", "fields"}),
        (Campaign, {"outcomes", "outcomes_judging", "contact_fields"}),
        (CampaignOutcomeCounts, set(REPORT["outcomes"])),
        (CampaignOutcomeCount, {"id", "name", "contacts"}),
        (CampaignCallResultCount, {"result", "calls"}),
        (CampaignAttemptCount, {"attempt", "calls", "conversations"}),
        (CampaignHourCount, {"hour", "calls", "conversations"}),
        (CampaignNotAnsweredCount, {"called", "status", "contacts"}),
        (CampaignOutcome, {"id", "name", "prompt"}),
        (CampaignContactOutcome, {"id", "name"}),
        (CampaignContactAnalysis, {"session_id", "summary", "data"}),
        (AgentSession, {"overrides", "init_webhook_ignored", "engine_refusal"}),
        (AgentSessionInitWebhookIgnored, {"path", "reason", "message"}),
        (
            AgentSessionEngineRefusal,
            {"occurred_at", "from_", "reason", "detail", "message"},
        ),
        (AgentKnowledgeSourceSnapshot, {"follows_latest"}),
        (
            KnowledgeSource,
            {
                "source_url",
                "last_fetched_at",
                "refresh_frequency",
                "next_refresh_at",
                "refresh_error",
            },
        ),
        (
            AgentDataRetentionPolicy,
            {"zero_data_retention", "default_hours", "min_hours", "max_hours"},
        ),
        (AgentDataRetention, {"agent_id", "hours", "effective_hours", "policy"}),
        (
            AgentDataRetentionUpdateResult,
            {"agent_id", "hours", "effective_hours", "policy", "rescheduled_sessions"},
        ),
        (
            KnowledgeSourceSummary,
            {
                "source_url",
                "last_fetched_at",
                "refresh_frequency",
                "next_refresh_at",
                "refresh_error",
            },
        ),
    ],
)
def test_the_new_response_fields_are_typed(model, fields):
    """``to_dict()`` keeps fields a model does not declare, so the fixtures alone
    would not notice one going missing."""
    assert fields <= set(model.model_fields)


def page(*ids, after=None):
    sessions = [{"session_id": i} for i in ids]
    return 200, {"sessions": sessions, "has_more": bool(after), "next_cursor": after}


class TestPages:
    def test_a_loop_gets_every_page(self):
        api = API(page("1", "2", after="b"), page("3"))
        sessions = api.client().agents.sessions.list(page=1, agent_id="a")
        assert [s.session_id for s in sessions.items] == ["1", "2"]
        assert len(api.requests) == 1
        assert [s.session_id for s in sessions] == ["1", "2", "3"]
        assert dict(api.requests[1].url.params) == {"agent_id": "a", "cursor": "b"}

    def test_other_fields_of_a_page_are_attributes(self):
        body = {"sessions": [], "region": "us"}
        sessions = API((200, body)).client().agents.sessions.list()
        assert sessions.region == "us"
        assert sessions.to_dict() == body
        with pytest.raises(AttributeError, match="items"):
            sessions.sessions  # noqa: B018

    @pytest.mark.parametrize("body", [{"error": "misrouted"}, {"sessions": "x"}])
    def test_a_page_without_its_list_is_an_api_error(self, body):
        with pytest.raises(APIError, match='no list in "sessions"'):
            API((200, body)).client().agents.sessions.list()

    def test_a_cursor_that_comes_back_ends_the_loop(self):
        api = API(page("1", after=5), page("2", after="a"))
        start = RequestOptions(additional_query_params={"cursor": "a"})
        sessions = api.client().agents.sessions.list(request_options=start)
        assert [s.session_id for s in sessions] == ["1", "2"]
        assert [r.url.params["cursor"] for r in api.requests] == ["a", "5"]

    async def test_an_async_list_is_awaited_or_looped_over(self):
        api = API(page("1", after="b"), page("1", after="b"), page("2"))
        sessions = api.async_client().agents.sessions
        assert (await sessions.list()).next_cursor == "b"
        assert [s.session_id async for s in sessions.list()] == ["1", "2"]


def batch(completed, **counts):
    return 200, {"batch_id": "b", "completed": completed, **counts}


class TestWaitingForABatch:
    @pytest.mark.parametrize("option", ["timeout", "poll_interval"])
    async def test_nan_is_rejected_before_polling(self, option):
        api = API(batch(True), batch(True))
        options = {option: float("nan")}
        with pytest.raises(ValueError, match=option):
            api.client().agents.tests.batches.wait("a", "b", **options)
        with pytest.raises(ValueError, match=option):
            await api.async_client().agents.tests.batches.wait("a", "b", **options)
        assert api.requests == []

    def test_it_asks_until_the_batch_is_completed(self, waits):
        runs = batch(True, passed=1, runs=[{"run_id": "r", "status": "failed"}])
        api = API(batch(False), 503, batch(False), batch(True), runs)
        done = api.client().agents.tests.batches.wait("a", "b", poll_interval=7)
        assert (done.passed, done.runs[0].status) == (1, "failed")
        assert [w for w in waits if w > 1] == [7, 7]
        asked = [r.url.params.get("include_runs") for r in api.requests]
        assert asked == ["false"] * 4 + [None]

    async def test_async(self, waits):
        runs = batch(True, runs=[{"run_id": "r", "status": "failed"}])
        api = API(batch(False), batch(True), runs)
        done = await api.async_client().agents.tests.batches.wait("a", "b")
        assert done.runs[0].status == "failed"
        assert waits == [3]

    async def test_a_last_read_that_is_older_is_not_returned(self):
        answers = [batch(True), batch(False, runs=[]), batch(True), batch(True)]
        api = API(*answers, *answers)
        done = api.client().agents.tests.batches.wait("a", "b")
        assert (done.completed, len(api.requests)) == (True, 4)
        done = await api.async_client().agents.tests.batches.wait("a", "b")
        assert (done.completed, len(api.requests)) == (True, 8)

    def test_it_gives_up_after_the_timeout(self, monkeypatch):
        now = [0.0]
        monkeypatch.setattr("fishaudio.core.batches.time.monotonic", lambda: now[0])
        monkeypatch.setattr(
            "fishaudio.core.batches.time.sleep",
            lambda seconds: now.__setitem__(0, now[0] + seconds),
        )
        api = API(*[batch(False, queued=0, running=3)] * 4)
        with pytest.raises(BatchTimeoutError, match="3 running") as error:
            api.client().agents.tests.batches.wait(
                "a", "b", timeout=12, poll_interval=5
            )
        assert now[0] == 12
        assert len(api.requests) == 4
        assert error.value.batch.running == 3
        assert pickle.loads(pickle.dumps(error.value)).batch.batch_id == "b"
