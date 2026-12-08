# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.tests.runs``."""

from typing import Literal, Optional, Union

from fishaudio.core import (
    OMIT,
    AsyncClientWrapper,
    AsyncPager,
    ClientWrapper,
    Page,
    RequestOptions,
    parse,
)
from fishaudio.types.agents import AgentTestRun, AgentTestRunSummary


class AgentsTestsRunsClient:
    """Synchronous operations of ``client.agents.tests.runs``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        agent_id: str = OMIT,
        test_id: str = OMIT,
        batch_id: str = OMIT,
        status: Union[
            Literal["queued", "running", "passed", "failed", "error", "cancelled"], str
        ] = OMIT,
        test_type: Union[Literal["next_reply", "tool", "simulation"], str] = OMIT,
        cursor: str = OMIT,
        page: int = OMIT,
        include_total: bool = OMIT,
        page_size: int = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> Page[AgentTestRunSummary]:
        """
        Your team's test runs, newest first, filtered by agent, test, batch, status or
        test type. `status` takes one value, so `status=error` lists the runs that ended
        in an error and leaves out the `cancelled` ones. Items leave out the
        conversation and the judge's output. Fetch one run with `GET
        /v1/agent/test-runs/{run_id}` for those. Paginate with `cursor` (follow
        `next_cursor` while `has_more` is true) or with `page` for offset pagination
        with a `total` count. The two are mutually exclusive.

        Args:
            page: 1-based page number, mutually exclusive with cursor.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/test-runs",
            items="runs",
            model=AgentTestRunSummary,
            query={
                "agent_id": agent_id,
                "test_id": test_id,
                "batch_id": batch_id,
                "status": status,
                "test_type": test_type,
                "cursor": cursor,
                "page": page,
                "include_total": include_total,
                "page_size": page_size,
            },
            request_options=request_options,
        )

    def get(
        self,
        run_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTestRun:
        """
        Fetch one test run. Runs start `queued` and end `passed`, `failed`, `error` or
        `cancelled`. A simulation run takes minutes, so poll until it finishes. A
        `cancelled` run never started because its batch was cancelled first. It has no
        `started_at`, its `finished_at` is the time of the cancel, and it is not billed.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "GET",
            "/v1/agent/test-runs/{run_id}",
            path_params={"run_id": run_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentTestRun)


class AsyncAgentsTestsRunsClient:
    """Asynchronous operations of ``client.agents.tests.runs``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        agent_id: str = OMIT,
        test_id: str = OMIT,
        batch_id: str = OMIT,
        status: Union[
            Literal["queued", "running", "passed", "failed", "error", "cancelled"], str
        ] = OMIT,
        test_type: Union[Literal["next_reply", "tool", "simulation"], str] = OMIT,
        cursor: str = OMIT,
        page: int = OMIT,
        include_total: bool = OMIT,
        page_size: int = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncPager[AgentTestRunSummary]:
        """
        Your team's test runs, newest first, filtered by agent, test, batch, status or
        test type. `status` takes one value, so `status=error` lists the runs that ended
        in an error and leaves out the `cancelled` ones. Items leave out the
        conversation and the judge's output. Fetch one run with `GET
        /v1/agent/test-runs/{run_id}` for those. Paginate with `cursor` (follow
        `next_cursor` while `has_more` is true) or with `page` for offset pagination
        with a `total` count. The two are mutually exclusive.

        Args:
            page: 1-based page number, mutually exclusive with cursor.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/test-runs",
            items="runs",
            model=AgentTestRunSummary,
            query={
                "agent_id": agent_id,
                "test_id": test_id,
                "batch_id": batch_id,
                "status": status,
                "test_type": test_type,
                "cursor": cursor,
                "page": page,
                "include_total": include_total,
                "page_size": page_size,
            },
            request_options=request_options,
        )

    async def get(
        self,
        run_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTestRun:
        """
        Fetch one test run. Runs start `queued` and end `passed`, `failed`, `error` or
        `cancelled`. A simulation run takes minutes, so poll until it finishes. A
        `cancelled` run never started because its batch was cancelled first. It has no
        `started_at`, its `finished_at` is the time of the cancel, and it is not billed.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "GET",
            "/v1/agent/test-runs/{run_id}",
            path_params={"run_id": run_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentTestRun)
