"""Real-time WebSocket streaming helpers."""

import queue
from collections.abc import AsyncIterator, Iterator
from typing import Any, Callable, Optional

import ormsgpack
from httpx_ws import WebSocketDisconnect

from fishaudio.exceptions import WebSocketError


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

    Yields:
        Audio bytes

    Raises:
        WebSocketError: On disconnect or error finish event
    """
    while True:
        error = failure() if failure is not None else None
        if error is not None:
            raise error
        try:
            if failure is None:
                message = ws.receive_bytes()
            else:
                try:
                    message = ws.receive_bytes(timeout=poll_seconds)
                except (queue.Empty, TimeoutError):  # httpx-ws < 0.8 / >= 0.8
                    continue
            data = ormsgpack.unpackb(message)

            if _should_stop(data):
                break

            audio = _process_audio_event(data)
            if audio is not None:
                yield audio

        except WebSocketDisconnect:
            raise WebSocketError("WebSocket disconnected unexpectedly")


async def aiter_websocket_audio(ws) -> AsyncIterator[bytes]:
    """
    Process WebSocket audio messages (async).

    Receives messages from WebSocket, yields audio chunks, handles errors.
    Unknown events are ignored and iteration continues.

    Args:
        ws: WebSocket connection from httpx_ws.aconnect_ws

    Yields:
        Audio bytes

    Raises:
        WebSocketError: On disconnect or error finish event
    """
    while True:
        try:
            message = await ws.receive_bytes()
            data = ormsgpack.unpackb(message)

            if _should_stop(data):
                break

            audio = _process_audio_event(data)
            if audio is not None:
                yield audio

        except WebSocketDisconnect:
            raise WebSocketError("WebSocket disconnected unexpectedly")
