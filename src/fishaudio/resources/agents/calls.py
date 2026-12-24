# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.calls``."""

from collections.abc import Mapping
from typing import Any, Optional, Union

from fishaudio.core import (
    OMIT,
    AsyncClientWrapper,
    ClientWrapper,
    RequestOptions,
    parse,
)
from fishaudio.types.agents import AgentSessionOverridesParam, PhoneCall


class AgentsCallsClient:
    """Synchronous operations of ``client.agents.calls``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def create(
        self,
        *,
        agent_id: str,
        phone_number_id: str,
        to_number: str,
        dynamic_variables: Optional[Mapping[str, Union[str, int, float, bool]]] = OMIT,
        overrides: Optional[AgentSessionOverridesParam] = OMIT,
        metadata: Optional[Mapping[str, Any]] = OMIT,
        llm_extra_body: Optional[Mapping[str, Any]] = OMIT,
        sip_headers: Optional[Mapping[str, str]] = OMIT,
        idempotency_key: Optional[str] = None,
        request_options: Optional[RequestOptions] = None,
    ) -> PhoneCall:
        """
        Place an outbound call from one of your phone numbers. Platform numbers dial US,
        Canada or Japan destinations, and a domestic trunk 0 after +81 (e.g. +81080...)
        is accepted and normalized to E.164 (+8180...). Imported SIP numbers dial
        through their own termination and may attach custom INVITE headers with
        `sip_headers`. Returns immediately with the session queued for dialing.
        Subscribe to the `phone_call.dial_finished` webhook or poll `GET
        /v1/agent/sessions/{session_id}` for the dial outcome and the leg's
        `sip_call_id`. Ringing is never billed: metering starts when the callee answers.

        Errors carry a machine-readable `reason` (e.g. `destination_not_allowed`,
        `insufficient_credit`, `concurrency_limit_exceeded`).

        `overrides` works as on `POST /v1/agent/sessions`: the agent config this call
        runs instead of the published one, in the shape of `PATCH
        /v1/agent/agents/{agent_id}/config`. Overriding `llm.custom`, `llm.fallback` or
        `conversation.transfer_destinations` needs the `agents:write` scope.

        An agent whose `voice.engine` is `live3` with `voice.live3_fallback` `none`
        answers 422 with `reason: "live3_setup_unsupported"` when live3 cannot run the
        call with its overrides applied: a language live3 does not speak, one of live3's
        own voices with a language other than English, or a voice that is no Voice
        Library voice or clone of the workspace. `mismatches` lists each one as
        `{reason, detail, message}`. Nothing is dialed.

        Args:
            phone_number_id: The team-owned number to dial from (twilio provider
                only).
            to_number: Destination in E.164, e.g. +14155550123.
            sip_headers: Custom SIP headers for this call's INVITE, imported SIP
                numbers only. Same rules as the number's termination_headers, and merged
                over them.
            idempotency_key: Your own key for this request. For 24 hours, the same
                key with the same body returns what the first request created instead of
                acting again; with a changed body it is refused (422, reason
                `idempotency_key_reuse`). So reuse it with the same arguments when you
                repeat the call yourself, for example after a timeout; after 24 hours,
                check whether the first request took effect before you send it again. By
                default each call gets a new one, which the SDK's own retries share.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/phone-calls",
            body={
                "agent_id": agent_id,
                "phone_number_id": phone_number_id,
                "to_number": to_number,
                "dynamic_variables": dynamic_variables,
                "overrides": overrides,
                "metadata": metadata,
                "llm_extra_body": llm_extra_body,
                "sip_headers": sip_headers,
            },
            retry="idempotency",
            idempotency_key=idempotency_key,
            request_options=request_options,
        )
        return parse(response, PhoneCall)


class AsyncAgentsCallsClient:
    """Asynchronous operations of ``client.agents.calls``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    async def create(
        self,
        *,
        agent_id: str,
        phone_number_id: str,
        to_number: str,
        dynamic_variables: Optional[Mapping[str, Union[str, int, float, bool]]] = OMIT,
        overrides: Optional[AgentSessionOverridesParam] = OMIT,
        metadata: Optional[Mapping[str, Any]] = OMIT,
        llm_extra_body: Optional[Mapping[str, Any]] = OMIT,
        sip_headers: Optional[Mapping[str, str]] = OMIT,
        idempotency_key: Optional[str] = None,
        request_options: Optional[RequestOptions] = None,
    ) -> PhoneCall:
        """
        Place an outbound call from one of your phone numbers. Platform numbers dial US,
        Canada or Japan destinations, and a domestic trunk 0 after +81 (e.g. +81080...)
        is accepted and normalized to E.164 (+8180...). Imported SIP numbers dial
        through their own termination and may attach custom INVITE headers with
        `sip_headers`. Returns immediately with the session queued for dialing.
        Subscribe to the `phone_call.dial_finished` webhook or poll `GET
        /v1/agent/sessions/{session_id}` for the dial outcome and the leg's
        `sip_call_id`. Ringing is never billed: metering starts when the callee answers.

        Errors carry a machine-readable `reason` (e.g. `destination_not_allowed`,
        `insufficient_credit`, `concurrency_limit_exceeded`).

        `overrides` works as on `POST /v1/agent/sessions`: the agent config this call
        runs instead of the published one, in the shape of `PATCH
        /v1/agent/agents/{agent_id}/config`. Overriding `llm.custom`, `llm.fallback` or
        `conversation.transfer_destinations` needs the `agents:write` scope.

        An agent whose `voice.engine` is `live3` with `voice.live3_fallback` `none`
        answers 422 with `reason: "live3_setup_unsupported"` when live3 cannot run the
        call with its overrides applied: a language live3 does not speak, one of live3's
        own voices with a language other than English, or a voice that is no Voice
        Library voice or clone of the workspace. `mismatches` lists each one as
        `{reason, detail, message}`. Nothing is dialed.

        Args:
            phone_number_id: The team-owned number to dial from (twilio provider
                only).
            to_number: Destination in E.164, e.g. +14155550123.
            sip_headers: Custom SIP headers for this call's INVITE, imported SIP
                numbers only. Same rules as the number's termination_headers, and merged
                over them.
            idempotency_key: Your own key for this request. For 24 hours, the same
                key with the same body returns what the first request created instead of
                acting again; with a changed body it is refused (422, reason
                `idempotency_key_reuse`). So reuse it with the same arguments when you
                repeat the call yourself, for example after a timeout; after 24 hours,
                check whether the first request took effect before you send it again. By
                default each call gets a new one, which the SDK's own retries share.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/phone-calls",
            body={
                "agent_id": agent_id,
                "phone_number_id": phone_number_id,
                "to_number": to_number,
                "dynamic_variables": dynamic_variables,
                "overrides": overrides,
                "metadata": metadata,
                "llm_extra_body": llm_extra_body,
                "sip_headers": sip_headers,
            },
            retry="idempotency",
            idempotency_key=idempotency_key,
            request_options=request_options,
        )
        return parse(response, PhoneCall)
