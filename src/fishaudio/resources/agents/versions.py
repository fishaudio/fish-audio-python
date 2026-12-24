# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.versions``."""

from typing import Optional

from fishaudio.core import (
    OMIT,
    AsyncClientWrapper,
    AsyncPager,
    ClientWrapper,
    Page,
    RequestOptions,
    parse,
)
from fishaudio.types.agents import (
    AgentRollbackResult,
    AgentVersion,
    AgentVersionSummary,
)


class AgentsVersionsClient:
    """Synchronous operations of ``client.agents.versions``."""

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
    ) -> Page[AgentVersionSummary]:
        """
        The publish history, newest first. The version with `is_live: true` is what new
        sessions run; after a rollback it is not necessarily the highest version_number.
        Compare a version's config_hash with the draft's to detect unpublished changes.
        A version published before a change in how the hash is computed keeps the hash
        it froze with; a publish that finds the draft unchanged realigns the live
        version's hash instead of creating an identical version. Superseded versions
        keep their frozen hash.

        Args:
            page: 1-based page number; mutually exclusive with cursor.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/agents/{agent_id}/versions",
            items="versions",
            model=AgentVersionSummary,
            path_params={"agent_id": agent_id},
            query={
                "cursor": cursor,
                "page": page,
                "include_total": include_total,
                "page_size": page_size,
            },
            request_options=request_options,
        )

    def get(
        self,
        agent_id: str,
        version_number: int,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentVersion:
        """
        One published version with its full frozen configuration snapshot — including
        the current live version. Secrets inside the snapshot are redacted the same way
        as the draft config. The snapshot equals the draft it froze, except
        `config.updated_at`, which is the publish time.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "GET",
            "/v1/agent/agents/{agent_id}/versions/{version_number}",
            path_params={"agent_id": agent_id, "version_number": version_number},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentVersion)

    def update(
        self,
        agent_id: str,
        version_number: int,
        *,
        version_title: Optional[str] = OMIT,
        version_description: Optional[str] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentVersionSummary:
        """
        Change the title and description of a published version, including the live one.
        Only the labels change: the frozen configuration and its `config_hash` stay as
        they were. An explicit `null` clears a label, an omitted field keeps its value,
        and `{}` changes nothing.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "PATCH",
            "/v1/agent/agents/{agent_id}/versions/{version_number}",
            path_params={"agent_id": agent_id, "version_number": version_number},
            body={
                "version_title": version_title,
                "version_description": version_description,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentVersionSummary)

    def rollback(
        self,
        agent_id: str,
        version_number: int,
        *,
        expected_live_version: int = OMIT,
        reason: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentRollbackResult:
        """
        Make a published version the live one: the version new sessions run. The target
        can be older or newer than the current live version, so the same call switches
        back to the latest version after a rollback.

        Nothing is created and the draft is not touched: it keeps its current content,
        including unpublished edits (`GET /config` shows a `config_hash` different from
        the live version's if they differ). Sessions in progress keep the version they
        started on; new sessions and incoming calls use the target at once. Agent-level
        settings (name, description, public access, allowed origins, overridable fields)
        and data retention are not part of a version and do not move.

        Publishing after a rollback publishes the draft: if it differs from the live
        version, a new version is created with the next version_number.

        The response is `version` (the live version, `is_live: true`),
        `previous_version_number` and `changed`. If the target is already live, nothing
        is written and `changed` is `false`. Every change is recorded: see List
        Deployments.

        The body is optional:
        - `expected_live_version` switches only while that is the live version
          number. Take it from List Agent Versions. Otherwise the call returns 409
          with `reason: "live_changed"` and `live_version_number`. Nothing is
          written.
        - `reason` is stored on the deployment record.

        409 with `reason: "missing_references"` means the target version uses something
        that no longer exists: a knowledge source's pinned revision or an integration
        connection (deleted). A deleted knowledge source does not block the rollback:
        the version keeps using it until the next publish. `missing` lists each as
        `{type, id}`. Restore it or choose another version; the live version stays.

        422 with `reason: "live3_setup_unsupported"` means the target version's
        `voice.engine` is `live3` with `voice.live3_fallback` `none` and live3 cannot
        run it: a language live3 does not speak, one of live3's own voices with a
        language other than English, or a voice that is no longer a Voice Library voice
        or clone of the workspace. `mismatches` lists each one as `{reason, detail,
        message}`. The live version stays.

        Args:
            expected_live_version: Switch only while this is the live version
                number. Otherwise 409 with reason `live_changed` and nothing is written.
            reason: Why the live version is moving. Kept on the deployment record.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/agents/{agent_id}/versions/{version_number}/rollback",
            path_params={"agent_id": agent_id, "version_number": version_number},
            body={"expected_live_version": expected_live_version, "reason": reason},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentRollbackResult)


class AsyncAgentsVersionsClient:
    """Asynchronous operations of ``client.agents.versions``."""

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
    ) -> AsyncPager[AgentVersionSummary]:
        """
        The publish history, newest first. The version with `is_live: true` is what new
        sessions run; after a rollback it is not necessarily the highest version_number.
        Compare a version's config_hash with the draft's to detect unpublished changes.
        A version published before a change in how the hash is computed keeps the hash
        it froze with; a publish that finds the draft unchanged realigns the live
        version's hash instead of creating an identical version. Superseded versions
        keep their frozen hash.

        Args:
            page: 1-based page number; mutually exclusive with cursor.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/agents/{agent_id}/versions",
            items="versions",
            model=AgentVersionSummary,
            path_params={"agent_id": agent_id},
            query={
                "cursor": cursor,
                "page": page,
                "include_total": include_total,
                "page_size": page_size,
            },
            request_options=request_options,
        )

    async def get(
        self,
        agent_id: str,
        version_number: int,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentVersion:
        """
        One published version with its full frozen configuration snapshot — including
        the current live version. Secrets inside the snapshot are redacted the same way
        as the draft config. The snapshot equals the draft it froze, except
        `config.updated_at`, which is the publish time.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "GET",
            "/v1/agent/agents/{agent_id}/versions/{version_number}",
            path_params={"agent_id": agent_id, "version_number": version_number},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentVersion)

    async def update(
        self,
        agent_id: str,
        version_number: int,
        *,
        version_title: Optional[str] = OMIT,
        version_description: Optional[str] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentVersionSummary:
        """
        Change the title and description of a published version, including the live one.
        Only the labels change: the frozen configuration and its `config_hash` stay as
        they were. An explicit `null` clears a label, an omitted field keeps its value,
        and `{}` changes nothing.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "PATCH",
            "/v1/agent/agents/{agent_id}/versions/{version_number}",
            path_params={"agent_id": agent_id, "version_number": version_number},
            body={
                "version_title": version_title,
                "version_description": version_description,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentVersionSummary)

    async def rollback(
        self,
        agent_id: str,
        version_number: int,
        *,
        expected_live_version: int = OMIT,
        reason: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentRollbackResult:
        """
        Make a published version the live one: the version new sessions run. The target
        can be older or newer than the current live version, so the same call switches
        back to the latest version after a rollback.

        Nothing is created and the draft is not touched: it keeps its current content,
        including unpublished edits (`GET /config` shows a `config_hash` different from
        the live version's if they differ). Sessions in progress keep the version they
        started on; new sessions and incoming calls use the target at once. Agent-level
        settings (name, description, public access, allowed origins, overridable fields)
        and data retention are not part of a version and do not move.

        Publishing after a rollback publishes the draft: if it differs from the live
        version, a new version is created with the next version_number.

        The response is `version` (the live version, `is_live: true`),
        `previous_version_number` and `changed`. If the target is already live, nothing
        is written and `changed` is `false`. Every change is recorded: see List
        Deployments.

        The body is optional:
        - `expected_live_version` switches only while that is the live version
          number. Take it from List Agent Versions. Otherwise the call returns 409
          with `reason: "live_changed"` and `live_version_number`. Nothing is
          written.
        - `reason` is stored on the deployment record.

        409 with `reason: "missing_references"` means the target version uses something
        that no longer exists: a knowledge source's pinned revision or an integration
        connection (deleted). A deleted knowledge source does not block the rollback:
        the version keeps using it until the next publish. `missing` lists each as
        `{type, id}`. Restore it or choose another version; the live version stays.

        422 with `reason: "live3_setup_unsupported"` means the target version's
        `voice.engine` is `live3` with `voice.live3_fallback` `none` and live3 cannot
        run it: a language live3 does not speak, one of live3's own voices with a
        language other than English, or a voice that is no longer a Voice Library voice
        or clone of the workspace. `mismatches` lists each one as `{reason, detail,
        message}`. The live version stays.

        Args:
            expected_live_version: Switch only while this is the live version
                number. Otherwise 409 with reason `live_changed` and nothing is written.
            reason: Why the live version is moving. Kept on the deployment record.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/agents/{agent_id}/versions/{version_number}/rollback",
            path_params={"agent_id": agent_id, "version_number": version_number},
            body={"expected_live_version": expected_live_version, "reason": reason},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentRollbackResult)
