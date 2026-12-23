"""``Session.tts`` of the legacy ``fish_audio_sdk`` against a local HTTP server
that answers with an error status.

Both calls read the error body for the API's message, then raise
``HttpCodeErr`` with the real status and close the connection. The async read
is bounded in size and time. A blocking read cannot be stopped from outside,
so the sync call reads only JSON of a declared, small length.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import socket
import sys
import threading
import time
from typing import TYPE_CHECKING

import pytest

if sys.version_info < (3, 10):
    pytest.skip(
        "fish_audio_sdk schemas use int | None and do not import on Python 3.9",
        allow_module_level=True,
    )

from fish_audio_sdk import Session, TTSRequest, io
from fish_audio_sdk.exceptions import HttpCodeErr

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

_SERVER_HOLD = 10.0
"""How long the server keeps a stalled answer open. A client that waits for
it fails the time limit of its test instead of hanging the suite."""


def _head(status: str, headers: dict[str, str]) -> bytes:
    lines = [f"HTTP/1.1 {status}", *(f"{k}: {v}" for k, v in headers.items())]
    return ("\r\n".join(lines) + "\r\n\r\n").encode()


def _complete(status: str, body: bytes, content_type: str) -> Callable:
    def answer(conn: socket.socket) -> None:
        head = {"Content-Type": content_type, "Content-Length": str(len(body))}
        conn.sendall(_head(status, head) + body)

    return answer


def _json(status: str, data: object) -> Callable:
    return _complete(status, json.dumps(data).encode(), "application/json")


def _stalled(conn: socket.socket) -> None:
    head = {"Content-Type": "application/json", "Content-Length": "100"}
    conn.sendall(_head("400 Bad Request", head) + b'{"message": "Refer')
    _wait_for_close(conn, _SERVER_HOLD)


def _broken_off(conn: socket.socket) -> None:
    head = {"Content-Type": "application/json", "Content-Length": "100"}
    conn.sendall(_head("400 Bad Request", head) + b'{"message": "Refer')
    conn.shutdown(socket.SHUT_WR)


def _endless(conn: socket.socket) -> None:
    head = {"Content-Type": "text/plain", "Transfer-Encoding": "chunked"}
    conn.sendall(_head("400 Bad Request", head))
    chunk = b"%x\r\n%s\r\n" % (4096, b"x" * 4096)
    deadline = time.monotonic() + _SERVER_HOLD
    with contextlib.suppress(OSError):
        while time.monotonic() < deadline:
            conn.sendall(chunk)


def _wait_for_close(conn: socket.socket, seconds: float) -> None:
    conn.settimeout(seconds)
    with contextlib.suppress(OSError):
        while conn.recv(65536):
            pass


class _Server:
    """Answers each request on a fresh connection with ``answer`` and records
    when the client closed the connection."""

    def __init__(self) -> None:
        self.answer: Callable[[socket.socket], None] = _json("200 OK", {})
        self.closed = threading.Event()
        self.answered = threading.Event()
        self._sock = socket.create_server(("127.0.0.1", 0))
        self._sock.settimeout(0.2)
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._accept = threading.Thread(target=self._loop, daemon=True)
        self._accept.start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._sock.getsockname()[1]}"

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self._sock.accept()
            except OSError:
                continue
            thread = threading.Thread(target=self._serve, args=(conn,), daemon=True)
            thread.start()
            self._threads.append(thread)

    def _serve(self, conn: socket.socket) -> None:
        with conn:
            conn.settimeout(_SERVER_HOLD)
            try:
                _read_request(conn)
                self.answer(conn)
                self.answered.set()
                _wait_for_close(conn, _SERVER_HOLD)
            except OSError:
                pass
            self.closed.set()

    def close(self) -> None:
        self._stop.set()
        self._accept.join()
        self._sock.close()


def _read_request(conn: socket.socket) -> None:
    data = b""
    while b"\r\n\r\n" not in data:
        data += conn.recv(65536)
    head, _, body = data.partition(b"\r\n\r\n")
    length = 0
    for line in head.split(b"\r\n")[1:]:
        name, _, value = line.partition(b":")
        if name.strip().lower() == b"content-length":
            length = int(value)
    while len(body) < length:
        body += conn.recv(65536)


@pytest.fixture
def server() -> Iterator[_Server]:
    srv = _Server()
    yield srv
    srv.close()


@pytest.fixture
def short_deadline(monkeypatch: pytest.MonkeyPatch) -> float:
    monkeypatch.setattr(io, "_ERROR_BODY_SECONDS", 0.5, raising=False)
    return 0.5


def _sync_error(server: _Server) -> HttpCodeErr:
    with (
        Session("k", base_url=server.url) as session,
        pytest.raises(HttpCodeErr) as raised,
    ):
        list(session.tts(TTSRequest(text="hi")))
    return raised.value


async def _async_error(server: _Server) -> HttpCodeErr:
    session = Session("k", base_url=server.url)
    async with session:
        with pytest.raises(HttpCodeErr) as raised:
            async for _ in session.tts.awaitable(TTSRequest(text="hi")):
                pass
    return raised.value


# The API's own answers: the message is the API's.

_MESSAGES = [
    pytest.param(
        _json("400 Bad Request", {"message": "Reference not found", "status": 400}),
        400,
        "Reference not found",
        id="json-message",
    ),
    pytest.param(
        _json("401 Unauthorized", {"detail": "Invalid API key"}),
        401,
        "Invalid API key",
        id="detail",
    ),
    pytest.param(
        _json("422 Unprocessable Entity", {"detail": [{"loc": ["text"]}]}),
        422,
        '[{"loc": ["text"]}]',
        id="detail-list",
    ),
]


@pytest.mark.parametrize(("answer", "status", "message"), _MESSAGES)
async def test_async_tts_error_has_the_api_message(
    server: _Server, answer: Callable, status: int, message: str
) -> None:
    server.answer = answer
    error = await _async_error(server)
    assert (error.status, error.message) == (status, message)
    assert server.closed.wait(2)


# Bodies that give no message: the reason phrase, the real status, soon.

_NO_MESSAGE = [
    pytest.param(
        _complete(
            "502 Bad Gateway", b"<html><body>bad gateway</body></html>", "text/html"
        ),
        502,
        "Bad Gateway",
        id="html-page",
    ),
    pytest.param(
        _complete("400 Bad Request", b"", "text/plain"), 400, "Bad Request", id="empty"
    ),
    pytest.param(_broken_off, 400, "Bad Request", id="broken-off"),
    pytest.param(_endless, 400, "Bad Request", id="endless"),
    pytest.param(
        _complete(
            "400 Bad Request",
            json.dumps({"message": "x" * 1024 * 1024}).encode(),
            "application/json",
        ),
        400,
        "Bad Request",
        id="too-long",
    ),
    pytest.param(_stalled, 400, "Bad Request", id="stalled"),
]


@pytest.mark.parametrize(("answer", "status", "message"), _NO_MESSAGE)
async def test_async_tts_error_without_a_message_raises_soon(
    server: _Server, short_deadline: float, answer: Callable, status: int, message: str
) -> None:
    server.answer = answer
    started = time.monotonic()
    error = await _async_error(server)
    assert time.monotonic() - started < short_deadline + 2
    assert (error.status, error.message) == (status, message)
    assert server.closed.wait(2)


# Not "stalled": the sync call waits for that body, like the calls that do not
# stream (see ``_read_error_body``).
@pytest.mark.parametrize(("answer", "status", "message"), _NO_MESSAGE[:-1])
def test_sync_tts_error_without_a_message_raises_soon(
    server: _Server, answer: Callable, status: int, message: str
) -> None:
    server.answer = answer
    started = time.monotonic()
    error = _sync_error(server)
    assert time.monotonic() - started < 2
    assert (error.status, error.message) == (status, message)
    assert server.closed.wait(2)


@pytest.mark.parametrize(("answer", "status", "message"), _MESSAGES)
def test_sync_tts_error_has_the_api_message(
    server: _Server, answer: Callable, status: int, message: str
) -> None:
    server.answer = answer
    error = _sync_error(server)
    assert (error.status, error.message) == (status, message)
    assert server.closed.wait(2)


async def test_async_tts_is_cancelled_while_the_error_body_stalls(
    server: _Server,
) -> None:
    server.answer = _stalled
    session = Session("k", base_url=server.url)

    async def consume() -> None:
        async for _ in session.tts.awaitable(TTSRequest(text="hi")):
            pass

    async with session:
        task = asyncio.ensure_future(consume())
        for _ in range(200):
            if server.answered.is_set():
                break
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.2)  # the call is now reading the stalled body
        started = time.monotonic()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert time.monotonic() - started < 1
    assert server.closed.wait(2)


async def test_async_tts_still_raises_at_the_default_deadline(
    server: _Server,
) -> None:
    server.answer = _stalled
    started = time.monotonic()
    error = await _async_error(server)
    elapsed = time.monotonic() - started
    assert io._ERROR_BODY_SECONDS <= elapsed < io._ERROR_BODY_SECONDS + 2
    assert (error.status, error.message) == (400, "Bad Request")


def _audio(conn: socket.socket) -> None:
    head = {"Content-Type": "audio/mpeg", "Transfer-Encoding": "chunked"}
    conn.sendall(_head("200 OK", head))
    for part in (b"ab", b"cd", b"ef"):
        conn.sendall(b"%x\r\n%s\r\n" % (len(part), part))
    conn.sendall(b"0\r\n\r\n")


async def test_async_tts_good_answer_gives_the_same_bytes(server: _Server) -> None:
    server.answer = _audio
    session = Session("k", base_url=server.url)
    async with session:
        chunks = [c async for c in session.tts.awaitable(TTSRequest(text="hi"))]
    assert b"".join(chunks) == b"abcdef"


def test_sync_tts_good_answer_gives_the_same_bytes(server: _Server) -> None:
    server.answer = _audio
    with Session("k", base_url=server.url) as session:
        assert b"".join(session.tts(TTSRequest(text="hi"))) == b"abcdef"
