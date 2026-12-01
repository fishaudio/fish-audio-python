"""Real-time WebSocket streaming helpers."""

import queue
from collections.abc import AsyncIterator, Iterator
from typing import Any, Callable, Optional

import ormsgpack
from httpx_ws import WebSocketDisconnect

from fishaudio.exceptions import WebSocketError

# Once a send has failed, only messages that already arrived are read: when
# none arrives within this time, the send error is raised. A send usually
# fails because the server is ending the connection, and what the server said
# (a finish, an error) is the better answer. Same rule as the realtime
# speech-to-text session.
_DRAIN_SECONDS = 0.05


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
    failure: Optional[Callable[[], Optional[BaseException]]] = None,
    poll_seconds: float = 0.25,
    send_failed: Optional[Callable[[], Optional[BaseException]]] = None,
) -> Iterator[bytes]:
    """
    Process WebSocket audio messages (sync).

    Receives messages from WebSocket, yields audio chunks, handles errors.
    Unknown events are ignored and iteration continues.

    Args:
        ws: WebSocket connection from httpx_ws.connect_ws
        failure: Returns why the text sender failed, or None. When given, a
            receive waits at most ``poll_seconds`` before checking it again,
            and a failure is raised as it is, instead of waiting for audio
            that will not come.
        poll_seconds: How often a waiting receive checks ``failure``.
        send_failed: Returns the error of a failed send, or None. Once it
            returns one, messages that already arrived are still read (a
            finish among them ends the stream normally); when none arrives
            within ``_DRAIN_SECONDS``, or the connection closes or fails,
            that error is raised. Needs ``failure``.

    Yields:
        Audio bytes

    Raises:
        WebSocketError: On disconnect or error finish event
    """
    while True:
        error = failure() if failure is not None else None
        if error is not None:
            raise error
        send_error = send_failed() if send_failed is not None else None
        try:
            if failure is None:
                message = ws.receive_bytes()
            else:
                try:
                    message = ws.receive_bytes(
                        timeout=poll_seconds if send_error is None else _DRAIN_SECONDS
                    )
                except (queue.Empty, TimeoutError):  # no message in time
                    if send_error is not None:
                        raise send_error
                    continue
                except Exception:
                    # The connection failed or closed while receiving. A send
                    # that failed meanwhile says why: checked now, not before
                    # the wait.
                    send_error = send_failed() if send_failed is not None else None
                    if send_error is not None:
                        raise send_error from None
                    raise
            data = ormsgpack.unpackb(message)

            if _should_stop(data):
                break

            audio = _process_audio_event(data)
            if audio is not None:
                yield audio

        except WebSocketDisconnect:
            raise WebSocketError("WebSocket disconnected unexpectedly")


async def aiter_websocket_audio(
    ws,
    send_failed: Optional[Callable[[], Optional[BaseException]]] = None,
    poll_seconds: float = 0.25,
) -> AsyncIterator[bytes]:
    """
    Process WebSocket audio messages (async).

    Receives messages from WebSocket, yields audio chunks, handles errors.
    Unknown events are ignored and iteration continues.

    Args:
        ws: WebSocket connection from httpx_ws.aconnect_ws
        send_failed: Returns the error of a failed send, or None. When given,
            a receive waits at most ``poll_seconds`` before checking it
            again. Once it returns one, messages that already arrived are
            still read (a finish among them ends the stream normally); when
            none arrives within ``_DRAIN_SECONDS``, or the connection
            closes or fails, that error is raised.
        poll_seconds: How often a waiting receive checks ``send_failed``.

    Yields:
        Audio bytes

    Raises:
        WebSocketError: On disconnect or error finish event
    """
    while True:
        send_error = send_failed() if send_failed is not None else None
        try:
            if send_failed is None:
                message = await ws.receive_bytes()
            else:
                try:
                    message = await ws.receive_bytes(
                        timeout=poll_seconds if send_error is None else _DRAIN_SECONDS
                    )
                except (queue.Empty, TimeoutError):  # no message in time
                    if send_error is not None:
                        raise send_error
                    continue
                except Exception:
                    # The connection failed or closed while receiving. A send
                    # that failed meanwhile says why: checked now, not before
                    # the wait.
                    send_error = send_failed() if send_failed is not None else None
                    if send_error is not None:
                        raise send_error from None
                    raise
            data = ormsgpack.unpackb(message)

            if _should_stop(data):
                break

            audio = _process_audio_event(data)
            if audio is not None:
                yield audio

        except WebSocketDisconnect:
            raise WebSocketError("WebSocket disconnected unexpectedly")
