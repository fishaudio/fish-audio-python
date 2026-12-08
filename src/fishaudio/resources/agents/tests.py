# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.tests``."""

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
    AgentTest,
    AgentTestJudgeParam,
    AgentTestMessageParam,
    AgentTestReferencedToolParam,
    AgentTestSimulationConfigParam,
    AgentTestSummary,
    AgentTestToolParameterParam,
)

from .tests_batches import AgentsTestsBatchesClient, AsyncAgentsTestsBatchesClient
from .tests_folders import AgentsTestsFoldersClient, AsyncAgentsTestsFoldersClient
from .tests_runs import AgentsTestsRunsClient, AsyncAgentsTestsRunsClient
from .tests_settings import AgentsTestsSettingsClient, AsyncAgentsTestsSettingsClient
from .tests_tools import AgentsTestsToolsClient, AsyncAgentsTestsToolsClient


class AgentsTestsClient:
    """Synchronous operations of ``client.agents.tests``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper
        self.settings = AgentsTestsSettingsClient(client_wrapper)
        self.folders = AgentsTestsFoldersClient(client_wrapper)
        self.batches = AgentsTestsBatchesClient(client_wrapper)
        self.tools = AgentsTestsToolsClient(client_wrapper)
        self.runs = AgentsTestsRunsClient(client_wrapper)

    def list(
        self,
        *,
        search: str = OMIT,
        agent_id: str = OMIT,
        folder_id: str = OMIT,
        test_type: Union[Literal["next_reply", "tool", "simulation"], str] = OMIT,
        cursor: str = OMIT,
        page: int = OMIT,
        include_total: bool = OMIT,
        page_size: int = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> Page[AgentTestSummary]:
        """
        List your team's tests, newest first. Filter with `agent_id` to see the tests
        attached to one agent, and with `folder_id` to see the tests in one test folder.
        Tests outside any folder have a null `folder_id`. Paginate with `cursor` (follow
        `next_cursor` while `has_more` is true) or with `page` for offset pagination
        with a `total` count. The two are mutually exclusive.

        Args:
            search: Case-insensitive match on name.
            agent_id: Only tests attached to this agent.
            folder_id: Only tests in this test folder. `root` or an empty value does
                not filter. An id that is not a folder lists nothing.
            page: 1-based page number, mutually exclusive with cursor.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/tests",
            items="tests",
            model=AgentTestSummary,
            query={
                "search": search,
                "agent_id": agent_id,
                "folder_id": folder_id,
                "test_type": test_type,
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
        name: str,
        test_type: Union[Literal["next_reply", "tool", "simulation"], str] = OMIT,
        folder_id: Optional[str] = OMIT,
        conversation: Sequence[AgentTestMessageParam] = OMIT,
        expectation: str = OMIT,
        success_examples: Sequence[str] = OMIT,
        failure_examples: Sequence[str] = OMIT,
        referenced_tool: Optional[AgentTestReferencedToolParam] = OMIT,
        tool_parameters: Sequence[AgentTestToolParameterParam] = OMIT,
        verify_absence: bool = OMIT,
        simulation: Optional[AgentTestSimulationConfigParam] = OMIT,
        channel: Optional[
            Union[Literal["web_voice", "phone_inbound", "phone_outbound"], str]
        ] = OMIT,
        dynamic_variables: Mapping[str, Union[str, int, float, bool]] = OMIT,
        judge: Optional[AgentTestJudgeParam] = OMIT,
        agent_ids: Sequence[str] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTest:
        """
        Create a test: `next_reply` judges the agent's next reply against an
        expectation, `tool` checks the tool the agent calls next, and `simulation` lets
        a simulated user hold a whole conversation that is scored against success
        conditions. Pass `agent_ids` to attach the test right away. `channel` sets the
        channel a `next_reply` or `tool` test plays.

        The body of `GET /v1/agent/tests/{test_id}` posts back as is, so tests can be
        exported and imported. Tool references use your workspace's tool ids (list them
        with `GET /v1/agent/agents/{agent_id}/test-tools`), so an export imports cleanly
        within the same team and needs its tool ids remapped elsewhere. System tools go
        by their tool name, the same in every team. `folder_id` puts the test in a test
        folder of the workspace it is created in. An id that is no folder there, as in
        an export from another team, is ignored and the test is created outside any
        folder.

        Args:
            folder_id: The test folder to put the test in
                (`/v1/agent/test-folders`). null, an empty value and `root` all mean
                outside any folder. An id that is not a folder of the workspace the test
                is created in is ignored, and the test is created outside any folder.
            channel: The channel a `next_reply` or `tool` test plays, `web_voice`
                when left out. The agent speaks and has the tools as on that channel:
                client tools on `web_voice` only, `_transfer_call` on the two phone
                channels, `_press_keys` and `_skip_turn` on `phone_outbound`. A `tool`
                test cannot reference a tool its channel lacks. A `simulation` test has
                its own in `simulation.channel`.
            judge: The judge of a `next_reply` or `simulation` test. Null follows
                the workspace's Tests settings (`GET /v1/agent/test-settings`). A `tool`
                test has no judge, it is null there.
            agent_ids: Agents to attach the test to. They must all be in one
                workspace, and the test is created there. Without agents the test goes
                into the API key owner's default workspace.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/tests",
            body={
                "name": name,
                "test_type": test_type,
                "folder_id": folder_id,
                "conversation": conversation,
                "expectation": expectation,
                "success_examples": success_examples,
                "failure_examples": failure_examples,
                "referenced_tool": referenced_tool,
                "tool_parameters": tool_parameters,
                "verify_absence": verify_absence,
                "simulation": simulation,
                "channel": channel,
                "dynamic_variables": dynamic_variables,
                "judge": judge,
                "agent_ids": agent_ids,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentTest)

    def get(
        self,
        test_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTest:
        """
        Fetch one test's full definition. The body is also the export format: post it to
        `POST /v1/agent/tests` to create a copy.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "GET",
            "/v1/agent/tests/{test_id}",
            path_params={"test_id": test_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentTest)

    def update(
        self,
        test_id: str,
        *,
        name: Optional[str] = OMIT,
        test_type: Optional[
            Union[Literal["next_reply", "tool", "simulation"], str]
        ] = OMIT,
        folder_id: Optional[str] = OMIT,
        conversation: Optional[Sequence[AgentTestMessageParam]] = OMIT,
        expectation: Optional[str] = OMIT,
        success_examples: Optional[Sequence[str]] = OMIT,
        failure_examples: Optional[Sequence[str]] = OMIT,
        referenced_tool: Optional[AgentTestReferencedToolParam] = OMIT,
        tool_parameters: Optional[Sequence[AgentTestToolParameterParam]] = OMIT,
        verify_absence: Optional[bool] = OMIT,
        simulation: Optional[AgentTestSimulationConfigParam] = OMIT,
        channel: Optional[
            Union[Literal["web_voice", "phone_inbound", "phone_outbound"], str]
        ] = OMIT,
        dynamic_variables: Optional[Mapping[str, Union[str, int, float, bool]]] = OMIT,
        judge: Optional[AgentTestJudgeParam] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTest:
        """
        Patch test fields. Omitted fields keep their value and null is rejected, except
        `referenced_tool: null`, which turns a `tool` test into a check that the agent
        calls no tool at all, and `folder_id: null`, which takes the test out of its
        folder. A request that only sends `folder_id` moves the test and leaves its
        `updated_at`. Attach and detach agents with `PUT` and `DELETE
        /v1/agent/agents/{agent_id}/tests/{test_id}`.

        Args:
            folder_id: The test folder to put the test in
                (`/v1/agent/test-folders`). null, an empty value and `root` all mean
                outside any folder. Leave it out to keep the test where it is. A folder
                that does not exist is a 404.
            channel: The channel a `next_reply` or `tool` test plays. `null` puts it
                back on `web_voice`.
            judge: The judge of a `next_reply` or `simulation` test. Null follows
                the workspace's Tests settings (`GET /v1/agent/test-settings`). A `tool`
                test has no judge, it is null there. Left out, the test keeps its judge.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "PATCH",
            "/v1/agent/tests/{test_id}",
            path_params={"test_id": test_id},
            body={
                "name": name,
                "test_type": test_type,
                "folder_id": folder_id,
                "conversation": conversation,
                "expectation": expectation,
                "success_examples": success_examples,
                "failure_examples": failure_examples,
                "referenced_tool": referenced_tool,
                "tool_parameters": tool_parameters,
                "verify_absence": verify_absence,
                "simulation": simulation,
                "channel": channel,
                "dynamic_variables": dynamic_variables,
                "judge": judge,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentTest)

    def delete(
        self,
        test_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Delete a test and detach it from every agent. Its past runs stay readable.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "DELETE",
            "/v1/agent/tests/{test_id}",
            path_params={"test_id": test_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    def attach(
        self,
        agent_id: str,
        test_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Attach a test to an agent so the agent's test runs include it. Attaching an
        attached test does nothing. The agent and the test must be in the same
        workspace.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "PUT",
            "/v1/agent/agents/{agent_id}/tests/{test_id}",
            path_params={"agent_id": agent_id, "test_id": test_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    def detach(
        self,
        agent_id: str,
        test_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Detach a test from an agent. The test itself stays in your library. Detaching a
        test that is not attached does nothing.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "DELETE",
            "/v1/agent/agents/{agent_id}/tests/{test_id}",
            path_params={"agent_id": agent_id, "test_id": test_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)


class AsyncAgentsTestsClient:
    """Asynchronous operations of ``client.agents.tests``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper
        self.settings = AsyncAgentsTestsSettingsClient(client_wrapper)
        self.folders = AsyncAgentsTestsFoldersClient(client_wrapper)
        self.batches = AsyncAgentsTestsBatchesClient(client_wrapper)
        self.tools = AsyncAgentsTestsToolsClient(client_wrapper)
        self.runs = AsyncAgentsTestsRunsClient(client_wrapper)

    def list(
        self,
        *,
        search: str = OMIT,
        agent_id: str = OMIT,
        folder_id: str = OMIT,
        test_type: Union[Literal["next_reply", "tool", "simulation"], str] = OMIT,
        cursor: str = OMIT,
        page: int = OMIT,
        include_total: bool = OMIT,
        page_size: int = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncPager[AgentTestSummary]:
        """
        List your team's tests, newest first. Filter with `agent_id` to see the tests
        attached to one agent, and with `folder_id` to see the tests in one test folder.
        Tests outside any folder have a null `folder_id`. Paginate with `cursor` (follow
        `next_cursor` while `has_more` is true) or with `page` for offset pagination
        with a `total` count. The two are mutually exclusive.

        Args:
            search: Case-insensitive match on name.
            agent_id: Only tests attached to this agent.
            folder_id: Only tests in this test folder. `root` or an empty value does
                not filter. An id that is not a folder lists nothing.
            page: 1-based page number, mutually exclusive with cursor.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/tests",
            items="tests",
            model=AgentTestSummary,
            query={
                "search": search,
                "agent_id": agent_id,
                "folder_id": folder_id,
                "test_type": test_type,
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
        name: str,
        test_type: Union[Literal["next_reply", "tool", "simulation"], str] = OMIT,
        folder_id: Optional[str] = OMIT,
        conversation: Sequence[AgentTestMessageParam] = OMIT,
        expectation: str = OMIT,
        success_examples: Sequence[str] = OMIT,
        failure_examples: Sequence[str] = OMIT,
        referenced_tool: Optional[AgentTestReferencedToolParam] = OMIT,
        tool_parameters: Sequence[AgentTestToolParameterParam] = OMIT,
        verify_absence: bool = OMIT,
        simulation: Optional[AgentTestSimulationConfigParam] = OMIT,
        channel: Optional[
            Union[Literal["web_voice", "phone_inbound", "phone_outbound"], str]
        ] = OMIT,
        dynamic_variables: Mapping[str, Union[str, int, float, bool]] = OMIT,
        judge: Optional[AgentTestJudgeParam] = OMIT,
        agent_ids: Sequence[str] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTest:
        """
        Create a test: `next_reply` judges the agent's next reply against an
        expectation, `tool` checks the tool the agent calls next, and `simulation` lets
        a simulated user hold a whole conversation that is scored against success
        conditions. Pass `agent_ids` to attach the test right away. `channel` sets the
        channel a `next_reply` or `tool` test plays.

        The body of `GET /v1/agent/tests/{test_id}` posts back as is, so tests can be
        exported and imported. Tool references use your workspace's tool ids (list them
        with `GET /v1/agent/agents/{agent_id}/test-tools`), so an export imports cleanly
        within the same team and needs its tool ids remapped elsewhere. System tools go
        by their tool name, the same in every team. `folder_id` puts the test in a test
        folder of the workspace it is created in. An id that is no folder there, as in
        an export from another team, is ignored and the test is created outside any
        folder.

        Args:
            folder_id: The test folder to put the test in
                (`/v1/agent/test-folders`). null, an empty value and `root` all mean
                outside any folder. An id that is not a folder of the workspace the test
                is created in is ignored, and the test is created outside any folder.
            channel: The channel a `next_reply` or `tool` test plays, `web_voice`
                when left out. The agent speaks and has the tools as on that channel:
                client tools on `web_voice` only, `_transfer_call` on the two phone
                channels, `_press_keys` and `_skip_turn` on `phone_outbound`. A `tool`
                test cannot reference a tool its channel lacks. A `simulation` test has
                its own in `simulation.channel`.
            judge: The judge of a `next_reply` or `simulation` test. Null follows
                the workspace's Tests settings (`GET /v1/agent/test-settings`). A `tool`
                test has no judge, it is null there.
            agent_ids: Agents to attach the test to. They must all be in one
                workspace, and the test is created there. Without agents the test goes
                into the API key owner's default workspace.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/tests",
            body={
                "name": name,
                "test_type": test_type,
                "folder_id": folder_id,
                "conversation": conversation,
                "expectation": expectation,
                "success_examples": success_examples,
                "failure_examples": failure_examples,
                "referenced_tool": referenced_tool,
                "tool_parameters": tool_parameters,
                "verify_absence": verify_absence,
                "simulation": simulation,
                "channel": channel,
                "dynamic_variables": dynamic_variables,
                "judge": judge,
                "agent_ids": agent_ids,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentTest)

    async def get(
        self,
        test_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTest:
        """
        Fetch one test's full definition. The body is also the export format: post it to
        `POST /v1/agent/tests` to create a copy.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "GET",
            "/v1/agent/tests/{test_id}",
            path_params={"test_id": test_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentTest)

    async def update(
        self,
        test_id: str,
        *,
        name: Optional[str] = OMIT,
        test_type: Optional[
            Union[Literal["next_reply", "tool", "simulation"], str]
        ] = OMIT,
        folder_id: Optional[str] = OMIT,
        conversation: Optional[Sequence[AgentTestMessageParam]] = OMIT,
        expectation: Optional[str] = OMIT,
        success_examples: Optional[Sequence[str]] = OMIT,
        failure_examples: Optional[Sequence[str]] = OMIT,
        referenced_tool: Optional[AgentTestReferencedToolParam] = OMIT,
        tool_parameters: Optional[Sequence[AgentTestToolParameterParam]] = OMIT,
        verify_absence: Optional[bool] = OMIT,
        simulation: Optional[AgentTestSimulationConfigParam] = OMIT,
        channel: Optional[
            Union[Literal["web_voice", "phone_inbound", "phone_outbound"], str]
        ] = OMIT,
        dynamic_variables: Optional[Mapping[str, Union[str, int, float, bool]]] = OMIT,
        judge: Optional[AgentTestJudgeParam] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTest:
        """
        Patch test fields. Omitted fields keep their value and null is rejected, except
        `referenced_tool: null`, which turns a `tool` test into a check that the agent
        calls no tool at all, and `folder_id: null`, which takes the test out of its
        folder. A request that only sends `folder_id` moves the test and leaves its
        `updated_at`. Attach and detach agents with `PUT` and `DELETE
        /v1/agent/agents/{agent_id}/tests/{test_id}`.

        Args:
            folder_id: The test folder to put the test in
                (`/v1/agent/test-folders`). null, an empty value and `root` all mean
                outside any folder. Leave it out to keep the test where it is. A folder
                that does not exist is a 404.
            channel: The channel a `next_reply` or `tool` test plays. `null` puts it
                back on `web_voice`.
            judge: The judge of a `next_reply` or `simulation` test. Null follows
                the workspace's Tests settings (`GET /v1/agent/test-settings`). A `tool`
                test has no judge, it is null there. Left out, the test keeps its judge.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "PATCH",
            "/v1/agent/tests/{test_id}",
            path_params={"test_id": test_id},
            body={
                "name": name,
                "test_type": test_type,
                "folder_id": folder_id,
                "conversation": conversation,
                "expectation": expectation,
                "success_examples": success_examples,
                "failure_examples": failure_examples,
                "referenced_tool": referenced_tool,
                "tool_parameters": tool_parameters,
                "verify_absence": verify_absence,
                "simulation": simulation,
                "channel": channel,
                "dynamic_variables": dynamic_variables,
                "judge": judge,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentTest)

    async def delete(
        self,
        test_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Delete a test and detach it from every agent. Its past runs stay readable.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "DELETE",
            "/v1/agent/tests/{test_id}",
            path_params={"test_id": test_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    async def attach(
        self,
        agent_id: str,
        test_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Attach a test to an agent so the agent's test runs include it. Attaching an
        attached test does nothing. The agent and the test must be in the same
        workspace.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "PUT",
            "/v1/agent/agents/{agent_id}/tests/{test_id}",
            path_params={"agent_id": agent_id, "test_id": test_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    async def detach(
        self,
        agent_id: str,
        test_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Detach a test from an agent. The test itself stays in your library. Detaching a
        test that is not attached does nothing.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "DELETE",
            "/v1/agent/agents/{agent_id}/tests/{test_id}",
            path_params={"agent_id": agent_id, "test_id": test_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)
