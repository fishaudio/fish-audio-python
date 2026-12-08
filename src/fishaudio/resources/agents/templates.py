# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.templates``."""

from typing import Optional

from fishaudio.core import (
    AsyncClientWrapper,
    AsyncPager,
    ClientWrapper,
    Page,
    RequestOptions,
    parse,
)
from fishaudio.types.agents import AgentTemplate, AgentTemplateSummary


class AgentsTemplatesClient:
    """Synchronous operations of ``client.agents.templates``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> Page[AgentTemplateSummary]:
        """
        List the agent templates the platform has published, ordered by their position
        in the console's gallery, then by key. Templates are the same for every team.
        Each carries its name, description and tags in every UI language it has, and the
        conversation languages it has content in. Read one with `GET
        /v1/agent/templates/{key}` for the rest.

        Unlike the other lists, this one is not paginated: the templates are a small set
        the platform maintains, and the response has no cursor. Every published template
        is in `templates`.

        Args:
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/templates",
            items="templates",
            model=AgentTemplateSummary,
            request_options=request_options,
        )

    def get(
        self,
        key: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTemplate:
        """
        Read one published agent template in full: the fields to fill in, its text in
        every UI language it has, and for each conversation language the agent config
        and the simulation tests an agent made from it has. Nothing is chosen for the
        caller, no language is asked for.

        Each `config` is in the shape of the body of `PATCH
        /v1/agent/agents/{agent_id}/config` and holds only the settings the template
        sets. Settings that request does not take are not in it. A key that is not a
        template, or not published, is a 404.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "GET",
            "/v1/agent/templates/{key}",
            path_params={"key": key},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentTemplate)


class AsyncAgentsTemplatesClient:
    """Asynchronous operations of ``client.agents.templates``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncPager[AgentTemplateSummary]:
        """
        List the agent templates the platform has published, ordered by their position
        in the console's gallery, then by key. Templates are the same for every team.
        Each carries its name, description and tags in every UI language it has, and the
        conversation languages it has content in. Read one with `GET
        /v1/agent/templates/{key}` for the rest.

        Unlike the other lists, this one is not paginated: the templates are a small set
        the platform maintains, and the response has no cursor. Every published template
        is in `templates`.

        Args:
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/templates",
            items="templates",
            model=AgentTemplateSummary,
            request_options=request_options,
        )

    async def get(
        self,
        key: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTemplate:
        """
        Read one published agent template in full: the fields to fill in, its text in
        every UI language it has, and for each conversation language the agent config
        and the simulation tests an agent made from it has. Nothing is chosen for the
        caller, no language is asked for.

        Each `config` is in the shape of the body of `PATCH
        /v1/agent/agents/{agent_id}/config` and holds only the settings the template
        sets. Settings that request does not take are not in it. A key that is not a
        template, or not published, is a 404.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "GET",
            "/v1/agent/templates/{key}",
            path_params={"key": key},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentTemplate)
