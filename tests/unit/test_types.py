"""Tests for type definitions."""

import typing
from decimal import Decimal

import pytest
from pydantic import ValidationError

from fishaudio.types import (
    ASRResponse,
    ASRSegment,
    Credits,
    Package,
    PaginatedResponse,
    Prosody,
    ReferenceAudio,
    SpeakerTurn,
    StartEvent,
    TTSConfig,
    TTSRequest,
    Voice,
)
from fishaudio.types.shared import LatencyMode


class TestVoice:
    """Test Voice model."""

    def test_voice_from_dict(self, sample_voice_response):
        voice = Voice.model_validate(sample_voice_response)
        assert voice.id == "voice123"
        assert voice.title == "Test Voice"
        assert voice.type == "tts"
        assert voice.state == "trained"
        assert len(voice.tags) == 2
        assert voice.author.id == "author123"

    def test_voice_alias_mapping(self, sample_voice_response):
        # Test that _id gets mapped to id
        voice = Voice.model_validate(sample_voice_response)
        assert voice.id == sample_voice_response["_id"]

    def test_voice_with_only_the_fields_the_api_requires(self, sample_voice_response):
        # The API reference gives these a default and allows train_mode "full".
        for field in (
            "description",
            "cover_image",
            "samples",
            "languages",
            "lock_visibility",
        ):
            del sample_voice_response[field]
        sample_voice_response["train_mode"] = "full"

        voice = Voice.model_validate(sample_voice_response)

        assert voice.train_mode == "full"
        assert voice.description == ""
        assert voice.samples == []


class TestPaginatedResponse:
    """Test PaginatedResponse model."""

    def test_paginated_voices(self, sample_paginated_voices_response):
        paginated = PaginatedResponse[Voice].model_validate(
            sample_paginated_voices_response
        )
        assert paginated.total == 1
        assert len(paginated.items) == 1
        assert isinstance(paginated.items[0], Voice)
        assert paginated.items[0].id == "voice123"

    def test_paging_fields(self, sample_paginated_voices_response):
        # The paging fields the public voice library sends on its last reachable page.
        body = {
            **sample_paginated_voices_response,
            "total": 1020,
            "has_more": False,
            "total_is_exact": False,
            "window_limited": True,
            "max_offset": 1000,
            "accessible_upper_bound": 1020,
        }
        page = PaginatedResponse[Voice].model_validate(body)
        assert page.has_more is False
        assert page.total_is_exact is False
        assert page.window_limited is True
        assert page.max_offset == 1000
        assert page.accessible_upper_bound == 1020

        # A response without them (or with nulls) still parses; nothing is filled in.
        for absent in ({}, dict.fromkeys(body.keys() - {"total", "items"})):
            page = PaginatedResponse[Voice].model_validate(
                {**sample_paginated_voices_response, **absent}
            )
            assert page.total == 1
            assert (
                page.has_more,
                page.total_is_exact,
                page.window_limited,
                page.max_offset,
                page.accessible_upper_bound,
            ) == (None, None, None, None, None)


class TestASRTypes:
    """Test ASR-related types."""

    def test_asr_segment(self):
        segment = ASRSegment(text="Hello", start=0.0, end=0.5)
        assert segment.text == "Hello"
        assert segment.start == 0.0
        assert segment.end == 0.5

    def test_speaker_turn(self):
        turn = SpeakerTurn(speaker="speaker:0", text="Hello", start=0.24, end=0.64)
        assert turn.speaker == "speaker:0"
        assert turn.text == "Hello"
        assert turn.start == 0.24
        assert turn.end == 0.64

    def test_asr_response(self, sample_asr_response):
        response = ASRResponse.model_validate(sample_asr_response)
        assert response.text == "Hello world"
        assert response.duration == 1.5
        assert len(response.segments) == 2
        assert isinstance(response.segments[0], ASRSegment)
        # Fields the API did not return default to None
        assert response.language is None
        assert response.language_code is None
        assert response.request_id is None
        assert response.speaker_turns is None

    def test_asr_response_standard_model(self, sample_asr_standard_response):
        """transcribe-1 returns the language but no request_id or speaker_turns."""
        response = ASRResponse.model_validate(sample_asr_standard_response)
        assert response.text == "Hello, world."
        assert response.duration == 1.62
        assert response.language == "English"
        assert response.language_code == "en"
        assert response.request_id is None
        assert response.speaker_turns is None
        assert response.model_dump(exclude_none=True) == sample_asr_standard_response

    def test_asr_response_pro_model(self, sample_asr_pro_response):
        """transcribe-1-pro also returns request_id and speaker_turns."""
        response = ASRResponse.model_validate(sample_asr_pro_response)
        assert response.duration == 3.5
        assert response.language == "English"
        assert response.language_code == "en"
        assert response.request_id == "0b9e4f5c-7d2a-4f1e-9c3b-5a8d6e2f1c07"
        assert len(response.segments) == 4
        assert response.speaker_turns is not None
        assert len(response.speaker_turns) == 2
        assert all(isinstance(turn, SpeakerTurn) for turn in response.speaker_turns)
        first, second = response.speaker_turns
        assert (first.speaker, first.text, first.start, first.end) == (
            "speaker:0",
            "Hello there.",
            0.24,
            1.2,
        )
        assert (second.speaker, second.text, second.start, second.end) == (
            "speaker:1",
            "Hi back.",
            1.8,
            3.1,
        )
        # Every field of the API response is kept
        assert response.model_dump() == sample_asr_pro_response

    def test_asr_response_empty_speaker_turns(self, sample_asr_pro_response):
        """An empty speaker_turns list (no speech) stays a list, not None."""
        sample_asr_pro_response.update(text="", segments=[], speaker_turns=[])
        response = ASRResponse.model_validate(sample_asr_pro_response)
        assert response.speaker_turns == []


class TestAccountTypes:
    """Test account-related types."""

    def test_credits(self, sample_credits_response):
        credits = Credits.model_validate(sample_credits_response)
        assert credits.id == "credit123"
        assert credits.user_id == "user123"
        assert isinstance(credits.credit, Decimal)
        assert credits.credit == Decimal("100.50")

    def test_package(self, sample_package_response):
        package = Package.model_validate(sample_package_response)
        assert package.id == "package123"
        assert package.total == 1000
        assert package.balance == 750


class TestTTSTypes:
    """Test TTS-related types."""

    def test_reference_audio(self):
        ref = ReferenceAudio(audio=b"audio_data", text="Sample text")
        assert ref.audio == b"audio_data"
        assert ref.text == "Sample text"

    def test_prosody_defaults(self):
        prosody = Prosody()
        assert prosody.speed == 1.0
        assert prosody.volume == 0.0

    def test_prosody_custom(self):
        prosody = Prosody(speed=1.5, volume=0.5)
        assert prosody.speed == 1.5
        assert prosody.volume == 0.5

    def test_prosody_unset_normalize_loudness_is_never_sent(self):
        # The WebSocket start event is serialized without exclude_none, so an
        # unset value must be dropped by Prosody itself, not sent as nil.
        request = TTSRequest(text="hi", prosody=Prosody(speed=1.2))
        assert "normalize_loudness" not in request.model_dump()["prosody"]
        start = StartEvent(request=request).model_dump()
        assert start["request"]["prosody"] == {"speed": 1.2, "volume": 0.0}

    def test_prosody_normalize_loudness_false_is_sent_and_kept_by_speed(self):
        base = Prosody(volume=-3, normalize_loudness=False)
        request = TTSRequest(text="hi", prosody=base)
        start = StartEvent(request=request).model_dump()
        assert start["request"]["prosody"]["normalize_loudness"] is False
        assert request.model_dump(exclude_none=True)["prosody"] == {
            "speed": 1.0,
            "volume": -3.0,
            "normalize_loudness": False,
        }
        overridden = Prosody.from_speed_override(1.5, base=base)
        assert overridden.normalize_loudness is False
        assert overridden.volume == -3.0

    def test_speed_override_out_of_range_keeps_base_and_names_speed(self):
        base = Prosody(volume=-3, normalize_loudness=False)
        with pytest.raises(
            ValueError, match=r"^speed must be a number from 0\.5 to 2\.0, not 3$"
        ):
            Prosody.from_speed_override(3, base=base)

    def test_speed_override_other_field_error_is_not_blamed_on_speed(self):
        base = Prosody.model_construct(volume=99.0, normalize_loudness=None)
        with pytest.raises(ValidationError, match="volume"):
            Prosody.from_speed_override(1.0, base=base)

    def test_tts_config_defaults(self):
        """Test TTSConfig default values including new parameters."""
        config = TTSConfig()
        # Existing defaults
        assert config.format == "mp3"
        assert config.mp3_bitrate == 128
        assert config.opus_bitrate == -1000
        assert config.normalize is True
        assert config.chunk_length == 200
        assert config.latency == "balanced"
        assert config.top_p == 0.7
        assert config.temperature == 0.7
        # New parameter defaults
        assert config.max_new_tokens == 1024
        assert config.repetition_penalty == 1.2
        assert config.min_chunk_length == 50
        assert config.condition_on_previous_chunks is True
        assert config.early_stop_threshold == 1.0

    def test_tts_config_custom_new_parameters(self):
        """Test TTSConfig with custom values for new parameters."""
        config = TTSConfig(
            max_new_tokens=2048,
            repetition_penalty=1.5,
            min_chunk_length=100,
            condition_on_previous_chunks=False,
            early_stop_threshold=0.8,
        )
        assert config.max_new_tokens == 2048
        assert config.repetition_penalty == 1.5
        assert config.min_chunk_length == 100
        assert config.condition_on_previous_chunks is False
        assert config.early_stop_threshold == 0.8

    def test_latency_mode_names_every_api_value(self):
        """LatencyMode offers the three values the API accepts, including low."""
        assert set(typing.get_args(LatencyMode)) == {"low", "normal", "balanced"}

    @pytest.mark.parametrize("latency", ["low", "normal", "balanced"])
    def test_tts_config_and_request_accept_latency(self, latency):
        """TTSConfig and TTSRequest accept each latency value."""
        assert TTSConfig(latency=latency).latency == latency
        assert TTSRequest(text="Hi", latency=latency).latency == latency

    def test_tts_config_rejects_unknown_latency(self):
        """A latency value the API does not know is rejected before sending."""
        with pytest.raises(ValidationError):
            TTSConfig(latency="fastest")  # ty: ignore[invalid-argument-type]

    def test_tts_request_defaults(self):
        """Test TTSRequest default values including new parameters."""
        request = TTSRequest(text="Hello world")
        # Existing defaults
        assert request.text == "Hello world"
        assert request.format == "mp3"
        assert request.chunk_length == 200
        assert request.latency == "balanced"
        # New parameter defaults
        assert request.max_new_tokens == 1024
        assert request.repetition_penalty == 1.2
        assert request.min_chunk_length == 50
        assert request.condition_on_previous_chunks is True
        assert request.early_stop_threshold == 1.0

    def test_tts_request_custom_new_parameters(self):
        """Test TTSRequest with custom values for new parameters."""
        request = TTSRequest(
            text="Hello world",
            max_new_tokens=512,
            repetition_penalty=1.0,
            min_chunk_length=25,
            condition_on_previous_chunks=False,
            early_stop_threshold=0.5,
        )
        assert request.max_new_tokens == 512
        assert request.repetition_penalty == 1.0
        assert request.min_chunk_length == 25
        assert request.condition_on_previous_chunks is False
        assert request.early_stop_threshold == 0.5


class TestVoiceVisibility:
    """Test Voice model with updated visibility."""

    def test_voice_with_unlist_visibility(self, sample_voice_response):
        """Test Voice model with 'unlist' visibility."""
        sample_voice_response["visibility"] = "unlist"
        voice = Voice.model_validate(sample_voice_response)
        assert voice.visibility == "unlist"


def test_tts_request_sends_opus_bitrate_in_bps():
    assert TTSRequest(text="hi", format="opus").model_dump()["opus_bitrate"] == -1000
    assert TTSRequest(text="hi", opus_bitrate=32).model_dump()["opus_bitrate"] == 32000
    assert TTSRequest(text="hi", opus_bitrate=64).model_dump()["opus_bitrate"] == 64000
    assert (
        TTSRequest(text="hi", opus_bitrate=-1000).model_dump()["opus_bitrate"] == -1000
    )
