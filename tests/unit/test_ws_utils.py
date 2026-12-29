"""Tests for the sync WebSocket reader-draining helper."""

import _thread
import contextlib
import queue
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import Future
from unittest.mock import Mock, patch

import httpx_ws
import pytest
import wsproto
from httpcore._backends.sync import SyncStream

from fishaudio.core import _ws_utils
from fishaudio.core._ws_utils import _READER_EXIT_SECONDS, SyncSession, drain_reader


def _make_ws(sock=None, thread=None):
    ws = Mock()
    stream = Mock()
    stream.get_extra_info.return_value = sock
    ws.stream = stream
    ws._background_receive_task = thread
    return ws


class TestDrainReader:
    def test_sends_close_frame_then_shuts_down_socket_and_joins_reader(self):
        sock = Mock()
        thread = Mock()
        thread.is_alive.return_value = False  # the reader exits on the first join
        ws = _make_ws(sock, thread)
        parent = Mock()
        parent.attach_mock(ws.send, "send")
        parent.attach_mock(sock.shutdown, "shutdown")
        parent.attach_mock(thread.join, "join")

        drain_reader(ws)

        assert [c[0] for c in parent.mock_calls] == ["send", "shutdown", "join"]
        (event,) = ws.send.call_args.args
        assert isinstance(event, wsproto.events.CloseConnection)
        assert event.code == 1000
        sock.shutdown.assert_called_once_with(socket.SHUT_RDWR)
        thread.join.assert_called_once_with(timeout=_READER_EXIT_SECONDS)

    def test_falls_back_to_response_network_stream(self):
        sock = Mock()
        ws = Mock()
        ws.stream = None
        stream = Mock()
        stream.get_extra_info.return_value = sock
        ws.response.extensions = {"network_stream": stream}
        ws._background_receive_task = Mock()
        drain_reader(ws)
        sock.shutdown.assert_called_once_with(socket.SHUT_RDWR)

    def test_shuts_down_socket_when_close_frame_send_fails(self):
        sock = Mock()
        ws = _make_ws(sock, Mock())
        ws.send.side_effect = httpx_ws.WebSocketNetworkError()
        drain_reader(ws)
        sock.shutdown.assert_called_once_with(socket.SHUT_RDWR)

    def test_joins_reader_when_socket_shutdown_fails(self):
        sock = Mock()
        sock.shutdown.side_effect = OSError("already closed")
        thread = Mock()
        thread.is_alive.return_value = False
        drain_reader(_make_ws(sock, thread))
        thread.join.assert_called_once_with(timeout=_READER_EXIT_SECONDS)

    def test_releases_keepalive_thread_blocked_on_full_queue_after_reader_exited(
        self,
    ):
        # httpx-ws's keepalive thread closes the transport on a ping timeout and
        # then puts an error into the event queue. With the queue full and the
        # reader already gone, nothing else would ever make room for it, and
        # httpx-ws joins that thread without a timeout.
        events = queue.Queue(2)
        events.put("unread 1")
        events.put("unread 2")
        reader = threading.Thread(target=lambda: None)
        reader.start()
        reader.join()
        keepalive = threading.Thread(
            target=events.put, args=(httpx_ws.WebSocketNetworkError(),), daemon=True
        )
        keepalive.start()
        ws = _make_ws(Mock(), reader)
        ws._events = events
        ws._background_keepalive_ping_task = keepalive

        drain_reader(ws)

        keepalive.join(timeout=1)
        assert not keepalive.is_alive()

    def test_tolerates_missing_socket_and_thread(self):
        ws = Mock()
        ws.stream = None
        ws.response = None
        del ws._background_receive_task
        drain_reader(ws)  # must not raise

    def test_swallows_unexpected_errors(self, caplog):
        ws = Mock()
        ws.stream = Mock()
        ws.stream.get_extra_info.side_effect = RuntimeError("boom")
        with caplog.at_level("DEBUG", logger="fishaudio.core._ws_utils"):
            drain_reader(ws)  # must not raise
        assert "drain_reader failed" in caplog.text

    def test_works_when_no_thread_can_be_started_for_it(self, monkeypatch):
        def refuse(function, args):
            raise RuntimeError("can't start new thread")

        monkeypatch.setattr(_ws_utils._thread, "start_new_thread", refuse)
        sock = Mock()
        drain_reader(_make_ws(sock, Mock()))  # must not raise
        sock.shutdown.assert_called_once_with(socket.SHUT_RDWR)

    @pytest.mark.parametrize("spare_threads", [0, 1, 2])
    def test_frees_the_reader_when_threads_run_out(self, monkeypatch, spare_threads):
        # Of its own threads. Without the last one the close frame is not sent.
        spare = [None] * spare_threads
        start_low, start = _ws_utils._thread.start_new_thread, threading.Thread.start

        def limited_low(function, args):
            if not spare:
                raise RuntimeError("can't start new thread")
            spare.pop()
            return start_low(function, args)

        def limited(thread):
            if not spare:
                raise RuntimeError("can't start new thread")
            spare.pop()
            start(thread)

        events = queue.Queue(1)
        events.put("unread")
        reader = threading.Thread(target=events.put, args=("next",), daemon=True)
        reader.start()
        sock = Mock()
        ws = _make_ws(sock, reader)
        ws._events = events
        with monkeypatch.context() as patched:
            patched.setattr(_ws_utils._thread, "start_new_thread", limited_low)
            patched.setattr(threading.Thread, "start", limited)
            drain_reader(ws)  # must not raise
        sock.shutdown.assert_called_once_with(socket.SHUT_RDWR)
        reader.join(1)
        assert not reader.is_alive()

    @pytest.mark.parametrize("first", [KeyboardInterrupt, SystemExit])
    def test_a_deadline_does_not_replace_ctrl_c(self, monkeypatch, first):
        def interrupted_once(function, args, calls=[]):  # noqa: B006
            calls.append(1)
            if len(calls) == 1:
                raise TimeoutError("a deadline")
            function(*args)

        monkeypatch.setattr(_ws_utils._thread, "start_new_thread", interrupted_once)
        with pytest.raises(first):
            try:
                raise first
            finally:
                drain_reader(_make_ws(Mock(), Mock()))

    def test_ctrl_c_after_a_deadline_is_not_lost(self, monkeypatch):
        errors = [TimeoutError("a deadline"), KeyboardInterrupt()]

        def interrupted_twice(function, args):
            if errors:
                raise errors.pop(0)
            function(*args)

        monkeypatch.setattr(_ws_utils._thread, "start_new_thread", interrupted_twice)
        with pytest.raises(KeyboardInterrupt):
            drain_reader(_make_ws(Mock(), Mock()))

    def test_an_error_raised_while_it_starts_its_thread_is_the_callers(
        self, monkeypatch
    ):
        # What a signal handler raises there; a RuntimeError is no exception.
        error = RuntimeError("the caller's own")
        start = _ws_utils._thread.start_new_thread
        calls = []

        def interrupted_once(function, args):
            calls.append(function)
            if len(calls) == 1:
                raise error
            return start(function, args)

        monkeypatch.setattr(_ws_utils._thread, "start_new_thread", interrupted_once)
        sock = Mock()
        with pytest.raises(RuntimeError) as raised:
            drain_reader(_make_ws(sock, Mock()))
        assert raised.value is error
        sock.shutdown.assert_called_once_with(socket.SHUT_RDWR)

    def test_does_not_wait_for_ever_for_a_thread_that_never_runs(self, monkeypatch):
        monkeypatch.setattr(_ws_utils._thread, "start_new_thread", lambda *args: 0)
        monkeypatch.setattr(_ws_utils, "_CLEANUP_SECONDS", 0.1)
        drain_reader(_make_ws(Mock(), Mock()))  # must return

    def test_does_not_wait_for_ever_when_every_wait_raises(self, monkeypatch):
        error = ValueError("the caller's own")

        class RaisingLock:
            def __init__(self):
                self._lock = _thread.allocate_lock()
                self.release = self._lock.release

            def __enter__(self):
                return self._lock.acquire()

            def __exit__(self, *exc):
                self._lock.release()

            def acquire(self, timeout=None):
                if timeout is not None:
                    raise error
                return self._lock.acquire()

        monkeypatch.setattr(_ws_utils._thread, "start_new_thread", lambda *args: 0)
        monkeypatch.setattr(_ws_utils.threading, "Lock", RaisingLock)
        monkeypatch.setattr(_ws_utils, "_CLEANUP_SECONDS", 0.1)
        with pytest.raises(ValueError) as raised:
            _ws_utils.run_cleanup(lambda: None)
        assert raised.value is error

    def test_repeated_signals_while_it_starts_do_not_lose_the_error(self, monkeypatch):
        errors = [TimeoutError("first"), TimeoutError("second"), TimeoutError("third")]
        left = list(errors)

        def interrupted(function, args):
            raise left.pop(0)

        monkeypatch.setattr(_ws_utils._thread, "start_new_thread", interrupted)
        done = []
        with pytest.raises(TimeoutError) as raised:
            _ws_utils.run_cleanup(lambda: done.append(True))
        assert raised.value is errors[0]
        assert done == [True]

    def test_does_not_hold_up_the_interpreter_exit(self):
        # A stream that is still open when the script ends is closed while the
        # interpreter shuts down, where a new thread may never run.
        script = """
import os, time
from fishaudio.core._ws_utils import run_cleanup

def stream(run=run_cleanup, clock=time.monotonic, write=os.write):
    try:
        yield
    finally:
        started = clock()
        try:
            run(lambda: None)
        finally:
            write(1, b"%d" % ((clock() - started) * 1000))

open_stream = stream()
next(open_stream)
"""
        done = subprocess.run(
            [sys.executable, "-c", script], capture_output=True, timeout=30, check=True
        )
        assert int(done.stdout) < 1000


class TestDrainReaderRealSession:
    def test_leaving_an_undrained_session_frees_its_keepalive_thread(self):
        # The reader has exited; the keepalive thread waits for room to report
        # a ping timeout.
        client_sock, server_sock = socket.socketpair()
        ws = SyncSession(
            SyncStream(client_sock), queue_size=1, keepalive_ping_interval_seconds=None
        )
        put = threading.Event()

        def keepalive():
            ws._events.put("unread")
            put.set()
            with contextlib.suppress(Exception):  # 0.10 shuts the queue down
                ws._events.put(httpx_ws.WebSocketNetworkError())

        task = threading.Thread(target=keepalive, daemon=True)

        def make_room():
            with contextlib.suppress(Exception):  # empty by now
                ws._events.get_nowait()

        rescue = threading.Timer(4, make_room)
        rescue.start()
        try:
            started = time.monotonic()
            with ws:
                task.start()
                assert put.wait(1)
                ws._background_keepalive_ping_task = task
                reader, ws._background_receive_task = (
                    ws._background_receive_task,
                    threading.Thread(target=int),
                )
                ws._background_receive_task.start()
                ws._background_receive_task.join()
            assert time.monotonic() - started < 3
            reader.join(1)
            assert not reader.is_alive()
        finally:
            rescue.cancel()
            server_sock.close()

    @pytest.mark.parametrize("late", ["the cleanup", "its thread"])
    def test_a_cleanup_that_outlasts_its_limit_runs_once(self, monkeypatch, late):
        runs = []
        release, ended = threading.Event(), threading.Event()
        drain, start = _ws_utils._drain, _ws_utils._thread.start_new_thread

        def noting_drain(ws):
            runs.append(ws)
            if late == "the cleanup" and len(runs) == 1:
                release.wait(5)
            drain(ws)

        def late_start(function, args):
            def run():
                release.wait(5)
                function(*args)
                time.sleep(0.2)  # the thread that it starts
                ended.set()

            monkeypatch.setattr(_ws_utils._thread, "start_new_thread", start)
            return start(run, ())

        monkeypatch.setattr(_ws_utils, "_drain", noting_drain)
        monkeypatch.setattr(_ws_utils, "_CLEANUP_SECONDS", 0.2)
        if late == "its thread":
            monkeypatch.setattr(_ws_utils._thread, "start_new_thread", late_start)
        client_sock, server_sock = socket.socketpair()
        try:
            with SyncSession(
                SyncStream(client_sock), keepalive_ping_interval_seconds=None
            ) as ws:
                drain_reader(ws)
            assert not ws._background_receive_task.is_alive()
            release.set()
            if late == "its thread":
                assert ended.wait(5)
            assert runs == [ws]
        finally:
            release.set()
            server_sock.close()

    def test_a_cleanup_cut_short_without_a_thread_runs_again(self, monkeypatch):
        # With no thread to be had it runs where a signal handler can raise.
        error = KeyboardInterrupt()
        runs = []
        drain = _ws_utils._drain

        def interrupted_once(ws):
            runs.append(ws)
            if len(runs) == 1:
                raise error
            drain(ws)

        def refuse(function, args):
            raise RuntimeError("can't start new thread")

        monkeypatch.setattr(_ws_utils, "_drain", interrupted_once)
        client_sock, server_sock = socket.socketpair()
        try:
            session = SyncSession(
                SyncStream(client_sock), keepalive_ping_interval_seconds=None
            )
            with pytest.raises(KeyboardInterrupt) as raised, session as ws:
                monkeypatch.setattr(_ws_utils._thread, "start_new_thread", refuse)
                drain_reader(ws)
            assert raised.value is error
            assert runs == [ws, ws]
            assert not ws._background_receive_task.is_alive()
        finally:
            server_sock.close()

    def test_leaving_an_undrained_session_does_not_wait_for_the_peer(self):
        # drain_reader was skipped, and the peer reads nothing: the close frame
        # cannot be written.
        client_sock, server_sock = socket.socketpair()
        client_sock.setblocking(False)
        with contextlib.suppress(BlockingIOError):
            while True:
                client_sock.send(b"x" * 65536)
        client_sock.setblocking(True)
        rescue = threading.Timer(4, server_sock.close)
        rescue.start()
        try:
            started = time.monotonic()
            with SyncSession(
                SyncStream(client_sock), keepalive_ping_interval_seconds=None
            ):
                pass
            assert time.monotonic() - started < 3
        finally:
            rescue.cancel()
            server_sock.close()

    def test_real_httpx_ws_session_over_socketpair(self):
        client_sock, server_sock = socket.socketpair()
        server_sock.settimeout(1)
        hook_calls = []
        old_hook = threading.excepthook
        threading.excepthook = lambda args: hook_calls.append(args)
        try:
            ws = httpx_ws.WebSocketSession(
                SyncStream(client_sock), keepalive_ping_interval_seconds=None
            )
            with ws:
                drain_reader(ws)
                assert not ws._background_receive_task.is_alive()
                assert (
                    ws.connection.state
                    is wsproto.connection.ConnectionState.LOCAL_CLOSING
                )

            # The peer must have received a clean close frame before FIN.
            received = b""
            while True:
                chunk = server_sock.recv(4096)
                if not chunk:
                    break
                received += chunk
            server = wsproto.connection.Connection(wsproto.ConnectionType.SERVER)
            server.receive_data(received)
            events = list(server.events())
            assert len(events) == 1
            assert isinstance(events[0], wsproto.events.CloseConnection)
            assert events[0].code == 1000
            assert hook_calls == []
        finally:
            threading.excepthook = old_hook
            server_sock.close()
            client_sock.close()

    def test_does_not_wait_for_a_close_frame_the_peer_is_not_reading(self):
        # No write is pending, but the send buffer is full: the last write just
        # fitted and the peer has stopped reading. The close frame is a write
        # too, and httpx-ws sends it without a timeout.
        client_sock, server_sock = socket.socketpair()
        try:
            # Filled before the session starts: its reader thread sets the
            # socket back to blocking every time it begins a read.
            client_sock.setblocking(False)
            with pytest.raises(BlockingIOError):
                while True:
                    client_sock.send(b"\x00" * 65536)
            client_sock.setblocking(True)
            ws = httpx_ws.WebSocketSession(
                SyncStream(client_sock), keepalive_ping_interval_seconds=None
            )
            with ws:
                draining = threading.Thread(target=drain_reader, args=(ws,))
                draining.daemon = True
                draining.start()
                draining.join(3)
                stuck = draining.is_alive()
                if stuck:  # let the write through so the test can end
                    server_sock.close()
                    draining.join(3)
                assert not stuck, "drain_reader is stuck behind the close frame"
                assert not ws._background_receive_task.is_alive()
        finally:
            server_sock.close()
            client_sock.close()


class TestDrainReaderIsCalledFromSyncPaths:
    @patch("fishaudio.resources.tts.drain_reader")
    @patch("fishaudio.resources.tts.connect_ws")
    @patch("fishaudio.resources.tts.ThreadPoolExecutor")
    def test_new_client_calls_drain_reader_on_success(
        self, mock_executor, mock_connect_ws, mock_drain
    ):
        from fishaudio.core import ClientWrapper
        from fishaudio.resources.tts import TTSClient

        ws = Mock()
        ws.__enter__ = Mock(return_value=ws)
        ws.__exit__ = Mock(return_value=None)
        mock_connect_ws.return_value = ws
        mock_executor.return_value.submit.return_value.result.return_value = None
        parent = Mock()
        parent.attach_mock(mock_drain, "drain")
        parent.attach_mock(ws.__exit__, "exit")

        client = TTSClient(ClientWrapper(api_key="k", base_url="https://x"))
        with patch("fishaudio.resources.realtime.SyncTTSSession.receive") as recv:
            recv.return_value = iter([b"a"])
            assert list(client.stream_websocket(iter(["hi"]))) == [b"a"]

        mock_drain.assert_called_once_with(ws)
        # drain must happen before the session's __exit__ closes the socket
        assert [c[0] for c in parent.mock_calls] == ["drain", "exit"]

    @patch("fishaudio.resources.tts.drain_reader")
    @patch("fishaudio.resources.tts.connect_ws")
    @patch("fishaudio.resources.tts.ThreadPoolExecutor")
    def test_new_client_calls_drain_reader_on_error(
        self, mock_executor, mock_connect_ws, mock_drain
    ):
        from fishaudio.core import ClientWrapper
        from fishaudio.resources.tts import TTSClient

        ws = Mock()
        ws.__enter__ = Mock(return_value=ws)
        ws.__exit__ = Mock(return_value=None)
        mock_connect_ws.return_value = ws

        client = TTSClient(ClientWrapper(api_key="k", base_url="https://x"))
        with patch("fishaudio.resources.realtime.SyncTTSSession.receive") as recv:
            recv.side_effect = RuntimeError("boom")
            with pytest.raises(RuntimeError):
                list(client.stream_websocket(iter(["hi"])))

        mock_drain.assert_called_once_with(ws)

    def test_legacy_session_calls_drain_reader(self):
        import ormsgpack

        try:
            from fish_audio_sdk import WebSocketSession
        except TypeError:  # legacy schemas use `X | None`, which fails on 3.9
            pytest.skip("fish_audio_sdk does not import on this Python version")

        ws = Mock()
        ws.__enter__ = Mock(return_value=ws)
        ws.__exit__ = Mock(return_value=None)
        ws.receive_bytes.side_effect = [
            ormsgpack.packb({"event": "audio", "audio": b"a"}),
            ormsgpack.packb({"event": "finish", "reason": "stop"}),
        ]

        connect = patch("fish_audio_sdk.websocket.connect_ws", return_value=ws)
        drain = patch("fish_audio_sdk.websocket.drain_reader")
        with connect, drain as mock_drain, WebSocketSession("k") as session:
            # Bypass the real sender thread; only the receive path is under test.
            sent: Future[None] = Future()
            sent.set_result(None)
            session._executor = Mock()
            session._executor.submit.return_value = sent
            chunks = list(session.tts(Mock(), iter(["hi"])))

        assert chunks == [b"a"]
        mock_drain.assert_called_once_with(ws)
