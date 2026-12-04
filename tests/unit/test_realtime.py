"""Tests for realtime WebSocket streaming helpers."""

import ormsgpack
import pytest
from httpx_ws import WebSocketDisconnect, WebSocketInvalidTypeReceived

from fishaudio.exceptions import WebSocketError
from fishaudio.resources.realtime import (
    _FINISHED,
    _decode,
    _encode,
    _process_audio_event,
    _receive_failure,
    _should_stop,
    closing_after_outcome,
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

    def test_text_frame_error_is_unchanged(self):
        cause = WebSocketInvalidTypeReceived("text")
        assert _receive_failure(cause) is cause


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
