# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.sessions``."""

from collections.abc import Mapping, Sequence
from typing import Any, Optional, Union

from fishaudio.core import (
    OMIT,
    AsyncClientWrapper,
    AsyncPager,
    ClientWrapper,
    Page,
    RequestOptions,
    no_content,
    parse,
)
from fishaudio.types.agents import (
    AgentSession,
    AgentSessionAnalysisResult,
    AgentSessionContextParam,
    AgentSessionDeleteResult,
    AgentSessionListenToken,
    AgentSessionOverridesParam,
    AgentSessionRecording,
    AgentSessionSummary,
    AgentSessionToken,
)


class AgentsSessionsClient:
    """Synchronous operations of ``client.agents.sessions``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        agent_id: str = OMIT,
        status: str = OMIT,
        end_reason: str = OMIT,
        rejection_reason: str = OMIT,
        conversation_status: str = OMIT,
        direction: str = OMIT,
        caller_number: str = OMIT,
        sip_call_id: str = OMIT,
        end_user_id: str = OMIT,
        call_sid: str = OMIT,
        campaign_id: str = OMIT,
        created_after: str = OMIT,
        created_before: str = OMIT,
        cursor: str = OMIT,
        page: int = OMIT,
        include_total: bool = OMIT,
        page_size: int = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> Page[AgentSessionSummary]:
        """
        List your team's sessions, newest first. Filter by agent, status, conversation
        status, end reason, rejection reason, caller number, SIP Call-ID, end user ID,
        call_sid, or creation time. Paginate with `cursor` (recommended; follow
        `next_cursor` while `has_more` is true) or with `page` for offset pagination
        with a `total` count. The two are mutually exclusive.

        Args:
            status: Comma-separated status filter
                (pending/active/completed/failed/unknown). Default: every status.
            end_reason: Comma-separated end reason filter
                (user_hangup/api_hangup/agent_hangup/escalated/conversation_timeout/heartbeat_timeout/agent_join_timeout/internal_error/llm_endpoint_failure/room_join_timeout/cancelled/dial_failed/call_rejected/out_of_credit).
            rejection_reason: Comma-separated rejection reason filter for
                call_rejected sessions
                (missing_dynamic_variables/agent_not_published/number_unassigned/number_not_active/out_of_credit/concurrency_limit_exceeded).
            conversation_status: Comma-separated filter on how the conversation went
                (active/resolved/escalated/missed/error); a session matches when it is
                any of the listed ones. Combines with the other filters: a session must
                match all of them. Each row reports its own `conversation_status`.
            direction: Filter by call direction (inbound/outbound). Sessions
                predating the field count as inbound.
            caller_number: Exact-match caller E.164 (phone sessions only).
            sip_call_id: Exact-match SIP Call-ID of the call's INVITE, for looking
                up the session behind a carrier CDR entry (phone sessions only).
            end_user_id: Exact-match end_user_id set at session creation.
            call_sid: Exact-match carrier call id (Twilio's CallSid on inbound calls
                through a Twilio number), the call_sid the conversation_init request
                carries, for finding the session behind that request.
            campaign_id: The calls one outbound campaign placed.
            page: 1-based page number (offset pagination). Returns total; mutually
                exclusive with cursor, which deep scans must use.
            include_total: Also count the filtered set on the cursor path.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/sessions",
            items="sessions",
            model=AgentSessionSummary,
            query={
                "agent_id": agent_id,
                "status": status,
                "end_reason": end_reason,
                "rejection_reason": rejection_reason,
                "conversation_status": conversation_status,
                "direction": direction,
                "caller_number": caller_number,
                "sip_call_id": sip_call_id,
                "end_user_id": end_user_id,
                "call_sid": call_sid,
                "campaign_id": campaign_id,
                "created_after": created_after,
                "created_before": created_before,
                "cursor": cursor,
                "page": page,
                "include_total": include_total,
                "page_size": page_size,
            },
            request_options=request_options,
        )

    def create(
        self,
        *,
        agent_id: str,
        name: Optional[str] = OMIT,
        timezone: Optional[str] = OMIT,
        client_timezone: Optional[str] = OMIT,
        context: Optional[AgentSessionContextParam] = OMIT,
        overrides: Optional[AgentSessionOverridesParam] = OMIT,
        dynamic_variables: Optional[Mapping[str, Union[str, int, float, bool]]] = OMIT,
        end_user_id: Optional[str] = OMIT,
        metadata: Optional[Mapping[str, Any]] = OMIT,
        llm_extra_body: Optional[Mapping[str, Any]] = OMIT,
        tool_events: bool = OMIT,
        record_audio: Optional[bool] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentSessionToken:
        """
        Start a conversation session with an agent and receive a join token for the
        session transport (currently LiveKit WebRTC). Authenticate with an API key to
        start sessions with any agent in your team; without credentials only agents
        published as public are reachable, and when the agent restricts origins the
        request `Origin` must match its allowed origins.

        This call only issues the join token. The conversation starts when a client (the
        web SDK or the widget) joins with it, so create a session when a user starts a
        call, one per call. A session that no client joins before `expires_at` ends as
        `failed`.

        `overrides` is the agent config this session runs instead of the published one,
        in the shape of `PATCH /v1/agent/agents/{agent_id}/config` with the same rules:
        each section sent is laid over the published config, and a field left out keeps
        the agent's value. A session can override `prompt`, `voice`, `asr`,
        `conversation`, `guardrails`, `context`, `llm` and `tools.system_tools`.
        `variables`, `analysis`, `webhooks`, `knowledge_base` and the other `tools`
        fields are a 422: code that runs after the call reads them from the published
        version. Sending only `prompt.first_message` speaks it as a fixed opener, only
        `prompt.first_message_prompt` generates the opener.

        With an API key every section is open. Overriding `llm.custom`, `llm.fallback`
        or `conversation.transfer_destinations` also needs the `agents:write` scope,
        else 403. Without credentials only `voice.voice_id` and
        `voice.speaking_language` can be overridden, each while the agent's
        `overrides_allowed` has `voice_id` or `language`, and `record_audio` and
        `llm_extra_body` are a 400.

        The flat fields from before (`system_prompt`, `first_message*`, `voice_id`,
        `language`) and the top-level `timezone`, `record_audio` and `context` are
        deprecated and still accepted. One of them sent with the section it belongs to
        is a 422.

        The session detail returns the overrides the session ran with.

        An agent whose `voice.engine` is `live3` with `voice.live3_fallback` `none`
        answers 422 with `reason: "live3_setup_unsupported"` when live3 cannot run the
        session with its overrides applied: a language live3 does not speak, one of
        live3's own voices with a language other than English, or a voice that is no
        Voice Library voice or clone of the workspace. `mismatches` lists each one as
        `{reason, detail, message}`. Nothing is started.

        When every concurrent line of your team is in use the answer is 429 with `code:
        concurrency_limit_exceeded`, a `retry_after` in seconds and a `Retry-After`
        header. The limit of a pay as you go team grows with its total top-ups, and
        burst admits sessions above it.

        When the session has no voice it can speak the answer is 422
        with `code: voice_unavailable`: the agent's voice was deleted from the Voice
        Library or taken down since it was saved, or `overrides.voice.voice_id` names a
        voice the agent's workspace cannot use. Select another voice.

        Args:
            timezone: IANA timezone (like `Asia/Tokyo`) for this session. Invalid
                names are rejected with 422. Deprecated: use
                `overrides.conversation.timezone`.
            client_timezone: The end user's device timezone as an IANA name (like
                `Asia/Tokyo`), used as a fallback hint: it applies only when neither
                `timezone` nor the agent's configured timezone is set, and invalid
                values are ignored rather than rejected. The Web SDK fills it
                automatically from the browser for public agents. When your backend
                creates the session, forward the value from your client.
            context: Deprecated: use `overrides.context`.
            end_user_id: Your identifier for the end user, stored verbatim. Returned
                on session reads and webhooks, and filterable with `GET
                /v1/agent/sessions?end_user_id=`.
            record_audio: Deprecated: use `overrides.conversation.record_audio`.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/sessions",
            body={
                "agent_id": agent_id,
                "name": name,
                "timezone": timezone,
                "client_timezone": client_timezone,
                "context": context,
                "overrides": overrides,
                "dynamic_variables": dynamic_variables,
                "end_user_id": end_user_id,
                "metadata": metadata,
                "llm_extra_body": llm_extra_body,
                "tool_events": tool_events,
                "record_audio": record_audio,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentSessionToken)

    def get(
        self,
        session_id: str,
        *,
        include: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentSession:
        """
        Fetch one session's full detail: status, timing, and the conversation timeline
        (transcript turns interleaved with tool calls, in order). Add `include=turns`
        for each turn's latency; it is not returned by default.

        Args:
            include: Comma-separated extra sections to return. Allowed values:
                `turns` (per-turn latency; without it `turns` is null). Any other value
                answers 400.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "GET",
            "/v1/agent/sessions/{session_id}",
            path_params={"session_id": session_id},
            query={"include": include},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentSession)

    def end(
        self,
        session_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Hang up a live session: the agent disconnects and the call terminates. The
        session record, transcript, and recording are retained and stay readable.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/sessions/{session_id}/end",
            path_params={"session_id": session_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    def listen(
        self,
        session_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentSessionListenToken:
        """
        Issue short-lived, hidden, subscribe-only LiveKit credentials to monitor an
        active phone or web session in real time. The observer cannot publish audio or
        data and is hidden from the caller and agent. Returns 409 if the session is not
        currently active.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/sessions/{session_id}/listen",
            path_params={"session_id": session_id},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentSessionListenToken)

    def get_recording(
        self,
        session_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentSessionRecording:
        """
        Return time-limited download URLs for the session's audio recording, one per
        speaker track (agent and user are recorded separately).

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "GET",
            "/v1/agent/sessions/{session_id}/recording",
            path_params={"session_id": session_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentSessionRecording)

    def rerun_analysis(
        self,
        session_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentSessionAnalysisResult:
        """
        Run the session's post-call analysis again when the first run did not give you a
        usable result. There is no request body.

        Only an analysis that ended in `error` or `skipped`, one that finished on a
        transcript that was still incomplete, or one that is stuck can be rerun. An
        analysis is stuck when it has been `queued` for more than 5 minutes, or
        `running` for more than 15 minutes (its processing lease has expired). Any other
        analysis returns 409. A session whose content has been deleted under the data
        retention policy returns 410. A session with no analysis record returns 404 with
        `Analysis not found`.

        The rerun uses the analysis settings that were pinned when the session started,
        so changing the agent's analysis settings afterwards does not change what a
        rerun produces. An analysis that completed on a full transcript is rejected with
        409.

        The call returns 201 with the analysis as it stands right after it was queued:
        `status` is usually `queued` and the results are empty. The run finishes in the
        background, so poll `GET /v1/agent/sessions/{session_id}` and read its
        `analysis` for the outcome. A finished rerun sends the `call.analyzed` webhook
        again.

        Each team can make 30 of these calls per minute; the 31st within the same minute
        returns 429 and the count starts again the next minute.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/sessions/{session_id}/analysis/rerun",
            path_params={"session_id": session_id},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentSessionAnalysisResult)

    def delete(
        self,
        *,
        session_ids: Sequence[str],
        request_options: Optional[RequestOptions] = None,
    ) -> AgentSessionDeleteResult:
        """
        Delete sessions of your team together with their transcript, recording and
        post-call analysis. Send between 1 and 100 session IDs: one ID deletes one
        session, several delete a batch. Deletion cannot be undone.

        The call returns 200 with one result per ID, in `results`. Each result carries
        an `outcome`: `deleted` (also for a session deleted earlier), `not_found` (your
        team has no session with this ID), `in_progress` (the call, or the work that
        follows it, is still running: end the session first or try again shortly) or
        `failed` (the session was left unchanged, try again). One session that cannot be
        deleted does not stop the others.

        A deleted session stays in `GET /v1/agent/sessions` and in its `total`. The list
        and `GET /v1/agent/sessions/{session_id}` return it with `conversation_status`
        `deleted` and `deleted_at` set. It keeps `session_id`, `agent_id`, `agent_name`,
        `status`, `source`, `direction`, `created_at` and `campaign`, and every other
        field is null or empty. Its recording and an analysis rerun answer 410. A list
        filter on a field the deleted session no longer shows (`conversation_status`,
        `end_reason`, `rejection_reason`, `caller_number`, `end_user_id`, `sip_call_id`,
        `call_sid`) does not match it. Billing and usage records are kept: deleting a
        session does not change what the call cost.

        Args:
            session_ids: IDs of the sessions to delete, between 1 and 100. One ID
                deletes one session. An ID listed more than once is handled once.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/sessions/delete",
            body={"session_ids": session_ids},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentSessionDeleteResult)


class AsyncAgentsSessionsClient:
    """Asynchronous operations of ``client.agents.sessions``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        agent_id: str = OMIT,
        status: str = OMIT,
        end_reason: str = OMIT,
        rejection_reason: str = OMIT,
        conversation_status: str = OMIT,
        direction: str = OMIT,
        caller_number: str = OMIT,
        sip_call_id: str = OMIT,
        end_user_id: str = OMIT,
        call_sid: str = OMIT,
        campaign_id: str = OMIT,
        created_after: str = OMIT,
        created_before: str = OMIT,
        cursor: str = OMIT,
        page: int = OMIT,
        include_total: bool = OMIT,
        page_size: int = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncPager[AgentSessionSummary]:
        """
        List your team's sessions, newest first. Filter by agent, status, conversation
        status, end reason, rejection reason, caller number, SIP Call-ID, end user ID,
        call_sid, or creation time. Paginate with `cursor` (recommended; follow
        `next_cursor` while `has_more` is true) or with `page` for offset pagination
        with a `total` count. The two are mutually exclusive.

        Args:
            status: Comma-separated status filter
                (pending/active/completed/failed/unknown). Default: every status.
            end_reason: Comma-separated end reason filter
                (user_hangup/api_hangup/agent_hangup/escalated/conversation_timeout/heartbeat_timeout/agent_join_timeout/internal_error/llm_endpoint_failure/room_join_timeout/cancelled/dial_failed/call_rejected/out_of_credit).
            rejection_reason: Comma-separated rejection reason filter for
                call_rejected sessions
                (missing_dynamic_variables/agent_not_published/number_unassigned/number_not_active/out_of_credit/concurrency_limit_exceeded).
            conversation_status: Comma-separated filter on how the conversation went
                (active/resolved/escalated/missed/error); a session matches when it is
                any of the listed ones. Combines with the other filters: a session must
                match all of them. Each row reports its own `conversation_status`.
            direction: Filter by call direction (inbound/outbound). Sessions
                predating the field count as inbound.
            caller_number: Exact-match caller E.164 (phone sessions only).
            sip_call_id: Exact-match SIP Call-ID of the call's INVITE, for looking
                up the session behind a carrier CDR entry (phone sessions only).
            end_user_id: Exact-match end_user_id set at session creation.
            call_sid: Exact-match carrier call id (Twilio's CallSid on inbound calls
                through a Twilio number), the call_sid the conversation_init request
                carries, for finding the session behind that request.
            campaign_id: The calls one outbound campaign placed.
            page: 1-based page number (offset pagination). Returns total; mutually
                exclusive with cursor, which deep scans must use.
            include_total: Also count the filtered set on the cursor path.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/sessions",
            items="sessions",
            model=AgentSessionSummary,
            query={
                "agent_id": agent_id,
                "status": status,
                "end_reason": end_reason,
                "rejection_reason": rejection_reason,
                "conversation_status": conversation_status,
                "direction": direction,
                "caller_number": caller_number,
                "sip_call_id": sip_call_id,
                "end_user_id": end_user_id,
                "call_sid": call_sid,
                "campaign_id": campaign_id,
                "created_after": created_after,
                "created_before": created_before,
                "cursor": cursor,
                "page": page,
                "include_total": include_total,
                "page_size": page_size,
            },
            request_options=request_options,
        )

    async def create(
        self,
        *,
        agent_id: str,
        name: Optional[str] = OMIT,
        timezone: Optional[str] = OMIT,
        client_timezone: Optional[str] = OMIT,
        context: Optional[AgentSessionContextParam] = OMIT,
        overrides: Optional[AgentSessionOverridesParam] = OMIT,
        dynamic_variables: Optional[Mapping[str, Union[str, int, float, bool]]] = OMIT,
        end_user_id: Optional[str] = OMIT,
        metadata: Optional[Mapping[str, Any]] = OMIT,
        llm_extra_body: Optional[Mapping[str, Any]] = OMIT,
        tool_events: bool = OMIT,
        record_audio: Optional[bool] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentSessionToken:
        """
        Start a conversation session with an agent and receive a join token for the
        session transport (currently LiveKit WebRTC). Authenticate with an API key to
        start sessions with any agent in your team; without credentials only agents
        published as public are reachable, and when the agent restricts origins the
        request `Origin` must match its allowed origins.

        This call only issues the join token. The conversation starts when a client (the
        web SDK or the widget) joins with it, so create a session when a user starts a
        call, one per call. A session that no client joins before `expires_at` ends as
        `failed`.

        `overrides` is the agent config this session runs instead of the published one,
        in the shape of `PATCH /v1/agent/agents/{agent_id}/config` with the same rules:
        each section sent is laid over the published config, and a field left out keeps
        the agent's value. A session can override `prompt`, `voice`, `asr`,
        `conversation`, `guardrails`, `context`, `llm` and `tools.system_tools`.
        `variables`, `analysis`, `webhooks`, `knowledge_base` and the other `tools`
        fields are a 422: code that runs after the call reads them from the published
        version. Sending only `prompt.first_message` speaks it as a fixed opener, only
        `prompt.first_message_prompt` generates the opener.

        With an API key every section is open. Overriding `llm.custom`, `llm.fallback`
        or `conversation.transfer_destinations` also needs the `agents:write` scope,
        else 403. Without credentials only `voice.voice_id` and
        `voice.speaking_language` can be overridden, each while the agent's
        `overrides_allowed` has `voice_id` or `language`, and `record_audio` and
        `llm_extra_body` are a 400.

        The flat fields from before (`system_prompt`, `first_message*`, `voice_id`,
        `language`) and the top-level `timezone`, `record_audio` and `context` are
        deprecated and still accepted. One of them sent with the section it belongs to
        is a 422.

        The session detail returns the overrides the session ran with.

        An agent whose `voice.engine` is `live3` with `voice.live3_fallback` `none`
        answers 422 with `reason: "live3_setup_unsupported"` when live3 cannot run the
        session with its overrides applied: a language live3 does not speak, one of
        live3's own voices with a language other than English, or a voice that is no
        Voice Library voice or clone of the workspace. `mismatches` lists each one as
        `{reason, detail, message}`. Nothing is started.

        When every concurrent line of your team is in use the answer is 429 with `code:
        concurrency_limit_exceeded`, a `retry_after` in seconds and a `Retry-After`
        header. The limit of a pay as you go team grows with its total top-ups, and
        burst admits sessions above it.

        When the session has no voice it can speak the answer is 422
        with `code: voice_unavailable`: the agent's voice was deleted from the Voice
        Library or taken down since it was saved, or `overrides.voice.voice_id` names a
        voice the agent's workspace cannot use. Select another voice.

        Args:
            timezone: IANA timezone (like `Asia/Tokyo`) for this session. Invalid
                names are rejected with 422. Deprecated: use
                `overrides.conversation.timezone`.
            client_timezone: The end user's device timezone as an IANA name (like
                `Asia/Tokyo`), used as a fallback hint: it applies only when neither
                `timezone` nor the agent's configured timezone is set, and invalid
                values are ignored rather than rejected. The Web SDK fills it
                automatically from the browser for public agents. When your backend
                creates the session, forward the value from your client.
            context: Deprecated: use `overrides.context`.
            end_user_id: Your identifier for the end user, stored verbatim. Returned
                on session reads and webhooks, and filterable with `GET
                /v1/agent/sessions?end_user_id=`.
            record_audio: Deprecated: use `overrides.conversation.record_audio`.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/sessions",
            body={
                "agent_id": agent_id,
                "name": name,
                "timezone": timezone,
                "client_timezone": client_timezone,
                "context": context,
                "overrides": overrides,
                "dynamic_variables": dynamic_variables,
                "end_user_id": end_user_id,
                "metadata": metadata,
                "llm_extra_body": llm_extra_body,
                "tool_events": tool_events,
                "record_audio": record_audio,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentSessionToken)

    async def get(
        self,
        session_id: str,
        *,
        include: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentSession:
        """
        Fetch one session's full detail: status, timing, and the conversation timeline
        (transcript turns interleaved with tool calls, in order). Add `include=turns`
        for each turn's latency; it is not returned by default.

        Args:
            include: Comma-separated extra sections to return. Allowed values:
                `turns` (per-turn latency; without it `turns` is null). Any other value
                answers 400.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "GET",
            "/v1/agent/sessions/{session_id}",
            path_params={"session_id": session_id},
            query={"include": include},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentSession)

    async def end(
        self,
        session_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Hang up a live session: the agent disconnects and the call terminates. The
        session record, transcript, and recording are retained and stay readable.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/sessions/{session_id}/end",
            path_params={"session_id": session_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    async def listen(
        self,
        session_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentSessionListenToken:
        """
        Issue short-lived, hidden, subscribe-only LiveKit credentials to monitor an
        active phone or web session in real time. The observer cannot publish audio or
        data and is hidden from the caller and agent. Returns 409 if the session is not
        currently active.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/sessions/{session_id}/listen",
            path_params={"session_id": session_id},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentSessionListenToken)

    async def get_recording(
        self,
        session_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentSessionRecording:
        """
        Return time-limited download URLs for the session's audio recording, one per
        speaker track (agent and user are recorded separately).

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "GET",
            "/v1/agent/sessions/{session_id}/recording",
            path_params={"session_id": session_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentSessionRecording)

    async def rerun_analysis(
        self,
        session_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentSessionAnalysisResult:
        """
        Run the session's post-call analysis again when the first run did not give you a
        usable result. There is no request body.

        Only an analysis that ended in `error` or `skipped`, one that finished on a
        transcript that was still incomplete, or one that is stuck can be rerun. An
        analysis is stuck when it has been `queued` for more than 5 minutes, or
        `running` for more than 15 minutes (its processing lease has expired). Any other
        analysis returns 409. A session whose content has been deleted under the data
        retention policy returns 410. A session with no analysis record returns 404 with
        `Analysis not found`.

        The rerun uses the analysis settings that were pinned when the session started,
        so changing the agent's analysis settings afterwards does not change what a
        rerun produces. An analysis that completed on a full transcript is rejected with
        409.

        The call returns 201 with the analysis as it stands right after it was queued:
        `status` is usually `queued` and the results are empty. The run finishes in the
        background, so poll `GET /v1/agent/sessions/{session_id}` and read its
        `analysis` for the outcome. A finished rerun sends the `call.analyzed` webhook
        again.

        Each team can make 30 of these calls per minute; the 31st within the same minute
        returns 429 and the count starts again the next minute.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/sessions/{session_id}/analysis/rerun",
            path_params={"session_id": session_id},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentSessionAnalysisResult)

    async def delete(
        self,
        *,
        session_ids: Sequence[str],
        request_options: Optional[RequestOptions] = None,
    ) -> AgentSessionDeleteResult:
        """
        Delete sessions of your team together with their transcript, recording and
        post-call analysis. Send between 1 and 100 session IDs: one ID deletes one
        session, several delete a batch. Deletion cannot be undone.

        The call returns 200 with one result per ID, in `results`. Each result carries
        an `outcome`: `deleted` (also for a session deleted earlier), `not_found` (your
        team has no session with this ID), `in_progress` (the call, or the work that
        follows it, is still running: end the session first or try again shortly) or
        `failed` (the session was left unchanged, try again). One session that cannot be
        deleted does not stop the others.

        A deleted session stays in `GET /v1/agent/sessions` and in its `total`. The list
        and `GET /v1/agent/sessions/{session_id}` return it with `conversation_status`
        `deleted` and `deleted_at` set. It keeps `session_id`, `agent_id`, `agent_name`,
        `status`, `source`, `direction`, `created_at` and `campaign`, and every other
        field is null or empty. Its recording and an analysis rerun answer 410. A list
        filter on a field the deleted session no longer shows (`conversation_status`,
        `end_reason`, `rejection_reason`, `caller_number`, `end_user_id`, `sip_call_id`,
        `call_sid`) does not match it. Billing and usage records are kept: deleting a
        session does not change what the call cost.

        Args:
            session_ids: IDs of the sessions to delete, between 1 and 100. One ID
                deletes one session. An ID listed more than once is handled once.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/sessions/delete",
            body={"session_ids": session_ids},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentSessionDeleteResult)
