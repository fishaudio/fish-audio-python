"""Tests for realtime WebSocket streaming helpers."""

from unittest.mock import Mock

import ormsgpack
import pytest
from httpx_ws import (
    WebSocketDisconnect,
    WebSocketInvalidTypeReceived,
    WebSocketNetworkError,
)

from fishaudio.exceptions import WebSocketConnectionError, WebSocketError
from fishaudio.resources.realtime import (
    _FINISHED,
    _connection_lost,
    _decode,
    _encode,
    _process_audio_event,
    _receive_failure,
    _should_stop,
    aiter_websocket_audio,
    closing_after_outcome,
    iter_websocket_audio,
)
from fishaudio.types import FlushEvent, TextEvent


class TestShouldStop:
    """Test _should_stop function."""

    def test_returns_true_for_finish_stop_event(self):
        """Test that finish event with stop reason returns True."""
        data = {"event": "finish", "reason": "stop"}
        assert _should_stop(data) is True

    def test_returns_false_for_finish_error_event(self):
        """Test that finish event with error reason returns False."""
        data = {"event": "finish", "reason": "error"}
        assert _should_stop(data) is False

    def test_returns_false_for_audio_event(self):
        """Test that audio event returns False."""
        data = {"event": "audio", "audio": b"data"}
        assert _should_stop(data) is False

    def test_returns_false_for_unknown_event(self):
        """Test that unknown event returns False."""
        data = {"event": "unknown", "data": "something"}
        assert _should_stop(data) is False

    def test_returns_false_for_missing_fields(self):
        """Test that missing event/reason fields returns False."""
        assert _should_stop({}) is False
        assert _should_stop({"event": "finish"}) is False
        assert _should_stop({"reason": "stop"}) is False


class TestProcessAudioEvent:
    """Test _process_audio_event function."""

    def test_audio_event_returns_audio_bytes(self):
        """Test that audio event returns audio bytes."""
        data = {"event": "audio", "audio": b"test_audio_data"}
        result = _process_audio_event(data)
        assert result == b"test_audio_data"

    def test_finish_event_with_error_raises_exception(self):
        """Test that finish event with error reason raises WebSocketError."""
        data = {"event": "finish", "reason": "error"}
        with pytest.raises(WebSocketError, match="WebSocket stream ended with error"):
            _process_audio_event(data)

    def test_error_event_raises_with_server_message(self):
        """An error event (sent when the server rejects the start event) raises."""
        data = {"event": "error", "error": 'Invalid language "en us".'}
        with pytest.raises(WebSocketError, match='Invalid language "en us"'):
            _process_audio_event(data)

    def test_finish_event_with_stop_returns_none(self):
        """Test that finish event with stop reason returns None."""
        data = {"event": "finish", "reason": "stop"}
        result = _process_audio_event(data)
        assert result is None

    def test_unknown_event_returns_none(self):
        """Test that unknown event types return None."""
        data = {"event": "unknown_event", "data": "something"}
        result = _process_audio_event(data)
        assert result is None

    def test_finish_event_with_unknown_reason_returns_none(self):
        """Test that finish event with unknown reason returns None."""
        data = {"event": "finish", "reason": "unknown_reason"}
        result = _process_audio_event(data)
        assert result is None


class TestDecode:
    """Test _decode, which turns one server message into audio, finish or skip."""

    def test_audio_event_returns_bytes(self):
        assert (
            _decode(ormsgpack.packb({"event": "audio", "audio": b"chunk"})) == b"chunk"
        )

    def test_finish_stop_returns_finished(self):
        assert (
            _decode(ormsgpack.packb({"event": "finish", "reason": "stop"})) is _FINISHED
        )

    def test_finish_error_raises(self):
        with pytest.raises(WebSocketError, match="WebSocket stream ended with error"):
            _decode(ormsgpack.packb({"event": "finish", "reason": "error"}))

    def test_error_event_raises_server_message(self):
        with pytest.raises(WebSocketError, match="Reference not found"):
            _decode(ormsgpack.packb({"event": "error", "error": "Reference not found"}))

    def test_unknown_event_is_skipped(self):
        assert _decode(ormsgpack.packb({"event": "unknown", "data": "x"})) is None


class TestEncode:
    """Test _encode, which packs one item of the text source."""

    def test_string_becomes_text_event(self):
        assert ormsgpack.unpackb(_encode("hi")) == TextEvent(text="hi").model_dump()

    def test_events_pass_through(self):
        assert ormsgpack.unpackb(_encode(FlushEvent())) == FlushEvent().model_dump()

    def test_invalid_item_raises(self):
        with pytest.raises(Exception):  # noqa: B017 - pydantic's ValidationError
            _encode(42)  # type: ignore[arg-type]


class TestReceiveFailure:
    """Test _receive_failure, which maps a failed read to what the caller gets."""

    def test_disconnect_is_unexpected_disconnect(self):
        cause = WebSocketDisconnect()
        error = _receive_failure(cause)
        assert isinstance(error, WebSocketError)
        assert str(error) == "WebSocket disconnected unexpectedly"
        assert error.__cause__ is cause

    def test_other_error_is_connection_lost(self):
        cause = OSError("reset")
        error = _receive_failure(cause)
        assert isinstance(error, WebSocketError)
        assert str(error) == "WebSocket connection lost"
        assert error.__cause__ is cause

    def test_text_frame_is_the_sdks_error_and_still_httpx_ws_one(self):
        cause = WebSocketInvalidTypeReceived("text")
        error = _receive_failure(cause)
        assert isinstance(error, WebSocketError)
        assert not isinstance(error, WebSocketConnectionError)  # not lost
        # COMPAT(1.9): tests the deprecated 1.9-style catches; remove with them.
        assert isinstance(error, WebSocketInvalidTypeReceived)  # as before 1.10
        assert error.event == "text"
        assert error.__cause__ is cause


class TestClosingAfterOutcome:
    """An error while leaving the sync connection never replaces the outcome."""

    class Connection:
        def __init__(self, exit_error=None):
            self.exit_error = exit_error
            self.exited_with = None

        def __enter__(self):
            return "ws"

        def __exit__(self, *exc_info):
            self.exited_with = exc_info[0]
            if self.exit_error is not None:
                raise self.exit_error
            return False

    def test_the_outcome_error_is_kept(self):
        outcome = WebSocketError("WebSocket stream failed: Reference not found")
        connection = self.Connection(exit_error=OSError("close failed"))
        with (
            pytest.raises(WebSocketError) as exc_info,
            closing_after_outcome(connection) as ws,
        ):
            assert ws == "ws"
            raise outcome
        assert exc_info.value is outcome
        assert exc_info.value.__context__ is None
        assert connection.exited_with is WebSocketError

    def test_a_normal_end_stays_normal(self):
        connection = self.Connection(exit_error=OSError("close failed"))
        with closing_after_outcome(connection):
            pass
        assert connection.exited_with is None

    def test_without_a_close_error_nothing_changes(self):
        connection = self.Connection()
        with pytest.raises(ValueError), closing_after_outcome(connection):
            raise ValueError("source")
        assert connection.exited_with is ValueError


# The two helpers below were public on 1.9.0 and stay importable, deprecated.
# The tests are 1.9.0's own, unchanged.

legacy = pytest.mark.filterwarnings("ignore::DeprecationWarning")


@pytest.mark.parametrize("name", ["iter_websocket_audio", "aiter_websocket_audio"])
def test_the_1_9_helpers_are_deprecated(name):
    from fishaudio.resources import realtime

    with pytest.warns(DeprecationWarning, match=name):
        getattr(realtime, name)(Mock())


@pytest.mark.parametrize(
    "cause",
    [WebSocketDisconnect(1009, "Message too big"), OSError("reset"), RuntimeError()],
    ids=["disconnect", "os error", "other"],
)
# COMPAT(1.9): tests the deprecated 1.9-style catches; remove with them.
def test_only_a_network_error_is_also_a_network_error(cause):
    """1.9.0 raised WebSocketNetworkError raw, and the SDK's error is also
    one only for that cause: no other cause adds httpx-ws's class."""
    for make in (_receive_failure, _connection_lost):
        failure = make(cause)
        assert isinstance(failure, WebSocketError)
        assert not isinstance(failure, WebSocketNetworkError)
        assert failure.__cause__ is cause
    assert type(_connection_lost(cause)) is WebSocketConnectionError
    if isinstance(cause, WebSocketDisconnect):  # a close, not a broken network
        assert type(_receive_failure(cause)) is WebSocketError
    network = WebSocketNetworkError("read failed")
    for make in (_receive_failure, _connection_lost):
        assert isinstance(make(network), WebSocketNetworkError)


@pytest.mark.parametrize("name", ["iter_websocket_audio", "aiter_websocket_audio"])
def test_the_1_9_helpers_still_import_from_tts(name):
    # 1.9.0 code could import them from fishaudio.resources.tts.
    from fishaudio.resources import realtime, tts

    assert getattr(tts, name) is getattr(realtime, name)


@legacy
class TestIterWebsocketAudio:
    """Test iter_websocket_audio function (sync)."""

    def test_yields_audio_chunks(self):
        """Test that audio chunks are yielded correctly."""
        # Create mock WebSocket
        mock_ws = Mock()

        # Prepare messages
        messages = [
            ormsgpack.packb({"event": "audio", "audio": b"chunk1"}),
            ormsgpack.packb({"event": "audio", "audio": b"chunk2"}),
            ormsgpack.packb({"event": "audio", "audio": b"chunk3"}),
            ormsgpack.packb({"event": "finish", "reason": "stop"}),
        ]

        mock_ws.receive_bytes = Mock(side_effect=messages)

        # Collect yielded audio
        audio_chunks = list(iter_websocket_audio(mock_ws))

        assert audio_chunks == [b"chunk1", b"chunk2", b"chunk3"]
        assert mock_ws.receive_bytes.call_count == 4

    def test_stops_on_finish_stop_event(self):
        """Test that iteration stops on finish stop event."""
        mock_ws = Mock()

        messages = [
            ormsgpack.packb({"event": "audio", "audio": b"chunk1"}),
            ormsgpack.packb({"event": "finish", "reason": "stop"}),
        ]

        mock_ws.receive_bytes = Mock(side_effect=messages)

        audio_chunks = list(iter_websocket_audio(mock_ws))

        assert audio_chunks == [b"chunk1"]
        assert mock_ws.receive_bytes.call_count == 2

    def test_raises_on_finish_error_event(self):
        """Test that WebSocketError is raised on error finish event."""
        mock_ws = Mock()

        messages = [
            ormsgpack.packb({"event": "audio", "audio": b"chunk1"}),
            ormsgpack.packb({"event": "finish", "reason": "error"}),
        ]

        mock_ws.receive_bytes = Mock(side_effect=messages)

        with pytest.raises(WebSocketError, match="WebSocket stream ended with error"):
            list(iter_websocket_audio(mock_ws))

    def test_raises_on_websocket_disconnect(self):
        """Test that WebSocketError is raised on unexpected disconnect."""
        mock_ws = Mock()

        messages = [
            ormsgpack.packb({"event": "audio", "audio": b"chunk1"}),
            WebSocketDisconnect(),
        ]

        mock_ws.receive_bytes = Mock(side_effect=messages)

        with pytest.raises(WebSocketError, match="WebSocket disconnected unexpectedly"):
            list(iter_websocket_audio(mock_ws))

    def test_ignores_unknown_events(self):
        """Test that unknown events are ignored and iteration continues."""
        mock_ws = Mock()

        messages = [
            ormsgpack.packb({"event": "audio", "audio": b"chunk1"}),
            ormsgpack.packb({"event": "unknown", "data": "ignored"}),
            ormsgpack.packb({"event": "audio", "audio": b"chunk2"}),
            ormsgpack.packb({"event": "finish", "reason": "stop"}),
        ]

        mock_ws.receive_bytes = Mock(side_effect=messages)

        audio_chunks = list(iter_websocket_audio(mock_ws))

        # Unknown event should be ignored, iteration continues
        assert audio_chunks == [b"chunk1", b"chunk2"]
        assert mock_ws.receive_bytes.call_count == 4

    def test_empty_stream_with_immediate_finish(self):
        """Test handling of stream that immediately finishes."""
        mock_ws = Mock()

        messages = [
            ormsgpack.packb({"event": "finish", "reason": "stop"}),
        ]

        mock_ws.receive_bytes = Mock(side_effect=messages)

        audio_chunks = list(iter_websocket_audio(mock_ws))

        assert audio_chunks == []


@legacy
class TestAiterWebsocketAudio:
    """Test aiter_websocket_audio function (async)."""

    @pytest.mark.asyncio
    async def test_yields_audio_chunks(self):
        """Test that audio chunks are yielded correctly."""
        # Create mock async WebSocket
        mock_ws = Mock()

        # Prepare messages
        messages = [
            ormsgpack.packb({"event": "audio", "audio": b"chunk1"}),
            ormsgpack.packb({"event": "audio", "audio": b"chunk2"}),
            ormsgpack.packb({"event": "audio", "audio": b"chunk3"}),
            ormsgpack.packb({"event": "finish", "reason": "stop"}),
        ]

        async def mock_receive_bytes():
            return messages.pop(0)

        mock_ws.receive_bytes = mock_receive_bytes

        # Collect yielded audio
        audio_chunks = []
        async for chunk in aiter_websocket_audio(mock_ws):
            audio_chunks.append(chunk)

        assert audio_chunks == [b"chunk1", b"chunk2", b"chunk3"]

    @pytest.mark.asyncio
    async def test_stops_on_finish_stop_event(self):
        """Test that iteration stops on finish stop event."""
        mock_ws = Mock()

        messages = [
            ormsgpack.packb({"event": "audio", "audio": b"chunk1"}),
            ormsgpack.packb({"event": "finish", "reason": "stop"}),
        ]

        async def mock_receive_bytes():
            return messages.pop(0)

        mock_ws.receive_bytes = mock_receive_bytes

        audio_chunks = []
        async for chunk in aiter_websocket_audio(mock_ws):
            audio_chunks.append(chunk)

        assert audio_chunks == [b"chunk1"]

    @pytest.mark.asyncio
    async def test_raises_on_finish_error_event(self):
        """Test that WebSocketError is raised on error finish event."""
        mock_ws = Mock()

        messages = [
            ormsgpack.packb({"event": "audio", "audio": b"chunk1"}),
            ormsgpack.packb({"event": "finish", "reason": "error"}),
        ]

        async def mock_receive_bytes():
            return messages.pop(0)

        mock_ws.receive_bytes = mock_receive_bytes

        with pytest.raises(WebSocketError, match="WebSocket stream ended with error"):
            async for _ in aiter_websocket_audio(mock_ws):
                pass

    @pytest.mark.asyncio
    async def test_raises_on_websocket_disconnect(self):
        """Test that WebSocketError is raised on unexpected disconnect."""
        mock_ws = Mock()

        call_count = [0]

        async def mock_receive_bytes():
            call_count[0] += 1
            if call_count[0] == 1:
                return ormsgpack.packb({"event": "audio", "audio": b"chunk1"})
            raise WebSocketDisconnect()

        mock_ws.receive_bytes = mock_receive_bytes

        with pytest.raises(WebSocketError, match="WebSocket disconnected unexpectedly"):
            async for _ in aiter_websocket_audio(mock_ws):
                pass

    @pytest.mark.asyncio
    async def test_ignores_unknown_events(self):
        """Test that unknown events are ignored and iteration continues."""
        mock_ws = Mock()

        messages = [
            ormsgpack.packb({"event": "audio", "audio": b"chunk1"}),
            ormsgpack.packb({"event": "unknown", "data": "ignored"}),
            ormsgpack.packb({"event": "audio", "audio": b"chunk2"}),
            ormsgpack.packb({"event": "finish", "reason": "stop"}),
        ]

        async def mock_receive_bytes():
            return messages.pop(0)

        mock_ws.receive_bytes = mock_receive_bytes

        audio_chunks = []
        async for chunk in aiter_websocket_audio(mock_ws):
            audio_chunks.append(chunk)

        # Unknown event should be ignored, iteration continues
        assert audio_chunks == [b"chunk1", b"chunk2"]

    @pytest.mark.asyncio
    async def test_empty_stream_with_immediate_finish(self):
        """Test handling of stream that immediately finishes."""
        mock_ws = Mock()

        messages = [
            ormsgpack.packb({"event": "finish", "reason": "stop"}),
        ]

        async def mock_receive_bytes():
            return messages.pop(0)

        mock_ws.receive_bytes = mock_receive_bytes

        audio_chunks = []
        async for chunk in aiter_websocket_audio(mock_ws):
            audio_chunks.append(chunk)

        assert audio_chunks == []

    @pytest.mark.asyncio
    async def test_multiple_audio_events_in_sequence(self):
        """Test handling of multiple consecutive audio events."""
        mock_ws = Mock()

        messages = [
            ormsgpack.packb({"event": "audio", "audio": b"a"}),
            ormsgpack.packb({"event": "audio", "audio": b"b"}),
            ormsgpack.packb({"event": "audio", "audio": b"c"}),
            ormsgpack.packb({"event": "audio", "audio": b"d"}),
            ormsgpack.packb({"event": "audio", "audio": b"e"}),
            ormsgpack.packb({"event": "finish", "reason": "stop"}),
        ]

        async def mock_receive_bytes():
            return messages.pop(0)

        mock_ws.receive_bytes = mock_receive_bytes

        audio_chunks = []
        async for chunk in aiter_websocket_audio(mock_ws):
            audio_chunks.append(chunk)

        assert audio_chunks == [b"a", b"b", b"c", b"d", b"e"]
