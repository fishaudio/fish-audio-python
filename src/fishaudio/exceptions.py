"""Custom exceptions for the Fish Audio SDK."""

import contextlib
import datetime as dt
import json
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from typing import TYPE_CHECKING, Any, Literal, Optional, TypeVar, cast

import httpx

if TYPE_CHECKING:
    from .types.agents import AgentTestBatch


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

# COMPAT(1.9): everything from here to _also_catchable_as exists only so code
# written for fish-audio-sdk <= 1.9.x keeps catching the httpx, httpx-ws and
# OSError classes it caught then. Deprecated; to be removed in the next major version.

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
    return (_rebuild_also, (sdk_class, original_class, self.args), vars(self))


def _rebuild_also(
    sdk_class: type[BaseException], original_class: type[BaseException], args: tuple
) -> BaseException:
    cls = _also_class(sdk_class, original_class) or sdk_class
    error = cls.__new__(cls)
    error.args = args
    return error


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
        trace_id: The ``x-fish-trace-id`` of the response the error belongs to,
            which is the error response or the handshake of the WebSocket session
            it happened in. Quote it when you contact support. None when
            there was no response (the connection failed) or it has no trace id
            of at most 128 printable ASCII characters without a space.
        error_code: A machine-readable code from the server: the
            ``x-fish-error-code`` header of an error response, else its
            body's ``reason`` or ``code``; or the ``error_type`` of a
            realtime speech-to-text error. None if the server sent no short plain
            token. ``DuplexError`` has its code as ``code`` instead.
    """

    trace_id: Optional[str] = None
    error_code: Optional[str] = None


@dataclass(frozen=True)
class FieldError:
    """One invalid field of a request, from ``APIError.errors``.

    Attributes:
        field: Path of the field, such as ``prompt.first_message``
        message: What is wrong with it
        code: A machine-readable code
        in_: The part of the request it is in: ``body``, ``query`` or ``header``
    """

    field: str
    message: str
    code: Optional[str] = None
    in_: Optional[str] = None


def _parse_json(body: Optional[str]) -> Any:
    try:
        return json.loads(body) if body else None
    except Exception:  # noqa: BLE001 - a body that is not JSON becomes None
        return None


def _first_string(*values: Any) -> Optional[str]:
    return next((v for v in values if isinstance(v, str) and v), None)


# A response is untrusted text. Only a short plain token is a code or a trace id;
# anything else counts as not sent.
_CODE = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
_TRACE_ID = re.compile(r"[!-~]{1,128}")


def _token(pattern: "re.Pattern[str]", *values: Any) -> Optional[str]:
    """The first of ``values`` that is a string ``pattern`` matches whole."""
    return next(
        (v for v in values if isinstance(v, str) and pattern.fullmatch(v)), None
    )


def _trace_id(headers: Optional[Mapping[str, str]]) -> Optional[str]:
    """The ``x-fish-trace-id`` of a response, or None."""
    return _token(_TRACE_ID, headers.get("x-fish-trace-id")) if headers else None


def _required_scope(headers: Mapping[str, str]) -> Optional[str]:
    """The ``x-fish-required-scope`` of a 403, or None."""
    return _token(_CODE, headers.get("x-fish-required-scope"))


def _error_code(headers: Mapping[str, str], data: Any) -> Optional[str]:
    """The ``x-fish-error-code`` header, else the ``reason`` of the parsed body,
    else its ``code``."""
    fields = data if isinstance(data, dict) else {}
    return _token(
        _CODE,
        headers.get("x-fish-error-code"),
        fields.get("reason"),
        fields.get("code"),
    )


_Error = TypeVar("_Error", bound="APIError")


def _with_code(error: _Error, data: Any) -> _Error:
    """``error`` with the code of ``data``, its body as the HTTP layer parsed it:
    also in an encoding, such as UTF-16, that its text was not decoded with."""
    if data is not None:
        error.error_code = _error_code(error.headers, data)
    return error


def _field_errors(entries: Any) -> list[FieldError]:
    return [
        FieldError(entry["field"], entry["message"], entry.get("code"), entry.get("in"))
        for entry in (entries if isinstance(entries, list) else [])
        if isinstance(entry, dict)
        and isinstance(entry.get("field"), str)
        and isinstance(entry.get("message"), str)
    ]


def _retry_after(header: Optional[str], body: Any) -> Optional[float]:
    """Seconds, from the ``Retry-After`` header (seconds or a date) or else the
    body's ``retry_after``."""
    if header is not None:
        if re.fullmatch(r"[0-9]+(\.[0-9]+)?", header.strip()):
            value = float(header)
            if math.isfinite(value):
                return value
        with contextlib.suppress(Exception):  # not a date either
            date = parsedate_to_datetime(header)
            if date.tzinfo is None:
                date = date.replace(tzinfo=dt.timezone.utc)
            return max(0.0, (date - dt.datetime.now(dt.timezone.utc)).total_seconds())
    if isinstance(body, (int, float)) and not isinstance(body, bool) and body >= 0:
        with contextlib.suppress(OverflowError):
            value = float(body)
            if math.isfinite(value):
                return value
    return None


class APIError(FishAudioError):
    """Raised when the API returns an error response.

    ``str(error)`` is the status and ``message``. For an invalid API key, a scope
    named in ``x-fish-required-scope``, and a WebSocket handshake refused for
    credit, a spend limit or an ephemeral token, it also says what to do.

    Attributes:
        status: HTTP status code
        message: Error message from the response, or the HTTP reason phrase
            for a refused WebSocket handshake
        body: Response body, if it was read
        headers: Headers of the error response (empty if there are none)
        trace_id: ``headers["x-fish-trace-id"]``, or None when it is not sent or
            not a trace id (see ``FishAudioError``)
        error_code: ``headers["x-fish-error-code"]``, else the ``reason`` or
            ``code`` of a body that was read, such as ``invalid_api_key`` or
            ``invalid_audio``, or None. Only a short plain token (at most 64
            letters, digits and ``_.:-``) counts; ``reason`` and ``headers`` have
            the value as sent
        data: The body parsed as JSON, or None if it is not JSON
        reason: Machine-readable reason from the body's ``reason`` or ``code``,
            such as ``draft_changed`` or ``concurrency_limit_exceeded``, or None
        errors: The invalid fields the JSON body names in its ``errors`` list
            (usually a 422), or an empty list. It is also empty when the body
            has the details in another shape, such as a ``detail`` list: read
            them from ``data``
        retry_after: Seconds to wait before calling again, if the API said so
        request_id: ``headers["x-request-id"]`` or the body's ``request_id``,
            or None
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
        self.trace_id = _trace_id(self.headers)
        self.data = data = _parse_json(body)
        fields = data if isinstance(data, dict) else {}
        self.reason = _first_string(fields.get("reason"), fields.get("code"))
        if isinstance(body, str) and body.startswith("\ufeff"):
            # A byte order mark: ``data`` and ``reason`` leave such a body out.
            data = _parse_json(body[1:])
        self.error_code = _error_code(self.headers, data)
        self.errors = _field_errors(fields.get("errors"))
        self.retry_after = _retry_after(
            self.headers.get("retry-after"), fields.get("retry_after")
        )
        self.request_id = _first_string(
            self.headers.get("x-request-id"), fields.get("request_id")
        )
        super().__init__(f"HTTP {status}: {message}")

    def __reduce__(self) -> Any:
        # Pickle (worker pools, multiprocessing) calls the class with args,
        # which hold only the formatted text. For the SDK's own construction,
        # pass the constructor's arguments instead (the headers as they are,
        # raw bytes kept); __dict__ carries the rest, and args the text. A
        # subclass that changes construction pickles as any exception does.
        if _builds_as(self, APIError):
            args = (self.status, self.message, self.body, self.headers)
            return (type(self), args, {**self.__dict__, "args": self.args})
        return super().__reduce__()


class BadRequestError(APIError):
    """Raised when the API rejects the request as invalid (400)."""


class AuthenticationError(APIError):
    """Raised when authentication fails (401)."""


class PaymentRequiredError(APIError):
    """Raised when the account has no credit or plan for the request (402)."""


class PermissionDeniedError(APIError):
    """Raised when permission is denied (403)."""


# The name before PermissionDeniedError: the same class, so code that catches
# it keeps working. It hides the builtin of that name where it is imported.
PermissionError = PermissionDeniedError
"""The older name of ``PermissionDeniedError``: the same class."""


class NotFoundError(APIError):
    """Raised when a resource is not found (404)."""


class ConflictError(APIError):
    """Raised when the request conflicts with the current state (409).

    ``reason`` says with what, such as ``draft_changed``.
    """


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


class APITimeoutError(APIConnectionError, httpx.TimeoutException):
    """Raised when a request or a WebSocket handshake times out.

    Also an ``httpx.TimeoutException``.
    """


class BatchTimeoutError(FishAudioError, TimeoutError):
    """Raised when a test batch is still running after the time that
    ``client.agents.tests.batches.wait`` was given. The batch goes on running.

    Also a ``TimeoutError``.

    Attributes:
        batch: The batch as it was last read, with its counts
    """

    batch: "AgentTestBatch"

    def __init__(self, message: str, batch: Any = None) -> None:
        self.batch = batch
        super().__init__(message)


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
            without one. Also available as ``error_code``, which is None when it
            is not a short plain token, as on ``APIError``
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
        self.error_code = _token(_CODE, error_type)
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


class DuplexError(WebSocketError):
    """Raised when a Duplex session ends with an error, or a sender cannot send.

    Attributes:
        message: A short English description, for humans
        code: The server's error code (e.g., "invalid_session_start"). None if
            the server sent no error event
        recoverable: The error event's ``recoverable``. None without one
        close_code: WebSocket close code (e.g., 4400, 4408). None if the
            session ended before a close arrived
        session_id: From ``session.started``. None before it
    """

    def __init__(
        self,
        message: str,
        *,
        code: Optional[str] = None,
        recoverable: Optional[bool] = None,
        close_code: Optional[int] = None,
        session_id: Optional[str] = None,
    ):
        self.message = message
        self.code = code
        self.recoverable = recoverable
        self.close_code = close_code
        self.session_id = session_id
        details = [
            f"close code {close_code}" if close_code is not None else None,
            f"session {session_id}" if session_id else None,
        ]
        suffix = ", ".join(d for d in details if d)
        super().__init__(
            (f"{code}: " if code else "") + message + (f" ({suffix})" if suffix else "")
        )


class TTSStreamError(FishAudioError):
    """Raised when a text-to-speech stream with timestamps
    (``tts.stream_with_timestamps()``, ``tts.convert_with_timestamps()``)
    fails after its response headers arrived. Check ``kind``, not the message.

    Attributes:
        kind: Why the stream failed; stable, unlike the message. It is
            ``"server_error"`` when the API reported an error inside the stream
            (an ``error`` event), ``"malformed_event"`` when the API sent an
            event the SDK cannot read, ``"incomplete"`` when the stream ended
            in the middle of an event, so the audio is incomplete, and
            ``"closed"`` when ``collect()`` cannot return the whole result,
            because the stream was closed before its end.
        trace_id: The ``x-fish-trace-id`` of the stream's response, or None, as on
            ``APIError``
    """

    def __init__(
        self,
        kind: Literal["server_error", "malformed_event", "incomplete", "closed"],
        message: str,
        *,
        trace_id: Optional[str] = None,
    ):
        self.kind = kind
        self.trace_id = _token(_TRACE_ID, trace_id)
        super().__init__(message)

    def __reduce__(self) -> Any:
        # As APIError.__reduce__: the SDK's own construction only.
        if _builds_as(self, TTSStreamError):
            return (type(self), (self.kind, self.args[0]), self.__dict__)
        return super().__reduce__()


class PlaybackError(FishAudioError):
    """Raised by ``fishaudio.stream()`` when mpv cannot be started or fails to
    play the audio. Its ``__cause__`` is the ``OSError`` of the start or of the
    write to mpv, or a ``subprocess.CalledProcessError`` with mpv's exit status.

    Attributes:
        audio: The complete audio, also what mpv did not play
    """

    def __init__(self, message: str, *, audio: bytes = b""):
        self.audio = audio
        super().__init__(message)


class ValidationError(FishAudioError):
    """Never raised by the SDK. A 422 is an ``UnprocessableEntityError``."""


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
