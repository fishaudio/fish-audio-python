"""Real-time WebSocket streaming helpers."""

from collections.abc import AsyncIterator, Iterator
from typing import Any, Optional

import ormsgpack
from httpx_ws import WebSocketDisconnect

from fishaudio.core.websocket_options import disconnect_message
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


def iter_websocket_audio(ws) -> Iterator[bytes]:
    """
    Process WebSocket audio messages (sync).

    Receives messages from WebSocket, yields audio chunks, handles errors.
    Unknown events are ignored and iteration continues.

    Args:
        ws: WebSocket connection from httpx_ws.connect_ws

    Yields:
        Audio bytes

    Raises:
        WebSocketError: On disconnect or error finish event; a message larger
            than ``WebSocketOptions.max_message_size_bytes`` gives one that
            names that option
    """
    while True:
        try:
            message = ws.receive_bytes()
            data = ormsgpack.unpackb(message)

            if _should_stop(data):
                break

            audio = _process_audio_event(data)
            if audio is not None:
                yield audio

        except WebSocketDisconnect as e:
            raise WebSocketError(disconnect_message(e.code, e.reason)) from e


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
        WebSocketError: On disconnect or error finish event; a message larger
            than ``WebSocketOptions.max_message_size_bytes`` gives one that
            names that option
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

        except WebSocketDisconnect as e:
            raise WebSocketError(disconnect_message(e.code, e.reason)) from e
