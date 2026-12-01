"""Real-time WebSocket streaming helpers."""

import queue
import time
from collections.abc import AsyncIterator, Iterator
from typing import Any, Callable, Optional

import ormsgpack
from httpx_ws import HTTPXWSException, WebSocketDisconnect

from fishaudio.exceptions import WebSocketError

# Which outcome a stream reports:
# 1. A failure of text_stream (the caller's input) that comes before the
#    outcome is decided wins, at once: over audio still queued for the
#    caller, and over anything the server says after it.
# 2. Otherwise the server's word decides: a finish is success; an error event
#    or a close is WebSocketError.
# 3. A failed send of ours decides only when the server stays silent: after
#    it, receiving may wait at most _DRAIN_SECONDS in all (time the caller
#    spends on a chunk does not count), so messages httpx-ws has already
#    received are still read. (On a broken write httpx-ws closes the
#    connection and reads nothing more.) A send usually fails because the
#    server is ending the connection, and what the server said is the better
#    answer.
# 4. A connection problem is WebSocketError, with the transport's error (a
#    failed send preferred) as its __cause__.
# 5. An error while cleaning up is never the outcome.
_DRAIN_SECONDS = 0.05


ErrorCheck = Callable[[], Optional[BaseException]]


def _check(check: Optional[ErrorCheck]) -> Optional[BaseException]:
    return check() if check is not None else None


def _connection_lost(cause: BaseException) -> WebSocketError:
    error = WebSocketError("WebSocket connection lost")
    error.__cause__ = cause
    return error


def _ended(
    error: HTTPXWSException, send_error: Optional[BaseException]
) -> WebSocketError:
    """The error for a connection that ended without a finish (rules 2, 4)."""
    if isinstance(error, WebSocketDisconnect):
        ended = WebSocketError("WebSocket disconnected unexpectedly")
        ended.__cause__ = send_error or error
        return ended
    return _connection_lost(send_error or error)


class _Drain:
    """The waiting budget once a send has failed (rule 3)."""

    def __init__(self) -> None:
        self.left: Optional[float] = None

    def timeout(self, send_error: Optional[BaseException], poll: float) -> float:
        if send_error is not None and self.left is None:
            self.left = _DRAIN_SECONDS
        return poll if self.left is None else max(self.left, 0.001)

    def waited(self, seconds: float) -> None:
        if self.left is not None:
            self.left -= seconds

    @property
    def spent(self) -> bool:
        return self.left is not None and self.left <= 0


def _should_stop(data: dict[str, Any]) -> bool:
    """
    Check if WebSocket event signals stream should stop.

    Args:
        data: Unpacked WebSocket message data

    Returns:
        True if stream should stop, False otherwise
    """
    return data.get("event") == "finish" and data.get("reason") == "stop"


def _process_audio_event(data: dict[str, Any]) -> Optional[bytes]:
    """
    Process a WebSocket audio event.

    Args:
        data: Unpacked WebSocket message data

    Returns:
        Audio bytes if audio event, None for unknown events

    Raises:
        WebSocketError: If the server reports an error, either as an error
            event or as a finish event with reason "error"
    """
    if data.get("event") == "audio":
        return data.get("audio")
    if data.get("event") == "error":
        # The server sends this when it rejects the start event (for example an
        # invalid language tag) and then sends nothing more, so waiting for a
        # finish event would block forever.
        raise WebSocketError(f"WebSocket stream failed: {data.get('error')}")
    if data.get("event") == "finish" and data.get("reason") == "error":
        raise WebSocketError("WebSocket stream ended with error")
    return None  # Ignore unknown events


def iter_websocket_audio(
    ws,
    failure: Optional[ErrorCheck] = None,
    poll_seconds: float = 0.25,
    send_failed: Optional[ErrorCheck] = None,
) -> Iterator[bytes]:
    """
    Process WebSocket audio messages (sync).

    Receives messages from WebSocket, yields audio chunks, handles errors.
    Unknown events are ignored and iteration continues. Which error is
    raised follows the rules at the top of this module.

    Args:
        ws: WebSocket connection from httpx_ws.connect_ws
        failure: Returns why the text sender's input failed, or None. It is
            checked before each receive and when the connection ends, and
            raised as it is.
        poll_seconds: How often a waiting receive checks ``failure`` and
            ``send_failed``.
        send_failed: Returns the error of a failed send, or None.

    Yields:
        Audio bytes

    Raises:
        WebSocketError: On disconnect or error finish event
    """
    watching = failure is not None or send_failed is not None
    drain = _Drain()
    while True:
        error = _check(failure)
        if error is not None:
            raise error
        send_error = _check(send_failed)
        try:
            if not watching:
                message = ws.receive_bytes()
            else:
                started = time.monotonic()
                try:
                    message = ws.receive_bytes(
                        timeout=drain.timeout(send_error, poll_seconds)
                    )
                except (queue.Empty, TimeoutError):  # no message in time
                    message = None
                finally:
                    drain.waited(time.monotonic() - started)
                if message is None:
                    if send_error is not None and drain.spent:
                        raise _connection_lost(send_error)
                    continue
        except HTTPXWSException as e:
            ended: Optional[HTTPXWSException] = e
        else:
            ended = None
        if ended is not None:
            # Checked now, not before the wait: either may have failed
            # meanwhile. Raised outside the except block, so the caller's
            # own exception is raised untouched.
            error = _check(failure)
            if error is not None:
                raise error
            raise _ended(ended, _check(send_failed))

        # text_stream may have failed while this receive waited: that came
        # first, so it decides over the message (rule 1).
        error = _check(failure)
        if error is not None:
            raise error
        assert message is not None  # None was handled above
        data = ormsgpack.unpackb(message)
        if _should_stop(data):
            break
        audio = _process_audio_event(data)
        if audio is not None:
            yield audio


async def aiter_websocket_audio(
    ws,
    send_failed: Optional[ErrorCheck] = None,
    poll_seconds: float = 0.25,
) -> AsyncIterator[bytes]:
    """
    Process WebSocket audio messages (async).

    Receives messages from WebSocket, yields audio chunks, handles errors.
    Unknown events are ignored and iteration continues. Which error is
    raised follows the rules at the top of this module (a failure of the
    caller's input is handled by the caller of this function).

    Args:
        ws: WebSocket connection from httpx_ws.aconnect_ws
        send_failed: Returns the error of a failed send, or None. When given,
            a receive waits at most ``poll_seconds`` before checking it again.
        poll_seconds: How often a waiting receive checks ``send_failed``.

    Yields:
        Audio bytes

    Raises:
        WebSocketError: On disconnect or error finish event
    """
    drain = _Drain()
    while True:
        send_error = _check(send_failed)
        try:
            if send_failed is None:
                message = await ws.receive_bytes()
            else:
                started = time.monotonic()
                try:
                    message = await ws.receive_bytes(
                        timeout=drain.timeout(send_error, poll_seconds)
                    )
                except (queue.Empty, TimeoutError):  # no message in time
                    message = None
                finally:
                    drain.waited(time.monotonic() - started)
                if message is None:
                    if send_error is not None and drain.spent:
                        raise _connection_lost(send_error)
                    continue
        except HTTPXWSException as e:
            ended: Optional[HTTPXWSException] = e
        else:
            ended = None
        if ended is not None:
            # Checked now, not before the wait: a send may have failed
            # meanwhile.
            raise _ended(ended, _check(send_failed))

        assert message is not None  # None was handled above
        data = ormsgpack.unpackb(message)
        if _should_stop(data):
            break
        audio = _process_audio_event(data)
        if audio is not None:
            yield audio
