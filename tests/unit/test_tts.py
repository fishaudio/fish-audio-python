"""Tests for TTS namespace client."""

import typing
from unittest.mock import AsyncMock, Mock

import ormsgpack
import pytest

from fishaudio.core import AsyncClientWrapper, ClientWrapper, RequestOptions
from fishaudio.resources.tts import AsyncTTSClient, TTSClient
from fishaudio.types import Prosody, ReferenceAudio, TTSConfig
from fishaudio.types.shared import Model


@pytest.fixture
def mock_client_wrapper(mock_api_key):
    """Mock client wrapper."""
    wrapper = Mock(spec=ClientWrapper)
    wrapper.api_key = mock_api_key
    return wrapper


@pytest.fixture
def async_mock_client_wrapper(mock_api_key):
    """Mock async client wrapper."""
    wrapper = Mock(spec=AsyncClientWrapper)
    wrapper.api_key = mock_api_key
    return wrapper


@pytest.fixture
def tts_client(mock_client_wrapper):
    """TTSClient instance with mocked wrapper."""
    return TTSClient(mock_client_wrapper)


@pytest.fixture
def async_tts_client(async_mock_client_wrapper):
    """AsyncTTSClient instance with mocked wrapper."""
    return AsyncTTSClient(async_mock_client_wrapper)


class TestTTSClient:
    """Test synchronous TTSClient."""

    def test_stream_basic(self, tts_client, mock_client_wrapper):
        """Test basic TTS streaming."""
        # Setup mock response with audio chunks
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"chunk1", b"chunk2", b"chunk3"])
        mock_client_wrapper.request.return_value = mock_response

        # Call stream
        audio_chunks = list(tts_client.stream(text="Hello world"))

        # Verify we got chunks back
        assert audio_chunks == [b"chunk1", b"chunk2", b"chunk3"]

        # Verify request was made correctly
        mock_client_wrapper.request.assert_called_once()
        call_args = mock_client_wrapper.request.call_args

        assert call_args[0][0] == "POST"
        assert call_args[0][1] == "/v1/tts"

        # Check headers
        assert call_args[1]["headers"]["Content-Type"] == "application/msgpack"
        assert call_args[1]["headers"]["model"] == "s3-pro"  # default model

        # Check payload was msgpack encoded
        assert "content" in call_args[1]

    def test_convert_basic(self, tts_client, mock_client_wrapper):
        """Test basic TTS conversion returns bytes."""
        # Setup mock response with audio chunks
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"chunk1", b"chunk2", b"chunk3"])
        mock_client_wrapper.request.return_value = mock_response

        # Call convert
        audio = tts_client.convert(text="Hello world")

        # Verify we got complete audio as bytes
        assert audio == b"chunk1chunk2chunk3"
        assert isinstance(audio, bytes)

        # Verify request was made correctly
        mock_client_wrapper.request.assert_called_once()
        call_args = mock_client_wrapper.request.call_args
        assert call_args[1]["headers"]["model"] == "s3-pro"

    def test_model_type_names_the_free_tier(self):
        """The Model type names s3-pro-free and keeps s2.1-pro-free."""
        names = typing.get_args(Model)
        assert "s3-pro-free" in names
        assert "s2.1-pro-free" in names

    @pytest.mark.parametrize("model", ["s3-pro-free", "s2.1-pro-free"])
    def test_convert_with_free_model(self, tts_client, mock_client_wrapper, model):
        """Test both free model names are sent unchanged."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"audio"])
        mock_client_wrapper.request.return_value = mock_response

        audio = tts_client.convert(text="Hello world", model=model)

        assert audio == b"audio"
        call_args = mock_client_wrapper.request.call_args
        assert call_args[1]["headers"]["model"] == model

    def test_convert_with_drama_3(self, tts_client, mock_client_wrapper):
        """Test the drama-3 model is sent as the model header."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"audio"])
        mock_client_wrapper.request.return_value = mock_response

        audio = tts_client.convert(text="Hello world", model="drama-3")

        assert audio == b"audio"
        call_args = mock_client_wrapper.request.call_args
        assert call_args[1]["headers"]["model"] == "drama-3"

    def test_convert_with_s3_pro(self, tts_client, mock_client_wrapper):
        """Test the s3-pro model is sent as the model header."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"audio"])
        mock_client_wrapper.request.return_value = mock_response

        audio = tts_client.convert(text="Hello world", model="s3-pro")

        assert audio == b"audio"
        call_args = mock_client_wrapper.request.call_args
        assert call_args[1]["headers"]["model"] == "s3-pro"

    def test_convert_with_reference_id(self, tts_client, mock_client_wrapper):
        """Test TTS with reference voice ID."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"audio"])
        mock_client_wrapper.request.return_value = mock_response

        config = TTSConfig(reference_id="voice_123")
        tts_client.convert(text="Hello", config=config)

        # Verify reference_id in payload
        call_args = mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["reference_id"] == "voice_123"

    def test_convert_with_reference_id_parameter(self, tts_client, mock_client_wrapper):
        """Test TTS with reference_id as direct parameter."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"audio"])
        mock_client_wrapper.request.return_value = mock_response

        tts_client.convert(text="Hello", reference_id="voice_456")

        # Verify reference_id in payload
        call_args = mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["reference_id"] == "voice_456"

    def test_convert_parameter_reference_id_overrides_config(
        self, tts_client, mock_client_wrapper
    ):
        """Test that parameter reference_id overrides config.reference_id."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"audio"])
        mock_client_wrapper.request.return_value = mock_response

        config = TTSConfig(reference_id="voice_from_config")
        tts_client.convert(text="Hello", reference_id="voice_from_param", config=config)

        # Verify parameter reference_id takes precedence
        call_args = mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["reference_id"] == "voice_from_param"

    def test_convert_with_references(self, tts_client, mock_client_wrapper):
        """Test TTS with reference audio samples."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"audio"])
        mock_client_wrapper.request.return_value = mock_response

        references = [
            ReferenceAudio(audio=b"ref_audio_1", text="Sample 1"),
            ReferenceAudio(audio=b"ref_audio_2", text="Sample 2"),
        ]

        config = TTSConfig(references=references)
        tts_client.convert(text="Hello", config=config)

        # Verify references in payload
        call_args = mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert len(payload["references"]) == 2
        assert payload["references"][0]["text"] == "Sample 1"
        assert payload["references"][1]["text"] == "Sample 2"

    def test_convert_with_references_parameter(self, tts_client, mock_client_wrapper):
        """Test TTS with references as direct parameter."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"audio"])
        mock_client_wrapper.request.return_value = mock_response

        references = [
            ReferenceAudio(audio=b"ref_audio_1", text="Sample 1"),
            ReferenceAudio(audio=b"ref_audio_2", text="Sample 2"),
        ]

        tts_client.convert(text="Hello", references=references)

        # Verify references in payload
        call_args = mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert len(payload["references"]) == 2
        assert payload["references"][0]["text"] == "Sample 1"
        assert payload["references"][1]["text"] == "Sample 2"

    def test_convert_parameter_references_overrides_config(
        self, tts_client, mock_client_wrapper
    ):
        """Test that parameter references overrides config.references."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"audio"])
        mock_client_wrapper.request.return_value = mock_response

        config_refs = [ReferenceAudio(audio=b"config_audio", text="Config")]
        param_refs = [ReferenceAudio(audio=b"param_audio", text="Param")]

        config = TTSConfig(references=config_refs)
        tts_client.convert(text="Hello", references=param_refs, config=config)

        # Verify parameter references take precedence
        call_args = mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert len(payload["references"]) == 1
        assert payload["references"][0]["text"] == "Param"

    @pytest.mark.filterwarnings("ignore::FutureWarning")
    def test_convert_with_different_backend(self, tts_client, mock_client_wrapper):
        """Test TTS with different backend/model."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"audio"])
        mock_client_wrapper.request.return_value = mock_response

        tts_client.convert(text="Hello", model="s1")

        # Verify model in headers
        call_args = mock_client_wrapper.request.call_args
        assert call_args[1]["headers"]["model"] == "s1"

    def test_convert_unknown_model_passed_through_to_header(
        self, tts_client, mock_client_wrapper
    ):
        """Test that an unknown model name is passed through to the HTTP header as-is."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"audio"])
        mock_client_wrapper.request.return_value = mock_response

        # Pass a model name that doesn't exist in the Model Literal type
        tts_client.convert(text="Hello", model="speech-99-nonexistent")

        # Verify the unknown model name still ends up in the request header
        call_args = mock_client_wrapper.request.call_args
        assert call_args[1]["headers"]["model"] == "speech-99-nonexistent"

    def test_convert_with_prosody(self, tts_client, mock_client_wrapper):
        """Test TTS with prosody settings."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"audio"])
        mock_client_wrapper.request.return_value = mock_response

        prosody = Prosody(speed=1.5, volume=0.5)
        config = TTSConfig(prosody=prosody)

        tts_client.convert(text="Hello", config=config)

        # Verify prosody in payload
        call_args = mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["prosody"]["speed"] == 1.5
        assert payload["prosody"]["volume"] == 0.5

    def test_convert_with_custom_parameters(self, tts_client, mock_client_wrapper):
        """Test TTS with custom audio parameters."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"audio"])
        mock_client_wrapper.request.return_value = mock_response

        config = TTSConfig(
            format="wav",
            sample_rate=48000,
            mp3_bitrate=192,
            chunk_length=150,
            normalize=False,
            latency="normal",
            top_p=0.9,
            temperature=0.8,
        )

        tts_client.convert(text="Hello", config=config)

        # Verify parameters in payload
        call_args = mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["format"] == "wav"
        assert payload["sample_rate"] == 48000
        assert payload["mp3_bitrate"] == 192
        assert payload["chunk_length"] == 150
        assert payload["normalize"] is False
        assert payload["latency"] == "normal"
        assert payload["top_p"] == 0.9
        assert payload["temperature"] == 0.8

    def test_convert_omit_parameters_not_sent(self, tts_client, mock_client_wrapper):
        """Test that None/optional parameters are not included in request."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"audio"])
        mock_client_wrapper.request.return_value = mock_response

        # Call with defaults (None values should be excluded)
        tts_client.convert(text="Hello")

        # Verify None params not in payload
        call_args = mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])

        # These should NOT be in payload (are None by default)
        assert "reference_id" not in payload
        assert "sample_rate" not in payload
        assert "prosody" not in payload

        # references is an empty list by default, so it IS included
        assert payload["references"] == []

    def test_convert_with_request_options(self, tts_client, mock_client_wrapper):
        """Test TTS with custom request options."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"audio"])
        mock_client_wrapper.request.return_value = mock_response

        request_options = RequestOptions(
            timeout=120.0, additional_headers={"X-Custom": "value"}
        )

        tts_client.convert(text="Hello", request_options=request_options)

        # Verify request_options passed through
        call_args = mock_client_wrapper.request.call_args
        assert call_args[1]["request_options"] == request_options

    def test_stream_behavior(self, tts_client, mock_client_wrapper):
        """Test that stream returns an iterator that can be consumed."""
        # Setup mock with multiple chunks
        mock_response = Mock()
        chunks = [b"chunk1", b"chunk2", b"chunk3", b""]  # Empty chunk should be skipped
        mock_response.iter_bytes.return_value = iter(chunks)
        mock_client_wrapper.request.return_value = mock_response

        # Get iterator
        audio_stream = tts_client.stream(text="Hello")

        # Consume through iteration
        result = list(audio_stream)

        # Empty chunk should be filtered out
        assert result == [b"chunk1", b"chunk2", b"chunk3"]

    def test_convert_empty_response(self, tts_client, mock_client_wrapper):
        """Test handling of empty audio response."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([])
        mock_client_wrapper.request.return_value = mock_response

        audio = tts_client.convert(text="Hello")

        assert audio == b""

    def test_convert_with_format_parameter(self, tts_client, mock_client_wrapper):
        """Test TTS with format as direct parameter."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"audio"])
        mock_client_wrapper.request.return_value = mock_response

        tts_client.convert(text="Hello", format="wav")

        # Verify format in payload
        call_args = mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["format"] == "wav"

    def test_convert_with_opus_format(self, tts_client, mock_client_wrapper):
        """Test TTS with opus format."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"audio"])
        mock_client_wrapper.request.return_value = mock_response

        tts_client.convert(text="Hello", format="opus")

        # Verify opus format in payload
        call_args = mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["format"] == "opus"
        assert payload["opus_bitrate"] == -1000

    def test_convert_with_latency_parameter(self, tts_client, mock_client_wrapper):
        """Test TTS with latency as direct parameter."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"audio"])
        mock_client_wrapper.request.return_value = mock_response

        tts_client.convert(text="Hello", latency="normal")

        # Verify latency in payload
        call_args = mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["latency"] == "normal"

    def test_convert_with_low_latency(self, tts_client, mock_client_wrapper):
        """latency="low", as a parameter or in the config, is sent as "low"."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"audio"])
        mock_client_wrapper.request.return_value = mock_response

        tts_client.convert(text="Hello", latency="low")
        payload = ormsgpack.unpackb(mock_client_wrapper.request.call_args[1]["content"])
        assert payload["latency"] == "low"

        mock_response.iter_bytes.return_value = iter([b"audio"])
        tts_client.convert(text="Hello", config=TTSConfig(latency="low"))
        payload = ormsgpack.unpackb(mock_client_wrapper.request.call_args[1]["content"])
        assert payload["latency"] == "low"

    def test_convert_with_speed_parameter(self, tts_client, mock_client_wrapper):
        """Test TTS with speed as direct parameter."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"audio"])
        mock_client_wrapper.request.return_value = mock_response

        tts_client.convert(text="Hello", speed=1.5)

        # Verify speed creates prosody in payload
        call_args = mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["prosody"]["speed"] == 1.5

    def test_convert_parameter_format_overrides_config(
        self, tts_client, mock_client_wrapper
    ):
        """Test that parameter format overrides config.format."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"audio"])
        mock_client_wrapper.request.return_value = mock_response

        config = TTSConfig(format="wav")
        tts_client.convert(text="Hello", format="pcm", config=config)

        # Verify parameter format takes precedence
        call_args = mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["format"] == "pcm"

    def test_convert_parameter_speed_overrides_config_prosody(
        self, tts_client, mock_client_wrapper
    ):
        """Test that parameter speed overrides config.prosody speed but preserves volume."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"audio"])
        mock_client_wrapper.request.return_value = mock_response

        config = TTSConfig(prosody=Prosody(speed=2.0, volume=0.5))
        tts_client.convert(text="Hello", speed=1.5, config=config)

        # Verify parameter speed takes precedence but volume is preserved
        call_args = mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["prosody"]["speed"] == 1.5
        assert payload["prosody"]["volume"] == 0.5  # Preserved from config!

    def test_convert_combined_convenience_parameters(
        self, tts_client, mock_client_wrapper
    ):
        """Test TTS with multiple convenience parameters combined."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"audio"])
        mock_client_wrapper.request.return_value = mock_response

        list(
            tts_client.convert(text="Hello", format="wav", speed=1.3, latency="normal")
        )

        # Verify all parameters in payload
        call_args = mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["format"] == "wav"
        assert payload["latency"] == "normal"
        assert payload["prosody"]["speed"] == 1.3

    def test_convert_with_new_advanced_parameters(
        self, tts_client, mock_client_wrapper
    ):
        """Test TTS with new advanced generation parameters."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"audio"])
        mock_client_wrapper.request.return_value = mock_response

        config = TTSConfig(
            max_new_tokens=2048,
            repetition_penalty=1.5,
            min_chunk_length=100,
            condition_on_previous_chunks=False,
            early_stop_threshold=0.8,
        )
        tts_client.convert(text="Hello", config=config)

        # Verify new parameters in payload
        call_args = mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["max_new_tokens"] == 2048
        assert payload["repetition_penalty"] == 1.5
        assert payload["min_chunk_length"] == 100
        assert payload["condition_on_previous_chunks"] is False
        assert payload["early_stop_threshold"] == 0.8

    def test_convert_new_parameters_have_defaults(
        self, tts_client, mock_client_wrapper
    ):
        """Test TTS default values for new advanced parameters."""
        mock_response = Mock()
        mock_response.iter_bytes.return_value = iter([b"audio"])
        mock_client_wrapper.request.return_value = mock_response

        tts_client.convert(text="Hello")

        # Verify default values for new parameters in payload
        call_args = mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["max_new_tokens"] == 1024
        assert payload["repetition_penalty"] == 1.2
        assert payload["min_chunk_length"] == 50
        assert payload["condition_on_previous_chunks"] is True
        assert payload["early_stop_threshold"] == 1.0


class TestAsyncTTSClient:
    """Test asynchronous AsyncTTSClient."""

    @pytest.mark.asyncio
    async def test_stream_basic(self, async_tts_client, async_mock_client_wrapper):
        """Test basic async TTS streaming."""
        # Setup mock response
        mock_response = Mock()

        async def async_iter_bytes():
            for chunk in [b"chunk1", b"chunk2", b"chunk3"]:
                yield chunk

        mock_response.aiter_bytes = async_iter_bytes
        mock_response.aclose = AsyncMock()
        async_mock_client_wrapper.request = AsyncMock(return_value=mock_response)

        # Call stream and collect chunks
        audio_chunks = []
        stream = await async_tts_client.stream(text="Hello world")
        async for chunk in stream:
            audio_chunks.append(chunk)

        assert audio_chunks == [b"chunk1", b"chunk2", b"chunk3"]

        # Verify request was made
        async_mock_client_wrapper.request.assert_called_once()
        call_args = async_mock_client_wrapper.request.call_args

        assert call_args[0][0] == "POST"
        assert call_args[0][1] == "/v1/tts"
        assert call_args[1]["headers"]["model"] == "s3-pro"

    @pytest.mark.asyncio
    async def test_convert_basic(self, async_tts_client, async_mock_client_wrapper):
        """Test basic async TTS conversion returns bytes."""
        # Setup mock response
        mock_response = Mock()

        async def async_iter_bytes():
            for chunk in [b"chunk1", b"chunk2", b"chunk3"]:
                yield chunk

        mock_response.aiter_bytes = async_iter_bytes
        mock_response.aclose = AsyncMock()
        async_mock_client_wrapper.request = AsyncMock(return_value=mock_response)

        # Call convert
        audio = await async_tts_client.convert(text="Hello world")

        # Verify we got complete audio as bytes
        assert audio == b"chunk1chunk2chunk3"
        assert isinstance(audio, bytes)

        # Verify request was made
        async_mock_client_wrapper.request.assert_called_once()
        call_args = async_mock_client_wrapper.request.call_args
        assert call_args[1]["headers"]["model"] == "s3-pro"

    @pytest.mark.asyncio
    async def test_convert_with_reference_id(
        self, async_tts_client, async_mock_client_wrapper
    ):
        """Test async TTS with reference voice ID."""
        mock_response = Mock()

        async def async_iter_bytes():
            yield b"audio"

        mock_response.aiter_bytes = async_iter_bytes
        mock_response.aclose = AsyncMock()
        async_mock_client_wrapper.request = AsyncMock(return_value=mock_response)

        config = TTSConfig(reference_id="voice_123")
        await async_tts_client.convert(text="Hello", config=config)

        # Verify reference_id in payload
        call_args = async_mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["reference_id"] == "voice_123"

    @pytest.mark.asyncio
    async def test_convert_with_reference_id_parameter(
        self, async_tts_client, async_mock_client_wrapper
    ):
        """Test async TTS with reference_id as direct parameter."""
        mock_response = Mock()

        async def async_iter_bytes():
            yield b"audio"

        mock_response.aiter_bytes = async_iter_bytes
        mock_response.aclose = AsyncMock()
        async_mock_client_wrapper.request = AsyncMock(return_value=mock_response)

        await async_tts_client.convert(text="Hello", reference_id="voice_456")

        # Verify reference_id in payload
        call_args = async_mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["reference_id"] == "voice_456"

    @pytest.mark.asyncio
    async def test_convert_parameter_reference_id_overrides_config(
        self, async_tts_client, async_mock_client_wrapper
    ):
        """Test that parameter reference_id overrides config.reference_id (async)."""
        mock_response = Mock()

        async def async_iter_bytes():
            yield b"audio"

        mock_response.aiter_bytes = async_iter_bytes
        mock_response.aclose = AsyncMock()
        async_mock_client_wrapper.request = AsyncMock(return_value=mock_response)

        config = TTSConfig(reference_id="voice_from_config")
        await async_tts_client.convert(
            text="Hello", reference_id="voice_from_param", config=config
        )

        # Verify parameter reference_id takes precedence
        call_args = async_mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["reference_id"] == "voice_from_param"

    @pytest.mark.asyncio
    async def test_convert_with_references_parameter(
        self, async_tts_client, async_mock_client_wrapper
    ):
        """Test async TTS with references as direct parameter."""
        mock_response = Mock()

        async def async_iter_bytes():
            yield b"audio"

        mock_response.aiter_bytes = async_iter_bytes
        mock_response.aclose = AsyncMock()
        async_mock_client_wrapper.request = AsyncMock(return_value=mock_response)

        references = [
            ReferenceAudio(audio=b"ref_audio_1", text="Sample 1"),
            ReferenceAudio(audio=b"ref_audio_2", text="Sample 2"),
        ]

        await async_tts_client.convert(text="Hello", references=references)

        # Verify references in payload
        call_args = async_mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert len(payload["references"]) == 2
        assert payload["references"][0]["text"] == "Sample 1"
        assert payload["references"][1]["text"] == "Sample 2"

    @pytest.mark.asyncio
    async def test_convert_parameter_references_overrides_config(
        self, async_tts_client, async_mock_client_wrapper
    ):
        """Test that parameter references overrides config.references (async)."""
        mock_response = Mock()

        async def async_iter_bytes():
            yield b"audio"

        mock_response.aiter_bytes = async_iter_bytes
        mock_response.aclose = AsyncMock()
        async_mock_client_wrapper.request = AsyncMock(return_value=mock_response)

        config_refs = [ReferenceAudio(audio=b"config_audio", text="Config")]
        param_refs = [ReferenceAudio(audio=b"param_audio", text="Param")]

        config = TTSConfig(references=config_refs)
        await async_tts_client.convert(
            text="Hello", references=param_refs, config=config
        )

        # Verify parameter references take precedence
        call_args = async_mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert len(payload["references"]) == 1
        assert payload["references"][0]["text"] == "Param"

    @pytest.mark.asyncio
    async def test_convert_with_prosody(
        self, async_tts_client, async_mock_client_wrapper
    ):
        """Test async TTS with prosody settings."""
        mock_response = Mock()

        async def async_iter_bytes():
            yield b"audio"

        mock_response.aiter_bytes = async_iter_bytes
        mock_response.aclose = AsyncMock()
        async_mock_client_wrapper.request = AsyncMock(return_value=mock_response)

        prosody = Prosody(speed=2.0, volume=1.0)
        config = TTSConfig(prosody=prosody)

        await async_tts_client.convert(text="Hello", config=config)

        # Verify prosody in payload
        call_args = async_mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["prosody"]["speed"] == 2.0
        assert payload["prosody"]["volume"] == 1.0

    @pytest.mark.asyncio
    async def test_convert_omit_parameters(
        self, async_tts_client, async_mock_client_wrapper
    ):
        """Test that OMIT parameters work in async client."""
        mock_response = Mock()

        async def async_iter_bytes():
            yield b"audio"

        mock_response.aiter_bytes = async_iter_bytes
        mock_response.aclose = AsyncMock()
        async_mock_client_wrapper.request = AsyncMock(return_value=mock_response)

        await async_tts_client.convert(text="Hello")

        # Verify OMIT params not in payload
        call_args = async_mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])

        assert "reference_id" not in payload
        assert "sample_rate" not in payload
        assert "prosody" not in payload

    @pytest.mark.asyncio
    async def test_convert_empty_response(
        self, async_tts_client, async_mock_client_wrapper
    ):
        """Test handling of empty async response."""
        mock_response = Mock()

        async def async_iter_bytes():
            return
            yield  # Make it a generator

        mock_response.aiter_bytes = async_iter_bytes
        mock_response.aclose = AsyncMock()
        async_mock_client_wrapper.request = AsyncMock(return_value=mock_response)

        audio = await async_tts_client.convert(text="Hello")

        assert audio == b""

    @pytest.mark.asyncio
    async def test_convert_with_format_parameter(
        self, async_tts_client, async_mock_client_wrapper
    ):
        """Test async TTS with format as direct parameter."""
        mock_response = Mock()

        async def async_iter_bytes():
            yield b"audio"

        mock_response.aiter_bytes = async_iter_bytes
        mock_response.aclose = AsyncMock()
        async_mock_client_wrapper.request = AsyncMock(return_value=mock_response)

        await async_tts_client.convert(text="Hello", format="wav")

        # Verify format in payload
        call_args = async_mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["format"] == "wav"

    @pytest.mark.asyncio
    async def test_convert_with_latency_parameter(
        self, async_tts_client, async_mock_client_wrapper
    ):
        """Test async TTS with latency as direct parameter."""
        mock_response = Mock()

        async def async_iter_bytes():
            yield b"audio"

        mock_response.aiter_bytes = async_iter_bytes
        mock_response.aclose = AsyncMock()
        async_mock_client_wrapper.request = AsyncMock(return_value=mock_response)

        await async_tts_client.convert(text="Hello", latency="normal")

        # Verify latency in payload
        call_args = async_mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["latency"] == "normal"

    @pytest.mark.asyncio
    async def test_convert_with_speed_parameter(
        self, async_tts_client, async_mock_client_wrapper
    ):
        """Test async TTS with speed as direct parameter."""
        mock_response = Mock()

        async def async_iter_bytes():
            yield b"audio"

        mock_response.aiter_bytes = async_iter_bytes
        mock_response.aclose = AsyncMock()
        async_mock_client_wrapper.request = AsyncMock(return_value=mock_response)

        await async_tts_client.convert(text="Hello", speed=1.5)

        # Verify speed creates prosody in payload
        call_args = async_mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["prosody"]["speed"] == 1.5

    @pytest.mark.asyncio
    async def test_convert_parameter_format_overrides_config(
        self, async_tts_client, async_mock_client_wrapper
    ):
        """Test that parameter format overrides config.format (async)."""
        mock_response = Mock()

        async def async_iter_bytes():
            yield b"audio"

        mock_response.aiter_bytes = async_iter_bytes
        mock_response.aclose = AsyncMock()
        async_mock_client_wrapper.request = AsyncMock(return_value=mock_response)

        config = TTSConfig(format="wav")
        await async_tts_client.convert(text="Hello", format="pcm", config=config)

        # Verify parameter format takes precedence
        call_args = async_mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["format"] == "pcm"

    @pytest.mark.asyncio
    async def test_convert_parameter_speed_overrides_config_prosody(
        self, async_tts_client, async_mock_client_wrapper
    ):
        """Test that parameter speed overrides config.prosody speed but preserves volume (async)."""
        mock_response = Mock()

        async def async_iter_bytes():
            yield b"audio"

        mock_response.aiter_bytes = async_iter_bytes
        mock_response.aclose = AsyncMock()
        async_mock_client_wrapper.request = AsyncMock(return_value=mock_response)

        config = TTSConfig(prosody=Prosody(speed=2.0, volume=0.5))
        await async_tts_client.convert(text="Hello", speed=1.5, config=config)

        # Verify parameter speed takes precedence but volume is preserved
        call_args = async_mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["prosody"]["speed"] == 1.5
        assert payload["prosody"]["volume"] == 0.5  # Preserved from config!

    @pytest.mark.asyncio
    async def test_convert_combined_convenience_parameters(
        self, async_tts_client, async_mock_client_wrapper
    ):
        """Test async TTS with multiple convenience parameters combined."""
        mock_response = Mock()

        async def async_iter_bytes():
            yield b"audio"

        mock_response.aiter_bytes = async_iter_bytes
        mock_response.aclose = AsyncMock()
        async_mock_client_wrapper.request = AsyncMock(return_value=mock_response)

        await async_tts_client.convert(
            text="Hello", format="wav", speed=1.3, latency="normal"
        )

        # Verify all parameters in payload
        call_args = async_mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["format"] == "wav"
        assert payload["latency"] == "normal"
        assert payload["prosody"]["speed"] == 1.3
