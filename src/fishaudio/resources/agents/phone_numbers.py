# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.phone_numbers``."""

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
    PhoneNumber,
    PhoneNumberSummary,
    WhatsAppSettingsParam,
)

from .phone_numbers_available import (
    AgentsPhoneNumbersAvailableClient,
    AsyncAgentsPhoneNumbersAvailableClient,
)


class AgentsPhoneNumbersClient:
    """Synchronous operations of ``client.agents.phone_numbers``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper
        self.available = AgentsPhoneNumbersAvailableClient(client_wrapper)

    def list(
        self,
        *,
        phone_number: str = OMIT,
        agent_id: str = OMIT,
        cursor: str = OMIT,
        page: int = OMIT,
        include_total: bool = OMIT,
        page_size: int = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> Page[PhoneNumberSummary]:
        """
        List your team's phone numbers, newest first. Released numbers are gone for good
        and never appear. Look an id up by E.164 with `phone_number`, or filter with
        `agent_id` to see one agent's numbers. Paginate with `cursor` (follow
        `next_cursor` while `has_more` is true) or with `page` for offset pagination
        with a `total` count — the two are mutually exclusive.

        Args:
            phone_number: Exact E.164 match, e.g. +14155550123.
            agent_id: Only numbers bound to this agent.
            page: 1-based page number; mutually exclusive with cursor.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/phone-numbers",
            items="phone_numbers",
            model=PhoneNumberSummary,
            query={
                "phone_number": phone_number,
                "agent_id": agent_id,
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
        provider: Literal["twilio", "sip"],
        phone_number: str,
        label: str = OMIT,
        agent_id: Optional[str] = OMIT,
        inbound_auth_username: str = OMIT,
        inbound_auth_password: str = OMIT,
        inbound_allowed_addresses: Sequence[str] = OMIT,
        termination_uri: str = OMIT,
        termination_transport: Union[Literal["auto", "udp", "tcp", "tls"], str] = OMIT,
        termination_auth_username: str = OMIT,
        termination_auth_password: str = OMIT,
        termination_headers: Mapping[str, str] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> PhoneNumber:
        """
        `provider` discriminates two variants. `twilio` buys a number from the
        managed inventory: it lands in your default workspace, any `agent_id` you bind
        must live there too, and its monthly fee is paid in advance. A whole month is
        charged before anything is bought (402 costs you nothing). From the next
        calendar month on the fee is charged on the 1st (UTC), the first time only for
        the part of that month the purchase has not paid. `sip` imports a number you
        already own at your carrier: point your trunk's origination at our SIP host,
        provide inbound authentication (digest and/or source CIDRs) and optionally a
        termination host so the number can place calls; nothing is rented and there is
        no monthly fee. Either way, 409 means the number is already on the platform, and
        502 means the provider or trunk provisioning refused. Nothing is charged and no
        number is added, so pick another number or correct the trunk settings and try
        again. If the provider did not answer, the number can stay in `error` with
        `status_reason` `provisioning_failed`, and releasing it cleans up. 403
        with `reason: phone_number_limit_reached` means your team already holds as many
        numbers as it may. An account that has never added credit holds one.

        Args:
            provider: `twilio` buys from the managed inventory (supports call
                transfer); `sip` imports a number you already own at your carrier; see
                the `sip` request variant.
            phone_number: E.164 number from `GET /v1/agent/available-phone-numbers`,
                e.g. +14155550123.
            agent_id: Bind an agent to answer inbound calls right away.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/phone-numbers",
            body={
                "provider": provider,
                "phone_number": phone_number,
                "label": label,
                "agent_id": agent_id,
                "inbound_auth_username": inbound_auth_username,
                "inbound_auth_password": inbound_auth_password,
                "inbound_allowed_addresses": inbound_allowed_addresses,
                "termination_uri": termination_uri,
                "termination_transport": termination_transport,
                "termination_auth_username": termination_auth_username,
                "termination_auth_password": termination_auth_password,
                "termination_headers": termination_headers,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, PhoneNumber)

    def get(
        self,
        phone_number_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> PhoneNumber:
        """
        Fetch one phone number, including its current agent binding and provisioning
        status.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "GET",
            "/v1/agent/phone-numbers/{phone_number_id}",
            path_params={"phone_number_id": phone_number_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, PhoneNumber)

    def update(
        self,
        phone_number_id: str,
        *,
        label: Optional[str] = OMIT,
        agent_id: Optional[str] = OMIT,
        transfer_caller_id: Optional[
            Union[Literal["agent_number", "original_caller"], str]
        ] = OMIT,
        retry_caller_id_sync: bool = OMIT,
        whatsapp_settings: Optional[WhatsAppSettingsParam] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> PhoneNumber:
        """
        Change the label and/or repoint the number at another agent — the
        deployment-pipeline move (rebind from the staging agent to the production one).
        Send `agent_id: null` to unbind; unbound numbers ring busy. The agent must live
        in the number's workspace. Rebinding is a routing-table update resolved on the
        next inbound call; nothing about the number itself is reprovisioned.

        Managed `twilio` numbers also accept `transfer_caller_id`, which picks the
        number a transfer target sees (cold and warm alike), and `retry_caller_id_sync`
        to re-apply it after a failed synchronization. Read `caller_id_sync_status` on
        the response. Imported `sip` numbers return 409 for either field because their
        carrier owns the setting.

        Every field here is a number setting, not agent config: changes apply from the
        next call without publishing, and publishing or rolling back the agent never
        changes them. Cold-transfer caller ID applies once `caller_id_sync_status` is
        `synced`.

        `whatsapp` numbers also accept `whatsapp_settings`, a partial object of the
        four switches: `calling_enabled`, `messaging_enabled`, `audio_reply_enabled` and
        `typing_indicator_enabled`. A key you send changes, a key you omit or send as
        `null` stays, and the field itself cannot be `null`. Changing `calling_enabled`
        is also applied at Meta: 409 while the WhatsApp account is not `active`, 502
        when Meta refuses or cannot be reached. Other number types return 409 for
        `whatsapp_settings`, and an unknown key returns 422. When one request carries
        the switches and `label` or `agent_id`, everything is checked first and the
        switches are applied before the label and binding, so a failure at Meta leaves
        all of them unchanged.

        Args:
            agent_id: Agent that answers this number's inbound calls. Explicit null
                unbinds; omit the field to keep the current binding.
            transfer_caller_id: Managed `twilio` numbers only: the caller ID a
                transfer target sees, `agent_number` (this number) or `original_caller`
                (the caller's own number). Applies to cold and warm transfers. It is a
                number setting, not agent config: no publish is needed and agent
                rollbacks leave it alone. Warm transfers follow it from the next call,
                cold transfers once `caller_id_sync_status` is `synced`. The deprecated
                boolean `cold_transfer_use_original_caller` is still accepted in its
                place.
            retry_caller_id_sync: Re-apply the current caller ID policy after a
                failed synchronization.
            whatsapp_settings: `whatsapp` numbers only: a partial object of switches
                (`calling_enabled`, `messaging_enabled`, `audio_reply_enabled`,
                `typing_indicator_enabled`). Keys you send change, keys you omit or send
                as `null` stay. Turning calling on or off is also applied at Meta. The
                field itself cannot be `null`; omit it to change no switch.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "PATCH",
            "/v1/agent/phone-numbers/{phone_number_id}",
            path_params={"phone_number_id": phone_number_id},
            body={
                "label": label,
                "agent_id": agent_id,
                "transfer_caller_id": transfer_caller_id,
                "retry_caller_id_sync": retry_caller_id_sync,
                "whatsapp_settings": whatsapp_settings,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, PhoneNumber)

    def delete(
        self,
        phone_number_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Release a number back to the provider's inventory and stop its monthly fee. What
        was already paid is not refunded. This is irreversible: anyone — including other
        platforms — can buy the number afterwards, so callers who saved it may reach a
        stranger. The number disappears from this API immediately. 409 while a SIP
        config update of an imported number is still running, retry shortly.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "DELETE",
            "/v1/agent/phone-numbers/{phone_number_id}",
            path_params={"phone_number_id": phone_number_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    def update_sip_config(
        self,
        phone_number_id: str,
        *,
        inbound_auth_username: str = OMIT,
        inbound_auth_password: str = OMIT,
        inbound_allowed_addresses: Sequence[str] = OMIT,
        termination_uri: str = OMIT,
        termination_transport: Union[Literal["auto", "udp", "tcp", "tls"], str] = OMIT,
        termination_auth_username: str = OMIT,
        termination_auth_password: str = OMIT,
        termination_headers: Mapping[str, str] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> PhoneNumber:
        """
        Replace the trunk configuration of an imported `sip` number in place: rotate
        digest credentials, change the allowed source addresses, or add, update and
        remove the termination host and its custom SIP headers. Send the complete
        desired configuration; an empty password beside a set username keeps the stored
        one. Trunk ids are stable across updates, so calls in flight are not affected.
        409 for numbers that are not `sip` imports or not active.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "PUT",
            "/v1/agent/phone-numbers/{phone_number_id}/sip-config",
            path_params={"phone_number_id": phone_number_id},
            body={
                "inbound_auth_username": inbound_auth_username,
                "inbound_auth_password": inbound_auth_password,
                "inbound_allowed_addresses": inbound_allowed_addresses,
                "termination_uri": termination_uri,
                "termination_transport": termination_transport,
                "termination_auth_username": termination_auth_username,
                "termination_auth_password": termination_auth_password,
                "termination_headers": termination_headers,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, PhoneNumber)


class AsyncAgentsPhoneNumbersClient:
    """Asynchronous operations of ``client.agents.phone_numbers``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper
        self.available = AsyncAgentsPhoneNumbersAvailableClient(client_wrapper)

    def list(
        self,
        *,
        phone_number: str = OMIT,
        agent_id: str = OMIT,
        cursor: str = OMIT,
        page: int = OMIT,
        include_total: bool = OMIT,
        page_size: int = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncPager[PhoneNumberSummary]:
        """
        List your team's phone numbers, newest first. Released numbers are gone for good
        and never appear. Look an id up by E.164 with `phone_number`, or filter with
        `agent_id` to see one agent's numbers. Paginate with `cursor` (follow
        `next_cursor` while `has_more` is true) or with `page` for offset pagination
        with a `total` count — the two are mutually exclusive.

        Args:
            phone_number: Exact E.164 match, e.g. +14155550123.
            agent_id: Only numbers bound to this agent.
            page: 1-based page number; mutually exclusive with cursor.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/phone-numbers",
            items="phone_numbers",
            model=PhoneNumberSummary,
            query={
                "phone_number": phone_number,
                "agent_id": agent_id,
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
        provider: Literal["twilio", "sip"],
        phone_number: str,
        label: str = OMIT,
        agent_id: Optional[str] = OMIT,
        inbound_auth_username: str = OMIT,
        inbound_auth_password: str = OMIT,
        inbound_allowed_addresses: Sequence[str] = OMIT,
        termination_uri: str = OMIT,
        termination_transport: Union[Literal["auto", "udp", "tcp", "tls"], str] = OMIT,
        termination_auth_username: str = OMIT,
        termination_auth_password: str = OMIT,
        termination_headers: Mapping[str, str] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> PhoneNumber:
        """
        `provider` discriminates two variants. `twilio` buys a number from the
        managed inventory: it lands in your default workspace, any `agent_id` you bind
        must live there too, and its monthly fee is paid in advance. A whole month is
        charged before anything is bought (402 costs you nothing). From the next
        calendar month on the fee is charged on the 1st (UTC), the first time only for
        the part of that month the purchase has not paid. `sip` imports a number you
        already own at your carrier: point your trunk's origination at our SIP host,
        provide inbound authentication (digest and/or source CIDRs) and optionally a
        termination host so the number can place calls; nothing is rented and there is
        no monthly fee. Either way, 409 means the number is already on the platform, and
        502 means the provider or trunk provisioning refused. Nothing is charged and no
        number is added, so pick another number or correct the trunk settings and try
        again. If the provider did not answer, the number can stay in `error` with
        `status_reason` `provisioning_failed`, and releasing it cleans up. 403
        with `reason: phone_number_limit_reached` means your team already holds as many
        numbers as it may. An account that has never added credit holds one.

        Args:
            provider: `twilio` buys from the managed inventory (supports call
                transfer); `sip` imports a number you already own at your carrier; see
                the `sip` request variant.
            phone_number: E.164 number from `GET /v1/agent/available-phone-numbers`,
                e.g. +14155550123.
            agent_id: Bind an agent to answer inbound calls right away.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/phone-numbers",
            body={
                "provider": provider,
                "phone_number": phone_number,
                "label": label,
                "agent_id": agent_id,
                "inbound_auth_username": inbound_auth_username,
                "inbound_auth_password": inbound_auth_password,
                "inbound_allowed_addresses": inbound_allowed_addresses,
                "termination_uri": termination_uri,
                "termination_transport": termination_transport,
                "termination_auth_username": termination_auth_username,
                "termination_auth_password": termination_auth_password,
                "termination_headers": termination_headers,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, PhoneNumber)

    async def get(
        self,
        phone_number_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> PhoneNumber:
        """
        Fetch one phone number, including its current agent binding and provisioning
        status.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "GET",
            "/v1/agent/phone-numbers/{phone_number_id}",
            path_params={"phone_number_id": phone_number_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, PhoneNumber)

    async def update(
        self,
        phone_number_id: str,
        *,
        label: Optional[str] = OMIT,
        agent_id: Optional[str] = OMIT,
        transfer_caller_id: Optional[
            Union[Literal["agent_number", "original_caller"], str]
        ] = OMIT,
        retry_caller_id_sync: bool = OMIT,
        whatsapp_settings: Optional[WhatsAppSettingsParam] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> PhoneNumber:
        """
        Change the label and/or repoint the number at another agent — the
        deployment-pipeline move (rebind from the staging agent to the production one).
        Send `agent_id: null` to unbind; unbound numbers ring busy. The agent must live
        in the number's workspace. Rebinding is a routing-table update resolved on the
        next inbound call; nothing about the number itself is reprovisioned.

        Managed `twilio` numbers also accept `transfer_caller_id`, which picks the
        number a transfer target sees (cold and warm alike), and `retry_caller_id_sync`
        to re-apply it after a failed synchronization. Read `caller_id_sync_status` on
        the response. Imported `sip` numbers return 409 for either field because their
        carrier owns the setting.

        Every field here is a number setting, not agent config: changes apply from the
        next call without publishing, and publishing or rolling back the agent never
        changes them. Cold-transfer caller ID applies once `caller_id_sync_status` is
        `synced`.

        `whatsapp` numbers also accept `whatsapp_settings`, a partial object of the
        four switches: `calling_enabled`, `messaging_enabled`, `audio_reply_enabled` and
        `typing_indicator_enabled`. A key you send changes, a key you omit or send as
        `null` stays, and the field itself cannot be `null`. Changing `calling_enabled`
        is also applied at Meta: 409 while the WhatsApp account is not `active`, 502
        when Meta refuses or cannot be reached. Other number types return 409 for
        `whatsapp_settings`, and an unknown key returns 422. When one request carries
        the switches and `label` or `agent_id`, everything is checked first and the
        switches are applied before the label and binding, so a failure at Meta leaves
        all of them unchanged.

        Args:
            agent_id: Agent that answers this number's inbound calls. Explicit null
                unbinds; omit the field to keep the current binding.
            transfer_caller_id: Managed `twilio` numbers only: the caller ID a
                transfer target sees, `agent_number` (this number) or `original_caller`
                (the caller's own number). Applies to cold and warm transfers. It is a
                number setting, not agent config: no publish is needed and agent
                rollbacks leave it alone. Warm transfers follow it from the next call,
                cold transfers once `caller_id_sync_status` is `synced`. The deprecated
                boolean `cold_transfer_use_original_caller` is still accepted in its
                place.
            retry_caller_id_sync: Re-apply the current caller ID policy after a
                failed synchronization.
            whatsapp_settings: `whatsapp` numbers only: a partial object of switches
                (`calling_enabled`, `messaging_enabled`, `audio_reply_enabled`,
                `typing_indicator_enabled`). Keys you send change, keys you omit or send
                as `null` stay. Turning calling on or off is also applied at Meta. The
                field itself cannot be `null`; omit it to change no switch.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "PATCH",
            "/v1/agent/phone-numbers/{phone_number_id}",
            path_params={"phone_number_id": phone_number_id},
            body={
                "label": label,
                "agent_id": agent_id,
                "transfer_caller_id": transfer_caller_id,
                "retry_caller_id_sync": retry_caller_id_sync,
                "whatsapp_settings": whatsapp_settings,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, PhoneNumber)

    async def delete(
        self,
        phone_number_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Release a number back to the provider's inventory and stop its monthly fee. What
        was already paid is not refunded. This is irreversible: anyone — including other
        platforms — can buy the number afterwards, so callers who saved it may reach a
        stranger. The number disappears from this API immediately. 409 while a SIP
        config update of an imported number is still running, retry shortly.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "DELETE",
            "/v1/agent/phone-numbers/{phone_number_id}",
            path_params={"phone_number_id": phone_number_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    async def update_sip_config(
        self,
        phone_number_id: str,
        *,
        inbound_auth_username: str = OMIT,
        inbound_auth_password: str = OMIT,
        inbound_allowed_addresses: Sequence[str] = OMIT,
        termination_uri: str = OMIT,
        termination_transport: Union[Literal["auto", "udp", "tcp", "tls"], str] = OMIT,
        termination_auth_username: str = OMIT,
        termination_auth_password: str = OMIT,
        termination_headers: Mapping[str, str] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> PhoneNumber:
        """
        Replace the trunk configuration of an imported `sip` number in place: rotate
        digest credentials, change the allowed source addresses, or add, update and
        remove the termination host and its custom SIP headers. Send the complete
        desired configuration; an empty password beside a set username keeps the stored
        one. Trunk ids are stable across updates, so calls in flight are not affected.
        409 for numbers that are not `sip` imports or not active.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "PUT",
            "/v1/agent/phone-numbers/{phone_number_id}/sip-config",
            path_params={"phone_number_id": phone_number_id},
            body={
                "inbound_auth_username": inbound_auth_username,
                "inbound_auth_password": inbound_auth_password,
                "inbound_allowed_addresses": inbound_allowed_addresses,
                "termination_uri": termination_uri,
                "termination_transport": termination_transport,
                "termination_auth_username": termination_auth_username,
                "termination_auth_password": termination_auth_password,
                "termination_headers": termination_headers,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, PhoneNumber)
