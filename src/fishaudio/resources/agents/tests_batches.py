# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.tests.batches``."""

from collections.abc import Sequence
from typing import Literal, Optional

from fishaudio.core import (
    OMIT,
    AsyncClientWrapper,
    AsyncPager,
    ClientWrapper,
    Page,
    RequestOptions,
    parse,
)
from fishaudio.core.batches import AsyncBatchWait, BatchWait
from fishaudio.types.agents import AgentTestBatch, AgentTestBatchSummary


class AgentsTestsBatchesClient(BatchWait):
    """Synchronous operations of ``client.agents.tests.batches``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        agent_id: str,
        *,
        cursor: str = OMIT,
        page_size: int = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> Page[AgentTestBatchSummary]:
        """
        The agent's test batches, newest first, with their counts by run status. Batches
        are ordered by their newest run. Two batches whose runs were created at the same
        time can come in either order of their `created_at`, which is the time of a
        batch's first run. Paginate with `cursor`, following `next_cursor` while
        `has_more` is true.

        Args:
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/agents/{agent_id}/test-batches",
            items="batches",
            model=AgentTestBatchSummary,
            path_params={"agent_id": agent_id},
            query={"cursor": cursor, "page_size": page_size},
            request_options=request_options,
        )

    def create(
        self,
        agent_id: str,
        *,
        all: Literal[True] = OMIT,
        test_ids: Sequence[str] = OMIT,
        folder_id: str = OMIT,
        repeat_count: int = OMIT,
        name: Optional[str] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTestBatch:
        """
        Start a batch that runs the agent's attached tests against its current draft,
        one run per test and repeat. Say which tests with one of `all`, `test_ids` and
        `folder_id`. `all` set to `true` runs every attached test, `test_ids` runs the
        listed tests, and `folder_id` runs the attached tests of one test folder. A
        request that names none of the three still runs every attached test. That form
        is deprecated, send `all` set to `true` instead. Which tests run is settled when
        the batch starts. A simulation test repeats `simulation.repeat_count` times, and
        a `repeat_count` in the body repeats every selected test that many times
        instead. A batch starts at most 1000 runs. Runs are queued and finish in the
        background, simulations take minutes. Poll `GET
        /v1/agent/agents/{agent_id}/test-batches/{batch_id}?include_runs=false` until
        `completed` is true, then gate on the batch's counts. To require every run to
        pass, compare `passed` with `run_count`, or require `failed`, `errors` and
        `cancelled` all to be 0. A gate on `pass_rate`, which leaves out runs without a
        verdict, should also require `cancelled` to be 0. Stop a batch with `POST
        /v1/agent/agents/{agent_id}/test-batches/{batch_id}/cancel`. A `name` in the
        body names the batch in the run history, and `PATCH
        /v1/agent/agents/{agent_id}/test-batches/{batch_id}` changes it later.

        Each run that ends `passed` or `failed` is billed a platform fee per agent reply
        plus the LLM tokens it used. A `next_reply` or `tool` run is one reply, with the
        tokens of the agent and, on `next_reply`, of the judge. A simulation run bills
        every agent reply, with the tokens of the agent, the simulated user and the
        judge. `error` and `cancelled` runs are not billed. A batch returns 402 when the
        team has no available Agent credit and does not have an active, unsuspended
        contract or an Agent overdraft exemption. A `folder_id` that is not a folder, or
        that holds no test attached to the agent, is a 400.

        Args:
            all: Set to `true` to run every test attached to the agent. `false` is
                not accepted. Cannot be combined with `test_ids` or `folder_id`.
            test_ids: Run only these tests, which must be attached to the agent.
                Cannot be combined with `all` or `folder_id`.
            folder_id: Run only the tests of this test folder that are attached to
                the agent. Cannot be combined with `all` or `test_ids`.
            repeat_count: Run every selected test this many times in this batch, in
                place of each test's own repeat count.
            name: A name for the batch, shown in the run history. 1 to 120
                characters after leading and trailing whitespace is removed. Left out or
                null, the batch has no name. It does not select tests and goes with any
                of `all`, `test_ids` and `folder_id`.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/agents/{agent_id}/tests/run",
            path_params={"agent_id": agent_id},
            body={
                "all": all,
                "test_ids": test_ids,
                "folder_id": folder_id,
                "repeat_count": repeat_count,
                "name": name,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentTestBatch)

    def get(
        self,
        agent_id: str,
        batch_id: str,
        *,
        include_runs: bool = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTestBatch:
        """
        One batch with its counts by run status and, unless `include_runs=false`, its
        runs in full. `status` is `running` until every run has finished, then
        `completed`. `run_count - queued - running` runs have finished so far. Once it
        is completed, list the runs that did not pass with `GET
        /v1/agent/test-runs?batch_id=<batch_id>` and `status=failed`, `status=error` or
        `status=cancelled`.

        Args:
            include_runs: false leaves the runs out. `runs` is then an empty list
                and the answer is the counts alone, which is all a poll needs.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "GET",
            "/v1/agent/agents/{agent_id}/test-batches/{batch_id}",
            path_params={"agent_id": agent_id, "batch_id": batch_id},
            query={"include_runs": include_runs},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentTestBatch)

    def update(
        self,
        agent_id: str,
        batch_id: str,
        *,
        name: Optional[str],
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTestBatch:
        """
        Name a batch, rename it, or remove its name with `name` set to null. The name is
        what the run history shows for the batch. Two batches can have the same name. A
        batch can be renamed while it runs and after it has completed, and a rename
        changes no run, no count and no charge. The answer is the batch with its current
        counts and an empty `runs`.

        Args:
            name: The new name. 1 to 120 characters after leading and trailing
                whitespace is removed, and a blank name is rejected. null removes the
                name.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "PATCH",
            "/v1/agent/agents/{agent_id}/test-batches/{batch_id}",
            path_params={"agent_id": agent_id, "batch_id": batch_id},
            body={"name": name},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentTestBatch)

    def cancel(
        self,
        agent_id: str,
        batch_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTestBatch:
        """
        Cancel the runs of a batch that have not started. Send no body. Runs in status
        `queued` end as `cancelled`, with the time of the cancel as their `finished_at`,
        and are not billed. Runs in progress are not interrupted. They finish with their
        result and are billed, and the batch turns `completed` once they have. The
        answer is the batch with its counts after the cancel and an empty `runs`.
        Cancelling a batch that has completed, or that has no queued run left, changes
        nothing and answers 200.

        Cancelled runs are counted in the batch's `cancelled`, not in `errors`, so a
        gate on a batch's counts has to look at `cancelled` as well. A batch that was
        cancelled before anything failed has `failed` and `errors` both 0.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/agents/{agent_id}/test-batches/{batch_id}/cancel",
            path_params={"agent_id": agent_id, "batch_id": batch_id},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentTestBatch)


class AsyncAgentsTestsBatchesClient(AsyncBatchWait):
    """Asynchronous operations of ``client.agents.tests.batches``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        agent_id: str,
        *,
        cursor: str = OMIT,
        page_size: int = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncPager[AgentTestBatchSummary]:
        """
        The agent's test batches, newest first, with their counts by run status. Batches
        are ordered by their newest run. Two batches whose runs were created at the same
        time can come in either order of their `created_at`, which is the time of a
        batch's first run. Paginate with `cursor`, following `next_cursor` while
        `has_more` is true.

        Args:
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/agents/{agent_id}/test-batches",
            items="batches",
            model=AgentTestBatchSummary,
            path_params={"agent_id": agent_id},
            query={"cursor": cursor, "page_size": page_size},
            request_options=request_options,
        )

    async def create(
        self,
        agent_id: str,
        *,
        all: Literal[True] = OMIT,
        test_ids: Sequence[str] = OMIT,
        folder_id: str = OMIT,
        repeat_count: int = OMIT,
        name: Optional[str] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTestBatch:
        """
        Start a batch that runs the agent's attached tests against its current draft,
        one run per test and repeat. Say which tests with one of `all`, `test_ids` and
        `folder_id`. `all` set to `true` runs every attached test, `test_ids` runs the
        listed tests, and `folder_id` runs the attached tests of one test folder. A
        request that names none of the three still runs every attached test. That form
        is deprecated, send `all` set to `true` instead. Which tests run is settled when
        the batch starts. A simulation test repeats `simulation.repeat_count` times, and
        a `repeat_count` in the body repeats every selected test that many times
        instead. A batch starts at most 1000 runs. Runs are queued and finish in the
        background, simulations take minutes. Poll `GET
        /v1/agent/agents/{agent_id}/test-batches/{batch_id}?include_runs=false` until
        `completed` is true, then gate on the batch's counts. To require every run to
        pass, compare `passed` with `run_count`, or require `failed`, `errors` and
        `cancelled` all to be 0. A gate on `pass_rate`, which leaves out runs without a
        verdict, should also require `cancelled` to be 0. Stop a batch with `POST
        /v1/agent/agents/{agent_id}/test-batches/{batch_id}/cancel`. A `name` in the
        body names the batch in the run history, and `PATCH
        /v1/agent/agents/{agent_id}/test-batches/{batch_id}` changes it later.

        Each run that ends `passed` or `failed` is billed a platform fee per agent reply
        plus the LLM tokens it used. A `next_reply` or `tool` run is one reply, with the
        tokens of the agent and, on `next_reply`, of the judge. A simulation run bills
        every agent reply, with the tokens of the agent, the simulated user and the
        judge. `error` and `cancelled` runs are not billed. A batch returns 402 when the
        team has no available Agent credit and does not have an active, unsuspended
        contract or an Agent overdraft exemption. A `folder_id` that is not a folder, or
        that holds no test attached to the agent, is a 400.

        Args:
            all: Set to `true` to run every test attached to the agent. `false` is
                not accepted. Cannot be combined with `test_ids` or `folder_id`.
            test_ids: Run only these tests, which must be attached to the agent.
                Cannot be combined with `all` or `folder_id`.
            folder_id: Run only the tests of this test folder that are attached to
                the agent. Cannot be combined with `all` or `test_ids`.
            repeat_count: Run every selected test this many times in this batch, in
                place of each test's own repeat count.
            name: A name for the batch, shown in the run history. 1 to 120
                characters after leading and trailing whitespace is removed. Left out or
                null, the batch has no name. It does not select tests and goes with any
                of `all`, `test_ids` and `folder_id`.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/agents/{agent_id}/tests/run",
            path_params={"agent_id": agent_id},
            body={
                "all": all,
                "test_ids": test_ids,
                "folder_id": folder_id,
                "repeat_count": repeat_count,
                "name": name,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentTestBatch)

    async def get(
        self,
        agent_id: str,
        batch_id: str,
        *,
        include_runs: bool = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTestBatch:
        """
        One batch with its counts by run status and, unless `include_runs=false`, its
        runs in full. `status` is `running` until every run has finished, then
        `completed`. `run_count - queued - running` runs have finished so far. Once it
        is completed, list the runs that did not pass with `GET
        /v1/agent/test-runs?batch_id=<batch_id>` and `status=failed`, `status=error` or
        `status=cancelled`.

        Args:
            include_runs: false leaves the runs out. `runs` is then an empty list
                and the answer is the counts alone, which is all a poll needs.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "GET",
            "/v1/agent/agents/{agent_id}/test-batches/{batch_id}",
            path_params={"agent_id": agent_id, "batch_id": batch_id},
            query={"include_runs": include_runs},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentTestBatch)

    async def update(
        self,
        agent_id: str,
        batch_id: str,
        *,
        name: Optional[str],
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTestBatch:
        """
        Name a batch, rename it, or remove its name with `name` set to null. The name is
        what the run history shows for the batch. Two batches can have the same name. A
        batch can be renamed while it runs and after it has completed, and a rename
        changes no run, no count and no charge. The answer is the batch with its current
        counts and an empty `runs`.

        Args:
            name: The new name. 1 to 120 characters after leading and trailing
                whitespace is removed, and a blank name is rejected. null removes the
                name.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "PATCH",
            "/v1/agent/agents/{agent_id}/test-batches/{batch_id}",
            path_params={"agent_id": agent_id, "batch_id": batch_id},
            body={"name": name},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentTestBatch)

    async def cancel(
        self,
        agent_id: str,
        batch_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTestBatch:
        """
        Cancel the runs of a batch that have not started. Send no body. Runs in status
        `queued` end as `cancelled`, with the time of the cancel as their `finished_at`,
        and are not billed. Runs in progress are not interrupted. They finish with their
        result and are billed, and the batch turns `completed` once they have. The
        answer is the batch with its counts after the cancel and an empty `runs`.
        Cancelling a batch that has completed, or that has no queued run left, changes
        nothing and answers 200.

        Cancelled runs are counted in the batch's `cancelled`, not in `errors`, so a
        gate on a batch's counts has to look at `cancelled` as well. A batch that was
        cancelled before anything failed has `failed` and `errors` both 0.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/agents/{agent_id}/test-batches/{batch_id}/cancel",
            path_params={"agent_id": agent_id, "batch_id": batch_id},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentTestBatch)
