# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.tests.tools``."""

from typing import Optional

from fishaudio.core import (
    AsyncClientWrapper,
    AsyncPager,
    ClientWrapper,
    Page,
    RequestOptions,
)
from fishaudio.types.agents import AgentTestTool


class AgentsTestsToolsClient:
    """Synchronous operations of ``client.agents.tests.tools``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        agent_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> Page[AgentTestTool]:
        """
        The tools a test can reference for this agent, exactly what a conversation on
        its draft offers. Use these ids in a test's tool mocks, assertions and
        `referenced_tool`, including integration tools such as
        `google_calendar:create_event` and the system tools the agent has turned on,
        such as `_end_call`. A system tool can be checked but never mocked.

        Args:
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/agents/{agent_id}/test-tools",
            items="tools",
            model=AgentTestTool,
            path_params={"agent_id": agent_id},
            request_options=request_options,
        )


class AsyncAgentsTestsToolsClient:
    """Asynchronous operations of ``client.agents.tests.tools``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        agent_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncPager[AgentTestTool]:
        """
        The tools a test can reference for this agent, exactly what a conversation on
        its draft offers. Use these ids in a test's tool mocks, assertions and
        `referenced_tool`, including integration tools such as
        `google_calendar:create_event` and the system tools the agent has turned on,
        such as `_end_call`. A system tool can be checked but never mocked.

        Args:
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/agents/{agent_id}/test-tools",
            items="tools",
            model=AgentTestTool,
            path_params={"agent_id": agent_id},
            request_options=request_options,
        )
