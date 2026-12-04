"""Custom exceptions for the Fish Audio SDK."""

from collections.abc import Mapping
from typing import Any, Optional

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


class FishAudioError(Exception):
    """Base exception for all Fish Audio SDK errors."""


class APIError(FishAudioError):
    """Raised when the API returns an error response.

    Attributes:
        status: HTTP status code
        message: Error message from the response, or the HTTP reason phrase
            for a refused WebSocket handshake
        body: Response body, if it was read
        headers: Headers of the error response (empty if there are none)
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


class AuthenticationError(APIError):
    """Raised when authentication fails (401)."""


class PermissionError(APIError):
    """Raised when permission is denied (403)."""


class NotFoundError(APIError):
    """Raised when a resource is not found (404)."""


class RateLimitError(APIError):
    """Raised when rate limit is exceeded (429)."""


class ServerError(APIError):
    """Raised when the server encounters an error (5xx)."""


class WebSocketError(FishAudioError):
    """Raised when WebSocket connection or streaming fails."""


class ASRRealtimeError(WebSocketError):
    """Raised when a realtime speech-to-text session ends with an error.

    Attributes:
        message: A short English description, for humans
        error_type: Machine-readable error type from the server's error event
            (e.g., "invalid_config", "idle_timeout"). None if the connection closed
            without one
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
