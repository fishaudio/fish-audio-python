"""Pages of list operations."""

import copy
from collections.abc import AsyncIterator, Awaitable, Generator, Iterator
from typing import Any, Callable, Generic, Optional, TypeVar

T = TypeVar("T")


class _BasePage(Generic[T]):
    """
    Attributes:
        items: The items of this page
        has_more: Whether there are more pages
        next_cursor: Pass it as ``cursor`` to get the next page. None on the
            last page
        total: How many items there are on all pages, if the API counted them
    """

    items: list[T]
    has_more: bool
    next_cursor: Optional[str]
    total: Optional[int]

    def __init__(
        self,
        body: dict[str, Any],
        *,
        items: list[T],
        items_key: str,
        cursor: Optional[str],
        fetch: Callable[[str], Any],
    ) -> None:
        self.items = items
        self.has_more = bool(body.get("has_more"))
        self.next_cursor = body.get("next_cursor")
        self.total = body.get("total")
        self._body = body
        self._fields = copy.deepcopy({k: v for k, v in body.items() if k != items_key})
        self._items_key = items_key
        self._cursor = cursor
        self._fetch = fetch

    def to_dict(self) -> dict[str, Any]:
        """The JSON object exactly as the API sent it, as a new dict."""
        return copy.deepcopy(self._body)

    def _following(self, seen: set[Optional[str]]) -> Optional[str]:
        """The cursor of the next page, or None to stop: on the last page, and
        on a cursor that comes back, which would repeat pages for ever."""
        cursor = self.next_cursor
        if isinstance(cursor, int) and not isinstance(cursor, bool):
            cursor = str(cursor)
        if not self.has_more or not cursor or not isinstance(cursor, str):
            return None
        if cursor in seen:
            return None
        seen.add(cursor)
        return cursor

    def __getattr__(self, name: str) -> Any:
        # Only called for names that are not set: other fields of the response.
        if not name.startswith("_"):
            if name == self._items_key:
                raise AttributeError(f"Use 'items' to read the {name} of this page")
            if name in self._fields:
                return self._fields[name]
        raise AttributeError(
            f"{type(self).__name__!r} object has no attribute {name!r}"
        )

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}(items={self.items!r}, has_more={self.has_more!r}, "
            f"next_cursor={self.next_cursor!r}, total={self.total!r})"
        )


class Page(_BasePage[T]):
    __doc__ = f"""
    One page of a list.

    Loop over it to get the items of this page and of every later one, which
    are requested as the loop reaches them. Read ``items`` for this page only.
    Other fields of the API's response are attributes under their own names.
    {_BasePage.__doc__}"""

    def __iter__(self) -> Iterator[T]:
        page, seen = self, {self._cursor}
        while True:
            yield from page.items
            cursor = page._following(seen)
            if cursor is None:
                return
            page = self._fetch(cursor)


class AsyncPage(_BasePage[T]):
    __doc__ = f"""
    One page of a list.

    Loop over it with ``async for`` to get the items of this page and of every
    later one, which are requested as the loop reaches them. Read ``items`` for
    this page only. Other fields of the API's response are attributes under
    their own names.
    {_BasePage.__doc__}"""

    async def __aiter__(self) -> AsyncIterator[T]:
        page, seen = self, {self._cursor}
        while True:
            for item in page.items:
                yield item
            cursor = page._following(seen)
            if cursor is None:
                return
            page = await self._fetch(cursor)


class AsyncPager(Generic[T]):
    """A list call of the async client: ``await`` it for one page, or loop over
    it with ``async for`` to get every item. Nothing is sent before that."""

    def __init__(self, first: Callable[[], Awaitable[AsyncPage[T]]]) -> None:
        self._first = first

    def __await__(self) -> Generator[Any, None, AsyncPage[T]]:
        return self._first().__await__()

    async def __aiter__(self) -> AsyncIterator[T]:
        async for item in await self._first():
            yield item
