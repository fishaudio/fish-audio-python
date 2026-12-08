# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.whatsapp_accounts``."""

from typing import Optional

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
from fishaudio.types.agents import WhatsAppAccount


class AgentsWhatsappAccountsClient:
    """Synchronous operations of ``client.agents.whatsapp_accounts``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> Page[WhatsAppAccount]:
        """
        The WhatsApp accounts of your team across all its workspaces, newest first, each
        with its connected numbers. Disconnected accounts are not listed. The list is
        not paginated. `webhook_callback_url` is repeated at the top level and on every
        account.

        Args:
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/whatsapp-accounts",
            items="accounts",
            model=WhatsAppAccount,
            request_options=request_options,
        )

    def create(
        self,
        *,
        app_id: str,
        app_secret: str,
        waba_id: str,
        phone_number_id: str,
        access_token: str,
        label: str = OMIT,
        agent_id: Optional[str] = OMIT,
        pin: Optional[str] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> WhatsAppAccount:
        """
        Connect one WhatsApp Business number through your own Meta app. The number and
        its account are created in your default workspace, and any `agent_id` you bind
        must live there too. Fish checks that the access token belongs to your app and
        carries both WhatsApp permissions, reads the number from Meta, subscribes your
        app to the WABA's webhooks and turns calling on. If Meta refuses to turn calling
        on (for example before Business Verification), the number is still connected
        with `calling_enabled: false` and the reason in its `status_detail`. A second
        number of the same WABA joins the existing account and replaces its stored
        credentials with the ones you send.

        The response is the account with its numbers. To finish, enter its
        `webhook_callback_url` and `webhook_verify_token` in your Meta app's WhatsApp
        webhook settings; once Meta has verified them, `webhook_verified_at` becomes
        non-null (poll `GET /v1/agent/whatsapp-accounts/{account_id}`). `app_secret` and
        `access_token` are write-only and never returned.

        Errors: 422 when the credentials are wrong (the app secret, a token that belongs
        to another app, a missing WhatsApp permission or an expired token; the message
        carries Meta's reason, never the token); 409 when the number is already
        connected to the platform or the WABA is connected in another workspace; 403
        with `reason: phone_number_limit_reached` when your team holds as many numbers
        as it may; 404 when `agent_id` is not an agent of your default workspace; 502
        when Meta cannot be reached, times out or fails (also while it checks your
        credentials, so nothing is known about them: retry later), or refuses a later
        step; 503 when this deployment cannot store credentials. Nothing is stored on
        any of them.

        Args:
            app_id: Id of your Meta app (the one whose webhook you will configure).
            app_secret: Secret of your Meta app. Write-only: stored encrypted, used
                to verify Meta's webhook signatures, never returned.
            waba_id: Id of the WhatsApp Business Account (WABA) the number belongs
                to.
            phone_number_id: Meta's id of the phone number to connect.
            access_token: System User access token issued for your Meta app, with
                the `whatsapp_business_management` and `whatsapp_business_messaging`
                permissions. Write-only: stored encrypted, never returned.
            label: Label of the number. Defaults to the verified business name.
            agent_id: Agent to bind to the number. It must live in your default
                workspace, where the account is created.
            pin: Six-digit two-step verification PIN. Send it only when the number
                still needs to be registered for the Cloud API.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/whatsapp-accounts",
            body={
                "app_id": app_id,
                "app_secret": app_secret,
                "waba_id": waba_id,
                "phone_number_id": phone_number_id,
                "access_token": access_token,
                "label": label,
                "agent_id": agent_id,
                "pin": pin,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, WhatsAppAccount)

    def get(
        self,
        account_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> WhatsAppAccount:
        """
        Fetch one WhatsApp account with its connected numbers. Poll it after connecting
        to watch `webhook_verified_at`: it turns from `null` to a timestamp once Meta
        has verified the callback URL and verify token you entered in your Meta app's
        webhook settings. 404 for an account that does not exist, belongs to another
        team, or was disconnected.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "GET",
            "/v1/agent/whatsapp-accounts/{account_id}",
            path_params={"account_id": account_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, WhatsAppAccount)

    def delete(
        self,
        account_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Disconnect a WhatsApp account: every number under it is released at once and the
        account is revoked (its WABA subscription is cancelled and both stored secrets
        are erased). This cannot be undone: to use the numbers again, connect them anew.
        The account and its numbers disappear from this API immediately. 404 for an
        account that does not exist, belongs to another team, or was already
        disconnected.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "DELETE",
            "/v1/agent/whatsapp-accounts/{account_id}",
            path_params={"account_id": account_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)


class AsyncAgentsWhatsappAccountsClient:
    """Asynchronous operations of ``client.agents.whatsapp_accounts``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncPager[WhatsAppAccount]:
        """
        The WhatsApp accounts of your team across all its workspaces, newest first, each
        with its connected numbers. Disconnected accounts are not listed. The list is
        not paginated. `webhook_callback_url` is repeated at the top level and on every
        account.

        Args:
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/whatsapp-accounts",
            items="accounts",
            model=WhatsAppAccount,
            request_options=request_options,
        )

    async def create(
        self,
        *,
        app_id: str,
        app_secret: str,
        waba_id: str,
        phone_number_id: str,
        access_token: str,
        label: str = OMIT,
        agent_id: Optional[str] = OMIT,
        pin: Optional[str] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> WhatsAppAccount:
        """
        Connect one WhatsApp Business number through your own Meta app. The number and
        its account are created in your default workspace, and any `agent_id` you bind
        must live there too. Fish checks that the access token belongs to your app and
        carries both WhatsApp permissions, reads the number from Meta, subscribes your
        app to the WABA's webhooks and turns calling on. If Meta refuses to turn calling
        on (for example before Business Verification), the number is still connected
        with `calling_enabled: false` and the reason in its `status_detail`. A second
        number of the same WABA joins the existing account and replaces its stored
        credentials with the ones you send.

        The response is the account with its numbers. To finish, enter its
        `webhook_callback_url` and `webhook_verify_token` in your Meta app's WhatsApp
        webhook settings; once Meta has verified them, `webhook_verified_at` becomes
        non-null (poll `GET /v1/agent/whatsapp-accounts/{account_id}`). `app_secret` and
        `access_token` are write-only and never returned.

        Errors: 422 when the credentials are wrong (the app secret, a token that belongs
        to another app, a missing WhatsApp permission or an expired token; the message
        carries Meta's reason, never the token); 409 when the number is already
        connected to the platform or the WABA is connected in another workspace; 403
        with `reason: phone_number_limit_reached` when your team holds as many numbers
        as it may; 404 when `agent_id` is not an agent of your default workspace; 502
        when Meta cannot be reached, times out or fails (also while it checks your
        credentials, so nothing is known about them: retry later), or refuses a later
        step; 503 when this deployment cannot store credentials. Nothing is stored on
        any of them.

        Args:
            app_id: Id of your Meta app (the one whose webhook you will configure).
            app_secret: Secret of your Meta app. Write-only: stored encrypted, used
                to verify Meta's webhook signatures, never returned.
            waba_id: Id of the WhatsApp Business Account (WABA) the number belongs
                to.
            phone_number_id: Meta's id of the phone number to connect.
            access_token: System User access token issued for your Meta app, with
                the `whatsapp_business_management` and `whatsapp_business_messaging`
                permissions. Write-only: stored encrypted, never returned.
            label: Label of the number. Defaults to the verified business name.
            agent_id: Agent to bind to the number. It must live in your default
                workspace, where the account is created.
            pin: Six-digit two-step verification PIN. Send it only when the number
                still needs to be registered for the Cloud API.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/whatsapp-accounts",
            body={
                "app_id": app_id,
                "app_secret": app_secret,
                "waba_id": waba_id,
                "phone_number_id": phone_number_id,
                "access_token": access_token,
                "label": label,
                "agent_id": agent_id,
                "pin": pin,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, WhatsAppAccount)

    async def get(
        self,
        account_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> WhatsAppAccount:
        """
        Fetch one WhatsApp account with its connected numbers. Poll it after connecting
        to watch `webhook_verified_at`: it turns from `null` to a timestamp once Meta
        has verified the callback URL and verify token you entered in your Meta app's
        webhook settings. 404 for an account that does not exist, belongs to another
        team, or was disconnected.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "GET",
            "/v1/agent/whatsapp-accounts/{account_id}",
            path_params={"account_id": account_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, WhatsAppAccount)

    async def delete(
        self,
        account_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Disconnect a WhatsApp account: every number under it is released at once and the
        account is revoked (its WABA subscription is cancelled and both stored secrets
        are erased). This cannot be undone: to use the numbers again, connect them anew.
        The account and its numbers disappear from this API immediately. 404 for an
        account that does not exist, belongs to another team, or was already
        disconnected.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "DELETE",
            "/v1/agent/whatsapp-accounts/{account_id}",
            path_params={"account_id": account_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)
