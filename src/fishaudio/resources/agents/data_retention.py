# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.data_retention``."""

from typing import Optional

from fishaudio.core import AsyncClientWrapper, ClientWrapper, RequestOptions, parse
from fishaudio.types.agents import AgentDataRetention, AgentDataRetentionUpdateResult


class AgentsDataRetentionClient:
    """Synchronous operations of ``client.agents.data_retention``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def get(
        self,
        agent_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentDataRetention:
        """
        Read how long this agent's session content (transcripts, recordings, analysis
        and caller details) is kept, along with the team policy that bounds it.

        `hours` is the agent's own setting (`null` follows the team default, `0` deletes
        content right after each call). `effective_hours` is the duration applied to new
        sessions after clamping against the team policy (`null` means content is kept
        indefinitely). Call duration and billing records are always kept.

        Requires an API key with the `agents:read` scope (or a classic key).

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "GET",
            "/v1/agent/agents/{agent_id}/data-retention",
            path_params={"agent_id": agent_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentDataRetention)

    def update(
        self,
        agent_id: str,
        *,
        hours: Optional[int],
        request_options: Optional[RequestOptions] = None,
    ) -> AgentDataRetentionUpdateResult:
        """
        Set how long this agent's session content is kept, in integer hours. Pass `0` to
        delete content right after each call (once post-call processing finishes), or
        `null` to reset the agent to the team default. Values outside
        `[policy.min_hours, policy.max_hours]` are rejected with 422.

        Data retention is an agent-level compliance setting and is not versioned:
        changes apply to new sessions immediately and do not move on publish or
        rollback. Shortening the period also shortens the agent's existing unpurged
        sessions (reported in `rescheduled_sessions`) and cannot be undone. Lengthening
        the period or resetting to indefinite only applies to new sessions.

        Requires an API key with the `agents:write` scope (or a classic key) created by
        an active team owner or admin. Calls made with a key whose creator is not
        currently an active owner or admin of the team return 403.

        Args:
            hours: Data retention duration in integer hours, bounded by
                `policy.min_hours` and `policy.max_hours`. Pass `0` to delete session
                content right after each call, or `null` to reset the agent to the team
                default.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "PUT",
            "/v1/agent/agents/{agent_id}/data-retention",
            path_params={"agent_id": agent_id},
            body={"hours": hours},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentDataRetentionUpdateResult)


class AsyncAgentsDataRetentionClient:
    """Asynchronous operations of ``client.agents.data_retention``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    async def get(
        self,
        agent_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentDataRetention:
        """
        Read how long this agent's session content (transcripts, recordings, analysis
        and caller details) is kept, along with the team policy that bounds it.

        `hours` is the agent's own setting (`null` follows the team default, `0` deletes
        content right after each call). `effective_hours` is the duration applied to new
        sessions after clamping against the team policy (`null` means content is kept
        indefinitely). Call duration and billing records are always kept.

        Requires an API key with the `agents:read` scope (or a classic key).

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "GET",
            "/v1/agent/agents/{agent_id}/data-retention",
            path_params={"agent_id": agent_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentDataRetention)

    async def update(
        self,
        agent_id: str,
        *,
        hours: Optional[int],
        request_options: Optional[RequestOptions] = None,
    ) -> AgentDataRetentionUpdateResult:
        """
        Set how long this agent's session content is kept, in integer hours. Pass `0` to
        delete content right after each call (once post-call processing finishes), or
        `null` to reset the agent to the team default. Values outside
        `[policy.min_hours, policy.max_hours]` are rejected with 422.

        Data retention is an agent-level compliance setting and is not versioned:
        changes apply to new sessions immediately and do not move on publish or
        rollback. Shortening the period also shortens the agent's existing unpurged
        sessions (reported in `rescheduled_sessions`) and cannot be undone. Lengthening
        the period or resetting to indefinite only applies to new sessions.

        Requires an API key with the `agents:write` scope (or a classic key) created by
        an active team owner or admin. Calls made with a key whose creator is not
        currently an active owner or admin of the team return 403.

        Args:
            hours: Data retention duration in integer hours, bounded by
                `policy.min_hours` and `policy.max_hours`. Pass `0` to delete session
                content right after each call, or `null` to reset the agent to the team
                default.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "PUT",
            "/v1/agent/agents/{agent_id}/data-retention",
            path_params={"agent_id": agent_id},
            body={"hours": hours},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentDataRetentionUpdateResult)
