# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.tests.folders``."""

from typing import Optional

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
from fishaudio.types.agents import TestFolder


class AgentsTestsFoldersClient:
    """Synchronous operations of ``client.agents.tests.folders``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        cursor: str = OMIT,
        page: int = OMIT,
        include_total: bool = OMIT,
        page_size: int = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> Page[TestFolder]:
        """
        List your team's test folders across all workspaces, newest first. A folder
        holds tests, one level deep, and is shared by every agent of its workspace.
        Folder names are unique per workspace, so two workspaces can each have a
        "Billing" folder. Tell them apart by `workspace_id`. Paginate with `cursor`
        (follow `next_cursor` while `has_more` is true) or with `page` for offset
        pagination with a `total` count. The two are mutually exclusive. To list the
        tests in a folder, call `GET /v1/agent/tests?folder_id=<folder_id>`, and pass
        `include_total=true` there for a count.

        Args:
            page: 1-based page number; mutually exclusive with cursor.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/test-folders",
            items="folders",
            model=TestFolder,
            query={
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
        request_options: Optional[RequestOptions] = None,
    ) -> TestFolder:
        """
        Create a folder in the API key owner's default workspace. Returns 409 if that
        workspace already has a folder with the same name (compared exactly,
        case-sensitive). Put tests in it by passing `folder_id` when you create or
        update them. A test is in one folder at most.

        Args:
            name: 1-120 characters after leading and trailing whitespace is removed
                (a blank name is rejected). Unique within the workspace, case-sensitive.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/test-folders",
            body={"name": name},
            retry="never",
            request_options=request_options,
        )
        return parse(response, TestFolder)

    def update(
        self,
        folder_id: str,
        *,
        name: str,
        request_options: Optional[RequestOptions] = None,
    ) -> TestFolder:
        """
        Rename a folder. The name must be free within the folder's own workspace (409
        otherwise). Renaming a folder to its current name succeeds.

        Args:
            name: 1-120 characters after leading and trailing whitespace is removed
                (a blank name is rejected). Unique within the workspace, case-sensitive.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "PATCH",
            "/v1/agent/test-folders/{folder_id}",
            path_params={"folder_id": folder_id},
            body={"name": name},
            retry="never",
            request_options=request_options,
        )
        return parse(response, TestFolder)

    def delete(
        self,
        folder_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Delete a folder, empty or not. The tests inside it are not deleted. They are
        taken out of the folder (`folder_id` becomes null) and stay attached to their
        agents.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "DELETE",
            "/v1/agent/test-folders/{folder_id}",
            path_params={"folder_id": folder_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)


class AsyncAgentsTestsFoldersClient:
    """Asynchronous operations of ``client.agents.tests.folders``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        cursor: str = OMIT,
        page: int = OMIT,
        include_total: bool = OMIT,
        page_size: int = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncPager[TestFolder]:
        """
        List your team's test folders across all workspaces, newest first. A folder
        holds tests, one level deep, and is shared by every agent of its workspace.
        Folder names are unique per workspace, so two workspaces can each have a
        "Billing" folder. Tell them apart by `workspace_id`. Paginate with `cursor`
        (follow `next_cursor` while `has_more` is true) or with `page` for offset
        pagination with a `total` count. The two are mutually exclusive. To list the
        tests in a folder, call `GET /v1/agent/tests?folder_id=<folder_id>`, and pass
        `include_total=true` there for a count.

        Args:
            page: 1-based page number; mutually exclusive with cursor.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/test-folders",
            items="folders",
            model=TestFolder,
            query={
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
        request_options: Optional[RequestOptions] = None,
    ) -> TestFolder:
        """
        Create a folder in the API key owner's default workspace. Returns 409 if that
        workspace already has a folder with the same name (compared exactly,
        case-sensitive). Put tests in it by passing `folder_id` when you create or
        update them. A test is in one folder at most.

        Args:
            name: 1-120 characters after leading and trailing whitespace is removed
                (a blank name is rejected). Unique within the workspace, case-sensitive.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/test-folders",
            body={"name": name},
            retry="never",
            request_options=request_options,
        )
        return parse(response, TestFolder)

    async def update(
        self,
        folder_id: str,
        *,
        name: str,
        request_options: Optional[RequestOptions] = None,
    ) -> TestFolder:
        """
        Rename a folder. The name must be free within the folder's own workspace (409
        otherwise). Renaming a folder to its current name succeeds.

        Args:
            name: 1-120 characters after leading and trailing whitespace is removed
                (a blank name is rejected). Unique within the workspace, case-sensitive.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "PATCH",
            "/v1/agent/test-folders/{folder_id}",
            path_params={"folder_id": folder_id},
            body={"name": name},
            retry="never",
            request_options=request_options,
        )
        return parse(response, TestFolder)

    async def delete(
        self,
        folder_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Delete a folder, empty or not. The tests inside it are not deleted. They are
        taken out of the folder (`folder_id` becomes null) and stay attached to their
        agents.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "DELETE",
            "/v1/agent/test-folders/{folder_id}",
            path_params={"folder_id": folder_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)
