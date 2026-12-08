# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.integrations``."""

from fishaudio.core import AsyncClientWrapper, ClientWrapper

from .integrations_connections import (
    AgentsIntegrationsConnectionsClient,
    AsyncAgentsIntegrationsConnectionsClient,
)
from .integrations_providers import (
    AgentsIntegrationsProvidersClient,
    AsyncAgentsIntegrationsProvidersClient,
)


class AgentsIntegrationsClient:
    """Synchronous operations of ``client.agents.integrations``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper
        self.providers = AgentsIntegrationsProvidersClient(client_wrapper)
        self.connections = AgentsIntegrationsConnectionsClient(client_wrapper)


class AsyncAgentsIntegrationsClient:
    """Asynchronous operations of ``client.agents.integrations``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper
        self.providers = AsyncAgentsIntegrationsProvidersClient(client_wrapper)
        self.connections = AsyncAgentsIntegrationsConnectionsClient(client_wrapper)
