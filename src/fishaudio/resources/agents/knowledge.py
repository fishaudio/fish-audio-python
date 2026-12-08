# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.knowledge``."""

from fishaudio.core import AsyncClientWrapper, ClientWrapper

from .knowledge_folders import (
    AgentsKnowledgeFoldersClient,
    AsyncAgentsKnowledgeFoldersClient,
)
from .knowledge_sources import (
    AgentsKnowledgeSourcesClient,
    AsyncAgentsKnowledgeSourcesClient,
)


class AgentsKnowledgeClient:
    """Synchronous operations of ``client.agents.knowledge``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper
        self.sources = AgentsKnowledgeSourcesClient(client_wrapper)
        self.folders = AgentsKnowledgeFoldersClient(client_wrapper)


class AsyncAgentsKnowledgeClient:
    """Asynchronous operations of ``client.agents.knowledge``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper
        self.sources = AsyncAgentsKnowledgeSourcesClient(client_wrapper)
        self.folders = AsyncAgentsKnowledgeFoldersClient(client_wrapper)
