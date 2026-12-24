# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.campaigns.contacts``."""

from collections.abc import Sequence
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
    CampaignContact,
    CampaignContactInputParam,
    CampaignContactsAddResult,
    CampaignContactSummary,
)


class AgentsCampaignsContactsClient:
    """Synchronous operations of ``client.agents.campaigns.contacts``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def list(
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
        to_number: str = OMIT,
        outcome: str = OMIT,
        funnel_step: str = OMIT,
        page_size: int = OMIT,
        cursor: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> Page[CampaignContactSummary]:
        """
        A campaign's contacts in the order they were added, each with its last call.

        Args:
            to_number: A whole number in E.164 or its first digits.
            outcome: The `id` of one of the campaign's outcomes, `other` or
                `do_not_call`. A name matches nothing: the result has no contacts, and
                there is no error.
            funnel_step: The `id` of a funnel step: the contacts at that step or at
                a later one of its funnel. A name matches nothing: the result has no
                contacts, and there is no error.
            cursor: `next_cursor` of the page before.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/campaigns/{campaign_id}/contacts",
            items="contacts",
            model=CampaignContactSummary,
            path_params={"campaign_id": campaign_id},
            query={
                "status": status,
                "to_number": to_number,
                "outcome": outcome,
                "funnel_step": funnel_step,
                "page_size": page_size,
                "cursor": cursor,
            },
            request_options=request_options,
        )

    def add(
        self,
        campaign_id: str,
        *,
        contacts: Sequence[CampaignContactInputParam],
        request_options: Optional[RequestOptions] = None,
    ) -> CampaignContactsAddResult:
        """
        Add up to 10,000 contacts. A row that cannot be called is left out and comes
        back in `rejected` with its reason, and the others are added. A number already
        in the campaign is rejected as `duplicate`, so sending the same rows again is
        safe.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/campaigns/{campaign_id}/contacts",
            path_params={"campaign_id": campaign_id},
            body={"contacts": contacts},
            retry="never",
            request_options=request_options,
        )
        return parse(response, CampaignContactsAddResult)

    def get(
        self,
        campaign_id: str,
        contact_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> CampaignContact:
        """
        One contact with every call placed to it.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "GET",
            "/v1/agent/campaigns/{campaign_id}/contacts/{contact_id}",
            path_params={"campaign_id": campaign_id, "contact_id": contact_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, CampaignContact)

    def delete(
        self,
        campaign_id: str,
        contact_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Place no more calls to a contact. A contact whose call is in progress is removed
        when that call ends.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "DELETE",
            "/v1/agent/campaigns/{campaign_id}/contacts/{contact_id}",
            path_params={"campaign_id": campaign_id, "contact_id": contact_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    def clear(
        self,
        campaign_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Remove every contact of a draft campaign.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "DELETE",
            "/v1/agent/campaigns/{campaign_id}/contacts",
            path_params={"campaign_id": campaign_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)


class AsyncAgentsCampaignsContactsClient:
    """Asynchronous operations of ``client.agents.campaigns.contacts``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    def list(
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
        to_number: str = OMIT,
        outcome: str = OMIT,
        funnel_step: str = OMIT,
        page_size: int = OMIT,
        cursor: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncPager[CampaignContactSummary]:
        """
        A campaign's contacts in the order they were added, each with its last call.

        Args:
            to_number: A whole number in E.164 or its first digits.
            outcome: The `id` of one of the campaign's outcomes, `other` or
                `do_not_call`. A name matches nothing: the result has no contacts, and
                there is no error.
            funnel_step: The `id` of a funnel step: the contacts at that step or at
                a later one of its funnel. A name matches nothing: the result has no
                contacts, and there is no error.
            cursor: `next_cursor` of the page before.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/campaigns/{campaign_id}/contacts",
            items="contacts",
            model=CampaignContactSummary,
            path_params={"campaign_id": campaign_id},
            query={
                "status": status,
                "to_number": to_number,
                "outcome": outcome,
                "funnel_step": funnel_step,
                "page_size": page_size,
                "cursor": cursor,
            },
            request_options=request_options,
        )

    async def add(
        self,
        campaign_id: str,
        *,
        contacts: Sequence[CampaignContactInputParam],
        request_options: Optional[RequestOptions] = None,
    ) -> CampaignContactsAddResult:
        """
        Add up to 10,000 contacts. A row that cannot be called is left out and comes
        back in `rejected` with its reason, and the others are added. A number already
        in the campaign is rejected as `duplicate`, so sending the same rows again is
        safe.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/campaigns/{campaign_id}/contacts",
            path_params={"campaign_id": campaign_id},
            body={"contacts": contacts},
            retry="never",
            request_options=request_options,
        )
        return parse(response, CampaignContactsAddResult)

    async def get(
        self,
        campaign_id: str,
        contact_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> CampaignContact:
        """
        One contact with every call placed to it.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "GET",
            "/v1/agent/campaigns/{campaign_id}/contacts/{contact_id}",
            path_params={"campaign_id": campaign_id, "contact_id": contact_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, CampaignContact)

    async def delete(
        self,
        campaign_id: str,
        contact_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Place no more calls to a contact. A contact whose call is in progress is removed
        when that call ends.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "DELETE",
            "/v1/agent/campaigns/{campaign_id}/contacts/{contact_id}",
            path_params={"campaign_id": campaign_id, "contact_id": contact_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    async def clear(
        self,
        campaign_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Remove every contact of a draft campaign.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "DELETE",
            "/v1/agent/campaigns/{campaign_id}/contacts",
            path_params={"campaign_id": campaign_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)
