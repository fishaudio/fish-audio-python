# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.deployments``."""

from typing import Optional

from fishaudio.core import (
    OMIT,
    AsyncClientWrapper,
    AsyncPager,
    ClientWrapper,
    Page,
    RequestOptions,
)
from fishaudio.types.agents import AgentDeployment


class AgentsDeploymentsClient:
    """Synchronous operations of ``client.agents.deployments``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        agent_id: str,
        *,
        cursor: str = OMIT,
        page: int = OMIT,
        include_total: bool = OMIT,
        page_size: int = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> Page[AgentDeployment]:
        """
        Every change of the agent's live version, newest first: each publish that
        created a version and each rollback. Use it to see what was live when, and who
        or what moved it (`source`: `console`, `api`, or `unknown` for changes from
        before deployments were recorded).

        Paginate with `cursor` (from `next_cursor`) or `page`; the two are mutually
        exclusive.

        Args:
            page: 1-based page number; mutually exclusive with cursor.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/agents/{agent_id}/deployments",
            items="deployments",
            model=AgentDeployment,
            path_params={"agent_id": agent_id},
            query={
                "cursor": cursor,
                "page": page,
                "include_total": include_total,
                "page_size": page_size,
            },
            request_options=request_options,
        )


class AsyncAgentsDeploymentsClient:
    """Asynchronous operations of ``client.agents.deployments``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        agent_id: str,
        *,
        cursor: str = OMIT,
        page: int = OMIT,
        include_total: bool = OMIT,
        page_size: int = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncPager[AgentDeployment]:
        """
        Every change of the agent's live version, newest first: each publish that
        created a version and each rollback. Use it to see what was live when, and who
        or what moved it (`source`: `console`, `api`, or `unknown` for changes from
        before deployments were recorded).

        Paginate with `cursor` (from `next_cursor`) or `page`; the two are mutually
        exclusive.

        Args:
            page: 1-based page number; mutually exclusive with cursor.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/agents/{agent_id}/deployments",
            items="deployments",
            model=AgentDeployment,
            path_params={"agent_id": agent_id},
            query={
                "cursor": cursor,
                "page": page,
                "include_total": include_total,
                "page_size": page_size,
            },
            request_options=request_options,
        )
