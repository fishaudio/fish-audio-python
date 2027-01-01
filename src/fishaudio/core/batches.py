"""``client.agents.tests.batches.wait``, the one method of ``client.agents``
that is not an operation of the API. The generated clients inherit it."""

import math
import time
from typing import TYPE_CHECKING, Optional

import anyio

from fishaudio.exceptions import BatchTimeoutError

from .request_options import RequestOptionsLike, as_request_options

if TYPE_CHECKING:
    from fishaudio.resources.agents import (
        AgentsTestsBatchesClient,
        AsyncAgentsTestsBatchesClient,
    )
    from fishaudio.types.agents import AgentTestBatch


class _Poll:
    """When to ask again."""

    def __init__(self, timeout: float, interval: float) -> None:
        if math.isnan(timeout):
            raise ValueError("timeout must not be NaN")
        if math.isnan(interval) or interval <= 0:
            raise ValueError("poll_interval must be more than 0 seconds")
        self._timeout = timeout
        self._interval = interval
        self._deadline = time.monotonic() + timeout

    def pause(self, batch: "AgentTestBatch") -> float:
        """Seconds until the next request. The last one is at the deadline."""
        left = self._deadline - time.monotonic()
        if left <= 0:
            raise BatchTimeoutError(
                f"Test batch {batch.batch_id} is still running after "
                f"{self._timeout:g} seconds: {batch.queued} runs queued, "
                f"{batch.running} running. It goes on; wait() can be called again",
                batch,
            )
        return min(self._interval, left)


class BatchWait:
    def wait(
        self: "AgentsTestsBatchesClient",
        agent_id: str,
        batch_id: str,
        *,
        timeout: float = 1800,
        poll_interval: float = 3,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> "AgentTestBatch":
        """
        Wait until every run of a test batch has finished, and return the batch
        with its counts and its runs. A completed batch is not a passed one:
        compare ``passed`` with ``run_count``.

        Args:
            agent_id: The agent the batch belongs to
            batch_id: The batch, from ``batches.create``
            timeout: Seconds after which it stops asking. A request under way is
                not cut off; ``request_options`` has the timeout of each
            poll_interval: Seconds between two requests
            request_options: Request-level overrides for each request

        Raises:
            BatchTimeoutError: If the batch is still running after ``timeout``.
                It goes on running: call ``wait`` again, or ``batches.cancel``
                to drop the runs that have not started
            ValueError: Before any request, if ``timeout`` is NaN, or if
                ``poll_interval`` is NaN or not more than 0
        """
        options = as_request_options(request_options)
        poll = _Poll(timeout, poll_interval)
        while True:
            batch = self.get(
                agent_id,
                batch_id,
                include_runs=False,
                request_options=options,
            )
            if batch.completed:
                # This read can be older than the one before.
                batch = self.get(agent_id, batch_id, request_options=options)
                if batch.completed:
                    return batch
            time.sleep(poll.pause(batch))


class AsyncBatchWait:
    async def wait(
        self: "AsyncAgentsTestsBatchesClient",
        agent_id: str,
        batch_id: str,
        *,
        timeout: float = 1800,
        poll_interval: float = 3,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> "AgentTestBatch":
        """
        Wait until every run of a test batch has finished, and return the batch
        with its counts and its runs. A completed batch is not a passed one:
        compare ``passed`` with ``run_count``.

        Args:
            agent_id: The agent the batch belongs to
            batch_id: The batch, from ``batches.create``
            timeout: Seconds after which it stops asking. A request under way is
                not cut off; ``request_options`` has the timeout of each
            poll_interval: Seconds between two requests
            request_options: Request-level overrides for each request

        Raises:
            BatchTimeoutError: If the batch is still running after ``timeout``.
                It goes on running: call ``wait`` again, or ``batches.cancel``
                to drop the runs that have not started
            ValueError: Before any request, if ``timeout`` is NaN, or if
                ``poll_interval`` is NaN or not more than 0
        """
        options = as_request_options(request_options)
        poll = _Poll(timeout, poll_interval)
        while True:
            batch = await self.get(
                agent_id,
                batch_id,
                include_runs=False,
                request_options=options,
            )
            if batch.completed:
                # This read can be older than the one before.
                batch = await self.get(agent_id, batch_id, request_options=options)
                if batch.completed:
                    return batch
            await anyio.sleep(poll.pause(batch))
