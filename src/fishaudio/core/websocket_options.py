"""WebSocket-level options for WebSocket connections."""

import warnings
from typing import Any, Optional

from fishaudio.types.shared import _stacklevel_outside_package

DEFAULT_MAX_MESSAGE_SIZE_BYTES = 64 * 1024 * 1024
"""The largest message the SDK accepts from the server unless
``WebSocketOptions.max_message_size_bytes`` says otherwise: 64 MiB.

The server sends each piece of audio as one message, and how big that is
depends on the request. With ``latency="balanced"`` or ``"low"`` a message
holds at most about 3 seconds of audio (measured: 512 KiB of PCM at speed
0.5). With ``latency="normal"`` a message holds a whole generated segment,
which grows with the text up to the next sentence break: 540 KB of PCM for
ordinary sentences, 7.1 MB for 100 words without punctuation at speed 0.5.
httpx-ws 0.10 closes the connection (code 1009) on a larger message than
its own default of 64 KiB, which is too small for any of these.

64 MiB is about 12 minutes of 44.1 kHz PCM in one message. It is a guard
against a broken server or proxy, not a budget: the SDK holds each message
whole anyway, so memory follows what the server sends, and that follows the
text you send.
"""

MESSAGE_TOO_BIG = 1009
"""WebSocket close code for a message larger than the receiver accepts."""

MESSAGE_TOO_BIG_ERROR = (
    "The server sent a message larger than the WebSocket message size limit "
    "(WebSocketOptions.max_message_size_bytes, 64 MiB unless you set it), "
    "so the connection was closed. Pass a larger limit, for example "
    "ws_options=WebSocketOptions(max_message_size_bytes=256 * 1024 * 1024)."
)
"""The error text when httpx-ws closed the connection over a server message."""

# The reason httpx-ws (0.10+) gives when it closes the connection itself
# because a message from the server is over max_message_size_bytes. A 1009
# close frame from the server carries the server's own reason instead, and
# means the server refused something the SDK sent (RFC 6455, 7.4.1).
_RECEIVE_LIMIT_REASON = "Message too big"


class WebSocketOptions:
    """
    Options for configuring WebSocket connections.

    All options except ``additional_headers`` are passed to httpx_ws's
    connect_ws/aconnect_ws functions when they are set. An option left as None
    is not passed, so httpx-ws's own default is used, except where the SDK sets
    its own: ``max_message_size_bytes``, and ``queue_size`` for the synchronous
    ``duplex.converse`` (see below). For complete documentation, see
    https://frankie567.github.io/httpx-ws/reference/httpx_ws/

    Attributes:
        keepalive_ping_timeout_seconds: Maximum delay the client will wait for an answer
            to its Ping event. If the delay is exceeded, the connection is closed and
            the SDK raises ``WebSocketConnectionError``. Default: 20 seconds.
        keepalive_ping_interval_seconds: Interval at which the client will automatically
            send a Ping event to keep the connection alive. Default: 20 seconds.
            None means the default, so pings cannot be turned off with this
            option; to make them rare, pass a large interval.
        max_message_size_bytes: The largest message, in bytes, accepted from the
            server. A larger one closes the connection with a WebSocketError
            that says so (with httpx-ws 0.10 and later; older httpx-ws accepts
            any size). Default: 64 MiB, see ``DEFAULT_MAX_MESSAGE_SIZE_BYTES``.
            The SDK passes this default itself, so httpx-ws's own default of
            64 KiB is never used.
        queue_size: With ``FishAudio``, how many received messages are held until
            they are consumed. If the queue is full, the client will stop receiving
            messages from the server until the queue has room available. Default:
            512, or 256 for ``duplex.converse``. It has no effect with
            ``AsyncFishAudio``, and setting it there emits a FutureWarning:
            ``tts.stream_websocket`` holds 512 audio chunks, and
            ``asr.stream_websocket`` and ``duplex.converse`` hold 256 events.
        additional_headers: Extra headers to send on the WebSocket handshake, for
            example ``{"traceparent": ...}``. They are merged as
            ``RequestOptions.additional_headers`` are on an HTTP call: an
            ``Authorization`` here replaces the API key and a ``User-Agent`` is
            appended to the SDK's own, in any casing; each is sent once, and
            with two spellings the last one given is used. ``model`` is always
            the method's argument. The dict is not modified.

    Note:
        Descriptions of the httpx_ws options adapted from httpx_ws documentation.
    """

    def __init__(
        self,
        *,
        keepalive_ping_timeout_seconds: Optional[float] = None,
        keepalive_ping_interval_seconds: Optional[float] = None,
        max_message_size_bytes: Optional[int] = None,
        queue_size: Optional[int] = None,
        additional_headers: Optional[dict[str, str]] = None,
    ):
        self.keepalive_ping_timeout_seconds = keepalive_ping_timeout_seconds
        self.keepalive_ping_interval_seconds = keepalive_ping_interval_seconds
        self.max_message_size_bytes = max_message_size_bytes
        self.queue_size = queue_size
        self.additional_headers = additional_headers

    def to_httpx_ws_kwargs(self) -> dict[str, Any]:
        """Convert to kwargs dict for httpx_ws aconnect_ws/connect_ws."""
        kwargs = {}
        if self.keepalive_ping_timeout_seconds is not None:
            kwargs["keepalive_ping_timeout_seconds"] = (
                self.keepalive_ping_timeout_seconds
            )
        if self.keepalive_ping_interval_seconds is not None:
            kwargs["keepalive_ping_interval_seconds"] = (
                self.keepalive_ping_interval_seconds
            )
        if self.max_message_size_bytes is not None:
            kwargs["max_message_size_bytes"] = self.max_message_size_bytes
        if self.queue_size is not None:
            kwargs["queue_size"] = self.queue_size
        return kwargs


def httpx_ws_kwargs(ws_options: Optional[WebSocketOptions]) -> dict[str, Any]:
    """The httpx-ws connect arguments for ``ws_options``, or for the defaults
    when it is None. Every WebSocket connection of the SDK is opened with these."""
    # The default is added here, not by the public to_httpx_ws_kwargs(), so
    # code that merges that method's result over its own values keeps them.
    return {
        "max_message_size_bytes": DEFAULT_MAX_MESSAGE_SIZE_BYTES,
        **(ws_options or WebSocketOptions()).to_httpx_ws_kwargs(),
    }


def warn_if_queue_size_set(ws_options: Optional[WebSocketOptions]) -> None:
    """Emit a FutureWarning when an async call is given ``queue_size``.

    httpx-ws uses it for sync sessions only. The async streams hold a fixed
    number of messages (see ``WebSocketOptions``). Attributed to the line that
    called the SDK method, as warn_if_deprecated_model is.
    """
    if ws_options is None or ws_options.queue_size is None:
        return
    warnings.warn(
        "WebSocketOptions.queue_size has no effect with AsyncFishAudio, which "
        "holds a fixed number of received messages. Leave it out of async calls.",
        FutureWarning,
        stacklevel=_stacklevel_outside_package(),
    )


def disconnect_message(code: int, reason: Optional[str]) -> str:
    """The error text for a connection that closed with ``code`` and ``reason``
    while the SDK still expected messages."""
    if code == MESSAGE_TOO_BIG and reason == _RECEIVE_LIMIT_REASON:
        return MESSAGE_TOO_BIG_ERROR
    if code == MESSAGE_TOO_BIG:
        detail = f": {reason}" if reason else ""
        return (
            "The server closed the connection because a message the SDK sent "
            f"was larger than the server accepts (close code 1009{detail})."
        )
    return "WebSocket disconnected unexpectedly"
