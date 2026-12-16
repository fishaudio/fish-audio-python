# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.do_not_call``."""

from collections.abc import Sequence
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
from fishaudio.types.agents import (
    DoNotCallAddResult,
    DoNotCallEntry,
    DoNotCallRemoveResult,
)


class AgentsDoNotCallClient:
    """Synchronous operations of ``client.agents.do_not_call``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        workspace_id: str = OMIT,
        phone_number: str = OMIT,
        page_size: int = OMIT,
        cursor: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> Page[DoNotCallEntry]:
        """
        The numbers a workspace's outbound calls never dial, newest first. A number gets
        on the list when the person asks not to be called again during an outbound call,
        or when you add it.

        Args:
            workspace_id: The workspace whose list to use. Required when your team
                has more than one workspace.
            phone_number: A whole number in E.164 or its first digits, e.g. +1415.
                Returns the entries whose number starts with it.
            cursor: `next_cursor` of the page before.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/do-not-call",
            items="entries",
            model=DoNotCallEntry,
            query={
                "workspace_id": workspace_id,
                "phone_number": phone_number,
                "page_size": page_size,
                "cursor": cursor,
            },
            request_options=request_options,
        )

    def add(
        self,
        *,
        phone_numbers: Sequence[str],
        workspace_id: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> DoNotCallAddResult:
        """
        Put up to 10,000 numbers on the list. Outbound calls from the workspace to a
        listed number are refused with the reason `do_not_call`. Numbers already on the
        list are left as they are, a number sent twice counts once, and values that are
        not numbers in E.164 come back in `invalid` while the rest are added.

        Args:
            phone_numbers: Numbers in E.164, e.g. +14155550123. Spaces, dashes, dots
                and parentheses are ignored.
            workspace_id: The workspace whose list to use. Required when your team
                has more than one workspace.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/do-not-call",
            query={"workspace_id": workspace_id},
            body={"phone_numbers": phone_numbers},
            retry="never",
            request_options=request_options,
        )
        return parse(response, DoNotCallAddResult)

    def remove(
        self,
        *,
        phone_numbers: Sequence[str],
        workspace_id: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> DoNotCallRemoveResult:
        """
        Take up to 10,000 numbers off the list by number. They can be called again.

        Args:
            phone_numbers: Numbers in E.164, e.g. +14155550123. Spaces, dashes, dots
                and parentheses are ignored.
            workspace_id: The workspace whose list to use. Required when your team
                has more than one workspace.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/do-not-call/remove",
            query={"workspace_id": workspace_id},
            body={"phone_numbers": phone_numbers},
            retry="never",
            request_options=request_options,
        )
        return parse(response, DoNotCallRemoveResult)

    def delete(
        self,
        entry_id: str,
        *,
        workspace_id: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Take one entry off the list. Its number can be called again.

        Args:
            workspace_id: The workspace whose list to use. Required when your team
                has more than one workspace.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "DELETE",
            "/v1/agent/do-not-call/{entry_id}",
            path_params={"entry_id": entry_id},
            query={"workspace_id": workspace_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)


class AsyncAgentsDoNotCallClient:
    """Asynchronous operations of ``client.agents.do_not_call``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        workspace_id: str = OMIT,
        phone_number: str = OMIT,
        page_size: int = OMIT,
        cursor: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncPager[DoNotCallEntry]:
        """
        The numbers a workspace's outbound calls never dial, newest first. A number gets
        on the list when the person asks not to be called again during an outbound call,
        or when you add it.

        Args:
            workspace_id: The workspace whose list to use. Required when your team
                has more than one workspace.
            phone_number: A whole number in E.164 or its first digits, e.g. +1415.
                Returns the entries whose number starts with it.
            cursor: `next_cursor` of the page before.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/do-not-call",
            items="entries",
            model=DoNotCallEntry,
            query={
                "workspace_id": workspace_id,
                "phone_number": phone_number,
                "page_size": page_size,
                "cursor": cursor,
            },
            request_options=request_options,
        )

    async def add(
        self,
        *,
        phone_numbers: Sequence[str],
        workspace_id: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> DoNotCallAddResult:
        """
        Put up to 10,000 numbers on the list. Outbound calls from the workspace to a
        listed number are refused with the reason `do_not_call`. Numbers already on the
        list are left as they are, a number sent twice counts once, and values that are
        not numbers in E.164 come back in `invalid` while the rest are added.

        Args:
            phone_numbers: Numbers in E.164, e.g. +14155550123. Spaces, dashes, dots
                and parentheses are ignored.
            workspace_id: The workspace whose list to use. Required when your team
                has more than one workspace.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/do-not-call",
            query={"workspace_id": workspace_id},
            body={"phone_numbers": phone_numbers},
            retry="never",
            request_options=request_options,
        )
        return parse(response, DoNotCallAddResult)

    async def remove(
        self,
        *,
        phone_numbers: Sequence[str],
        workspace_id: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> DoNotCallRemoveResult:
        """
        Take up to 10,000 numbers off the list by number. They can be called again.

        Args:
            phone_numbers: Numbers in E.164, e.g. +14155550123. Spaces, dashes, dots
                and parentheses are ignored.
            workspace_id: The workspace whose list to use. Required when your team
                has more than one workspace.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/do-not-call/remove",
            query={"workspace_id": workspace_id},
            body={"phone_numbers": phone_numbers},
            retry="never",
            request_options=request_options,
        )
        return parse(response, DoNotCallRemoveResult)

    async def delete(
        self,
        entry_id: str,
        *,
        workspace_id: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Take one entry off the list. Its number can be called again.

        Args:
            workspace_id: The workspace whose list to use. Required when your team
                has more than one workspace.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "DELETE",
            "/v1/agent/do-not-call/{entry_id}",
            path_params={"entry_id": entry_id},
            query={"workspace_id": workspace_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)
