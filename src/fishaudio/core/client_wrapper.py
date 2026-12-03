"""HTTP client wrapper for managing requests and authentication."""

import json
import os
import platform
import re
import sys
from typing import Any, Optional, Union

import httpx

from fishaudio._version import __version__
from fishaudio.exceptions import (
    APIError,
    AuthenticationError,
    NotFoundError,
    PermissionError,
    RateLimitError,
    ServerError,
)

from .request_options import RequestOptions
from .websocket_options import WebSocketOptions


def _api_error(
    status: int,
    message: str,
    body: Optional[str] = None,
    headers: Optional[httpx.Headers] = None,
) -> APIError:
    """Build the exception that matches an HTTP error status."""
    error_class = APIError
    if status == 401:
        error_class = AuthenticationError
    elif status == 403:
        error_class = PermissionError
    elif status == 404:
        error_class = NotFoundError
    elif status == 429:
        error_class = RateLimitError
    elif status >= 500:
        error_class = ServerError
    return error_class(status, message, body, headers)


def _read_error_body(response: httpx.Response) -> tuple[Any, str]:
    """The parsed JSON and the text of an error response's body.

    The text is decoded with the response's charset; if that raises an
    exception, the body is decoded as UTF-8 with replacement characters, or is
    empty if it was never read. The JSON is None if parsing raises an exception.
    BaseExceptions such as KeyboardInterrupt and cancellation propagate.
    """
    try:
        text = response.text
    except Exception:  # noqa: BLE001 - an unreadable body becomes an empty text
        try:
            text = response.content.decode("utf-8", errors="replace")
        except Exception:  # noqa: BLE001 - an unreadable body becomes an empty text
            text = ""
    try:
        data = response.json()
    except Exception:  # noqa: BLE001 - a body that is not JSON becomes None
        data = None
    return data, text


_EXCERPT_LIMIT = 300
"""The most characters of a structured ``message`` or ``detail``, or of a body
without either, that are put in an error's message; the body keeps the whole
response."""


def _cut(text: str) -> str:
    """``text`` cut to ``_EXCERPT_LIMIT`` characters with an ellipsis.

    A Python string is cut between code points, so a character is never split;
    a high surrogate left at the end (a pair kept as two code points, as
    ``unicode_escape`` can decode it) is dropped with the rest.
    """
    if len(text) <= _EXCERPT_LIMIT:
        return text
    kept = text[:_EXCERPT_LIMIT]
    if "\ud800" <= kept[-1] <= "\udbff":
        kept = kept[:-1]
    return kept + "…"


def _is_location(loc: object) -> bool:
    """Whether ``loc`` is a non-empty list of strings and numbers."""
    return (
        isinstance(loc, list)
        and len(loc) > 0
        and all(
            isinstance(part, (str, int, float)) and not isinstance(part, bool)
            for part in loc
        )
    )


def _validation_reason(entries: object) -> Optional[str]:
    """The reason given by a list of validation entries, or None if ``entries``
    is not one.

    Each entry must be an object with a string ``msg``. The reason is each
    ``msg``, prefixed with its ``loc`` when that is a list of strings and
    numbers (``query.page_size: Must be at least 1``), joined with ``"; "``.
    No other field of an entry is used: ``input`` holds the caller's own data.
    """
    if not isinstance(entries, list) or not entries:
        return None
    parts = []
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("msg"), str):
            return None
        loc = entry.get("loc")
        if _is_location(loc):
            parts.append(".".join(str(part) for part in loc) + ": " + entry["msg"])
        else:
            parts.append(entry["msg"])
    return "; ".join(parts)


def _excerpt(value: object) -> Optional[str]:
    """Compact JSON text of ``value``, cut to ``_EXCERPT_LIMIT`` characters
    with an ellipsis; None if it cannot be written as JSON."""
    try:
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    except Exception:  # noqa: BLE001 - a value that cannot be written is skipped
        return None
    return _cut(text)


def _reason(data: object) -> Optional[str]:
    """The reason in a parsed error body, or None if it has none.

    A truthy string ``message``, else a truthy string ``detail``. Else the
    first truthy one of the two that is a list of validation entries, given
    by ``_validation_reason``. Else a bounded JSON excerpt of the first truthy
    one, never its full value.
    """
    if not isinstance(data, dict):
        return None
    fields = [data.get("message"), data.get("detail")]
    for value in fields:
        if value and isinstance(value, str):
            return value
    present = [value for value in fields if value]
    for value in present:
        reason = _validation_reason(value)
        if reason:
            return reason
    for value in present:
        reason = _excerpt(value)
        if reason:
            return reason
    return None


def _raise_for_status(response: httpx.Response) -> None:
    """Raise the APIError subclass for the response's status, whatever the body contains.

    Errors while the body is being received, such as a transport error or a body
    that fails to decompress, happen before this is called and propagate.

    If the body is a JSON object, the message is its reason (``_reason``): a
    string ``message`` or ``detail``, a list of validation entries given as
    their locations and messages only, or a bounded JSON excerpt of another
    shape. In every other case the message is the body text, cut like the
    excerpt (an HTML page from a proxy, say), or the status phrase when the
    text is empty. ``body`` is always the full text as received.
    """
    status = response.status_code
    data, text = _read_error_body(response)

    raise _api_error(
        status,
        _reason(data) or _cut(text) or httpx.codes.get_reason_phrase(status),
        text,
        response.headers,
    )


PRODUCT = f"fish-audio-python/{__version__}"
"""The SDK's product, ``fish-audio-<language>/<version>``: the format every Fish
Audio SDK sends, so the API can tell which SDK and version made a request."""

_SAFE_PREFIX = re.compile(r"[A-Za-z0-9._+-]+")


def _comment_value(value: object) -> str:
    """Make a value safe inside an RFC 9110 comment.

    Keeps the leading run of letters, digits and ``._+-`` (at most 32
    characters) and drops the rest, so ``(``, ``)``, ``\\``, whitespace and
    control characters never reach the header. Returns ``unknown`` when
    nothing usable is left.
    """
    if not isinstance(value, str):
        return "unknown"
    match = _SAFE_PREFIX.match(value.strip())
    return match.group(0)[:32] if match else "unknown"


def _os_family(sys_platform: object) -> str:
    """The OS family as one short lowercase word: linux, darwin, windows, ..."""
    os_name = _comment_value(
        sys_platform.lower() if isinstance(sys_platform, str) else sys_platform
    )
    if os_name in ("win32", "cygwin", "msys"):
        return "windows"
    # sys.platform carries a version on some systems, e.g. freebsd14.
    return os_name.rstrip("0123456789") or "unknown"


def build_user_agent(python_version: object, sys_platform: object) -> str:
    """Return ``fish-audio-python/<version> (python <python version>; <os>)``.

    Only the runtime, its version and the OS family are included: nothing
    that identifies a person or machine.
    """
    return (
        f"{PRODUCT} (python {_comment_value(python_version)}; "
        f"{_os_family(sys_platform)})"
    )


USER_AGENT = build_user_agent(platform.python_version(), sys.platform)
"""The User-Agent the SDK sends, computed once at import, e.g.
``fish-audio-python/1.6.0 (python 3.12.1; linux)``."""

# What httpx sends when nobody set a User-Agent; only this exact value is ignored.
_HTTPX_DEFAULT_USER_AGENT = f"python-httpx/{httpx.__version__}"


def user_agent(caller: Optional[str] = None) -> str:
    """Return the User-Agent to send: the SDK's own, then ``caller`` if set.

    A caller's value is appended after the SDK's product and runtime comment
    rather than allowed to replace them, so an app can name itself without
    hiding which SDK made the request. A value that already starts with the
    SDK's User-Agent is not doubled.
    """
    value = (caller or "").strip()
    if value == USER_AGENT or value.startswith(f"{USER_AGENT} "):
        value = value[len(USER_AGENT) :].strip()
    return f"{USER_AGENT} {value}" if value else USER_AGENT


def _caller_user_agent(
    client: Union[httpx.Client, httpx.AsyncClient, None],
) -> Optional[str]:
    """The User-Agent on an httpx client, unless it is httpx's unchanged default.

    A customised value that merely starts with httpx's product, such as
    ``python-httpx/0.28.1 my-app/1.0``, is kept.
    """
    if client is None:
        return None
    value = client.headers.get("user-agent")
    if not value or value.strip() == _HTTPX_DEFAULT_USER_AGENT:
        return None
    return value


class BaseClientWrapper:
    """Base wrapper with shared logic for sync/async clients."""

    def __init__(
        self,
        *,
        api_key: Optional[str] = None,
        base_url: str = "https://api.fish.audio",
    ):
        # Without the whitespace around it: a key read from a file or an
        # environment variable often ends with a newline, which httpx refuses
        # with an error that prints the whole Authorization header.
        self.api_key = (api_key or os.getenv("FISH_API_KEY") or "").strip()
        if not self.api_key:
            raise ValueError(
                "API key must be provided either as argument or via FISH_API_KEY environment variable"
            )
        self.base_url = base_url

    def get_headers(
        self, additional_headers: Optional[dict[str, str]] = None
    ) -> dict[str, str]:
        """Build headers including authentication and user agent.

        A name in ``additional_headers`` replaces the SDK's header of that
        name whatever its case, so the two are never sent side by side. The
        exception is ``User-Agent``: one in ``additional_headers`` (any
        casing), or else one set on a user-supplied httpx client, is appended
        to the SDK's own. ``Authorization`` and ``User-Agent`` are each sent
        once: given in two spellings, the last one given is used.
        """
        headers: dict[str, str] = {"Authorization": f"Bearer {self.api_key}"}
        # Read from the client on every call, so a User-Agent changed on a
        # supplied httpx client after construction is used. The SDK's own
        # client carries USER_AGENT, which user_agent() does not double.
        caller = _caller_user_agent(getattr(self, "_client", None))
        extra = {}
        for name, value in (additional_headers or {}).items():
            lowered = name.lower()
            if lowered == "user-agent":
                caller = value
                continue
            if lowered == "authorization":
                # Sent once: with two spellings, the last one given wins,
                # as for User-Agent.
                for given in [k for k in extra if k.lower() == lowered]:
                    del extra[given]
            extra[name] = value
        replaced = {name.lower() for name in extra}
        headers = {k: v for k, v in headers.items() if k.lower() not in replaced}
        headers.update(extra)
        headers["User-Agent"] = user_agent(caller)
        return headers

    def _prepare_request_kwargs(
        self, request_options: Optional[RequestOptions], kwargs: dict[str, Any]
    ) -> None:
        """Prepare request kwargs by merging headers, timeout, and query params."""
        # Merge headers
        headers = self.get_headers(
            request_options.additional_headers if request_options else None
        )
        # Headers set by the calling method win, whatever the case of the name:
        # {"Model": ...} from request options must not travel next to {"model": ...}.
        explicit = kwargs.get("headers", {})
        explicit_names = {name.lower() for name in explicit}
        kwargs["headers"] = {
            **{k: v for k, v in headers.items() if k.lower() not in explicit_names},
            **explicit,
        }

        # Apply timeout override if provided
        if request_options and request_options.timeout is not None:
            kwargs["timeout"] = httpx.Timeout(request_options.timeout)

        # Add query params override if provided
        if request_options and request_options.additional_query_params:
            params = kwargs.get("params", {})
            if isinstance(params, dict):
                params.update(request_options.additional_query_params)
                kwargs["params"] = params


def _handshake_headers(
    client_wrapper: BaseClientWrapper,
    model: str,
    ws_options: Optional[WebSocketOptions],
) -> httpx.Headers:
    """Build the headers of a WebSocket handshake, as for an HTTP call.

    ``ws_options.additional_headers`` go through ``get_headers()``: an
    ``Authorization`` there replaces the API key and a ``User-Agent`` is
    appended to the SDK's own, in any casing. ``model`` is the method's
    argument, whatever the additional headers say.
    """
    additional = {
        name: value
        for name, value in (
            (ws_options.additional_headers if ws_options else None) or {}
        ).items()
        if name.lower() != "model"
    }
    additional["model"] = model
    return httpx.Headers(client_wrapper.get_headers(additional))


class ClientWrapper(BaseClientWrapper):
    """Wrapper for httpx.Client that handles authentication and error handling."""

    def __init__(
        self,
        *,
        api_key: Optional[str] = None,
        base_url: str = "https://api.fish.audio",
        timeout: float = 240.0,
        httpx_client: Optional[httpx.Client] = None,
    ):
        super().__init__(api_key=api_key, base_url=base_url)

        if httpx_client is not None:
            self._client = httpx_client
        else:
            self._client = httpx.Client(
                base_url=base_url,
                timeout=httpx.Timeout(timeout),
                headers=self.get_headers(),
            )

    def request(
        self,
        method: str,
        path: str,
        *,
        request_options: Optional[RequestOptions] = None,
        stream: bool = False,
        **kwargs: Any,
    ) -> httpx.Response:
        """
        Make an HTTP request with error handling.

        Args:
            method: HTTP method (GET, POST, etc.)
            path: API endpoint path
            request_options: Optional request-level overrides
            stream: If True, return as soon as the response headers arrive and
                leave the body unread. The caller must consume it with
                `iter_bytes()` and then call `close()` on the response.
            **kwargs: Additional arguments to pass to httpx.request

        Returns:
            httpx.Response object

        Raises:
            APIError: On non-2xx responses
        """
        self._prepare_request_kwargs(request_options, kwargs)

        if stream:
            timeout = kwargs.pop("timeout", httpx.USE_CLIENT_DEFAULT)
            http_request = self._client.build_request(
                method, path, timeout=timeout, **kwargs
            )
            response = self._client.send(http_request, stream=True)
            if not response.is_success:
                try:
                    response.read()
                finally:
                    response.close()
                _raise_for_status(response)
            return response

        # Make the request
        response = self._client.request(method, path, **kwargs)

        # Handle errors
        if not response.is_success:
            _raise_for_status(response)

        return response

    @property
    def client(self) -> httpx.Client:
        """Get underlying httpx.Client for advanced usage (e.g., WebSockets)."""
        return self._client

    def close(self) -> None:
        """Close the HTTP client."""
        self._client.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


class AsyncClientWrapper(BaseClientWrapper):
    """Wrapper for httpx.AsyncClient that handles authentication and error handling."""

    def __init__(
        self,
        *,
        api_key: Optional[str] = None,
        base_url: str = "https://api.fish.audio",
        timeout: float = 240.0,
        httpx_client: Optional[httpx.AsyncClient] = None,
    ):
        super().__init__(api_key=api_key, base_url=base_url)

        if httpx_client is not None:
            self._client = httpx_client
        else:
            self._client = httpx.AsyncClient(
                base_url=base_url,
                timeout=httpx.Timeout(timeout),
                headers=self.get_headers(),
            )

    async def request(
        self,
        method: str,
        path: str,
        *,
        request_options: Optional[RequestOptions] = None,
        stream: bool = False,
        **kwargs: Any,
    ) -> httpx.Response:
        """
        Make an async HTTP request with error handling.

        Args:
            method: HTTP method (GET, POST, etc.)
            path: API endpoint path
            request_options: Optional request-level overrides
            stream: If True, return as soon as the response headers arrive and
                leave the body unread. The caller must consume it with
                `aiter_bytes()` and then call `aclose()` on the response.
            **kwargs: Additional arguments to pass to httpx.request

        Returns:
            httpx.Response object

        Raises:
            APIError: On non-2xx responses
        """
        self._prepare_request_kwargs(request_options, kwargs)

        if stream:
            timeout = kwargs.pop("timeout", httpx.USE_CLIENT_DEFAULT)
            http_request = self._client.build_request(
                method, path, timeout=timeout, **kwargs
            )
            response = await self._client.send(http_request, stream=True)
            if not response.is_success:
                try:
                    await response.aread()
                finally:
                    await response.aclose()
                _raise_for_status(response)
            return response

        # Make the request
        response = await self._client.request(method, path, **kwargs)

        # Handle errors
        if not response.is_success:
            _raise_for_status(response)

        return response

    @property
    def client(self) -> httpx.AsyncClient:
        """Get underlying httpx.AsyncClient for advanced usage (e.g., WebSockets)."""
        return self._client

    async def close(self) -> None:
        """Close the HTTP client."""
        await self._client.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()
