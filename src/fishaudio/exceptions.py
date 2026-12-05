"""Custom exceptions for the Fish Audio SDK."""

import contextlib
from collections.abc import Mapping
from typing import Any, Optional, TypeVar, cast

import httpx


def _builds_as(error: BaseException, cls: type) -> bool:
    """Whether error's class is constructed exactly as cls is (the SDK's own
    construction), not by a subclass that changed __init__ or __new__, or
    whose metaclass does the constructing."""
    kind = type(error)
    return (
        type(kind) is type(cls)
        and kind.__init__ is cls.__init__
        and kind.__new__ is cls.__new__
    )


_E = TypeVar("_E", bound=BaseException)

# COMPAT(1.9): everything from here to _also_catchable_as (except _without_secrets and
# _response_without_request, which every pickle uses) exists only so code
# written for fish-audio-sdk <= 1.9.x keeps catching the httpx and httpx-ws
# classes it caught then. Deprecated; to be removed in the next major version.

# (SDK class, original class) -> the class that is both; built on first use.
_ALSO_CLASSES: dict[
    tuple[type[BaseException], type[BaseException]], type[BaseException]
] = {}


# COMPAT(1.9): builds the dual classes; remove with _also_catchable_as.
def _also_class(
    sdk_class: type[BaseException], original_class: type[BaseException]
) -> Optional[type[BaseException]]:
    """The class that is both ``sdk_class`` and ``original_class``, named as
    ``sdk_class``; None if Python cannot combine them."""
    key = (sdk_class, original_class)
    if key not in _ALSO_CLASSES:
        try:
            _ALSO_CLASSES[key] = type(
                sdk_class.__name__,
                (sdk_class, original_class),
                {
                    "__module__": sdk_class.__module__,
                    "__qualname__": sdk_class.__qualname__,
                    "__doc__": sdk_class.__doc__,
                    "__reduce__": _reduce_also,
                },
            )
        except TypeError:  # an instance layout Python cannot merge
            return None
    return _ALSO_CLASSES[key]


# COMPAT(1.9): pickling of the dual classes; remove with _also_catchable_as.
def _reduce_also(self: BaseException) -> Any:
    sdk_class, original_class = type(self).__bases__[:2]
    state = _without_secrets(vars(self))
    return (_rebuild_also, (sdk_class, original_class, self.args), state)


def _rebuild_also(
    sdk_class: type[BaseException], original_class: type[BaseException], args: tuple
) -> BaseException:
    cls = _also_class(sdk_class, original_class) or sdk_class
    error = cls.__new__(cls)
    error.args = args
    return error


def _without_secrets(state: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    """An error's ``__dict__`` for pickling, without what holds the API key.

    httpx requests carry the ``Authorization`` header, and a response refers
    to its request. Requests are left out, and a response is replaced by a
    copy with the same status, headers and body but no request: after
    unpickling, ``e.response.status_code`` and ``e.response.headers`` work,
    ``e.request`` and ``e.response.request`` raise httpx's RuntimeError.
    """
    if not state:
        return state
    kept: dict[str, Any] = {}
    for name, value in state.items():
        if isinstance(value, httpx.Request):
            continue
        if isinstance(value, httpx.Response):
            value = _response_without_request(value)
        kept[name] = value
    return kept


def _response_without_request(response: httpx.Response) -> httpx.Response:
    content = getattr(response, "_content", b"")  # not read: no body
    return httpx.Response(
        response.status_code,
        headers=response.headers,
        content=content,
        extensions={
            k: v
            for k, v in response.extensions.items()
            if isinstance(v, (bytes, str, int, float))
        },
    )


_MISSING = object()


def _attributes(error: BaseException) -> dict[str, Any]:
    """``error``'s instance attributes: its ``__dict__`` and its slots."""
    found = dict(getattr(error, "__dict__", {}))
    for klass in type(error).__mro__:
        slots = klass.__dict__.get("__slots__", ())
        for name in (slots,) if isinstance(slots, str) else slots:
            if name in ("__dict__", "__weakref__") or name in found:
                continue
            value = getattr(error, name, _MISSING)
            if value is not _MISSING:
                found[name] = value
    return found


def _also_catchable_as(error: _E, original: BaseException) -> _E:
    """COMPAT(1.9): ``error``, made also an instance of ``original``'s class, with
    its attributes. Deprecated compatibility for fish-audio-sdk <= 1.9.x
    callers; to be removed in the next major version, with every place that
    carries the ``COMPAT(1.9)`` marker.

    The SDK raises its own classes where it used to let an httpx or httpx-ws
    error through (a refused handshake, a failed connection). Code written
    for the old behaviour, such as ``except httpx.ConnectError`` or
    ``except WebSocketUpgradeError as e: e.response``, keeps working. The
    message, ``args`` and the SDK's attributes are ``error``'s; the
    original's attributes (``response``, ``request``, and any its class
    adds, slots included) are kept too.

    Never raises. If ``original``'s class cannot be combined with
    ``error``'s (an instance layout Python cannot merge, or a ``__new__``
    that needs arguments), the result is ``error`` itself, with those of the
    original's attributes that ``error``'s class also has (an httpx error's
    ``request``); the caller sets ``original`` as its ``__cause__``.
    """
    both: BaseException = error
    if not isinstance(error, type(original)):
        try:
            cls = _also_class(type(error), type(original))
            if cls is not None:
                combined = cls.__new__(cls)
                combined.args = error.args
                combined.__dict__.update(vars(error))
                both = combined
        except Exception:  # noqa: BLE001 - keep the SDK's error as it is
            both = error
    combined_class = both is not error or isinstance(error, type(original))
    try:
        attributes = _attributes(original)
    except Exception:  # noqa: BLE001
        attributes = {}
    for name, value in attributes.items():
        # httpx's __init__ gave error a request of None; the original has
        # it. Names error's class does not have are added only when the
        # result is also original's class. A property that raises or cannot
        # be set is left as it is.
        with contextlib.suppress(Exception):
            current = getattr(both, name, _MISSING)
            if current is None or (current is _MISSING and combined_class):
                setattr(both, name, value)
    return cast("_E", both)


class FishAudioError(Exception):
    """Base exception for all Fish Audio SDK errors.

    Attributes:
        trace_id: The ``x-fish-trace-id`` of the response the error belongs
            to: the error response, or the handshake of the WebSocket session
            it happened in. Quote it when you contact support. None when
            there was no response (the connection failed) or the server sent
            none.
        error_code: A machine-readable code from the server: the
            ``x-fish-error-code`` header of an error response, or the
            ``error_type`` of a realtime speech-to-text error. None if the
            server sent none.
    """

    trace_id: Optional[str] = None
    error_code: Optional[str] = None


class APIError(FishAudioError):
    """Raised when the API returns an error response.

    Attributes:
        status: HTTP status code
        message: Error message from the response, or the HTTP reason phrase
            for a refused WebSocket handshake
        body: Response body, if it was read
        headers: Headers of the error response (empty if there are none)
        trace_id: ``headers["x-fish-trace-id"]``, or None
        error_code: ``headers["x-fish-error-code"]``, or None
    """

    def __init__(
        self,
        status: int,
        message: str,
        body: Optional[str] = None,
        headers: Optional[Mapping[str, str]] = None,
    ):
        self.status = status
        self.message = message
        self.body = body
        if isinstance(headers, httpx.Headers):
            self.headers = headers.copy()
        else:
            # httpx encodes str values as ASCII unless told otherwise.
            self.headers = httpx.Headers(headers, encoding="utf-8")
        self.trace_id = self.headers.get("x-fish-trace-id")
        self.error_code = self.headers.get("x-fish-error-code")
        super().__init__(f"HTTP {status}: {message}")

    def __reduce__(self) -> Any:
        # Pickle (worker pools, multiprocessing) calls the class with args,
        # which hold only the formatted text. For the SDK's own construction,
        # pass the constructor's arguments instead (the headers as they are,
        # raw bytes kept); __dict__ carries the rest. A subclass that changes
        # construction pickles as any exception does.
        if _builds_as(self, APIError):
            args = (self.status, self.message, self.body, self.headers)
            return (type(self), args, self.__dict__)
        return super().__reduce__()


class BadRequestError(APIError):
    """Raised when the API rejects the request as invalid (400)."""


class AuthenticationError(APIError):
    """Raised when authentication fails (401)."""


class PaymentRequiredError(APIError):
    """Raised when the account has no credit or plan for the request (402)."""


class PermissionError(APIError):
    """Raised when permission is denied (403)."""


class NotFoundError(APIError):
    """Raised when a resource is not found (404)."""


class UnprocessableEntityError(APIError):
    """Raised when the API cannot process the request's values (422)."""


class RateLimitError(APIError):
    """Raised when rate limit is exceeded (429)."""


class ServerError(APIError):
    """Raised when the server encounters an error (5xx)."""


class APIConnectionError(FishAudioError, httpx.TransportError):
    """Raised when the connection to the API fails or breaks: refused, DNS,
    TLS, or lost in the middle of a response or a WebSocket session.

    The httpx (or httpx-ws) error is the ``__cause__``. The error raised is
    also an instance of that error's class (``httpx.ConnectError``,
    ``httpx.ReadError``, ...), so code that caught httpx's errors keeps
    working.
    """

    def __init__(self, message: str) -> None:
        super().__init__(message)

    def __reduce__(self) -> Any:
        # The request holds the Authorization header: not pickled (see
        # _without_secrets). After unpickling, e.request raises.
        reduced = super().__reduce__()
        if isinstance(reduced, tuple) and len(reduced) >= 3:
            reduced = (*reduced[:2], _without_secrets(reduced[2]), *reduced[3:])
        return reduced


class APITimeoutError(APIConnectionError, httpx.TimeoutException):
    """Raised when a request or a WebSocket handshake times out.

    Also an ``httpx.TimeoutException``.
    """


class WebSocketError(FishAudioError):
    """Raised when WebSocket connection or streaming fails."""


class WebSocketConnectionError(WebSocketError, APIConnectionError):
    """Raised when a WebSocket session's connection is lost.

    Both a ``WebSocketError`` and an ``APIConnectionError``.
    """


class ASRRealtimeError(WebSocketError):
    """Raised when a realtime speech-to-text session ends with an error.

    Attributes:
        message: A short English description, for humans
        error_type: Machine-readable error type from the server's error event
            (e.g., "invalid_config", "idle_timeout"). None if the connection closed
            without one. Also available as ``error_code``
        code: HTTP-style status from the server's error event. None if not sent
        request_id: Identifier of the request; quote it when reporting a problem
        close_code: WebSocket close code (e.g., 4400, 4408, 1012). None if the error
            was raised before the connection closed
    """

    def __init__(
        self,
        message: str,
        *,
        error_type: Optional[str] = None,
        code: Optional[int] = None,
        request_id: Optional[str] = None,
        close_code: Optional[int] = None,
    ):
        self.message = message
        self.error_type = error_type
        self.error_code = error_type
        self.code = code
        self.request_id = request_id
        self.close_code = close_code
        details = [
            f"close code {close_code}" if close_code is not None else None,
            f"request {request_id}" if request_id else None,
        ]
        suffix = ", ".join(d for d in details if d)
        super().__init__(
            (f"{error_type}: " if error_type else "")
            + message
            + (f" ({suffix})" if suffix else "")
        )


class ValidationError(FishAudioError):
    """Raised when request validation fails."""


class DependencyError(FishAudioError):
    """Raised when a required dependency is missing."""

    def __init__(self, dependency: str, install_command: str):
        self.dependency = dependency
        self.install_command = install_command
        super().__init__(
            f"Missing required dependency: {dependency}\n"
            f"Install it with: {install_command}"
        )

    def __reduce__(self) -> Any:
        # As APIError.__reduce__: the SDK's own construction only.
        if _builds_as(self, DependencyError):
            args = (self.dependency, self.install_command)
            return (type(self), args, self.__dict__)
        return super().__reduce__()
