"""A scripted WebSocket server for the SDK's realtime endpoints.

It listens on a real TCP socket and frames messages with wsproto, so the tests
exercise the SDK's actual transport (httpx + httpx-ws) rather than mocks of it.
"""

from __future__ import annotations

import array
import asyncio
import contextlib
import socket
import threading
import time
from collections import deque
from typing import TYPE_CHECKING, Any, Callable, Optional

import ormsgpack
from wsproto import ConnectionType, WSConnection
from wsproto.events import (
    AcceptConnection,
    BytesMessage,
    CloseConnection,
    Ping,
    Pong,
    RejectConnection,
    Request,
    TextMessage,
)
from wsproto.frame_protocol import FrameProtocol

from fishaudio import AsyncFishAudio, FishAudio

if TYPE_CHECKING:
    from fishaudio.core import WebSocketOptions

try:
    import fcntl
    import termios
except ImportError:  # Windows
    CAN_SEE_UNREAD_BYTES = False
else:
    CAN_SEE_UNREAD_BYTES = True

SESSION_STARTED = {
    "type": "session_started",
    "seq": 0,
    "session_id": "s_test",
    "request_id": "req_test",
    "config": {"model": "transcribe-stream-1"},
    "limits": {"max_session_ms": 3600000},
}


# Test values, sent with every handshake this server refuses.
REJECT_HEADERS = [
    (b"x-fish-trace-id", b"trace-123"),
    (b"x-fish-error-code", b"invalid_api_key"),
]


class ClientGone(Exception):
    """The client closed the connection."""


class _WriteFailed(Exception):
    """A write to the client failed; decided in RealtimeServer._serve."""


# Sent with every accepted handshake, as the API does.
ACCEPT_HEADERS = [(b"x-fish-trace-id", b"trace-123")]


class Connection:
    """One client connection, as seen by a server script."""

    def __init__(
        self,
        sock: socket.socket,
        reject_status: Optional[int],
        reject_headers: Optional[list[tuple[bytes, bytes]]] = None,
        accept_when: Optional[threading.Event] = None,
    ):
        self._sock = sock
        self._ws = WSConnection(ConnectionType.SERVER)
        self._reject_status = reject_status
        self._reject_headers = reject_headers or []
        self._accept_when = accept_when
        self._hold_close = False
        self._pending: deque[dict[str, Any]] = deque()
        self._partial = b""
        self.headers: dict[str, str] = {}
        # The handshake's headers in order, as wsproto reports them: names in
        # lower case, repeated names kept, without Host and the WebSocket
        # negotiation headers it handles itself.
        self.header_list: list[tuple[str, str]] = []
        self.path: Optional[str] = None
        self.received: list[dict[str, Any]] = []
        self.close_code: Optional[int] = None
        self.pongs = 0
        # A script write that failed because the client had already closed
        # (see RealtimeServer._serve). Tests that need every write of the
        # script to land can assert it is None.
        self.write_lost_to_close: Optional[OSError] = None

    def _write(self, event: Any) -> None:
        self._write_bytes(self._ws.send(event))

    def _write_bytes(self, data: bytes) -> None:
        try:
            self._sock.sendall(data)
        except (BrokenPipeError, ConnectionResetError) as e:
            raise _WriteFailed from e

    def _read(self) -> None:
        try:
            data = self._sock.recv(65536)
        except socket.timeout:
            raise
        except OSError:
            data = b""
        if not data:
            raise ClientGone
        self._ws.receive_data(data)
        for event in self._ws.events():
            if isinstance(event, Request):
                self.path = event.target
                self.header_list = [
                    (k.decode(), v.decode()) for k, v in event.extra_headers
                ]
                self.headers = dict(self.header_list)
                if self._reject_status is not None:
                    self._write(
                        RejectConnection(
                            status_code=self._reject_status,
                            headers=REJECT_HEADERS + self._reject_headers,
                        )
                    )
                    raise ClientGone
                if self._accept_when is not None:
                    self._accept_when.wait(10)  # a handshake that takes its time
                self._write(AcceptConnection(extra_headers=ACCEPT_HEADERS))
            elif isinstance(event, BytesMessage):
                self._partial += bytes(event.data)
                if event.message_finished:
                    self._pending.append(ormsgpack.unpackb(self._partial))
                    self._partial = b""
            elif isinstance(event, Ping):
                self._write(event.response())
            elif isinstance(event, Pong):
                self.pongs += 1
            elif isinstance(event, CloseConnection):
                self.close_code = event.code
                if self._hold_close:
                    return
                with contextlib.suppress(Exception):
                    self._write(event.response())
                raise ClientGone

    def handshake(self) -> None:
        while self.path is None:
            self._read()

    def recv(self) -> dict[str, Any]:
        """The next message from the client. Raises ClientGone when it has left."""
        while not self._pending:
            self._read()
        message = self._pending.popleft()
        self.received.append(message)
        return message

    def recv_until(self, message_type: str) -> list[dict[str, Any]]:
        """Read up to and including the first message of the given type."""
        messages = []
        while not messages or messages[-1]["type"] != message_type:
            messages.append(self.recv())
        return messages

    def quiet_for(self, seconds: float) -> bool:
        """True if the client sends no message for the whole of the given time.

        Pings and partial frames do not end the wait early.
        """
        deadline = time.monotonic() + seconds
        try:
            while not self._pending:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                self._sock.settimeout(remaining)
                try:
                    self._read()
                except socket.timeout:
                    break
        finally:
            self._sock.settimeout(5)
        return not self._pending

    def wait_for_a_stalled_write(self, still: float = 0.2) -> None:
        """Block until the client's writes have stalled: bytes it sent wait
        unread here and have not grown for ``still`` seconds, so a write of
        the client's is blocked on this side not reading. FIONREAD: Linux
        and macOS; tests that use it skip without CAN_SEE_UNREAD_BYTES."""
        last, since = -1, time.monotonic()
        deadline = since + 6.0
        while time.monotonic() < deadline:
            unread = array.array("i", [0])
            fcntl.ioctl(self._sock.fileno(), termios.FIONREAD, unread)
            now = time.monotonic()
            if unread[0] != last:
                last, since = unread[0], now
            elif last > 0 and now - since >= still:
                return
            time.sleep(0.02)
        raise TimeoutError("the client's writes did not stall")

    def wait_until_read(self) -> None:
        """Block until the client has read everything sent so far: a ping
        goes after it, and the client answers it when it reads it."""
        pongs = self.pongs
        self._write(Ping(b"read"))
        while self.pongs == pongs:
            self._read()

    def hold_close(self) -> None:
        """From now on, a close frame from the client is not answered: the
        script can still send frames with ``send_after_close``, then answer
        with ``close()``. Call it before reading what may arrive with the
        close frame."""
        self._hold_close = True

    def read_close_frame(self) -> None:
        """Read until the client's close frame arrives (see ``hold_close``)."""
        self._hold_close = True
        while self.close_code is None:
            self._read()

    def send_after_close(
        self, message: Optional[dict[str, Any]] = None, *, ping: bool = False
    ) -> None:
        """A message or a ping after the client's close frame, framed by hand:
        wsproto sends neither once the peer has closed."""
        frames = FrameProtocol(client=False, extensions=[])
        if ping:
            self._write_bytes(frames.ping(b"keepalive"))
        else:
            self._write_bytes(frames.send_data(ormsgpack.packb(message), True))

    def send(self, message: dict[str, Any]) -> None:
        if message is SESSION_STARTED:
            # As the API does: transcribe-stream-2 when the header names it
            # exactly, transcribe-stream-1 for any other value or none.
            asked = self.headers.get("model")
            served = asked if asked == "transcribe-stream-2" else "transcribe-stream-1"
            message = {**message, "config": {**message["config"], "model": served}}
        self._write(BytesMessage(data=ormsgpack.packb(message)))

    def send_raw(self, data: bytes) -> None:
        self._write(BytesMessage(data=data))

    def send_text(self, text: str) -> None:
        """A text frame, where the SDK expects binary ones."""
        self._write(TextMessage(data=text))

    def send_repeated(self, message: dict[str, Any], count: int) -> None:
        """``count`` copies of one message in a single write, so the client
        finds them all waiting at once."""
        frame = self._ws.send(BytesMessage(data=ormsgpack.packb(message)))
        self._write_bytes(frame * count)

    def close(self, code: int = 1000, reason: str = "") -> None:
        self._write(CloseConnection(code=code, reason=reason))

    def drop(self) -> None:
        """Cut the TCP connection without a close frame."""
        self._sock.close()

    def wait_gone(self) -> None:
        """Block until the client has closed the connection."""
        with contextlib.suppress(ClientGone):
            while True:
                self.recv()
        # Messages that arrived in the same read as the close frame.
        self.received.extend(self._pending)
        self._pending.clear()


class RealtimeServer:
    """Runs ``script(connection)`` for the first client that connects."""

    def __init__(
        self,
        script: Callable[[Connection], None],
        *,
        reject_status: Optional[int] = None,
        reject_headers: Optional[list[tuple[bytes, bytes]]] = None,
        accept_when: Optional[threading.Event] = None,
    ):
        self._script = script
        self._reject_status = reject_status
        self._reject_headers = reject_headers
        self._accept_when = accept_when
        self._listener = socket.create_server(("127.0.0.1", 0))
        self._listener.settimeout(5)
        self.url = f"http://127.0.0.1:{self._listener.getsockname()[1]}"
        self.connection: Optional[Connection] = None
        self.error: Optional[BaseException] = None
        self.finished = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self) -> None:
        try:
            sock, _ = self._listener.accept()
        except OSError:
            self.finished.set()
            return
        sock.settimeout(5)
        self.connection = Connection(
            sock, self._reject_status, self._reject_headers, self._accept_when
        )
        try:
            self.connection.handshake()
            self._script(self.connection)
            self.connection.wait_gone()
        except ClientGone:
            pass
        except _WriteFailed as e:
            # A write can lose the race with the client's close: the client
            # stopped early (break, cancel, an error on its side) while the
            # script was still sending. That is an end like ClientGone, but
            # only if the client did close: its close frame is then already
            # here, so read what it sent. Without a close frame the
            # connection broke for another reason and the test sees it.
            cause = e.__cause__
            assert isinstance(cause, OSError)
            try:
                with contextlib.suppress(ClientGone, _WriteFailed, OSError):
                    self.connection.wait_gone()
            except BaseException as unexpected:  # noqa: BLE001 - e.g. a frame that does not decode
                self.error = unexpected
            else:
                if self.connection.close_code is None:
                    self.error = cause
                else:
                    self.connection.write_lost_to_close = cause
        except BaseException as e:  # noqa: BLE001 - re-raised by the test
            self.error = e
        finally:
            with contextlib.suppress(OSError):
                sock.close()
            self.finished.set()

    def stop(self) -> Connection:
        """Wait for the script to end, re-raise its failure, return the connection."""
        assert self.finished.wait(10), "server script did not finish"
        self.close()
        if self.error is not None:
            raise self.error
        assert self.connection is not None, "no client connected"
        return self.connection

    def close(self) -> None:
        """Stop listening. Called by stop(); safe to call again."""
        self._listener.close()


# Driving each of the SDK's four WebSocket paths against a RealtimeServer.

WS_PATHS = ["tts", "asr", "async tts", "async asr"]


def _tts_script(conn: Connection) -> None:
    conn.send({"event": "finish", "reason": "stop"})


def _asr_script(conn: Connection) -> None:
    conn.recv()
    conn.send(SESSION_STARTED)
    conn.send({"type": "session_done", "seq": 1, "stats": {"audio_ms": 0, "turns": 0}})
    conn.close(1000)


def _default_client(url: str, is_async: bool) -> Any:
    if is_async:
        return AsyncFishAudio(api_key="test-key", base_url=url)
    return FishAudio(api_key="test-key", base_url=url)


@contextlib.contextmanager
def ws_server(path: str, make_client: Callable[[str, bool], Any] = _default_client):
    """Yield (server, client) for one connection on ``path`` (one of WS_PATHS)."""
    server = RealtimeServer(_asr_script if path.endswith("asr") else _tts_script)
    is_async = path.startswith("async")
    client = make_client(server.url, is_async)
    try:
        yield server, client
    finally:
        if is_async:
            asyncio.run(client.close())
        else:
            client.close()
        server.close()


async def _aiter(items: list[Any]) -> Any:
    for item in items:
        yield item


def open_stream(
    client: Any, path: str, ws_options: Optional[WebSocketOptions] = None
) -> Any:
    """A stream on ``path``. It connects when ``consume`` iterates it."""
    if path.endswith("asr"):
        resource, items = client.asr, [b"\x00\x00" * 320]
    else:
        resource, items = client.tts, ["Hello"]
    source = _aiter(items) if path.startswith("async") else iter(items)
    return resource.stream_websocket(source, ws_options=ws_options)


def consume(stream: Any) -> None:
    """Iterate a sync or async stream to its end."""
    if hasattr(stream, "__anext__"):

        async def drain() -> None:
            async for _ in stream:
                pass

        asyncio.run(drain())
    else:
        for _ in stream:
            pass
