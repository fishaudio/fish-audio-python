# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.knowledge.sources``."""

from typing import Optional

from fishaudio.core import (
    OMIT,
    AsyncClientWrapper,
    AsyncPager,
    ClientWrapper,
    FileInput,
    Page,
    RequestOptions,
    no_content,
    parse,
)
from fishaudio.types.agents import (
    DependentAgent,
    KnowledgeSource,
    KnowledgeSourceSummary,
)


class AgentsKnowledgeSourcesClient:
    """Synchronous operations of ``client.agents.knowledge.sources``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        search: str = OMIT,
        folder_id: str = OMIT,
        cursor: str = OMIT,
        page: int = OMIT,
        include_total: bool = OMIT,
        page_size: int = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> Page[KnowledgeSourceSummary]:
        """
        List your team's knowledge sources, newest first: the shared ones and the
        private ones that belong to a single agent, with no field telling them apart.
        Paginate with `cursor` (follow `next_cursor` while `has_more` is true) or with
        `page` for offset pagination with a `total` count — the two are mutually
        exclusive. Filter by folder with `folder_id=<id>`, which lists shared sources
        only (private ones are never in a folder); with `folder_id=root` or no
        `folder_id` you get every source, and the ones outside any folder have a null
        `folder_id`.

        Args:
            search: Case-insensitive match on name and file name.
            folder_id: Only sources in this knowledge folder. Omit it, or pass
                `root` (an empty value counts as omitted), to list every source across
                all workspaces, in a folder or not; sources outside any folder have a
                null `folder_id`. An unknown or deleted folder id gives an empty list.
                Combines with `search`.
            page: 1-based page number; mutually exclusive with cursor.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/knowledge-sources",
            items="knowledge_sources",
            model=KnowledgeSourceSummary,
            query={
                "search": search,
                "folder_id": folder_id,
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

        Or import a public web page: send its address in `url` instead of a file. The
        page is fetched during the request and its text becomes the source's content;
        `name` defaults to the page's title, and `source_url` keeps the address. Send
        `refresh_frequency` (`daily` or `weekly`) to have the page read again by itself;
        without it the source changes only when Refresh Knowledge Source is called. Page
        imports and refreshes together are limited to 120 a minute per team (429).

        To import a whole website, call this once per page, a second or so apart.

        Without `agent_id` it creates a shared knowledge source: send `folder_id` to put
        it in a knowledge folder (otherwise it is created outside any folder;
        `folder_id=root` says so explicitly), and attach it to agents via the agent
        config's `knowledge_base.knowledge_source_ids`.

        With `agent_id` it creates a private knowledge source of that agent and mounts
        it on the agent's draft, so there is nothing to attach afterwards; publish the
        agent to put it live. Private sources cannot go in a folder. Omit `folder_id`,
        pass `root`, or pass an empty string.

        Args:
            source: The file to import: plain text or Markdown, UTF-8, up to 1 MB.
                Send this or `url`, not both (422).
            folder_id: If you pass `agent_id`, passing a folder ID returns 400. Omit
                `folder_id`, pass `root`, or pass an empty string to leave the source
                outside any folder. For a shared source, you can pass a folder ID from
                your default workspace. If the folder does not exist there, the request
                returns 404.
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

    def create_from_url(
        self,
        *,
        url: str,
        refresh_frequency: str = OMIT,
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

        Or import a public web page: send its address in `url` instead of a file. The
        page is fetched during the request and its text becomes the source's content;
        `name` defaults to the page's title, and `source_url` keeps the address. Send
        `refresh_frequency` (`daily` or `weekly`) to have the page read again by itself;
        without it the source changes only when Refresh Knowledge Source is called. Page
        imports and refreshes together are limited to 120 a minute per team (429).

        To import a whole website, call this once per page, a second or so apart.

        Without `agent_id` it creates a shared knowledge source: send `folder_id` to put
        it in a knowledge folder (otherwise it is created outside any folder;
        `folder_id=root` says so explicitly), and attach it to agents via the agent
        config's `knowledge_base.knowledge_source_ids`.

        With `agent_id` it creates a private knowledge source of that agent and mounts
        it on the agent's draft, so there is nothing to attach afterwards; publish the
        agent to put it live. Private sources cannot go in a folder. Omit `folder_id`,
        pass `root`, or pass an empty string.

        Args:
            url: The address of a public web page to import instead of a file. The
                page is fetched once, now, and its text is stored as the
                source's content: headings, lists and tables are kept, scripts are not
                run. An address without a scheme is read as https. Send this or
                `source`, not both (422). 400 with the reason when the page cannot
                be imported: it cannot be reached, needs a sign-in, is not a web page,
                its robots.txt does not allow `FishAudioBot`, it has almost no text
                without JavaScript, or its text is over 1 MB.
            refresh_frequency: How often the web page is read again by itself: `off`
                (the default), `daily` or `weekly`. Only for a source imported with
                `url`; any value but `off` with a file returns 400. While it is `daily`
                or `weekly`, sessions use the source's newest text without the agent
                being published again.
            folder_id: If you pass `agent_id`, passing a folder ID returns 400. Omit
                `folder_id`, pass `root`, or pass an empty string to leave the source
                outside any folder. For a shared source, you can pass a folder ID from
                your default workspace. If the folder does not exist there, the request
                returns 404.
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
                "url": url,
                "refresh_frequency": refresh_frequency,
                "name": name,
                "description": description,
                "folder_id": folder_id,
                "agent_id": agent_id,
            },
            files={},
            retry="never",
            request_options=request_options,
        )
        return parse(response, KnowledgeSource)

    def get(
        self,
        source_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> KnowledgeSource:
        """
        Fetch the full text and current revision number of a knowledge source. Use the
        source ID from the agent's config for both shared and private sources. If the
        source has been deleted (archived), the request returns 404.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "GET",
            "/v1/agent/knowledge-sources/{source_id}",
            path_params={"source_id": source_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, KnowledgeSource)

    def update(
        self,
        source_id: str,
        *,
        source: FileInput = OMIT,
        name: str = OMIT,
        description: str = OMIT,
        refresh_frequency: str = OMIT,
        folder_id: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> KnowledgeSource:
        """
        Rename the source and/or replace its content by uploading a new file in `source`
        (multipart). Replacing content increments `revision_number` while the id stays
        stable, and every attached agent's draft picks it up immediately; published
        versions pin the revision they were published with, so republish each affected
        agent to put the new content live — that two-step (sync content, republish) is
        the nightly content-sync recipe. Send `folder_id` to move the source into a
        knowledge folder, or `folder_id=root` to take it out of its folder; a move alone
        does not create a revision. Works the same for a private knowledge source,
        except that it cannot be put in a folder. Uploading the bytes the current
        revision already holds does not create a new revision.

        A source imported from a web page (`source_url` is set) can be renamed and
        moved, but not given a file: sending `source` returns 400. Its content changes
        through Refresh Knowledge Source, or by itself when `refresh_frequency` is
        `daily` or `weekly`.

        Args:
            refresh_frequency: Change how often the web page is read again
                by itself: `off`, `daily` or `weekly`. The next read is counted from
                now, and a refresh that was paused after failed reads starts again. Omit
                to leave it as it is. Any value but `off` for a source made from a file
                returns 400.
            folder_id: Move the source into this knowledge folder, which must be in
                the source's own workspace. `root` (or an empty value) takes it out of
                its folder; omit to leave it where it is. Moving never creates a new
                revision. 404 if the folder does not exist there. A private knowledge
                source cannot be moved into a folder (400); `root` is accepted.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "PATCH",
            "/v1/agent/knowledge-sources/{source_id}",
            path_params={"source_id": source_id},
            form={
                "name": name,
                "description": description,
                "refresh_frequency": refresh_frequency,
                "folder_id": folder_id,
            },
            files={"source": source},
            retry="never",
            request_options=request_options,
        )
        return parse(response, KnowledgeSource)

    def delete(
        self,
        source_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Delete a knowledge source, shared or private. It is archived: reads of it return
        404, and it is taken off the draft of every agent that had it (a private one,
        off its own agent's draft). Agents already published keep using it until they
        are published again, so a live agent does not change under you; to take it off a
        live agent right away, publish that agent again (any other unpublished changes
        in its draft go live with it). `GET
        /v1/agent/knowledge-sources/{source_id}/agents` lists the agents using it before
        you delete.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "DELETE",
            "/v1/agent/knowledge-sources/{source_id}",
            path_params={"source_id": source_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    def refresh(
        self,
        source_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> KnowledgeSource:
        """
        Read the web page of a source imported with `url` again and store its text.
        `last_fetched_at` moves every time. `revision_number` goes up only when the
        page's text changed: then every attached agent's draft picks the new revision
        up, and published versions keep the revision they pinned until the agent is
        published again, exactly as after replacing a file. When the text is the same,
        nothing else changes.

        400 for a source made from a file (it has no page to read), and 400 with the
        reason when the page cannot be read now, in which case the source keeps the
        content it had. A refresh that works also clears `refresh_error` and restarts a
        paused automatic refresh. Page imports and refreshes together are limited to 120
        a minute per team (429).

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/knowledge-sources/{source_id}/refresh",
            path_params={"source_id": source_id},
            retry="never",
            request_options=request_options,
        )
        return parse(response, KnowledgeSource)

    def list_agents(
        self,
        source_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> Page[DependentAgent]:
        """
        Every agent that references this source in its draft or live version's
        configuration — the check before a delete. For a private knowledge source this
        is at most its own agent, and only while it is mounted.

        Args:
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/knowledge-sources/{source_id}/agents",
            items="agents",
            model=DependentAgent,
            path_params={"source_id": source_id},
            request_options=request_options,
        )


class AsyncAgentsKnowledgeSourcesClient:
    """Asynchronous operations of ``client.agents.knowledge.sources``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        search: str = OMIT,
        folder_id: str = OMIT,
        cursor: str = OMIT,
        page: int = OMIT,
        include_total: bool = OMIT,
        page_size: int = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncPager[KnowledgeSourceSummary]:
        """
        List your team's knowledge sources, newest first: the shared ones and the
        private ones that belong to a single agent, with no field telling them apart.
        Paginate with `cursor` (follow `next_cursor` while `has_more` is true) or with
        `page` for offset pagination with a `total` count — the two are mutually
        exclusive. Filter by folder with `folder_id=<id>`, which lists shared sources
        only (private ones are never in a folder); with `folder_id=root` or no
        `folder_id` you get every source, and the ones outside any folder have a null
        `folder_id`.

        Args:
            search: Case-insensitive match on name and file name.
            folder_id: Only sources in this knowledge folder. Omit it, or pass
                `root` (an empty value counts as omitted), to list every source across
                all workspaces, in a folder or not; sources outside any folder have a
                null `folder_id`. An unknown or deleted folder id gives an empty list.
                Combines with `search`.
            page: 1-based page number; mutually exclusive with cursor.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/knowledge-sources",
            items="knowledge_sources",
            model=KnowledgeSourceSummary,
            query={
                "search": search,
                "folder_id": folder_id,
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

        Or import a public web page: send its address in `url` instead of a file. The
        page is fetched during the request and its text becomes the source's content;
        `name` defaults to the page's title, and `source_url` keeps the address. Send
        `refresh_frequency` (`daily` or `weekly`) to have the page read again by itself;
        without it the source changes only when Refresh Knowledge Source is called. Page
        imports and refreshes together are limited to 120 a minute per team (429).

        To import a whole website, call this once per page, a second or so apart.

        Without `agent_id` it creates a shared knowledge source: send `folder_id` to put
        it in a knowledge folder (otherwise it is created outside any folder;
        `folder_id=root` says so explicitly), and attach it to agents via the agent
        config's `knowledge_base.knowledge_source_ids`.

        With `agent_id` it creates a private knowledge source of that agent and mounts
        it on the agent's draft, so there is nothing to attach afterwards; publish the
        agent to put it live. Private sources cannot go in a folder. Omit `folder_id`,
        pass `root`, or pass an empty string.

        Args:
            source: The file to import: plain text or Markdown, UTF-8, up to 1 MB.
                Send this or `url`, not both (422).
            folder_id: If you pass `agent_id`, passing a folder ID returns 400. Omit
                `folder_id`, pass `root`, or pass an empty string to leave the source
                outside any folder. For a shared source, you can pass a folder ID from
                your default workspace. If the folder does not exist there, the request
                returns 404.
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

    async def create_from_url(
        self,
        *,
        url: str,
        refresh_frequency: str = OMIT,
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

        Or import a public web page: send its address in `url` instead of a file. The
        page is fetched during the request and its text becomes the source's content;
        `name` defaults to the page's title, and `source_url` keeps the address. Send
        `refresh_frequency` (`daily` or `weekly`) to have the page read again by itself;
        without it the source changes only when Refresh Knowledge Source is called. Page
        imports and refreshes together are limited to 120 a minute per team (429).

        To import a whole website, call this once per page, a second or so apart.

        Without `agent_id` it creates a shared knowledge source: send `folder_id` to put
        it in a knowledge folder (otherwise it is created outside any folder;
        `folder_id=root` says so explicitly), and attach it to agents via the agent
        config's `knowledge_base.knowledge_source_ids`.

        With `agent_id` it creates a private knowledge source of that agent and mounts
        it on the agent's draft, so there is nothing to attach afterwards; publish the
        agent to put it live. Private sources cannot go in a folder. Omit `folder_id`,
        pass `root`, or pass an empty string.

        Args:
            url: The address of a public web page to import instead of a file. The
                page is fetched once, now, and its text is stored as the
                source's content: headings, lists and tables are kept, scripts are not
                run. An address without a scheme is read as https. Send this or
                `source`, not both (422). 400 with the reason when the page cannot
                be imported: it cannot be reached, needs a sign-in, is not a web page,
                its robots.txt does not allow `FishAudioBot`, it has almost no text
                without JavaScript, or its text is over 1 MB.
            refresh_frequency: How often the web page is read again by itself: `off`
                (the default), `daily` or `weekly`. Only for a source imported with
                `url`; any value but `off` with a file returns 400. While it is `daily`
                or `weekly`, sessions use the source's newest text without the agent
                being published again.
            folder_id: If you pass `agent_id`, passing a folder ID returns 400. Omit
                `folder_id`, pass `root`, or pass an empty string to leave the source
                outside any folder. For a shared source, you can pass a folder ID from
                your default workspace. If the folder does not exist there, the request
                returns 404.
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
                "url": url,
                "refresh_frequency": refresh_frequency,
                "name": name,
                "description": description,
                "folder_id": folder_id,
                "agent_id": agent_id,
            },
            files={},
            retry="never",
            request_options=request_options,
        )
        return parse(response, KnowledgeSource)

    async def get(
        self,
        source_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> KnowledgeSource:
        """
        Fetch the full text and current revision number of a knowledge source. Use the
        source ID from the agent's config for both shared and private sources. If the
        source has been deleted (archived), the request returns 404.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "GET",
            "/v1/agent/knowledge-sources/{source_id}",
            path_params={"source_id": source_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, KnowledgeSource)

    async def update(
        self,
        source_id: str,
        *,
        source: FileInput = OMIT,
        name: str = OMIT,
        description: str = OMIT,
        refresh_frequency: str = OMIT,
        folder_id: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> KnowledgeSource:
        """
        Rename the source and/or replace its content by uploading a new file in `source`
        (multipart). Replacing content increments `revision_number` while the id stays
        stable, and every attached agent's draft picks it up immediately; published
        versions pin the revision they were published with, so republish each affected
        agent to put the new content live — that two-step (sync content, republish) is
        the nightly content-sync recipe. Send `folder_id` to move the source into a
        knowledge folder, or `folder_id=root` to take it out of its folder; a move alone
        does not create a revision. Works the same for a private knowledge source,
        except that it cannot be put in a folder. Uploading the bytes the current
        revision already holds does not create a new revision.

        A source imported from a web page (`source_url` is set) can be renamed and
        moved, but not given a file: sending `source` returns 400. Its content changes
        through Refresh Knowledge Source, or by itself when `refresh_frequency` is
        `daily` or `weekly`.

        Args:
            refresh_frequency: Change how often the web page is read again
                by itself: `off`, `daily` or `weekly`. The next read is counted from
                now, and a refresh that was paused after failed reads starts again. Omit
                to leave it as it is. Any value but `off` for a source made from a file
                returns 400.
            folder_id: Move the source into this knowledge folder, which must be in
                the source's own workspace. `root` (or an empty value) takes it out of
                its folder; omit to leave it where it is. Moving never creates a new
                revision. 404 if the folder does not exist there. A private knowledge
                source cannot be moved into a folder (400); `root` is accepted.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "PATCH",
            "/v1/agent/knowledge-sources/{source_id}",
            path_params={"source_id": source_id},
            form={
                "name": name,
                "description": description,
                "refresh_frequency": refresh_frequency,
                "folder_id": folder_id,
            },
            files={"source": source},
            retry="never",
            request_options=request_options,
        )
        return parse(response, KnowledgeSource)

    async def delete(
        self,
        source_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Delete a knowledge source, shared or private. It is archived: reads of it return
        404, and it is taken off the draft of every agent that had it (a private one,
        off its own agent's draft). Agents already published keep using it until they
        are published again, so a live agent does not change under you; to take it off a
        live agent right away, publish that agent again (any other unpublished changes
        in its draft go live with it). `GET
        /v1/agent/knowledge-sources/{source_id}/agents` lists the agents using it before
        you delete.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "DELETE",
            "/v1/agent/knowledge-sources/{source_id}",
            path_params={"source_id": source_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    async def refresh(
        self,
        source_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> KnowledgeSource:
        """
        Read the web page of a source imported with `url` again and store its text.
        `last_fetched_at` moves every time. `revision_number` goes up only when the
        page's text changed: then every attached agent's draft picks the new revision
        up, and published versions keep the revision they pinned until the agent is
        published again, exactly as after replacing a file. When the text is the same,
        nothing else changes.

        400 for a source made from a file (it has no page to read), and 400 with the
        reason when the page cannot be read now, in which case the source keeps the
        content it had. A refresh that works also clears `refresh_error` and restarts a
        paused automatic refresh. Page imports and refreshes together are limited to 120
        a minute per team (429).

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/knowledge-sources/{source_id}/refresh",
            path_params={"source_id": source_id},
            retry="never",
            request_options=request_options,
        )
        return parse(response, KnowledgeSource)

    def list_agents(
        self,
        source_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncPager[DependentAgent]:
        """
        Every agent that references this source in its draft or live version's
        configuration — the check before a delete. For a private knowledge source this
        is at most its own agent, and only while it is mounted.

        Args:
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/knowledge-sources/{source_id}/agents",
            items="agents",
            model=DependentAgent,
            path_params={"source_id": source_id},
            request_options=request_options,
        )
