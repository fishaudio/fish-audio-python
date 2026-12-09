# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.knowledge.sources``."""

from typing import Optional

from fishaudio.core import (
    OMIT,
    AsyncClientWrapper,
    ClientWrapper,
    FileInput,
    RequestOptions,
    parse,
)
from fishaudio.types.agents import KnowledgeSource


class AgentsKnowledgeSourcesClient:
    """Synchronous operations of ``client.agents.knowledge.sources``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def create(
        self,
        *,
        source: FileInput,
        name: str = OMIT,
        description: str = OMIT,
        folder_id: str = OMIT,
        agent_id: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> KnowledgeSource:
        """
        Upload a plain-text or Markdown file (UTF-8, up to 1 MB) as a knowledge source.
        Send `multipart/form-data` with the file in `source`; `name` defaults to the
        file name.

        Without `agent_id` it creates a shared knowledge source: send `folder_id` to put
        it in a knowledge folder (otherwise it is created outside any folder;
        `folder_id=root` says so explicitly), and attach it to agents via the agent
        config's `knowledge_base.knowledge_source_ids`.

        With `agent_id` it creates a private knowledge source of that agent and mounts
        it on the agent's draft, so there is nothing to attach afterwards; publish the
        agent to put it live. It cannot be combined with a folder.

        Args:
            folder_id: Put the source in this knowledge folder, which must be in the
                workspace the source is created in (your default workspace). Omit it, or
                send `root` (or an empty value), to create it outside any folder. 404 if
                the folder does not exist there. Not allowed together with `agent_id`: a
                private knowledge source cannot be in a folder (400).
            agent_id: Create the source as a private knowledge source of this agent,
                in the agent's own workspace: it is appended to the agent's draft
                `knowledge_base.knowledge_source_ids` and the draft's
                `knowledge_base.enabled` is turned on. It reaches the live agent only
                after the next publish. 404 if the agent does not exist in your team;
                400 if the draft already holds the maximum of 100 knowledge sources
                (nothing is created). Omit it to create a shared knowledge source in
                your default workspace.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/knowledge-sources",
            form={
                "name": name,
                "description": description,
                "folder_id": folder_id,
                "agent_id": agent_id,
            },
            files={"source": source},
            retry="never",
            request_options=request_options,
        )
        return parse(response, KnowledgeSource)


class AsyncAgentsKnowledgeSourcesClient:
    """Asynchronous operations of ``client.agents.knowledge.sources``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    async def create(
        self,
        *,
        source: FileInput,
        name: str = OMIT,
        description: str = OMIT,
        folder_id: str = OMIT,
        agent_id: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> KnowledgeSource:
        """
        Upload a plain-text or Markdown file (UTF-8, up to 1 MB) as a knowledge source.
        Send `multipart/form-data` with the file in `source`; `name` defaults to the
        file name.

        Without `agent_id` it creates a shared knowledge source: send `folder_id` to put
        it in a knowledge folder (otherwise it is created outside any folder;
        `folder_id=root` says so explicitly), and attach it to agents via the agent
        config's `knowledge_base.knowledge_source_ids`.

        With `agent_id` it creates a private knowledge source of that agent and mounts
        it on the agent's draft, so there is nothing to attach afterwards; publish the
        agent to put it live. It cannot be combined with a folder.

        Args:
            folder_id: Put the source in this knowledge folder, which must be in the
                workspace the source is created in (your default workspace). Omit it, or
                send `root` (or an empty value), to create it outside any folder. 404 if
                the folder does not exist there. Not allowed together with `agent_id`: a
                private knowledge source cannot be in a folder (400).
            agent_id: Create the source as a private knowledge source of this agent,
                in the agent's own workspace: it is appended to the agent's draft
                `knowledge_base.knowledge_source_ids` and the draft's
                `knowledge_base.enabled` is turned on. It reaches the live agent only
                after the next publish. 404 if the agent does not exist in your team;
                400 if the draft already holds the maximum of 100 knowledge sources
                (nothing is created). Omit it to create a shared knowledge source in
                your default workspace.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/knowledge-sources",
            form={
                "name": name,
                "description": description,
                "folder_id": folder_id,
                "agent_id": agent_id,
            },
            files={"source": source},
            retry="never",
            request_options=request_options,
        )
        return parse(response, KnowledgeSource)
