# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.tests.settings``."""

from typing import Optional

from fishaudio.core import (
    OMIT,
    AsyncClientWrapper,
    ClientWrapper,
    RequestOptions,
    parse,
)
from fishaudio.types.agents import AgentTestJudgeParam, AgentTestSettings


class AgentsTestsSettingsClient:
    """Synchronous operations of ``client.agents.tests.settings``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def get(
        self,
        *,
        workspace_id: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTestSettings:
        """
        Get the Tests settings of a workspace, the defaults every test in it uses unless
        the test sets its own. `judge` judges the Single Turn and Simulation tests
        without a `judge` of their own.

        Args:
            workspace_id: The workspace whose settings to use. Required when your
                team has more than one workspace.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "GET",
            "/v1/agent/test-settings",
            query={"workspace_id": workspace_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentTestSettings)

    def update(
        self,
        *,
        judge: Optional[AgentTestJudgeParam] = OMIT,
        workspace_id: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTestSettings:
        """
        Change the Tests settings of a workspace. Only the fields you send change. A
        test run picks its judge when it starts, so runs already started keep the judge
        they started with.

        Args:
            judge: Null goes back to the platform default. Left out, unchanged.
            workspace_id: The workspace whose settings to use. Required when your
                team has more than one workspace.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "PATCH",
            "/v1/agent/test-settings",
            query={"workspace_id": workspace_id},
            body={"judge": judge},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentTestSettings)


class AsyncAgentsTestsSettingsClient:
    """Asynchronous operations of ``client.agents.tests.settings``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    async def get(
        self,
        *,
        workspace_id: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTestSettings:
        """
        Get the Tests settings of a workspace, the defaults every test in it uses unless
        the test sets its own. `judge` judges the Single Turn and Simulation tests
        without a `judge` of their own.

        Args:
            workspace_id: The workspace whose settings to use. Required when your
                team has more than one workspace.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "GET",
            "/v1/agent/test-settings",
            query={"workspace_id": workspace_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentTestSettings)

    async def update(
        self,
        *,
        judge: Optional[AgentTestJudgeParam] = OMIT,
        workspace_id: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTestSettings:
        """
        Change the Tests settings of a workspace. Only the fields you send change. A
        test run picks its judge when it starts, so runs already started keep the judge
        they started with.

        Args:
            judge: Null goes back to the platform default. Left out, unchanged.
            workspace_id: The workspace whose settings to use. Required when your
                team has more than one workspace.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "PATCH",
            "/v1/agent/test-settings",
            query={"workspace_id": workspace_id},
            body={"judge": judge},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentTestSettings)
