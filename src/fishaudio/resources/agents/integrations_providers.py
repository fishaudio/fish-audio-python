# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.integrations.providers``."""

from typing import Optional

from fishaudio.core import (
    AsyncClientWrapper,
    AsyncPager,
    ClientWrapper,
    Page,
    RequestOptions,
)
from fishaudio.types.agents import IntegrationProvider


class AgentsIntegrationsProvidersClient:
    """Synchronous operations of ``client.agents.integrations.providers``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> Page[IntegrationProvider]:
        """
        List the third-party providers an agent can connect to: how each one
        authenticates, what the token form asks for, the tools it adds to an agent and
        the options it offers. A provider with a `credential` takes a pasted token; one
        without it connects in the dashboard, through OAuth or, for a remote MCP server
        (`auth_kind` `mcp`), by its address. An MCP server lists its own tools, so
        `tools` is empty for it here. The catalogue is short, so it comes back in
        one page: `has_more` is always false.

        Args:
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/integration-providers",
            items="providers",
            model=IntegrationProvider,
            request_options=request_options,
        )


class AsyncAgentsIntegrationsProvidersClient:
    """Asynchronous operations of ``client.agents.integrations.providers``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncPager[IntegrationProvider]:
        """
        List the third-party providers an agent can connect to: how each one
        authenticates, what the token form asks for, the tools it adds to an agent and
        the options it offers. A provider with a `credential` takes a pasted token; one
        without it connects in the dashboard, through OAuth or, for a remote MCP server
        (`auth_kind` `mcp`), by its address. An MCP server lists its own tools, so
        `tools` is empty for it here. The catalogue is short, so it comes back in
        one page: `has_more` is always false.

        Args:
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/integration-providers",
            items="providers",
            model=IntegrationProvider,
            request_options=request_options,
        )
