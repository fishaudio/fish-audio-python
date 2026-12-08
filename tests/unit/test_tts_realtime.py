"""Tests for TTS realtime streaming."""

import asyncio
import contextlib
import gc
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import ormsgpack
import pytest

from fishaudio import AsyncFishAudio
from fishaudio.core import AsyncClientWrapper, ClientWrapper, WebSocketOptions
from fishaudio.exceptions import WebSocketError
from fishaudio.resources.tts import AsyncTTSClient, TTSClient
from fishaudio.types import FlushEvent, Prosody, ReferenceAudio, TextEvent, TTSConfig

from .realtime_server import RealtimeServer


@contextlib.contextmanager
def _serving(mock_ws, chunks):
    """Make the mocked socket answer like the server: once the start message is
    written, each chunk as an audio event, then the finish event."""
    started = asyncio.Event()
    sent = mock_ws.send_bytes

    async def send_bytes(data):
        started.set()
        return await sent(data)

    async def messages():
        await started.wait()
        async for chunk in chunks:
            yield ormsgpack.packb({"event": "audio", "audio": chunk})
        yield ormsgpack.packb({"event": "finish", "reason": "stop"})

    stream = messages()

    async def receive_bytes():
        return await stream.__anext__()

    mock_ws.send_bytes = AsyncMock(side_effect=send_bytes)
    mock_ws.receive_bytes = receive_bytes
    mock_ws.close = AsyncMock()
    yield


@pytest.fixture
def mock_client_wrapper(mock_api_key):
    """Mock client wrapper."""
    wrapper = Mock(spec=ClientWrapper)
    wrapper.api_key = mock_api_key
    # Mock the underlying httpx.Client
    wrapper._client = Mock()
    wrapper.url = lambda path: path
    # Mock get_headers to return a dict with the additional headers merged
    wrapper.get_headers = lambda additional=None: {
        "Authorization": f"Bearer {mock_api_key}",
        "User-Agent": "fish-audio-python/test",
        **(additional or {}),
    }
    return wrapper


@pytest.fixture
def async_mock_client_wrapper(mock_api_key):
    """Mock async client wrapper."""
    wrapper = Mock(spec=AsyncClientWrapper)
    wrapper.api_key = mock_api_key
    # Mock the underlying httpx.AsyncClient
    wrapper._client = Mock()
    wrapper.url = lambda path: path
    # Mock get_headers to return a dict with the additional headers merged
    wrapper.get_headers = lambda additional=None: {
        "Authorization": f"Bearer {mock_api_key}",
        "User-Agent": "fish-audio-python/test",
        **(additional or {}),
    }
    return wrapper


@pytest.fixture
def tts_client(mock_client_wrapper):
    """TTSClient instance with mocked wrapper."""
    return TTSClient(mock_client_wrapper)


@pytest.fixture
def async_tts_client(async_mock_client_wrapper):
    """AsyncTTSClient instance with mocked wrapper."""
    return AsyncTTSClient(async_mock_client_wrapper)


class TestTTSRealtimeClient:
    """Test synchronous TTSClient realtime streaming."""

    @patch("fishaudio.resources.tts.connect_ws")
    @patch("fishaudio.resources.tts.ThreadPoolExecutor")
    def test_stream_websocket_basic(
        self, mock_executor, mock_connect_ws, tts_client, mock_client_wrapper
    ):
        """Test basic WebSocket streaming."""
        # Setup mock WebSocket
        mock_ws = MagicMock()
        mock_ws.__enter__ = Mock(return_value=mock_ws)
        mock_ws.__exit__ = Mock(return_value=None)
        mock_connect_ws.return_value = mock_ws

        # Setup mock executor
        mock_future = Mock()
        mock_future.result.return_value = None
        mock_executor_instance = Mock()
        mock_executor_instance.submit.return_value = mock_future
        mock_executor.return_value = mock_executor_instance

        # Mock the audio receiver (iter_websocket_audio)
        with patch(
            "fishaudio.resources.realtime.SyncTTSSession.receive"
        ) as mock_receiver:
            mock_receiver.return_value = iter([b"audio1", b"audio2", b"audio3"])

            # Create text stream
            text_stream = iter(["Hello ", "world", "!"])

            # Call stream_websocket
            audio_chunks = list(tts_client.stream_websocket(text_stream))

            # Verify audio chunks
            assert audio_chunks == [b"audio1", b"audio2", b"audio3"]

            # Verify WebSocket connection was created
            mock_connect_ws.assert_called_once()
            assert mock_connect_ws.call_args[0][0] == "/v1/tts/live"
            assert mock_connect_ws.call_args[1]["headers"]["model"] == "s3-pro"

    @pytest.mark.filterwarnings("ignore::FutureWarning")
    @patch("fishaudio.resources.tts.connect_ws")
    @patch("fishaudio.resources.tts.ThreadPoolExecutor")
    def test_stream_websocket_with_config(
        self, mock_executor, mock_connect_ws, tts_client, mock_client_wrapper
    ):
        """Test WebSocket streaming with custom config."""
        # Setup mocks
        mock_ws = MagicMock()
        mock_ws.__enter__ = Mock(return_value=mock_ws)
        mock_ws.__exit__ = Mock(return_value=None)
        mock_connect_ws.return_value = mock_ws

        mock_future = Mock()
        mock_future.result.return_value = None
        mock_executor_instance = Mock()
        mock_executor_instance.submit.return_value = mock_future
        mock_executor.return_value = mock_executor_instance

        with patch(
            "fishaudio.resources.realtime.SyncTTSSession.receive"
        ) as mock_receiver:
            mock_receiver.return_value = iter([b"audio"])

            # Custom config
            config = TTSConfig(
                reference_id="voice_123",
                format="wav",
                prosody=Prosody(speed=1.2, volume=0.5),
            )

            text_stream = iter(["Test"])
            list(
                tts_client.stream_websocket(
                    text_stream, config=config, model="speech-1.5"
                )
            )

            # Verify model in headers
            call_args = mock_connect_ws.call_args
            assert call_args[1]["headers"]["model"] == "speech-1.5"

    @patch("fishaudio.resources.tts.connect_ws")
    @patch("fishaudio.resources.tts.ThreadPoolExecutor")
    def test_stream_websocket_with_text_events(
        self, mock_executor, mock_connect_ws, tts_client, mock_client_wrapper
    ):
        """Test WebSocket streaming with TextEvent and FlushEvent."""
        # Setup mocks
        mock_ws = MagicMock()
        mock_ws.__enter__ = Mock(return_value=mock_ws)
        mock_ws.__exit__ = Mock(return_value=None)
        mock_connect_ws.return_value = mock_ws

        mock_future = Mock()
        mock_future.result.return_value = None
        mock_executor_instance = Mock()
        mock_executor_instance.submit.return_value = mock_future
        mock_executor.return_value = mock_executor_instance

        with patch(
            "fishaudio.resources.realtime.SyncTTSSession.receive"
        ) as mock_receiver:
            mock_receiver.return_value = iter([b"audio1", b"audio2"])

            # Mix of strings and events
            text_stream = iter(
                [
                    "Hello ",
                    TextEvent(text="world"),
                    FlushEvent(),
                ]
            )

            audio_chunks = list(tts_client.stream_websocket(text_stream))

            # Should receive audio
            assert len(audio_chunks) == 2
            assert audio_chunks == [b"audio1", b"audio2"]

    @patch("fishaudio.resources.tts.connect_ws")
    @patch("fishaudio.resources.tts.ThreadPoolExecutor")
    def test_stream_websocket_max_workers(
        self, mock_executor, mock_connect_ws, tts_client, mock_client_wrapper
    ):
        """Test WebSocket streaming with custom max_workers."""
        # Setup mocks
        mock_ws = MagicMock()
        mock_ws.__enter__ = Mock(return_value=mock_ws)
        mock_ws.__exit__ = Mock(return_value=None)
        mock_connect_ws.return_value = mock_ws

        mock_future = Mock()
        mock_future.result.return_value = None
        mock_executor_instance = Mock()
        mock_executor_instance.submit.return_value = mock_future
        mock_executor.return_value = mock_executor_instance

        with patch(
            "fishaudio.resources.realtime.SyncTTSSession.receive"
        ) as mock_receiver:
            mock_receiver.return_value = iter([b"audio"])

            text_stream = iter(["Test"])
            list(tts_client.stream_websocket(text_stream, max_workers=5))

            # Verify ThreadPoolExecutor was created with max_workers=5
            mock_executor.assert_called_once_with(max_workers=5)

    @patch("fishaudio.resources.tts.connect_ws")
    @patch("fishaudio.resources.tts.ThreadPoolExecutor")
    def test_stream_websocket_with_reference_id_parameter(
        self, mock_executor, mock_connect_ws, tts_client, mock_client_wrapper
    ):
        """Test WebSocket streaming with reference_id as direct parameter."""
        # Setup mocks
        mock_ws = MagicMock()
        mock_ws.__enter__ = Mock(return_value=mock_ws)
        mock_ws.__exit__ = Mock(return_value=None)
        mock_ws.send_bytes = Mock()
        mock_connect_ws.return_value = mock_ws

        # Make executor.submit actually run the function
        def submit_side_effect(fn, *args):
            fn(*args)  # Execute the sender function
            mock_future = Mock()
            mock_future.result.return_value = None
            return mock_future

        mock_executor_instance = Mock()
        mock_executor_instance.submit.side_effect = submit_side_effect
        mock_executor.return_value = mock_executor_instance

        with patch(
            "fishaudio.resources.realtime.SyncTTSSession.receive"
        ) as mock_receiver:
            mock_receiver.return_value = iter([b"audio"])

            text_stream = iter(["Test"])
            list(tts_client.stream_websocket(text_stream, reference_id="voice_456"))

            # Verify WebSocket was called with StartEvent containing reference_id
            assert mock_ws.send_bytes.called
            # Get the first call (StartEvent)
            first_call = mock_ws.send_bytes.call_args_list[0]
            start_event_payload = ormsgpack.unpackb(first_call[0][0])
            assert start_event_payload["request"]["reference_id"] == "voice_456"

    @patch("fishaudio.resources.tts.connect_ws")
    @patch("fishaudio.resources.tts.ThreadPoolExecutor")
    def test_stream_websocket_parameter_reference_id_overrides_config(
        self, mock_executor, mock_connect_ws, tts_client, mock_client_wrapper
    ):
        """Test that parameter reference_id overrides config.reference_id."""
        # Setup mocks
        mock_ws = MagicMock()
        mock_ws.__enter__ = Mock(return_value=mock_ws)
        mock_ws.__exit__ = Mock(return_value=None)
        mock_ws.send_bytes = Mock()
        mock_connect_ws.return_value = mock_ws

        # Make executor.submit actually run the function
        def submit_side_effect(fn, *args):
            fn(*args)  # Execute the sender function
            mock_future = Mock()
            mock_future.result.return_value = None
            return mock_future

        mock_executor_instance = Mock()
        mock_executor_instance.submit.side_effect = submit_side_effect
        mock_executor.return_value = mock_executor_instance

        with patch(
            "fishaudio.resources.realtime.SyncTTSSession.receive"
        ) as mock_receiver:
            mock_receiver.return_value = iter([b"audio"])

            config = TTSConfig(reference_id="voice_from_config")
            text_stream = iter(["Test"])
            list(
                tts_client.stream_websocket(
                    text_stream, reference_id="voice_from_param", config=config
                )
            )

            # Verify parameter reference_id takes precedence
            first_call = mock_ws.send_bytes.call_args_list[0]
            start_event_payload = ormsgpack.unpackb(first_call[0][0])
            assert start_event_payload["request"]["reference_id"] == "voice_from_param"

    @patch("fishaudio.resources.tts.connect_ws")
    @patch("fishaudio.resources.tts.ThreadPoolExecutor")
    def test_stream_websocket_with_references_parameter(
        self, mock_executor, mock_connect_ws, tts_client, mock_client_wrapper
    ):
        """Test WebSocket streaming with references as direct parameter."""
        # Setup mocks
        mock_ws = MagicMock()
        mock_ws.__enter__ = Mock(return_value=mock_ws)
        mock_ws.__exit__ = Mock(return_value=None)
        mock_ws.send_bytes = Mock()
        mock_connect_ws.return_value = mock_ws

        # Make executor.submit actually run the function
        def submit_side_effect(fn, *args):
            fn(*args)  # Execute the sender function
            mock_future = Mock()
            mock_future.result.return_value = None
            return mock_future

        mock_executor_instance = Mock()
        mock_executor_instance.submit.side_effect = submit_side_effect
        mock_executor.return_value = mock_executor_instance

        with patch(
            "fishaudio.resources.realtime.SyncTTSSession.receive"
        ) as mock_receiver:
            mock_receiver.return_value = iter([b"audio"])

            references = [
                ReferenceAudio(audio=b"ref_audio_1", text="Sample 1"),
                ReferenceAudio(audio=b"ref_audio_2", text="Sample 2"),
            ]

            text_stream = iter(["Test"])
            list(tts_client.stream_websocket(text_stream, references=references))

            # Verify references in StartEvent
            first_call = mock_ws.send_bytes.call_args_list[0]
            start_event_payload = ormsgpack.unpackb(first_call[0][0])
            assert len(start_event_payload["request"]["references"]) == 2
            assert start_event_payload["request"]["references"][0]["text"] == "Sample 1"
            assert start_event_payload["request"]["references"][1]["text"] == "Sample 2"

    @patch("fishaudio.resources.tts.connect_ws")
    @patch("fishaudio.resources.tts.ThreadPoolExecutor")
    def test_stream_websocket_parameter_references_overrides_config(
        self, mock_executor, mock_connect_ws, tts_client, mock_client_wrapper
    ):
        """Test that parameter references overrides config.references."""
        # Setup mocks
        mock_ws = MagicMock()
        mock_ws.__enter__ = Mock(return_value=mock_ws)
        mock_ws.__exit__ = Mock(return_value=None)
        mock_ws.send_bytes = Mock()
        mock_connect_ws.return_value = mock_ws

        # Make executor.submit actually run the function
        def submit_side_effect(fn, *args):
            fn(*args)  # Execute the sender function
            mock_future = Mock()
            mock_future.result.return_value = None
            return mock_future

        mock_executor_instance = Mock()
        mock_executor_instance.submit.side_effect = submit_side_effect
        mock_executor.return_value = mock_executor_instance

        with patch(
            "fishaudio.resources.realtime.SyncTTSSession.receive"
        ) as mock_receiver:
            mock_receiver.return_value = iter([b"audio"])

            config_refs = [ReferenceAudio(audio=b"config_audio", text="Config")]
            param_refs = [ReferenceAudio(audio=b"param_audio", text="Param")]

            config = TTSConfig(references=config_refs)
            text_stream = iter(["Test"])
            list(
                tts_client.stream_websocket(
                    text_stream, references=param_refs, config=config
                )
            )

            # Verify parameter references take precedence
            first_call = mock_ws.send_bytes.call_args_list[0]
            start_event_payload = ormsgpack.unpackb(first_call[0][0])
            assert len(start_event_payload["request"]["references"]) == 1
            assert start_event_payload["request"]["references"][0]["text"] == "Param"

    @patch("fishaudio.resources.tts.connect_ws")
    @patch("fishaudio.resources.tts.ThreadPoolExecutor")
    def test_stream_websocket_with_ws_options(
        self, mock_executor, mock_connect_ws, tts_client, mock_client_wrapper
    ):
        """Test WebSocket streaming passes through WebSocketOptions."""
        mock_ws = MagicMock()
        mock_ws.__enter__ = Mock(return_value=mock_ws)
        mock_ws.__exit__ = Mock(return_value=None)
        mock_connect_ws.return_value = mock_ws
        mock_future = Mock()
        mock_future.result.return_value = None
        mock_executor_instance = Mock()
        mock_executor_instance.submit.return_value = mock_future
        mock_executor.return_value = mock_executor_instance

        with patch(
            "fishaudio.resources.realtime.SyncTTSSession.receive"
        ) as mock_receiver:
            mock_receiver.return_value = iter([b"audio"])
            ws_options = WebSocketOptions(keepalive_ping_timeout_seconds=60.0)
            list(tts_client.stream_websocket(iter(["Test"]), ws_options=ws_options))
            assert (
                mock_connect_ws.call_args[1]["keepalive_ping_timeout_seconds"] == 60.0
            )


class TestAsyncTTSRealtimeClient:
    """Test asynchronous AsyncTTSClient realtime streaming."""

    @pytest.mark.asyncio
    @patch("fishaudio.resources.tts.aconnect_ws")
    async def test_stream_websocket_basic(
        self, mock_aconnect_ws, async_tts_client, async_mock_client_wrapper
    ):
        """Test basic async WebSocket streaming."""
        # Setup mock WebSocket
        mock_ws = MagicMock()
        mock_ws.__aenter__ = AsyncMock(return_value=mock_ws)
        mock_ws.__aexit__ = AsyncMock(return_value=None)
        mock_ws.send_bytes = AsyncMock()
        mock_aconnect_ws.return_value = mock_ws

        # Mock the audio receiver
        async def mock_audio_receiver(ws):
            for chunk in [b"audio1", b"audio2", b"audio3"]:
                yield chunk

        with _serving(mock_ws, mock_audio_receiver(mock_ws)):
            # Create async text stream
            async def text_stream():
                for text in ["Hello ", "world", "!"]:
                    yield text

            # Call stream_websocket
            audio_chunks = []
            async for chunk in async_tts_client.stream_websocket(text_stream()):
                audio_chunks.append(chunk)

            # Verify audio chunks
            assert audio_chunks == [b"audio1", b"audio2", b"audio3"]

            # Verify WebSocket connection was created
            mock_aconnect_ws.assert_called_once()
            assert mock_aconnect_ws.call_args[0][0] == "/v1/tts/live"
            assert mock_aconnect_ws.call_args[1]["headers"]["model"] == "s3-pro"

    @pytest.mark.filterwarnings("ignore::FutureWarning")
    @pytest.mark.asyncio
    @patch("fishaudio.resources.tts.aconnect_ws")
    async def test_stream_websocket_with_config(
        self, mock_aconnect_ws, async_tts_client, async_mock_client_wrapper
    ):
        """Test async WebSocket streaming with custom config."""
        # Setup mocks
        mock_ws = MagicMock()
        mock_ws.__aenter__ = AsyncMock(return_value=mock_ws)
        mock_ws.__aexit__ = AsyncMock(return_value=None)
        mock_ws.send_bytes = AsyncMock()
        mock_aconnect_ws.return_value = mock_ws

        async def mock_audio_receiver(ws):
            yield b"audio"

        with _serving(mock_ws, mock_audio_receiver(mock_ws)):
            # Custom config
            config = TTSConfig(
                reference_id="voice_123",
                format="wav",
                prosody=Prosody(speed=1.2, volume=0.5),
            )

            async def text_stream():
                yield "Test"

            audio_chunks = []
            async for chunk in async_tts_client.stream_websocket(
                text_stream(), config=config, model="speech-1.6"
            ):
                audio_chunks.append(chunk)

            # Verify model in headers
            call_args = mock_aconnect_ws.call_args
            assert call_args[1]["headers"]["model"] == "speech-1.6"

    @pytest.mark.asyncio
    @patch("fishaudio.resources.tts.aconnect_ws")
    async def test_stream_websocket_with_text_events(
        self, mock_aconnect_ws, async_tts_client, async_mock_client_wrapper
    ):
        """Test async WebSocket streaming with TextEvent and FlushEvent."""
        # Setup mocks
        mock_ws = MagicMock()
        mock_ws.__aenter__ = AsyncMock(return_value=mock_ws)
        mock_ws.__aexit__ = AsyncMock(return_value=None)
        mock_ws.send_bytes = AsyncMock()
        mock_aconnect_ws.return_value = mock_ws

        async def mock_audio_receiver(ws):
            yield b"audio1"
            yield b"audio2"

        with _serving(mock_ws, mock_audio_receiver(mock_ws)):
            # Mix of strings and events
            async def text_stream():
                yield "Hello "
                yield TextEvent(text="world")
                yield FlushEvent()

            audio_chunks = []
            async for chunk in async_tts_client.stream_websocket(text_stream()):
                audio_chunks.append(chunk)

            # Should receive audio
            assert len(audio_chunks) == 2
            assert audio_chunks == [b"audio1", b"audio2"]

    @pytest.mark.asyncio
    @patch("fishaudio.resources.tts.aconnect_ws")
    async def test_stream_websocket_empty_stream(
        self, mock_aconnect_ws, async_tts_client, async_mock_client_wrapper
    ):
        """Test async WebSocket streaming with empty text stream."""
        # Setup mocks
        mock_ws = MagicMock()
        mock_ws.__aenter__ = AsyncMock(return_value=mock_ws)
        mock_ws.__aexit__ = AsyncMock(return_value=None)
        mock_ws.send_bytes = AsyncMock()
        mock_aconnect_ws.return_value = mock_ws

        async def mock_audio_receiver(ws):
            return
            yield  # Make it a generator

        with _serving(mock_ws, mock_audio_receiver(mock_ws)):

            async def text_stream():
                return
                yield  # Empty stream

            audio_chunks = []
            async for chunk in async_tts_client.stream_websocket(text_stream()):
                audio_chunks.append(chunk)

            # Should have no audio
            assert audio_chunks == []

    @pytest.mark.asyncio
    @patch("fishaudio.resources.tts.aconnect_ws")
    async def test_stream_websocket_with_reference_id_parameter(
        self, mock_aconnect_ws, async_tts_client, async_mock_client_wrapper
    ):
        """Test async WebSocket streaming with reference_id as direct parameter."""
        # Setup mocks
        mock_ws = MagicMock()
        mock_ws.__aenter__ = AsyncMock(return_value=mock_ws)
        mock_ws.__aexit__ = AsyncMock(return_value=None)
        mock_ws.send_bytes = AsyncMock()
        mock_aconnect_ws.return_value = mock_ws

        async def mock_audio_receiver(ws):
            yield b"audio"

        with _serving(mock_ws, mock_audio_receiver(mock_ws)):

            async def text_stream():
                yield "Test"

            audio_chunks = []
            async for chunk in async_tts_client.stream_websocket(
                text_stream(), reference_id="voice_456"
            ):
                audio_chunks.append(chunk)

            # Verify WebSocket was called with StartEvent containing reference_id
            assert mock_ws.send_bytes.called
            # Get the first call (StartEvent)
            first_call = mock_ws.send_bytes.call_args_list[0]
            start_event_payload = ormsgpack.unpackb(first_call[0][0])
            assert start_event_payload["request"]["reference_id"] == "voice_456"

    @pytest.mark.asyncio
    @patch("fishaudio.resources.tts.aconnect_ws")
    async def test_stream_websocket_parameter_reference_id_overrides_config(
        self, mock_aconnect_ws, async_tts_client, async_mock_client_wrapper
    ):
        """Test that parameter reference_id overrides config.reference_id (async)."""
        # Setup mocks
        mock_ws = MagicMock()
        mock_ws.__aenter__ = AsyncMock(return_value=mock_ws)
        mock_ws.__aexit__ = AsyncMock(return_value=None)
        mock_ws.send_bytes = AsyncMock()
        mock_aconnect_ws.return_value = mock_ws

        async def mock_audio_receiver(ws):
            yield b"audio"

        with _serving(mock_ws, mock_audio_receiver(mock_ws)):
            config = TTSConfig(reference_id="voice_from_config")

            async def text_stream():
                yield "Test"

            audio_chunks = []
            async for chunk in async_tts_client.stream_websocket(
                text_stream(), reference_id="voice_from_param", config=config
            ):
                audio_chunks.append(chunk)

            # Verify parameter reference_id takes precedence
            first_call = mock_ws.send_bytes.call_args_list[0]
            start_event_payload = ormsgpack.unpackb(first_call[0][0])
            assert start_event_payload["request"]["reference_id"] == "voice_from_param"

    @pytest.mark.asyncio
    @patch("fishaudio.resources.tts.aconnect_ws")
    async def test_stream_websocket_with_references_parameter(
        self, mock_aconnect_ws, async_tts_client, async_mock_client_wrapper
    ):
        """Test async WebSocket streaming with references as direct parameter."""
        # Setup mocks
        mock_ws = MagicMock()
        mock_ws.__aenter__ = AsyncMock(return_value=mock_ws)
        mock_ws.__aexit__ = AsyncMock(return_value=None)
        mock_ws.send_bytes = AsyncMock()
        mock_aconnect_ws.return_value = mock_ws

        async def mock_audio_receiver(ws):
            yield b"audio"

        with _serving(mock_ws, mock_audio_receiver(mock_ws)):
            references = [
                ReferenceAudio(audio=b"ref_audio_1", text="Sample 1"),
                ReferenceAudio(audio=b"ref_audio_2", text="Sample 2"),
            ]

            async def text_stream():
                yield "Test"

            audio_chunks = []
            async for chunk in async_tts_client.stream_websocket(
                text_stream(), references=references
            ):
                audio_chunks.append(chunk)

            # Verify references in StartEvent
            first_call = mock_ws.send_bytes.call_args_list[0]
            start_event_payload = ormsgpack.unpackb(first_call[0][0])
            assert len(start_event_payload["request"]["references"]) == 2
            assert start_event_payload["request"]["references"][0]["text"] == "Sample 1"
            assert start_event_payload["request"]["references"][1]["text"] == "Sample 2"

    @pytest.mark.asyncio
    @patch("fishaudio.resources.tts.aconnect_ws")
    async def test_stream_websocket_parameter_references_overrides_config(
        self, mock_aconnect_ws, async_tts_client, async_mock_client_wrapper
    ):
        """Test that parameter references overrides config.references (async)."""
        # Setup mocks
        mock_ws = MagicMock()
        mock_ws.__aenter__ = AsyncMock(return_value=mock_ws)
        mock_ws.__aexit__ = AsyncMock(return_value=None)
        mock_ws.send_bytes = AsyncMock()
        mock_aconnect_ws.return_value = mock_ws

        async def mock_audio_receiver(ws):
            yield b"audio"

        with _serving(mock_ws, mock_audio_receiver(mock_ws)):
            config_refs = [ReferenceAudio(audio=b"config_audio", text="Config")]
            param_refs = [ReferenceAudio(audio=b"param_audio", text="Param")]

            config = TTSConfig(references=config_refs)

            async def text_stream():
                yield "Test"

            audio_chunks = []
            async for chunk in async_tts_client.stream_websocket(
                text_stream(), references=param_refs, config=config
            ):
                audio_chunks.append(chunk)

            # Verify parameter references take precedence
            first_call = mock_ws.send_bytes.call_args_list[0]
            start_event_payload = ormsgpack.unpackb(first_call[0][0])
            assert len(start_event_payload["request"]["references"]) == 1
            assert start_event_payload["request"]["references"][0]["text"] == "Param"

    @pytest.mark.asyncio
    @patch("fishaudio.resources.tts.aconnect_ws")
    async def test_stream_websocket_with_ws_options(
        self, mock_aconnect_ws, async_tts_client, async_mock_client_wrapper
    ):
        """Test async WebSocket streaming passes through WebSocketOptions."""
        mock_ws = MagicMock()
        mock_ws.__aenter__ = AsyncMock(return_value=mock_ws)
        mock_ws.__aexit__ = AsyncMock(return_value=None)
        mock_ws.send_bytes = AsyncMock()
        mock_aconnect_ws.return_value = mock_ws

        async def mock_audio_receiver(ws):
            yield b"audio"

        with _serving(mock_ws, mock_audio_receiver(mock_ws)):
            ws_options = WebSocketOptions(keepalive_ping_timeout_seconds=60.0)

            async def text_stream():
                yield "Test"

            async for _ in async_tts_client.stream_websocket(
                text_stream(), ws_options=ws_options
            ):
                pass
            assert (
                mock_aconnect_ws.call_args[1]["keepalive_ping_timeout_seconds"] == 60.0
            )


class TestAsyncTTSRealtimeCleanup:
    """Real-transport cleanup tests for AsyncTTSClient.stream_websocket."""

    @pytest.mark.asyncio
    async def test_stream_websocket_cancels_sender_on_server_error(self):
        unhandled = []
        loop = asyncio.get_running_loop()
        previous_handler = loop.get_exception_handler()
        loop.set_exception_handler(lambda _loop, ctx: unhandled.append(ctx))

        def error_script(conn):
            start = conn.recv()
            assert start["event"] == "start"
            conn.send({"event": "audio", "audio": b"chunk1"})
            conn.send({"event": "finish", "reason": "error"})

        server = RealtimeServer(error_script)
        stream_closed = False

        async def slow_text_stream():
            nonlocal stream_closed
            try:
                for i in range(5):
                    yield f"word {i}"
                    await asyncio.sleep(0.05)
            finally:
                stream_closed = True

        try:
            async with AsyncFishAudio(api_key="test", base_url=server.url) as client:
                received = []
                with pytest.raises(WebSocketError):
                    async for chunk in client.tts.stream_websocket(slow_text_stream()):
                        received.append(chunk)

            await asyncio.sleep(0.15)
            gc.collect()
            await asyncio.sleep(0)
            await asyncio.to_thread(server.stop)
        finally:
            loop.set_exception_handler(previous_handler)

        assert received == [b"chunk1"]
        assert stream_closed is True
        assert unhandled == []

    @pytest.mark.asyncio
    async def test_stream_websocket_cancels_sender_on_early_close(self):
        unhandled = []
        loop = asyncio.get_running_loop()
        previous_handler = loop.get_exception_handler()
        loop.set_exception_handler(lambda _loop, ctx: unhandled.append(ctx))

        def streaming_script(conn):
            start = conn.recv()
            assert start["event"] == "start"
            conn.send({"event": "audio", "audio": b"chunk1"})
            conn.send({"event": "audio", "audio": b"chunk2"})
            conn.wait_gone()

        server = RealtimeServer(streaming_script)
        stream_closed = False

        async def slow_text_stream():
            nonlocal stream_closed
            try:
                for i in range(10):
                    yield f"word {i}"
                    await asyncio.sleep(0.05)
            finally:
                stream_closed = True

        try:
            async with AsyncFishAudio(api_key="test", base_url=server.url) as client:
                gen = client.tts.stream_websocket(slow_text_stream())
                try:
                    received = []
                    async for chunk in gen:
                        received.append(chunk)
                        break
                finally:
                    await gen.aclose()

            await asyncio.sleep(0.15)
            gc.collect()
            await asyncio.sleep(0)
            await asyncio.to_thread(server.stop)
        finally:
            loop.set_exception_handler(previous_handler)

        assert received == [b"chunk1"]
        assert stream_closed is True
        assert unhandled == []

    @pytest.mark.asyncio
    async def test_stream_websocket_propagates_sender_error_without_hanging(self):
        unhandled = []
        loop = asyncio.get_running_loop()
        previous_handler = loop.get_exception_handler()
        loop.set_exception_handler(lambda _loop, ctx: unhandled.append(ctx))

        def wait_for_stop(conn):
            start = conn.recv()
            assert start["event"] == "start"
            while True:
                msg = conn.recv()
                if msg["event"] == "stop":
                    conn.send({"event": "finish", "reason": "stop"})
                    break
                conn.send({"event": "audio", "audio": b"chunk1"})

        server = RealtimeServer(wait_for_stop)

        async def failing_text_stream():
            yield "hello"
            await asyncio.sleep(0.02)
            raise ValueError("text stream failed")

        try:
            async with AsyncFishAudio(api_key="test", base_url=server.url) as client:

                async def consume():
                    chunks = []
                    async for chunk in client.tts.stream_websocket(
                        failing_text_stream()
                    ):
                        chunks.append(chunk)
                    return chunks

                with pytest.raises(ValueError, match="text stream failed"):
                    await asyncio.wait_for(consume(), timeout=2.0)

            await asyncio.sleep(0.05)
            gc.collect()
            await asyncio.sleep(0)
            await asyncio.to_thread(server.stop)
        finally:
            loop.set_exception_handler(previous_handler)

        assert unhandled == []
