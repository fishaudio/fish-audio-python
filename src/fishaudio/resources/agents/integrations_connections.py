# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.integrations.connections``."""

from collections.abc import Mapping, Sequence
from typing import Any, Optional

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
    AgentIntegrationAttachment,
    AgentIntegrationPreToolSpeechParam,
    IntegrationConnection,
)


class AgentsIntegrationsConnectionsClient:
    """Synchronous operations of ``client.agents.integrations.connections``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        provider_key: str = OMIT,
        cursor: str = OMIT,
        page: int = OMIT,
        include_total: bool = OMIT,
        page_size: int = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> Page[IntegrationConnection]:
        """
        List your team's integration connections across all workspaces, newest first.
        Each connection says which workspace it lives in and which agents have it
        attached (`used_by`, counted within the connection's own workspace). Credentials
        are never returned. Filter with `provider_key`. Paginate with `cursor` (follow
        `next_cursor` while `has_more` is true) or with `page` for offset pagination
        with a `total` count — the two are mutually exclusive.

        Args:
            provider_key: Only connections of this provider, e.g. `calcom`.
            page: 1-based page number; mutually exclusive with cursor.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/integration-connections",
            items="connections",
            model=IntegrationConnection,
            query={
                "provider_key": provider_key,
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
        credential: str,
        provider_key: str,
        name: Optional[str] = OMIT,
        options: Optional[Mapping[str, Any]] = OMIT,
        workspace_id: Optional[str] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> IntegrationConnection:
        """
        Connect a provider with a token you paste: Cal.com or Calendly. Fish checks the
        token with the provider first, read-only, and stores it encrypted only if the
        check passes. The connection is created in `workspace_id`, or in the default
        workspace of the API key's owner when you leave it out, and comes back without
        the token. A `workspace_id` that is not one of your team's returns 404.

        Only providers that take a token can be created here: Cal.com and Calendly.
        Google Calendar connects through OAuth; connect it in the dashboard (asking for
        it here returns 422 with reason `oauth_provider`). A `provider_key` Fish does
        not know also returns 422, as does a token the provider refuses: the response
        carries `reason` (for example `not_connected` or `missing_scope`) and a
        `message` you can show.

        Each team can make 30 of these calls per minute; the 31st within the same minute
        returns 429 and the count starts again the next minute.

        Args:
            provider_key: `calcom` or `calendly`. `google_calendar` connects through
                OAuth in the dashboard.
            workspace_id: The workspace the connection is created in. Defaults to
                the default workspace of the API key's owner.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/integration-connections",
            body={
                "name": name,
                "credential": credential,
                "options": options,
                "provider_key": provider_key,
                "workspace_id": workspace_id,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, IntegrationConnection)

    def get(
        self,
        connection_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> IntegrationConnection:
        """
        Fetch one integration connection of your team: its status, the account it
        belongs to, its settings and the agents that have it attached. Credentials are
        never returned.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "GET",
            "/v1/agent/integration-connections/{connection_id}",
            path_params={"connection_id": connection_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, IntegrationConnection)

    def update(
        self,
        connection_id: str,
        *,
        name: Optional[str] = OMIT,
        settings: Optional[Mapping[str, Any]] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> IntegrationConnection:
        """
        Rename a connection or change its settings. Leave a field out to keep its value;
        sending `null` is a 422. `settings` is merged into the stored settings key by
        key rather than replacing them. A setting the provider knows is checked: a value
        of the wrong kind or out of range is a 422. A setting key the provider does not
        know is not rejected; it is stored as sent and has no effect on the connection's
        tools. Renaming also updates the connection name shown in the draft config of
        every agent that has it attached; published versions keep the name they were
        published with. Works on any of your team's connections, including Google
        Calendar ones connected in the dashboard.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "PATCH",
            "/v1/agent/integration-connections/{connection_id}",
            path_params={"connection_id": connection_id},
            body={"name": name, "settings": settings},
            retry="never",
            request_options=request_options,
        )
        return parse(response, IntegrationConnection)

    def delete(
        self,
        connection_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Delete a connection. It is refused with 409 while any agent's draft config still
        has it attached; detach it from those agents first (the 409 names them). A
        connection that only a published version still uses can be deleted, but calls on
        that version can no longer use its tools, and rolling back to it is refused with
        409. The provider token is not revoked for connections created with a pasted
        token; revoke it at the provider. Deleting is permanent.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "DELETE",
            "/v1/agent/integration-connections/{connection_id}",
            path_params={"connection_id": connection_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    def attach(
        self,
        connection_id: str,
        agent_id: str,
        *,
        enabled_tools: Optional[Sequence[str]] = OMIT,
        confirm_before_write: Optional[bool] = OMIT,
        pre_tool_speech: Optional[AgentIntegrationPreToolSpeechParam] = OMIT,
        settings: Optional[Mapping[str, Any]] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentIntegrationAttachment:
        """
        Attach a connection to an agent, or change the settings of an attachment the
        agent already has. The agent must be in the connection's workspace, otherwise it
        is a 404 "Agent not found".

        A new attachment starts from defaults for the fields you leave out: the
        provider's default tools enabled, `confirm_before_write` true and
        `pre_tool_speech` `{"mode": "auto"}`. For an existing attachment only the fields
        you send change; `settings` is merged into the stored settings. Send `{}` to
        attach with all defaults. A null value is rejected (omit the field to keep it),
        and so are unknown tool names and `pre_tool_speech.mode: "static"`.

        This writes the agent's draft, like the config PATCH: calls use the
        attachment after you publish the agent. The draft's `config_hash` changes,
        so a publish that still sends the earlier `expected_config_hash` gets a
        409. Read what an agent has attached from `tools.integrations` in its
        config.

        Args:
            pre_tool_speech: What the caller hears as one of this attachment's tools
                starts, one setting for all of them. `auto` (the default for a
                new attachment): the platform decides for each call whether a line is
                worth saying, and the model writes the line when one is said. `off`:
                nothing (what an attachment made before this field reads as).
            request_options: Request-level overrides
        """
        response = self._client.send(
            "PUT",
            "/v1/agent/integration-connections/{connection_id}/agents/{agent_id}",
            path_params={"connection_id": connection_id, "agent_id": agent_id},
            body={
                "enabled_tools": enabled_tools,
                "confirm_before_write": confirm_before_write,
                "pre_tool_speech": pre_tool_speech,
                "settings": settings,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentIntegrationAttachment)

    def detach(
        self,
        connection_id: str,
        agent_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Remove a connection from an agent's draft. It is a 404 when the agent does not
        have the connection attached ("Integration is not attached to this agent"), or
        when the agent is not in the connection's workspace.

        This writes the agent's draft: published versions keep the attachment until you
        publish again. The draft's `config_hash` changes, so a publish that still sends
        the earlier `expected_config_hash` gets a 409.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "DELETE",
            "/v1/agent/integration-connections/{connection_id}/agents/{agent_id}",
            path_params={"connection_id": connection_id, "agent_id": agent_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    def update_credentials(
        self,
        connection_id: str,
        *,
        credential: str,
        request_options: Optional[RequestOptions] = None,
    ) -> IntegrationConnection:
        """
        Swap the token of a Cal.com or Calendly connection in place. The connection
        keeps its id and stays attached to its agents. Fish checks the new token with
        the provider first, read-only: it must belong to the same provider account,
        otherwise the call returns 422 with reason `account_mismatch` and the old token
        stays. A Google Calendar connection has no token to replace: it returns 422 with
        reason `oauth_connection`; reconnect it in the dashboard. A connection of
        another team returns 404.

        Each team can make 30 of these calls per minute; the 31st within the same minute
        returns 429 and the count starts again the next minute.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "PUT",
            "/v1/agent/integration-connections/{connection_id}/credentials",
            path_params={"connection_id": connection_id},
            body={"credential": credential},
            retry="never",
            request_options=request_options,
        )
        return parse(response, IntegrationConnection)


class AsyncAgentsIntegrationsConnectionsClient:
    """Asynchronous operations of ``client.agents.integrations.connections``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        provider_key: str = OMIT,
        cursor: str = OMIT,
        page: int = OMIT,
        include_total: bool = OMIT,
        page_size: int = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncPager[IntegrationConnection]:
        """
        List your team's integration connections across all workspaces, newest first.
        Each connection says which workspace it lives in and which agents have it
        attached (`used_by`, counted within the connection's own workspace). Credentials
        are never returned. Filter with `provider_key`. Paginate with `cursor` (follow
        `next_cursor` while `has_more` is true) or with `page` for offset pagination
        with a `total` count — the two are mutually exclusive.

        Args:
            provider_key: Only connections of this provider, e.g. `calcom`.
            page: 1-based page number; mutually exclusive with cursor.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/integration-connections",
            items="connections",
            model=IntegrationConnection,
            query={
                "provider_key": provider_key,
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
        credential: str,
        provider_key: str,
        name: Optional[str] = OMIT,
        options: Optional[Mapping[str, Any]] = OMIT,
        workspace_id: Optional[str] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> IntegrationConnection:
        """
        Connect a provider with a token you paste: Cal.com or Calendly. Fish checks the
        token with the provider first, read-only, and stores it encrypted only if the
        check passes. The connection is created in `workspace_id`, or in the default
        workspace of the API key's owner when you leave it out, and comes back without
        the token. A `workspace_id` that is not one of your team's returns 404.

        Only providers that take a token can be created here: Cal.com and Calendly.
        Google Calendar connects through OAuth; connect it in the dashboard (asking for
        it here returns 422 with reason `oauth_provider`). A `provider_key` Fish does
        not know also returns 422, as does a token the provider refuses: the response
        carries `reason` (for example `not_connected` or `missing_scope`) and a
        `message` you can show.

        Each team can make 30 of these calls per minute; the 31st within the same minute
        returns 429 and the count starts again the next minute.

        Args:
            provider_key: `calcom` or `calendly`. `google_calendar` connects through
                OAuth in the dashboard.
            workspace_id: The workspace the connection is created in. Defaults to
                the default workspace of the API key's owner.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/integration-connections",
            body={
                "name": name,
                "credential": credential,
                "options": options,
                "provider_key": provider_key,
                "workspace_id": workspace_id,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, IntegrationConnection)

    async def get(
        self,
        connection_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> IntegrationConnection:
        """
        Fetch one integration connection of your team: its status, the account it
        belongs to, its settings and the agents that have it attached. Credentials are
        never returned.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "GET",
            "/v1/agent/integration-connections/{connection_id}",
            path_params={"connection_id": connection_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, IntegrationConnection)

    async def update(
        self,
        connection_id: str,
        *,
        name: Optional[str] = OMIT,
        settings: Optional[Mapping[str, Any]] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> IntegrationConnection:
        """
        Rename a connection or change its settings. Leave a field out to keep its value;
        sending `null` is a 422. `settings` is merged into the stored settings key by
        key rather than replacing them. A setting the provider knows is checked: a value
        of the wrong kind or out of range is a 422. A setting key the provider does not
        know is not rejected; it is stored as sent and has no effect on the connection's
        tools. Renaming also updates the connection name shown in the draft config of
        every agent that has it attached; published versions keep the name they were
        published with. Works on any of your team's connections, including Google
        Calendar ones connected in the dashboard.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "PATCH",
            "/v1/agent/integration-connections/{connection_id}",
            path_params={"connection_id": connection_id},
            body={"name": name, "settings": settings},
            retry="never",
            request_options=request_options,
        )
        return parse(response, IntegrationConnection)

    async def delete(
        self,
        connection_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Delete a connection. It is refused with 409 while any agent's draft config still
        has it attached; detach it from those agents first (the 409 names them). A
        connection that only a published version still uses can be deleted, but calls on
        that version can no longer use its tools, and rolling back to it is refused with
        409. The provider token is not revoked for connections created with a pasted
        token; revoke it at the provider. Deleting is permanent.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "DELETE",
            "/v1/agent/integration-connections/{connection_id}",
            path_params={"connection_id": connection_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    async def attach(
        self,
        connection_id: str,
        agent_id: str,
        *,
        enabled_tools: Optional[Sequence[str]] = OMIT,
        confirm_before_write: Optional[bool] = OMIT,
        pre_tool_speech: Optional[AgentIntegrationPreToolSpeechParam] = OMIT,
        settings: Optional[Mapping[str, Any]] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentIntegrationAttachment:
        """
        Attach a connection to an agent, or change the settings of an attachment the
        agent already has. The agent must be in the connection's workspace, otherwise it
        is a 404 "Agent not found".

        A new attachment starts from defaults for the fields you leave out: the
        provider's default tools enabled, `confirm_before_write` true and
        `pre_tool_speech` `{"mode": "auto"}`. For an existing attachment only the fields
        you send change; `settings` is merged into the stored settings. Send `{}` to
        attach with all defaults. A null value is rejected (omit the field to keep it),
        and so are unknown tool names and `pre_tool_speech.mode: "static"`.

        This writes the agent's draft, like the config PATCH: calls use the
        attachment after you publish the agent. The draft's `config_hash` changes,
        so a publish that still sends the earlier `expected_config_hash` gets a
        409. Read what an agent has attached from `tools.integrations` in its
        config.

        Args:
            pre_tool_speech: What the caller hears as one of this attachment's tools
                starts, one setting for all of them. `auto` (the default for a
                new attachment): the platform decides for each call whether a line is
                worth saying, and the model writes the line when one is said. `off`:
                nothing (what an attachment made before this field reads as).
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "PUT",
            "/v1/agent/integration-connections/{connection_id}/agents/{agent_id}",
            path_params={"connection_id": connection_id, "agent_id": agent_id},
            body={
                "enabled_tools": enabled_tools,
                "confirm_before_write": confirm_before_write,
                "pre_tool_speech": pre_tool_speech,
                "settings": settings,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentIntegrationAttachment)

    async def detach(
        self,
        connection_id: str,
        agent_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Remove a connection from an agent's draft. It is a 404 when the agent does not
        have the connection attached ("Integration is not attached to this agent"), or
        when the agent is not in the connection's workspace.

        This writes the agent's draft: published versions keep the attachment until you
        publish again. The draft's `config_hash` changes, so a publish that still sends
        the earlier `expected_config_hash` gets a 409.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "DELETE",
            "/v1/agent/integration-connections/{connection_id}/agents/{agent_id}",
            path_params={"connection_id": connection_id, "agent_id": agent_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    async def update_credentials(
        self,
        connection_id: str,
        *,
        credential: str,
        request_options: Optional[RequestOptions] = None,
    ) -> IntegrationConnection:
        """
        Swap the token of a Cal.com or Calendly connection in place. The connection
        keeps its id and stays attached to its agents. Fish checks the new token with
        the provider first, read-only: it must belong to the same provider account,
        otherwise the call returns 422 with reason `account_mismatch` and the old token
        stays. A Google Calendar connection has no token to replace: it returns 422 with
        reason `oauth_connection`; reconnect it in the dashboard. A connection of
        another team returns 404.

        Each team can make 30 of these calls per minute; the 31st within the same minute
        returns 429 and the count starts again the next minute.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "PUT",
            "/v1/agent/integration-connections/{connection_id}/credentials",
            path_params={"connection_id": connection_id},
            body={"credential": credential},
            retry="never",
            request_options=request_options,
        )
        return parse(response, IntegrationConnection)
