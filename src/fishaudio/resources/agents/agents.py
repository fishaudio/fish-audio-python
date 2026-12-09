# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents``."""

from typing import Optional

from fishaudio.core import AsyncClientWrapper, ClientWrapper, RequestOptions, no_content

from .calls import AgentsCallsClient, AsyncAgentsCallsClient
from .config import AgentsConfigClient, AsyncAgentsConfigClient
from .knowledge import AgentsKnowledgeClient, AsyncAgentsKnowledgeClient
from .sessions import AgentsSessionsClient, AsyncAgentsSessionsClient


class AgentsClient:
    """Synchronous operations of ``client.agents``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper
        self.config = AgentsConfigClient(client_wrapper)
        self.knowledge = AgentsKnowledgeClient(client_wrapper)
        self.sessions = AgentsSessionsClient(client_wrapper)
        self.calls = AgentsCallsClient(client_wrapper)

    def delete(
        self,
        agent_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Delete an agent together with its configuration and version history. Existing
        session records are retained.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "DELETE",
            "/v1/agent/agents/{agent_id}",
            path_params={"agent_id": agent_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)


class AsyncAgentsClient:
    """Asynchronous operations of ``client.agents``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper
        self.config = AsyncAgentsConfigClient(client_wrapper)
        self.knowledge = AsyncAgentsKnowledgeClient(client_wrapper)
        self.sessions = AsyncAgentsSessionsClient(client_wrapper)
        self.calls = AsyncAgentsCallsClient(client_wrapper)

    async def delete(
        self,
        agent_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Delete an agent together with its configuration and version history. Existing
        session records are retained.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "DELETE",
            "/v1/agent/agents/{agent_id}",
            path_params={"agent_id": agent_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)
