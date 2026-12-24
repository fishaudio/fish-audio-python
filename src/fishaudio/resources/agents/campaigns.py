# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.campaigns``."""

from collections.abc import Mapping, Sequence
from typing import Literal, Optional, Union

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
    CallingHoursParam,
    Campaign,
    CampaignOutcomesInputParam,
    CampaignOutcomesOutdated,
    CampaignReport,
    CampaignRetryParam,
)

from .campaigns_contacts import (
    AgentsCampaignsContactsClient,
    AsyncAgentsCampaignsContactsClient,
)


class AgentsCampaignsClient:
    """Synchronous operations of ``client.agents.campaigns``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper
        self.contacts = AgentsCampaignsContactsClient(client_wrapper)

    def list(
        self,
        *,
        workspace_id: str = OMIT,
        agent_id: str = OMIT,
        phone_number_id: str = OMIT,
        status: str = OMIT,
        page_size: int = OMIT,
        cursor: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> Page[Campaign]:
        """
        Your team's campaigns with their counts, newest first.

        Args:
            workspace_id: Only the campaigns of this workspace.
            agent_id: Only the campaigns of this agent.
            phone_number_id: Only the campaigns calling from this number.
            status: Only campaigns in these statuses, comma separated.
            cursor: `next_cursor` of the page before.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/campaigns",
            items="campaigns",
            model=Campaign,
            query={
                "workspace_id": workspace_id,
                "agent_id": agent_id,
                "phone_number_id": phone_number_id,
                "status": status,
                "page_size": page_size,
                "cursor": cursor,
            },
            request_options=request_options,
        )

    def create(
        self,
        *,
        name: str,
        agent_id: str,
        phone_number_ids: Sequence[str],
        calling_hours: CallingHoursParam,
        start_at: Optional[str] = OMIT,
        end_at: Optional[str] = OMIT,
        retries: Optional[Sequence[CampaignRetryParam]] = OMIT,
        max_concurrency: Optional[int] = OMIT,
        voicemail_message_on: Union[Literal["last_call", "every_call"], str] = OMIT,
        default_dynamic_variables: Optional[
            Mapping[str, Union[str, int, float, bool]]
        ] = OMIT,
        outcomes: Optional[CampaignOutcomesInputParam] = OMIT,
        contact_fields: Optional[Sequence[str]] = OMIT,
        idempotency_key: Optional[str] = None,
        request_options: Optional[RequestOptions] = None,
    ) -> Campaign:
        """
        Create an outbound campaign as a draft. It calls nobody until it is started. The
        campaign belongs to the workspace of its phone number, and its agent has to be
        in that workspace.

        Args:
            phone_number_ids: The number the campaign calls from. One for now.
            start_at: The earliest call. Null starts as soon as `start` is called.
            end_at: No call is placed after it, and the campaign stops.
            retries: The redials after the first call, in order. Omitted: 1 hour, 1
                day and 3 days. An empty list: no redial.
            max_concurrency: Calls of this campaign in progress at once. Omitted:
                half of the team's lines.
            outcomes: Omitted: none, and no call is sorted. The campaign returned
                has the `id` of each outcome. In a later agents.campaigns.update, send
                each existing outcome back with its `id`: one without an `id` becomes a
                new outcome, the contacts already sorted under the old one fall to
                `other`, and sorting them again is a paid
                agents.campaigns.rejudge_outcomes.
            contact_fields: Up to two fields of the agent's post-call analysis that
                the contact list returns for each contact, from its last call a person
                answered.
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
            "/v1/agent/campaigns",
            body={
                "name": name,
                "agent_id": agent_id,
                "phone_number_ids": phone_number_ids,
                "start_at": start_at,
                "end_at": end_at,
                "calling_hours": calling_hours,
                "retries": retries,
                "max_concurrency": max_concurrency,
                "voicemail_message_on": voicemail_message_on,
                "default_dynamic_variables": default_dynamic_variables,
                "outcomes": outcomes,
                "contact_fields": contact_fields,
            },
            retry="idempotency",
            idempotency_key=idempotency_key,
            request_options=request_options,
        )
        return parse(response, Campaign)

    def get(
        self,
        campaign_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> Campaign:
        """
        One campaign with its counts.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "GET",
            "/v1/agent/campaigns/{campaign_id}",
            path_params={"campaign_id": campaign_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, Campaign)

    def update(
        self,
        campaign_id: str,
        *,
        name: Optional[str] = OMIT,
        agent_id: Optional[str] = OMIT,
        phone_number_ids: Optional[Sequence[str]] = OMIT,
        start_at: Optional[str] = OMIT,
        end_at: Optional[str] = OMIT,
        calling_hours: Optional[CallingHoursParam] = OMIT,
        retries: Optional[Sequence[CampaignRetryParam]] = OMIT,
        max_concurrency: Optional[int] = OMIT,
        voicemail_message_on: Optional[
            Union[Literal["last_call", "every_call"], str]
        ] = OMIT,
        default_dynamic_variables: Optional[
            Mapping[str, Union[str, int, float, bool]]
        ] = OMIT,
        outcomes: Optional[CampaignOutcomesInputParam] = OMIT,
        contact_fields: Optional[Sequence[str]] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> Campaign:
        """
        Change the fields sent. A draft takes any of them. A scheduled, running or
        completed campaign takes `name`, `max_concurrency`, `voicemail_message_on` and
        `calling_hours.excluded_dates`. A paused one also takes `agent_id`,
        `phone_number_ids`, `calling_hours` and `default_dynamic_variables`. `outcomes`
        and `contact_fields` can change in every status.

        Args:
            outcomes: Replaced whole. Send each existing outcome back with its `id`:
                one without an `id` becomes a new outcome, also under the same name, and
                the contacts already sorted under the old one fall to `other`. Sorting
                them again is a paid agents.campaigns.rejudge_outcomes. Calls answered
                before the change that were never sorted are sorted now, as far as their
                content is still kept.
            contact_fields: Replaced whole. Up to two fields of the agent's
                post-call analysis that the contact list returns for each contact, from
                its last call a person answered.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "PATCH",
            "/v1/agent/campaigns/{campaign_id}",
            path_params={"campaign_id": campaign_id},
            body={
                "name": name,
                "agent_id": agent_id,
                "phone_number_ids": phone_number_ids,
                "start_at": start_at,
                "end_at": end_at,
                "calling_hours": calling_hours,
                "retries": retries,
                "max_concurrency": max_concurrency,
                "voicemail_message_on": voicemail_message_on,
                "default_dynamic_variables": default_dynamic_variables,
                "outcomes": outcomes,
                "contact_fields": contact_fields,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, Campaign)

    def delete(
        self,
        campaign_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Delete a draft, completed or stopped campaign and its contacts. The sessions of
        its calls stay.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "DELETE",
            "/v1/agent/campaigns/{campaign_id}",
            path_params={"campaign_id": campaign_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    def start(
        self,
        campaign_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> Campaign:
        """
        Start a draft. It runs at once, or is scheduled when `start_at` is still ahead.
        Calling it again changes nothing.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/campaigns/{campaign_id}/start",
            path_params={"campaign_id": campaign_id},
            retry="never",
            request_options=request_options,
        )
        return parse(response, Campaign)

    def pause(
        self,
        campaign_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> Campaign:
        """
        Place no new calls. Calls in progress finish.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/campaigns/{campaign_id}/pause",
            path_params={"campaign_id": campaign_id},
            retry="never",
            request_options=request_options,
        )
        return parse(response, Campaign)

    def resume(
        self,
        campaign_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> Campaign:
        """
        Dial again. A campaign the platform paused is checked first and stays paused,
        with its reason, while the cause still holds.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/campaigns/{campaign_id}/resume",
            path_params={"campaign_id": campaign_id},
            retry="never",
            request_options=request_options,
        )
        return parse(response, Campaign)

    def stop(
        self,
        campaign_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> Campaign:
        """
        End the campaign for good: contacts still waiting are canceled, and calls in
        progress finish. A stopped campaign cannot be resumed.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/campaigns/{campaign_id}/stop",
            path_params={"campaign_id": campaign_id},
            retry="never",
            request_options=request_options,
        )
        return parse(response, Campaign)

    def export(
        self,
        campaign_id: str,
        *,
        status: Union[
            Literal[
                "pending",
                "in_progress",
                "reached",
                "not_reached",
                "do_not_call",
                "invalid",
                "removed",
                "canceled",
            ],
            str,
        ] = OMIT,
        outcome: str = OMIT,
        funnel_step: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> str:
        """
        A CSV row per contact, every contact or the ones `status`, `outcome` and
        `funnel_step` narrow it to: its number, status, calls, next call and outcome,
        its own variables as `var.` columns, and the post-call analysis of its last call
        a person answered (else of its last answered call).

        Args:
            outcome: The `id` of one of the campaign's outcomes, `other` or
                `do_not_call`. A name matches nothing: the result has no contacts, and
                there is no error.
            funnel_step: The `id` of a funnel step: the contacts at that step or at
                a later one of its funnel. A name matches nothing: the result has no
                contacts, and there is no error.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "GET",
            "/v1/agent/campaigns/{campaign_id}/export",
            path_params={"campaign_id": campaign_id},
            query={"status": status, "outcome": outcome, "funnel_step": funnel_step},
            retry="read",
            request_options=request_options,
        )
        return response.text

    def get_report(
        self,
        campaign_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> CampaignReport:
        """
        What a campaign's calls reached (by result, by which call to the contact it was,
        by the hour it started) and what came of its contacts: the ones a person
        answered by the outcome their last such call was sorted into, the others by
        whether they were called and by status.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "GET",
            "/v1/agent/campaigns/{campaign_id}/report",
            path_params={"campaign_id": campaign_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, CampaignReport)

    def rejudge_outcomes(
        self,
        campaign_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> CampaignOutcomesOutdated:
        """
        Sort the campaign's earlier calls again under its outcomes as they are now, and
        charge for each of them. These are the calls that kept their outcome when the
        campaign's outcomes changed: `outcomes.outdated` of agents.campaigns.get_report
        has their number and price beforehand.

        Returns how many calls it sorts again in `calls` and what was charged for them
        in `amount_usd`. With no such call, `calls` is 0 and nothing is charged. The
        calls are sorted after the answer: the campaign's `outcomes_judging` is true
        until that is done. Asked again for the same outcomes, it charges nothing more.
        402 `insufficient_credit` when the balance does not cover it, 409
        `outcomes_changed` when the outcomes changed while it ran, 503
        `billing_maintenance` while billing is under maintenance: nothing is charged
        then.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/campaigns/{campaign_id}/outcomes/rejudge",
            path_params={"campaign_id": campaign_id},
            retry="never",
            request_options=request_options,
        )
        return parse(response, CampaignOutcomesOutdated)


class AsyncAgentsCampaignsClient:
    """Asynchronous operations of ``client.agents.campaigns``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper
        self.contacts = AsyncAgentsCampaignsContactsClient(client_wrapper)

    def list(
        self,
        *,
        workspace_id: str = OMIT,
        agent_id: str = OMIT,
        phone_number_id: str = OMIT,
        status: str = OMIT,
        page_size: int = OMIT,
        cursor: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncPager[Campaign]:
        """
        Your team's campaigns with their counts, newest first.

        Args:
            workspace_id: Only the campaigns of this workspace.
            agent_id: Only the campaigns of this agent.
            phone_number_id: Only the campaigns calling from this number.
            status: Only campaigns in these statuses, comma separated.
            cursor: `next_cursor` of the page before.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/campaigns",
            items="campaigns",
            model=Campaign,
            query={
                "workspace_id": workspace_id,
                "agent_id": agent_id,
                "phone_number_id": phone_number_id,
                "status": status,
                "page_size": page_size,
                "cursor": cursor,
            },
            request_options=request_options,
        )

    async def create(
        self,
        *,
        name: str,
        agent_id: str,
        phone_number_ids: Sequence[str],
        calling_hours: CallingHoursParam,
        start_at: Optional[str] = OMIT,
        end_at: Optional[str] = OMIT,
        retries: Optional[Sequence[CampaignRetryParam]] = OMIT,
        max_concurrency: Optional[int] = OMIT,
        voicemail_message_on: Union[Literal["last_call", "every_call"], str] = OMIT,
        default_dynamic_variables: Optional[
            Mapping[str, Union[str, int, float, bool]]
        ] = OMIT,
        outcomes: Optional[CampaignOutcomesInputParam] = OMIT,
        contact_fields: Optional[Sequence[str]] = OMIT,
        idempotency_key: Optional[str] = None,
        request_options: Optional[RequestOptions] = None,
    ) -> Campaign:
        """
        Create an outbound campaign as a draft. It calls nobody until it is started. The
        campaign belongs to the workspace of its phone number, and its agent has to be
        in that workspace.

        Args:
            phone_number_ids: The number the campaign calls from. One for now.
            start_at: The earliest call. Null starts as soon as `start` is called.
            end_at: No call is placed after it, and the campaign stops.
            retries: The redials after the first call, in order. Omitted: 1 hour, 1
                day and 3 days. An empty list: no redial.
            max_concurrency: Calls of this campaign in progress at once. Omitted:
                half of the team's lines.
            outcomes: Omitted: none, and no call is sorted. The campaign returned
                has the `id` of each outcome. In a later agents.campaigns.update, send
                each existing outcome back with its `id`: one without an `id` becomes a
                new outcome, the contacts already sorted under the old one fall to
                `other`, and sorting them again is a paid
                agents.campaigns.rejudge_outcomes.
            contact_fields: Up to two fields of the agent's post-call analysis that
                the contact list returns for each contact, from its last call a person
                answered.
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
            "/v1/agent/campaigns",
            body={
                "name": name,
                "agent_id": agent_id,
                "phone_number_ids": phone_number_ids,
                "start_at": start_at,
                "end_at": end_at,
                "calling_hours": calling_hours,
                "retries": retries,
                "max_concurrency": max_concurrency,
                "voicemail_message_on": voicemail_message_on,
                "default_dynamic_variables": default_dynamic_variables,
                "outcomes": outcomes,
                "contact_fields": contact_fields,
            },
            retry="idempotency",
            idempotency_key=idempotency_key,
            request_options=request_options,
        )
        return parse(response, Campaign)

    async def get(
        self,
        campaign_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> Campaign:
        """
        One campaign with its counts.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "GET",
            "/v1/agent/campaigns/{campaign_id}",
            path_params={"campaign_id": campaign_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, Campaign)

    async def update(
        self,
        campaign_id: str,
        *,
        name: Optional[str] = OMIT,
        agent_id: Optional[str] = OMIT,
        phone_number_ids: Optional[Sequence[str]] = OMIT,
        start_at: Optional[str] = OMIT,
        end_at: Optional[str] = OMIT,
        calling_hours: Optional[CallingHoursParam] = OMIT,
        retries: Optional[Sequence[CampaignRetryParam]] = OMIT,
        max_concurrency: Optional[int] = OMIT,
        voicemail_message_on: Optional[
            Union[Literal["last_call", "every_call"], str]
        ] = OMIT,
        default_dynamic_variables: Optional[
            Mapping[str, Union[str, int, float, bool]]
        ] = OMIT,
        outcomes: Optional[CampaignOutcomesInputParam] = OMIT,
        contact_fields: Optional[Sequence[str]] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> Campaign:
        """
        Change the fields sent. A draft takes any of them. A scheduled, running or
        completed campaign takes `name`, `max_concurrency`, `voicemail_message_on` and
        `calling_hours.excluded_dates`. A paused one also takes `agent_id`,
        `phone_number_ids`, `calling_hours` and `default_dynamic_variables`. `outcomes`
        and `contact_fields` can change in every status.

        Args:
            outcomes: Replaced whole. Send each existing outcome back with its `id`:
                one without an `id` becomes a new outcome, also under the same name, and
                the contacts already sorted under the old one fall to `other`. Sorting
                them again is a paid agents.campaigns.rejudge_outcomes. Calls answered
                before the change that were never sorted are sorted now, as far as their
                content is still kept.
            contact_fields: Replaced whole. Up to two fields of the agent's
                post-call analysis that the contact list returns for each contact, from
                its last call a person answered.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "PATCH",
            "/v1/agent/campaigns/{campaign_id}",
            path_params={"campaign_id": campaign_id},
            body={
                "name": name,
                "agent_id": agent_id,
                "phone_number_ids": phone_number_ids,
                "start_at": start_at,
                "end_at": end_at,
                "calling_hours": calling_hours,
                "retries": retries,
                "max_concurrency": max_concurrency,
                "voicemail_message_on": voicemail_message_on,
                "default_dynamic_variables": default_dynamic_variables,
                "outcomes": outcomes,
                "contact_fields": contact_fields,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, Campaign)

    async def delete(
        self,
        campaign_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Delete a draft, completed or stopped campaign and its contacts. The sessions of
        its calls stay.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "DELETE",
            "/v1/agent/campaigns/{campaign_id}",
            path_params={"campaign_id": campaign_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    async def start(
        self,
        campaign_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> Campaign:
        """
        Start a draft. It runs at once, or is scheduled when `start_at` is still ahead.
        Calling it again changes nothing.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/campaigns/{campaign_id}/start",
            path_params={"campaign_id": campaign_id},
            retry="never",
            request_options=request_options,
        )
        return parse(response, Campaign)

    async def pause(
        self,
        campaign_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> Campaign:
        """
        Place no new calls. Calls in progress finish.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/campaigns/{campaign_id}/pause",
            path_params={"campaign_id": campaign_id},
            retry="never",
            request_options=request_options,
        )
        return parse(response, Campaign)

    async def resume(
        self,
        campaign_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> Campaign:
        """
        Dial again. A campaign the platform paused is checked first and stays paused,
        with its reason, while the cause still holds.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/campaigns/{campaign_id}/resume",
            path_params={"campaign_id": campaign_id},
            retry="never",
            request_options=request_options,
        )
        return parse(response, Campaign)

    async def stop(
        self,
        campaign_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> Campaign:
        """
        End the campaign for good: contacts still waiting are canceled, and calls in
        progress finish. A stopped campaign cannot be resumed.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/campaigns/{campaign_id}/stop",
            path_params={"campaign_id": campaign_id},
            retry="never",
            request_options=request_options,
        )
        return parse(response, Campaign)

    async def export(
        self,
        campaign_id: str,
        *,
        status: Union[
            Literal[
                "pending",
                "in_progress",
                "reached",
                "not_reached",
                "do_not_call",
                "invalid",
                "removed",
                "canceled",
            ],
            str,
        ] = OMIT,
        outcome: str = OMIT,
        funnel_step: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> str:
        """
        A CSV row per contact, every contact or the ones `status`, `outcome` and
        `funnel_step` narrow it to: its number, status, calls, next call and outcome,
        its own variables as `var.` columns, and the post-call analysis of its last call
        a person answered (else of its last answered call).

        Args:
            outcome: The `id` of one of the campaign's outcomes, `other` or
                `do_not_call`. A name matches nothing: the result has no contacts, and
                there is no error.
            funnel_step: The `id` of a funnel step: the contacts at that step or at
                a later one of its funnel. A name matches nothing: the result has no
                contacts, and there is no error.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "GET",
            "/v1/agent/campaigns/{campaign_id}/export",
            path_params={"campaign_id": campaign_id},
            query={"status": status, "outcome": outcome, "funnel_step": funnel_step},
            retry="read",
            request_options=request_options,
        )
        return response.text

    async def get_report(
        self,
        campaign_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> CampaignReport:
        """
        What a campaign's calls reached (by result, by which call to the contact it was,
        by the hour it started) and what came of its contacts: the ones a person
        answered by the outcome their last such call was sorted into, the others by
        whether they were called and by status.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "GET",
            "/v1/agent/campaigns/{campaign_id}/report",
            path_params={"campaign_id": campaign_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, CampaignReport)

    async def rejudge_outcomes(
        self,
        campaign_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> CampaignOutcomesOutdated:
        """
        Sort the campaign's earlier calls again under its outcomes as they are now, and
        charge for each of them. These are the calls that kept their outcome when the
        campaign's outcomes changed: `outcomes.outdated` of agents.campaigns.get_report
        has their number and price beforehand.

        Returns how many calls it sorts again in `calls` and what was charged for them
        in `amount_usd`. With no such call, `calls` is 0 and nothing is charged. The
        calls are sorted after the answer: the campaign's `outcomes_judging` is true
        until that is done. Asked again for the same outcomes, it charges nothing more.
        402 `insufficient_credit` when the balance does not cover it, 409
        `outcomes_changed` when the outcomes changed while it ran, 503
        `billing_maintenance` while billing is under maintenance: nothing is charged
        then.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/campaigns/{campaign_id}/outcomes/rejudge",
            path_params={"campaign_id": campaign_id},
            retry="never",
            request_options=request_options,
        )
        return parse(response, CampaignOutcomesOutdated)
