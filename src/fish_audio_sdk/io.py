from __future__ import annotations

import contextlib
import dataclasses
import json
import typing
from collections.abc import AsyncGenerator, Awaitable, Generator
from http.client import responses as http_responses
from typing import (
    Any,
    Callable,
    Generic,
    TypeVar,
)

import anyio
import httpx
import httpx._client
import httpx._types
from typing_extensions import Concatenate, ParamSpec

from fishaudio.core.client_wrapper import USER_AGENT, _sendable_api_key

from .exceptions import HttpCodeErr

# The SDK's User-Agent, product and runtime comment, followed by a second
# comment that marks the legacy API. RFC 9110 allows several comments
# (product *( RWS ( product / comment ) )), and the runtime comment keeps the
# same shape as in the new SDK, e.g.
# fish-audio-python/1.6.0 (python 3.12.1; linux) (legacy).
LEGACY_USER_AGENT = f"{USER_AGENT} (legacy)"


def _checked_api_key(apikey: str) -> str:
    """``apikey`` as it can be sent. Checked when a session is made: httpx and
    h11 refuse a key they cannot send with an error that quotes the whole
    Authorization header."""
    if not isinstance(apikey, str) or not apikey.strip():
        raise ValueError("API key must be provided")
    return _sendable_api_key(apikey)


class RemoteCall:
    _base_url: str
    _async_client: httpx.AsyncClient
    _sync_client: httpx.Client

    def __init__(self, apikey: str, *, base_url: str = "https://api.fish.audio"):
        self._apikey = _checked_api_key(apikey)
        self._base_url = base_url
        self.init_async_client()
        self.init_sync_client()

    def init_async_client(self):
        self._async_client = httpx.AsyncClient(
            base_url=self._base_url,
            headers={
                "Authorization": f"Bearer {self._apikey}",
                "User-Agent": LEGACY_USER_AGENT,
            },
            timeout=None,
        )

    def init_sync_client(self):
        self._sync_client = httpx.Client(
            base_url=self._base_url,
            headers={
                "Authorization": f"Bearer {self._apikey}",
                "User-Agent": LEGACY_USER_AGENT,
            },
            timeout=None,
        )

    async def __aenter__(self):
        if self._async_client.is_closed:
            self.init_async_client()
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        await self._async_client.aclose()

    def __enter__(self):
        if self._sync_client.is_closed:
            self.init_sync_client()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self._sync_client.close()

    @staticmethod
    def _try_raise_http_exception(resp: httpx.Response) -> None:
        if not resp.is_success:
            raise HttpCodeErr(status=resp.status_code, message=_error_message(resp))


def _error_message(resp: httpx.Response) -> str:
    """The message of an error answer: its JSON "message" or "detail", else the
    reason phrase. A streamed body is not read here; a proxy's page is not
    JSON."""
    try:
        data = resp.json()
    except (httpx.ResponseNotRead, ValueError):
        data = None
    return _message(resp.status_code, data)


def _message(status: int, data: Any) -> str:
    """The JSON "message" or "detail" of ``data``, else the reason phrase."""
    if isinstance(data, dict):
        for key in ("message", "detail"):
            value = data.get(key)
            if isinstance(value, str) and value:
                return value
            if value:
                return json.dumps(value)
    return http_responses.get(status, "")


_ERROR_BODY_LIMIT = 64 * 1024
"""The most bytes of a streamed error answer read for its message. The API's
own error bodies are a few hundred bytes."""

_ERROR_BODY_SECONDS = 5.0
"""How long the body of a streamed error answer may take in all. The clients
have no timeout, and an error status must still raise when the body stalls."""


async def _aread_error_body(resp: httpx.Response) -> bytes | None:
    """The whole body of a streamed error answer, or None if it is longer than
    ``_ERROR_BODY_LIMIT``, breaks off, or has not ended after
    ``_ERROR_BODY_SECONDS``. The caller's cancellation propagates."""
    body = bytearray()
    with anyio.move_on_after(_ERROR_BODY_SECONDS):
        try:
            async for chunk in resp.aiter_bytes():
                body += chunk
                if len(body) > _ERROR_BODY_LIMIT:
                    return None
        except Exception:  # noqa: BLE001 - a broken body gives no message
            return None
        return bytes(body)
    return None  # the deadline passed


def _read_error_body(resp: httpx.Response) -> bytes | None:
    """The body of a streamed error answer if it is JSON of a declared, small
    length, as the API sends; else, or if it breaks off, None.

    A blocking read cannot be stopped from outside, so a body that stalls is
    waited for, as in the calls that do not stream. The checks keep out a
    proxy's page and a body without an end."""
    length = resp.headers.get("content-length", "")
    if (
        not resp.headers.get("content-type", "").startswith("application/json")
        or not length.isdecimal()
        or int(length) > _ERROR_BODY_LIMIT
    ):
        return None
    try:
        return resp.read()
    except Exception:  # noqa: BLE001 - a broken body gives no message
        return None


def _body_message(status: int, body: bytes | None) -> str:
    """``_message`` of an error answer's body as read; the reason phrase for a
    body that is missing or not JSON."""
    try:
        return _message(status, json.loads(body) if body else None)
    except Exception:  # noqa: BLE001 - any body still raises the status error
        return http_responses.get(status, "")


_NOT_THE_API = (
    "The API did not answer with a JSON object. Check the Session's base_url "
    "and any proxy in between."
)


def _json_object(response: httpx.Response) -> dict[str, Any]:
    """The response's JSON object. Any other body, such as a proxy's sign-in
    page answered with 200, raises ``HttpCodeErr``."""
    try:
        data = response.json()
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        raise HttpCodeErr(response.status_code, _NOT_THE_API)
    return data


def _no_content(response: httpx.Response) -> None:
    """Check the answer of an operation without a result: no body, or JSON."""
    if response.content.strip():
        try:
            response.json()
        except (ValueError, RecursionError):
            raise HttpCodeErr(response.status_code, _NOT_THE_API) from None


P = ParamSpec("P")
R = TypeVar("R")


@dataclasses.dataclass
class IOCall(Generic[P, R]):
    _awaitable: Callable[Concatenate[RemoteCall, P], Awaitable[R]]
    _syncable: Callable[Concatenate[RemoteCall, P], R]
    this: RemoteCall

    def __call__(self, *args: P.args, **kwargs: P.kwargs) -> R:
        return self._syncable(self.this, *args, **kwargs)

    def awaitable(self, *args: P.args, **kwargs: P.kwargs) -> Awaitable[R]:
        return self._awaitable(self.this, *args, **kwargs)


class IOCallDescriptor(Generic[P, R]):
    def __init__(
        self,
        awaitable: Callable[Concatenate[RemoteCall, P], Awaitable[R]],
        syncable: Callable[Concatenate[RemoteCall, P], R],
    ):
        self.awaitable = awaitable
        self.syncable = syncable

    def __get__(self, instance: RemoteCall, owner: type[RemoteCall]) -> IOCall[P, R]:
        return IOCall(self.awaitable, self.syncable, instance)


@dataclasses.dataclass
class StreamIOCall(Generic[P]):
    _awaitable: Callable[Concatenate[RemoteCall, P], AsyncGenerator[bytes, None]]
    _syncable: Callable[Concatenate[RemoteCall, P], Generator[bytes, None, None]]
    this: RemoteCall

    def __call__(
        self, *args: P.args, **kwargs: P.kwargs
    ) -> Generator[bytes, None, None]:
        return self._syncable(self.this, *args, **kwargs)

    def awaitable(
        self, *args: P.args, **kwargs: P.kwargs
    ) -> AsyncGenerator[bytes, None]:
        # The stream itself, not a wrapper around it: closing what the caller
        # holds closes the response at once.
        return self._awaitable(self.this, *args, **kwargs)


class StreamIOCallDescriptor(Generic[P]):
    def __init__(
        self,
        awaitable: Callable[Concatenate[RemoteCall, P], AsyncGenerator[bytes, None]],
        syncable: Callable[Concatenate[RemoteCall, P], Generator[bytes, None, None]],
    ):
        self.awaitable = awaitable
        self.syncable = syncable

    def __get__(self, instance: RemoteCall, owner: type[RemoteCall]) -> StreamIOCall[P]:
        return StreamIOCall(self.awaitable, self.syncable, instance)


@dataclasses.dataclass
class Request:
    method: str
    url: str

    content: httpx._types.RequestContent | None = None
    data: httpx._types.RequestData | None = None
    files: httpx._types.RequestFiles | None = None
    json: Any | None = None
    params: httpx._types.QueryParamTypes | None = None
    headers: httpx._types.HeaderTypes | None = None
    cookies: httpx._types.CookieTypes | None = None
    timeout: httpx._types.TimeoutTypes = None
    extensions: httpx._types.RequestExtensions | None = None


Response = httpx.Response


G = Generator[Request, Response, R]


def convert(
    func: Callable[Concatenate[typing.Any, P], Generator[Request, Response, R]],
) -> IOCallDescriptor[P, R]:
    async def async_wrapper(self: RemoteCall, *args: P.args, **kwargs: P.kwargs) -> R:
        g = func(self, *args, **kwargs)
        request = next(g)

        request = self._async_client.build_request(**dataclasses.asdict(request))
        resp = await self._async_client.send(request)
        self._try_raise_http_exception(resp)
        try:
            g.send(resp)
        except StopIteration as exc:
            return exc.value
        raise RuntimeError("Generator did not stop")

    def sync_wrapper(self: RemoteCall, *args: P.args, **kwargs: P.kwargs) -> R:
        g = func(self, *args, **kwargs)
        request = next(g)

        request = self._sync_client.build_request(**dataclasses.asdict(request))
        resp = self._sync_client.send(request)
        self._try_raise_http_exception(resp)
        try:
            g.send(resp)
        except StopIteration as exc:
            return exc.value
        raise RuntimeError("Generator did not stop")

    return IOCallDescriptor(async_wrapper, sync_wrapper)


GStream = G[Generator[bytes, bytes, None]]


def convert_stream(
    func: Callable[
        Concatenate[typing.Any, P],
        Generator[Request, Response, Generator[bytes, bytes, None]],
    ],
) -> StreamIOCallDescriptor[P]:
    async def async_wrapper(
        self: RemoteCall, *args: P.args, **kwargs: P.kwargs
    ) -> AsyncGenerator[bytes, None]:
        g = func(self, *args, **kwargs)
        request = next(g)

        request = self._async_client.build_request(**dataclasses.asdict(request))
        resp = await self._async_client.send(request, stream=True)
        # Closed on every way out: an error status, the end of the body, and a
        # caller that stops iterating early. Else the connection is held.
        try:
            try:
                if not resp.is_success:
                    # Read for its message, bounded in size and time.
                    body = await _aread_error_body(resp)
                    message = _body_message(resp.status_code, body)
                    raise HttpCodeErr(status=resp.status_code, message=message)
            except BaseException:
                # Closed here, so that a failing close cannot hide the API error.
                with contextlib.suppress(Exception):
                    await resp.aclose()
                raise
            try:
                g.send(resp)
            except StopIteration as exc:
                generator: Generator[bytes, bytes, None] = exc.value
                next(generator)
                try:
                    async for chunk in resp.aiter_bytes():
                        yield generator.send(chunk)
                    yield generator.send(b"")
                except StopIteration:
                    return
                finally:
                    generator.close()

            raise RuntimeError("Generator did not stop")
        finally:
            await resp.aclose()

    def sync_wrapper(
        self: RemoteCall, *args: P.args, **kwargs: P.kwargs
    ) -> Generator[bytes, None, None]:
        g = func(self, *args, **kwargs)
        request = next(g)

        request = self._sync_client.build_request(**dataclasses.asdict(request))
        resp = self._sync_client.send(request, stream=True)
        # Closed on every way out: an error status, the end of the body, and a
        # caller that stops iterating early. Else the connection is held.
        try:
            try:
                if not resp.is_success:
                    body = _read_error_body(resp)
                    message = _body_message(resp.status_code, body)
                    raise HttpCodeErr(status=resp.status_code, message=message)
            except BaseException:
                # Closed here, so that a failing close cannot hide the API error.
                with contextlib.suppress(Exception):
                    resp.close()
                raise
            try:
                g.send(resp)
            except StopIteration as exc:
                try:
                    generator: Generator[bytes, bytes, None] = exc.value
                    next(generator)
                    for chunk in resp.iter_bytes():
                        yield generator.send(chunk)
                    yield generator.send(b"")
                except StopIteration:
                    return
                finally:
                    generator.close()

            raise RuntimeError("Generator did not stop")
        finally:
            resp.close()

    return StreamIOCallDescriptor(async_wrapper, sync_wrapper)
