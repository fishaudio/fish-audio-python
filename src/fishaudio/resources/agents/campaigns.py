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
from fishaudio.types.agents import CallingHoursParam, Campaign, CampaignRetryParam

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
        request_options: Optional[RequestOptions] = None,
    ) -> Campaign:
        """
        Change the fields sent. A draft takes any of them. A scheduled, running or
        completed campaign takes `name`, `max_concurrency`, `voicemail_message_on` and
        `calling_hours.excluded_dates`. A paused one also takes `agent_id`,
        `phone_number_ids`, `calling_hours` and `default_dynamic_variables`.

        Args:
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
        request_options: Optional[RequestOptions] = None,
    ) -> str:
        """
        Every contact as a CSV row: its number, status, calls and next call, its own
        variables as `var.` columns, and the post-call analysis of its last answered
        call.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "GET",
            "/v1/agent/campaigns/{campaign_id}/export",
            path_params={"campaign_id": campaign_id},
            retry="read",
            request_options=request_options,
        )
        return response.text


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
        request_options: Optional[RequestOptions] = None,
    ) -> Campaign:
        """
        Change the fields sent. A draft takes any of them. A scheduled, running or
        completed campaign takes `name`, `max_concurrency`, `voicemail_message_on` and
        `calling_hours.excluded_dates`. A paused one also takes `agent_id`,
        `phone_number_ids`, `calling_hours` and `default_dynamic_variables`.

        Args:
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
        request_options: Optional[RequestOptions] = None,
    ) -> str:
        """
        Every contact as a CSV row: its number, status, calls and next call, its own
        variables as `var.` columns, and the post-call analysis of its last answered
        call.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "GET",
            "/v1/agent/campaigns/{campaign_id}/export",
            path_params={"campaign_id": campaign_id},
            retry="read",
            request_options=request_options,
        )
        return response.text
