"""Tests for ASR namespace client."""

from unittest.mock import AsyncMock, Mock

import httpx
import ormsgpack
import pytest

from fishaudio import AsyncFishAudio, FishAudio
from fishaudio.core import AsyncClientWrapper, ClientWrapper, RequestOptions
from fishaudio.resources.asr import ASRClient, AsyncASRClient
from fishaudio.types import ASRResponse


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
def asr_client(mock_client_wrapper):
    """ASRClient instance with mocked wrapper."""
    return ASRClient(mock_client_wrapper)


@pytest.fixture
def async_asr_client(async_mock_client_wrapper):
    """AsyncASRClient instance with mocked wrapper."""
    return AsyncASRClient(async_mock_client_wrapper)


class TestASRClient:
    """Test synchronous ASRClient."""

    def test_transcribe_basic(
        self, asr_client, mock_client_wrapper, sample_asr_response
    ):
        """Test basic transcription."""
        mock_response = Mock()
        mock_response.json.return_value = sample_asr_response
        mock_client_wrapper.request.return_value = mock_response

        result = asr_client.transcribe(audio=b"fake_audio")

        assert isinstance(result, ASRResponse)
        assert result.text == "Hello world"
        assert result.duration == 1.5
        assert len(result.segments) == 2
        assert result.language_code is None
        assert result.speaker_turns is None

        mock_client_wrapper.request.assert_called_once()
        call_args = mock_client_wrapper.request.call_args
        assert call_args[0][0] == "POST"
        assert call_args[0][1] == "/v1/asr"
        assert call_args[1]["headers"]["Content-Type"] == "application/msgpack"

        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["audio"] == b"fake_audio"
        assert payload["ignore_timestamps"] is False
        assert "language" not in payload

    def test_transcribe_with_language(
        self, asr_client, mock_client_wrapper, sample_asr_response
    ):
        """Test transcription with language specified."""
        mock_response = Mock()
        mock_response.json.return_value = sample_asr_response
        mock_client_wrapper.request.return_value = mock_response

        asr_client.transcribe(audio=b"fake_audio", language="en")

        call_args = mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["language"] == "en"

    def test_transcribe_without_timestamps(
        self, asr_client, mock_client_wrapper, sample_asr_response
    ):
        """Test transcription with timestamps disabled."""
        mock_response = Mock()
        mock_response.json.return_value = sample_asr_response
        mock_client_wrapper.request.return_value = mock_response

        asr_client.transcribe(audio=b"fake_audio", include_timestamps=False)

        call_args = mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["ignore_timestamps"] is True

    def test_transcribe_with_request_options(
        self, asr_client, mock_client_wrapper, sample_asr_response
    ):
        """Test transcription with custom request options."""
        mock_response = Mock()
        mock_response.json.return_value = sample_asr_response
        mock_client_wrapper.request.return_value = mock_response

        request_options = RequestOptions(timeout=60.0)
        asr_client.transcribe(audio=b"fake_audio", request_options=request_options)

        call_args = mock_client_wrapper.request.call_args
        assert call_args[1]["request_options"] == request_options

    def test_transcribe_language_none(
        self, asr_client, mock_client_wrapper, sample_asr_response
    ):
        """Test transcription with language explicitly set to None."""
        mock_response = Mock()
        mock_response.json.return_value = sample_asr_response
        mock_client_wrapper.request.return_value = mock_response

        asr_client.transcribe(audio=b"fake_audio", language=None)

        call_args = mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["language"] is None

    def test_transcribe_standard_model_response(
        self, asr_client, mock_client_wrapper, sample_asr_standard_response
    ):
        """Test that a transcribe-1 response keeps its language fields."""
        mock_response = Mock()
        mock_response.json.return_value = sample_asr_standard_response
        mock_client_wrapper.request.return_value = mock_response

        result = asr_client.transcribe(audio=b"fake_audio")

        assert result.text == "Hello, world."
        assert result.duration == 1.62
        assert result.language == "English"
        assert result.language_code == "en"
        assert result.request_id is None
        assert result.speaker_turns is None

    def test_transcribe_pro_model_response(
        self, asr_client, mock_client_wrapper, sample_asr_pro_response
    ):
        """Test that a transcribe-1-pro response keeps request_id and speaker_turns."""
        mock_response = Mock()
        mock_response.json.return_value = sample_asr_pro_response
        mock_client_wrapper.request.return_value = mock_response

        request_options = RequestOptions(
            additional_headers={"model": "transcribe-1-pro"}
        )
        result = asr_client.transcribe(
            audio=b"fake_audio", request_options=request_options
        )

        assert result.duration == 3.5
        assert result.language == "English"
        assert result.language_code == "en"
        assert result.request_id == "0b9e4f5c-7d2a-4f1e-9c3b-5a8d6e2f1c07"
        assert result.speaker_turns is not None
        assert [turn.speaker for turn in result.speaker_turns] == [
            "speaker:0",
            "speaker:1",
        ]
        assert result.speaker_turns[1].text == "Hi back."
        assert result.speaker_turns[1].start == 1.8
        assert result.speaker_turns[1].end == 3.1

        call_args = mock_client_wrapper.request.call_args
        assert call_args[1]["request_options"] is request_options


class TestAsyncASRClient:
    """Test asynchronous AsyncASRClient."""

    @pytest.mark.asyncio
    async def test_transcribe_basic(
        self, async_asr_client, async_mock_client_wrapper, sample_asr_response
    ):
        """Test basic transcription (async)."""
        mock_response = Mock()
        mock_response.json.return_value = sample_asr_response
        async_mock_client_wrapper.request = AsyncMock(return_value=mock_response)

        result = await async_asr_client.transcribe(audio=b"fake_audio")

        assert isinstance(result, ASRResponse)
        assert result.text == "Hello world"
        assert result.duration == 1.5
        assert len(result.segments) == 2
        assert result.language_code is None
        assert result.speaker_turns is None

        async_mock_client_wrapper.request.assert_called_once()
        call_args = async_mock_client_wrapper.request.call_args
        assert call_args[0][0] == "POST"
        assert call_args[0][1] == "/v1/asr"

        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["audio"] == b"fake_audio"
        assert payload["ignore_timestamps"] is False
        assert "language" not in payload

    @pytest.mark.asyncio
    async def test_transcribe_with_language(
        self, async_asr_client, async_mock_client_wrapper, sample_asr_response
    ):
        """Test transcription with language specified (async)."""
        mock_response = Mock()
        mock_response.json.return_value = sample_asr_response
        async_mock_client_wrapper.request = AsyncMock(return_value=mock_response)

        await async_asr_client.transcribe(audio=b"fake_audio", language="zh")

        call_args = async_mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["language"] == "zh"

    @pytest.mark.asyncio
    async def test_transcribe_without_timestamps(
        self, async_asr_client, async_mock_client_wrapper, sample_asr_response
    ):
        """Test transcription with timestamps disabled (async)."""
        mock_response = Mock()
        mock_response.json.return_value = sample_asr_response
        async_mock_client_wrapper.request = AsyncMock(return_value=mock_response)

        await async_asr_client.transcribe(audio=b"fake_audio", include_timestamps=False)

        call_args = async_mock_client_wrapper.request.call_args
        payload = ormsgpack.unpackb(call_args[1]["content"])
        assert payload["ignore_timestamps"] is True

    @pytest.mark.asyncio
    async def test_transcribe_with_request_options(
        self, async_asr_client, async_mock_client_wrapper, sample_asr_response
    ):
        """Test transcription with custom request options (async)."""
        mock_response = Mock()
        mock_response.json.return_value = sample_asr_response
        async_mock_client_wrapper.request = AsyncMock(return_value=mock_response)

        request_options = RequestOptions(timeout=60.0)
        await async_asr_client.transcribe(
            audio=b"fake_audio", request_options=request_options
        )

        call_args = async_mock_client_wrapper.request.call_args
        assert call_args[1]["request_options"] == request_options

    @pytest.mark.asyncio
    async def test_transcribe_standard_model_response(
        self, async_asr_client, async_mock_client_wrapper, sample_asr_standard_response
    ):
        """Test that a transcribe-1 response keeps its language fields (async)."""
        mock_response = Mock()
        mock_response.json.return_value = sample_asr_standard_response
        async_mock_client_wrapper.request = AsyncMock(return_value=mock_response)

        result = await async_asr_client.transcribe(audio=b"fake_audio")

        assert result.text == "Hello, world."
        assert result.duration == 1.62
        assert result.language == "English"
        assert result.language_code == "en"
        assert result.request_id is None
        assert result.speaker_turns is None

    @pytest.mark.asyncio
    async def test_transcribe_pro_model_response(
        self, async_asr_client, async_mock_client_wrapper, sample_asr_pro_response
    ):
        """Test that a transcribe-1-pro response keeps request_id and speaker_turns (async)."""
        mock_response = Mock()
        mock_response.json.return_value = sample_asr_pro_response
        async_mock_client_wrapper.request = AsyncMock(return_value=mock_response)

        request_options = RequestOptions(
            additional_headers={"model": "transcribe-1-pro"}
        )
        result = await async_asr_client.transcribe(
            audio=b"fake_audio", request_options=request_options
        )

        assert result.duration == 3.5
        assert result.language == "English"
        assert result.language_code == "en"
        assert result.request_id == "0b9e4f5c-7d2a-4f1e-9c3b-5a8d6e2f1c07"
        assert result.speaker_turns is not None
        assert [turn.speaker for turn in result.speaker_turns] == [
            "speaker:0",
            "speaker:1",
        ]
        assert result.speaker_turns[0].text == "Hello there."
        assert result.speaker_turns[0].start == 0.24
        assert result.speaker_turns[0].end == 1.2

        call_args = async_mock_client_wrapper.request.call_args
        assert call_args[1]["request_options"] is request_options


class TestTranscribeModel:
    """The model parameter, checked on the HTTP request that leaves the client."""

    @staticmethod
    def _handler(seen, response):
        def handler(request):
            seen.append(request)
            return httpx.Response(200, json=response)

        return handler

    def test_model_is_sent_as_header(self, sample_asr_response):
        seen = []
        http = httpx.Client(
            base_url="https://api.test.fish.audio",
            transport=httpx.MockTransport(self._handler(seen, sample_asr_response)),
        )
        client = FishAudio(api_key="test-key", httpx_client=http)

        client.asr.transcribe(audio=b"fake_audio", model="transcribe-1-pro")

        assert seen[0].headers["model"] == "transcribe-1-pro"
        assert seen[0].headers["content-type"] == "application/msgpack"

    def test_no_model_header_by_default(self, sample_asr_response):
        seen = []
        http = httpx.Client(
            base_url="https://api.test.fish.audio",
            transport=httpx.MockTransport(self._handler(seen, sample_asr_response)),
        )
        client = FishAudio(api_key="test-key", httpx_client=http)

        client.asr.transcribe(audio=b"fake_audio")

        assert "model" not in seen[0].headers

    def test_model_wins_over_request_options_header(self, sample_asr_response):
        seen = []
        http = httpx.Client(
            base_url="https://api.test.fish.audio",
            transport=httpx.MockTransport(self._handler(seen, sample_asr_response)),
        )
        client = FishAudio(api_key="test-key", httpx_client=http)

        client.asr.transcribe(
            audio=b"fake_audio",
            model="transcribe-1-pro",
            request_options=RequestOptions(additional_headers={"model": "other"}),
        )

        assert seen[0].headers["model"] == "transcribe-1-pro"

    async def test_model_is_sent_as_header_async(self, sample_asr_response):
        seen = []
        http = httpx.AsyncClient(
            base_url="https://api.test.fish.audio",
            transport=httpx.MockTransport(self._handler(seen, sample_asr_response)),
        )
        client = AsyncFishAudio(api_key="test-key", httpx_client=http)

        await client.asr.transcribe(audio=b"fake_audio", model="transcribe-1-pro")
        await client.asr.transcribe(audio=b"fake_audio")
        await client.close()

        assert seen[0].headers["model"] == "transcribe-1-pro"
        assert "model" not in seen[1].headers


class TestTranscribeProOptions:
    """The Pro model fields, checked on the body of the HTTP request that
    leaves the client: MessagePack, typed as the API requires."""

    @staticmethod
    def _sync(seen, response):
        def handler(request):
            seen.append(request)
            return httpx.Response(200, json=response)

        return FishAudio(
            api_key="test-key",
            httpx_client=httpx.Client(
                base_url="https://api.test.fish.audio",
                transport=httpx.MockTransport(handler),
            ),
        )

    @staticmethod
    def _async(seen, response):
        def handler(request):
            seen.append(request)
            return httpx.Response(200, json=response)

        return AsyncFishAudio(
            api_key="test-key",
            httpx_client=httpx.AsyncClient(
                base_url="https://api.test.fish.audio",
                transport=httpx.MockTransport(handler),
            ),
        )

    # No model, as before: the no-model notice is not what is tested here.
    @pytest.mark.filterwarnings("ignore::FutureWarning")
    def test_without_options_the_body_is_unchanged(self, sample_asr_response):
        # The exact bytes the SDK sent before these options existed.
        seen = []
        self._sync(seen, sample_asr_response).asr.transcribe(
            audio=b"fake_audio", language="en"
        )
        assert seen[0].content == ormsgpack.packb(
            {"audio": b"fake_audio", "ignore_timestamps": False, "language": "en"}
        )

    @pytest.mark.parametrize(
        ("options", "sent"),
        [
            ({"tag_audio_events": False}, {"tag_audio_events": False}),
            ({"diarize": False}, {"diarize": False}),
            ({"diarize": True}, {"diarize": True}),
            ({"diarize": "auto"}, {"diarize": "auto"}),
            ({"num_speakers": 2}, {"num_speakers": 2}),
            (
                {"min_speakers": 1, "max_speakers": 3},
                {"min_speakers": 1, "max_speakers": 3},
            ),
            ({"text_format": "spoken"}, {"text_format": "spoken"}),
            ({"verbatim": False}, {"verbatim": False}),
            (
                {"keyterms": ["Kubernetes", "Fish Audio"]},
                {"keyterms": ["Kubernetes", "Fish Audio"]},
            ),
            ({"keyterms": ("Fish Audio",)}, {"keyterms": ["Fish Audio"]}),
            ({"keyterms": []}, {"keyterms": []}),
        ],
    )
    def test_each_option_reaches_the_body_typed(
        self, sample_asr_response, options, sent
    ):
        seen = []
        self._sync(seen, sample_asr_response).asr.transcribe(
            audio=b"fake_audio", model="transcribe-2-pro", **options
        )
        body = ormsgpack.unpackb(seen[0].content)
        assert body == {"audio": b"fake_audio", "ignore_timestamps": False, **sent}
        for name, value in sent.items():
            assert type(body[name]) is type(value)  # bool stays bool, list an array

    def test_all_options_together(self, sample_asr_response):
        seen = []
        options = {
            "tag_audio_events": False,
            "diarize": True,
            "num_speakers": 2,
            "text_format": "written",
            "verbatim": True,
            "keyterms": ["Fish Audio"],
        }
        self._sync(seen, sample_asr_response).asr.transcribe(
            audio=b"a", model="transcribe-2-pro", include_timestamps=False, **options
        )
        assert ormsgpack.unpackb(seen[0].content) == {
            "audio": b"a",
            "ignore_timestamps": True,
            **options,
        }

    @pytest.mark.parametrize(
        "keyterms",
        [
            "Acme Secret Product",
            b"Acme Secret Product",
            {"terms": ["Acme Secret Product"]},
            {"Acme Secret Product"},
            (term for term in ["Acme Secret Product"]),
        ],
        ids=["str", "bytes", "dict", "set", "generator"],
    )
    def test_keyterms_not_a_sequence_of_terms_is_refused(
        self, sample_asr_response, keyterms
    ):
        seen = []
        client = self._sync(seen, sample_asr_response)
        with pytest.raises(TypeError, match="list of terms") as exc_info:
            client.asr.transcribe(
                audio=b"a", model="transcribe-2-pro", keyterms=keyterms
            )
        assert seen == []
        # A glossary can hold names that must not end up in logs.
        assert "Acme" not in str(exc_info.value)

    def test_keyterms_other_sequences_are_sent_as_an_array(self, sample_asr_response):
        import collections

        seen = []
        client = self._sync(seen, sample_asr_response)
        client.asr.transcribe(
            audio=b"a",
            model="transcribe-2-pro",
            keyterms=collections.UserList(["Fish Audio", ""]),
        )
        # The terms themselves are the API's to check.
        assert ormsgpack.unpackb(seen[0].content)["keyterms"] == ["Fish Audio", ""]

    @pytest.mark.asyncio
    async def test_async_sends_the_same_body(self, sample_asr_response):
        seen_sync, seen_async = [], []
        options = {
            "diarize": False,
            "tag_audio_events": False,
            "text_format": "spoken",
            "verbatim": False,
            "keyterms": ("Kubernetes",),
        }
        self._sync(seen_sync, sample_asr_response).asr.transcribe(
            audio=b"a", model="transcribe-2-pro", **options
        )
        client = self._async(seen_async, sample_asr_response)
        await client.asr.transcribe(audio=b"a", model="transcribe-2-pro", **options)
        assert seen_async[0].content == seen_sync[0].content
        assert ormsgpack.unpackb(seen_async[0].content)["keyterms"] == ["Kubernetes"]

    # No model, as before: the no-model notice is not what is tested here.
    @pytest.mark.filterwarnings("ignore::FutureWarning")
    @pytest.mark.asyncio
    async def test_async_without_options_the_body_is_unchanged(
        self, sample_asr_response
    ):
        seen = []
        await self._async(seen, sample_asr_response).asr.transcribe(audio=b"a")
        assert seen[0].content == ormsgpack.packb(
            {"audio": b"a", "ignore_timestamps": False}
        )

    @pytest.mark.asyncio
    async def test_async_keyterms_as_a_dict_is_refused(self, sample_asr_response):
        seen = []
        client = self._async(seen, sample_asr_response)
        with pytest.raises(TypeError, match="list of terms"):
            await client.asr.transcribe(
                audio=b"a", model="transcribe-2-pro", keyterms={"terms": ["Fish Audio"]}
            )
        assert seen == []

    def test_speaker_turns_parse(self):
        seen = []
        response = {
            "text": "<|speaker:0|> Hi. <|speaker:1|> [excited] Yes!",
            "duration": 4.2,
            "segments": [{"text": "Hi", "start": 0.08, "end": 0.4}],
            "speaker_turns": [
                {"speaker": "speaker:0", "text": "Hi.", "start": 0.08, "end": 0.4},
                {
                    "speaker": "speaker:1",
                    "text": "[excited] Yes!",
                    "start": 1.0,
                    "end": 1.6,
                },
            ],
            "request_id": "r",
        }
        result = self._sync(seen, response).asr.transcribe(
            audio=b"a", model="transcribe-2-pro"
        )
        assert [(t.speaker, t.text) for t in result.speaker_turns] == [
            ("speaker:0", "Hi."),
            ("speaker:1", "[excited] Yes!"),
        ]
