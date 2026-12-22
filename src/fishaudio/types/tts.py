"""TTS-related types."""

from typing import Annotated, Literal, Optional

import httpx
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    ValidationError,
    field_serializer,
    model_serializer,
)

from .shared import AudioFormat, LatencyMode, _get_response_headers


class ReferenceAudio(BaseModel):
    """Reference audio for voice cloning/style.

    Attributes:
        audio: Audio file bytes for the reference sample
        text: Transcription of what is spoken in the reference audio. Should match exactly
            what's spoken and include punctuation for proper prosody.
    """

    audio: bytes
    text: str


class Prosody(BaseModel):
    """Speech prosody settings (speed, volume and loudness normalization).

    Attributes:
        speed: Speech speed multiplier. Range: 0.5-2.0. Default: 1.0.
            For example, 1.5 = 50% faster, 0.8 = 20% slower
        volume: Volume adjustment in decibels. Range: -20.0 to 20.0. Default: 0.0 (no change).
            Positive values increase volume, negative values decrease it.
        normalize_loudness: Whether the API evens out the loudness of the output.
            None (the default) leaves it out, and the API normalizes; False turns
            it off. It applies on s3-pro and the S2 family; s1 accepts it with no
            effect.
    """

    speed: Annotated[float, Field(ge=0.5, le=2.0)] = 1.0
    volume: Annotated[float, Field(ge=-20.0, le=20.0)] = 0.0
    normalize_loudness: Optional[bool] = None

    @classmethod
    def from_speed_override(
        cls, speed: float, base: Optional["Prosody"] = None
    ) -> "Prosody":
        """
        Create Prosody with speed override, preserving the rest of base.

        Args:
            speed: Speed value to use
            base: Base prosody to preserve volume and normalize_loudness from (if any)

        Returns:
            New Prosody instance with overridden speed

        Raises:
            ValueError: speed is not a number from 0.5 to 2.0.
        """
        try:
            if base:
                return cls(
                    speed=speed,
                    volume=base.volume,
                    # getattr: a Prosody pickled before this field has no attribute.
                    normalize_loudness=getattr(base, "normalize_loudness", None),
                )
            return cls(speed=speed)
        except ValidationError as exc:
            if any(error["loc"] != ("speed",) for error in exc.errors()):
                raise
            raise ValueError(
                f"speed must be a number from 0.5 to 2.0, not {speed!r}"
            ) from None

    @model_serializer(mode="wrap")
    def _omit_unset_normalize_loudness(self, handler: SerializerFunctionWrapHandler):
        # Unset must not reach the API as null, including in the WebSocket
        # start event, which is serialized without exclude_none.
        # No return annotation: see TTSRequest._omit_unset_language.
        data = handler(self)
        if getattr(self, "normalize_loudness", None) is None:
            data.pop("normalize_loudness", None)
        return data


class TTSConfig(BaseModel):
    """
    TTS generation configuration.

    Reusable configuration for text-to-speech requests. Create once, use multiple times.
    All parameters have sensible defaults.

    Attributes:
        format: Audio output format. Options: "mp3", "wav", "pcm", "opus". Default: "mp3"
        sample_rate: Audio sample rate in Hz. If None, uses format-specific default.
        mp3_bitrate: MP3 bitrate in kbps. Options: 64, 128, 192. Default: 128
        opus_bitrate: Opus bitrate in kbps. Options: -1000 (automatic), 24, 32, 48, 64.
            Defaults to -1000, the same as the API
        normalize: Whether to normalize/clean the input text. Default: True
        language: BCP-47 tag of the text's language, such as "en", "es-MX" or "zh-CN".
            Only changes how text normalization spells out numbers, dates, units
            and symbols (and word-timestamp alignment); it does not change the
            voice or accent. Sent as given; the API checks it. Default: None
            (not sent, the API detects the language of each chunk)
        chunk_length: Characters per generation chunk. Range: 100-300. Default: 200.
            Lower values = faster initial response, higher values = better quality
        latency: Generation mode. Options: "normal" (higher quality), "balanced" (faster),
            "low" (earlier first audio on s3-pro). Default: "balanced"
        reference_id: Voice model ID from fish.audio (e.g., "802e3bc2b27e49c2995d23ef70e6ac89").
            Find IDs in voice URLs or via voices.list()
        references: List of reference audio samples for instant voice cloning. Default: []
        prosody: Speech speed, volume and loudness normalization. Default: None (uses natural prosody)
        top_p: Nucleus sampling parameter for token selection. Range: 0.0-1.0. Default: 0.7
        temperature: Randomness in generation. Range: 0.0-1.0. Default: 0.7.
            Higher = more varied, lower = more consistent
        max_new_tokens: Maximum number of tokens to generate. Default: 1024
        repetition_penalty: Penalty for repeated tokens. Default: 1.2
        min_chunk_length: Minimum chunk length for generation. Default: 50
        condition_on_previous_chunks: Whether to condition generation on previous chunks. Default: True
        early_stop_threshold: Threshold for early stopping. Default: 1.0
    """

    # Audio output settings
    format: AudioFormat = "mp3"
    sample_rate: Optional[int] = None
    mp3_bitrate: Literal[64, 128, 192] = 128
    opus_bitrate: Literal[-1000, 24, 32, 48, 64] = -1000
    normalize: bool = True
    language: Optional[str] = None

    # Generation settings
    chunk_length: Annotated[int, Field(ge=100, le=300, strict=True)] = 200
    latency: LatencyMode = "balanced"

    # Voice/style settings
    reference_id: Optional[str] = None
    references: list[ReferenceAudio] = []
    prosody: Optional[Prosody] = None

    # Model parameters
    top_p: Annotated[float, Field(ge=0.0, le=1.0)] = 0.7
    temperature: Annotated[float, Field(ge=0.0, le=1.0)] = 0.7

    # Advanced generation parameters
    max_new_tokens: int = 1024
    repetition_penalty: float = 1.2
    min_chunk_length: int = 50
    condition_on_previous_chunks: bool = True
    early_stop_threshold: float = 1.0


class TTSRequest(BaseModel):
    """
    Request parameters for text-to-speech generation.

    This model is used internally for WebSocket streaming.
    For the HTTP API, parameters are passed directly to methods.

    Attributes:
        text: Text to synthesize into speech
        chunk_length: Characters per generation chunk. Range: 100-300. Default: 200
        format: Audio output format. Options: "mp3", "wav", "pcm", "opus". Default: "mp3"
        sample_rate: Audio sample rate in Hz. If None, uses format-specific default
        mp3_bitrate: MP3 bitrate in kbps. Options: 64, 128, 192. Default: 128
        opus_bitrate: Opus bitrate in kbps. Options: -1000 (automatic), 24, 32, 48, 64.
            Defaults to -1000, the same as the API
        references: List of reference audio samples for voice cloning. Default: []
        reference_id: Voice model ID for using a specific voice. Default: None
        normalize: Whether to normalize/clean the input text. Default: True
        language: BCP-47 tag of the text's language for text normalization.
            Defaults to None, which leaves the field out of the request
        latency: Generation mode. Options: "normal", "balanced". Default: "balanced"
            "low" is also accepted; it gives earlier first audio on s3-pro.
        prosody: Speech speed, volume and loudness normalization. Default: None
        top_p: Nucleus sampling for token selection. Range: 0.0-1.0. Default: 0.7
        temperature: Randomness in generation. Range: 0.0-1.0. Default: 0.7
        max_new_tokens: Maximum number of tokens to generate. Default: 1024
        repetition_penalty: Penalty for repeated tokens. Default: 1.2
        min_chunk_length: Minimum chunk length for generation. Default: 50
        condition_on_previous_chunks: Whether to condition generation on previous chunks. Default: True
        early_stop_threshold: Threshold for early stopping. Default: 1.0
    """

    text: str
    chunk_length: Annotated[int, Field(ge=100, le=300, strict=True)] = 200
    format: AudioFormat = "mp3"
    sample_rate: Optional[int] = None
    mp3_bitrate: Literal[64, 128, 192] = 128
    opus_bitrate: Literal[-1000, 24, 32, 48, 64] = -1000
    references: list[ReferenceAudio] = []
    reference_id: Optional[str] = None
    normalize: bool = True
    language: Optional[str] = None
    latency: LatencyMode = "balanced"
    prosody: Optional[Prosody] = None
    top_p: Annotated[float, Field(ge=0.0, le=1.0)] = 0.7
    temperature: Annotated[float, Field(ge=0.0, le=1.0)] = 0.7
    max_new_tokens: int = 1024
    repetition_penalty: float = 1.2
    min_chunk_length: int = 50
    condition_on_previous_chunks: bool = True
    early_stop_threshold: float = 1.0

    @field_serializer("opus_bitrate")
    def _opus_bitrate_bps(self, value: int) -> int:
        # The API takes opus_bitrate in bps (24000, 32000, ...); -1000 means auto.
        return value * 1000 if value > 0 else value

    @model_serializer(mode="wrap")
    def _omit_unset_language(self, handler: SerializerFunctionWrapHandler):
        # An unset language must not reach the API as null, including in the
        # WebSocket start event, which is serialized without exclude_none.
        # No return annotation: Pydantic would publish it as the
        # serialization schema in place of the model's fields.
        data = handler(self)
        # getattr: a request pickled before language existed has no attribute.
        if getattr(self, "language", None) is None:
            data.pop("language", None)
        return data


# WebSocket event types for streaming TTS
class StartEvent(BaseModel):
    """WebSocket start event to initiate TTS streaming.

    Attributes:
        event: Event type identifier, always "start"
        request: TTS configuration for the streaming session
    """

    event: Literal["start"] = "start"
    request: TTSRequest


class TextEvent(BaseModel):
    """WebSocket event to send a text chunk for synthesis.

    Attributes:
        event: Event type identifier, always "text"
        text: Text chunk to synthesize
    """

    event: Literal["text"] = "text"
    text: str


class FlushEvent(BaseModel):
    """WebSocket event to force immediate audio generation from buffered text.

    Use this to ensure all buffered text is synthesized without waiting for more input.

    Attributes:
        event: Event type identifier, always "flush"
    """

    event: Literal["flush"] = "flush"


class CloseEvent(BaseModel):
    """WebSocket event to end the streaming session.

    Attributes:
        event: Event type identifier, always "stop"
    """

    event: Literal["stop"] = "stop"


# Text-to-speech with timestamps
class TTSTimestampSegment(BaseModel):
    """Timing of one piece of text (usually a word) in generated speech.

    Attributes:
        text: The text covered by this entry. Punctuation is not included, and
            languages written without spaces are split per character.
        start: Start time in seconds
        end: End time in seconds
    """

    model_config = ConfigDict(extra="allow")

    text: str
    start: float
    end: float


class TTSAlignment(BaseModel):
    """Timing snapshot for one text chunk.

    Attributes:
        segments: Timing entries produced so far, with times measured from the
            start of the chunk's audio
        audio_duration: Seconds of the chunk's audio rendered so far
    """

    model_config = ConfigDict(extra="allow")

    segments: list[TTSTimestampSegment]
    audio_duration: float


class TTSTimestampEvent(BaseModel):
    """One event from a text-to-speech stream with timestamps.

    Audio and timing travel together but are not aligned to each other: `audio`
    is the next piece of the audio file, while `alignment` is the newest timing
    snapshot for the text chunk `chunk_seq`. Each snapshot replaces the earlier
    one for the same chunk. The stream objects do this bookkeeping for you and
    expose the result as `segments`.

    Attributes:
        audio: Next audio bytes. Join them in arrival order to get the complete
            audio. May be empty on a closing event that only corrects timings.
        content: Text of the chunk that `alignment` describes. Long input is
            split into several chunks.
        alignment: Newest timing snapshot for chunk `chunk_seq`, or None when
            there is none yet or the API cannot time this text
        chunk_seq: Index of the text chunk that `content` and `alignment` describe
        chunk_audio_offset_sec: Where that chunk starts in the complete audio,
            in seconds
    """

    model_config = ConfigDict(extra="allow")

    audio: bytes
    content: str = ""
    alignment: Optional[TTSAlignment] = None
    chunk_seq: int = 0
    chunk_audio_offset_sec: float = 0.0

    @property
    def segments(self) -> list[TTSTimestampSegment]:
        """This event's snapshot with times measured from the start of the complete audio."""
        if self.alignment is None:
            return []
        offset = self.chunk_audio_offset_sec
        return [
            TTSTimestampSegment(
                text=segment.text,
                start=segment.start + offset,
                end=segment.end + offset,
            )
            for segment in self.alignment.segments
        ]


class TTSTimestampResult(BaseModel):
    """Complete audio together with the timing of its text.

    The API cannot always time the text, for example when it contains no words
    (only punctuation or a sound tag such as "[sigh]"). The audio is complete
    in that case too, but `segments` is empty and `duration` is None. Parts of
    a long text can also be missing from `segments` for the same reason.

    Attributes:
        audio: Complete audio as bytes
        segments: Timing entries (usually words) in speaking order, with times
            in seconds from the start of `audio`. Empty when the API returned
            no timings.
        duration: Length of `audio` in seconds as reported by the API, or None
            when the API did not report it. The API reports it together with
            the timings, so it is None when the end of the audio has no
            timings. It is never measured from `audio`; decode the audio if you
            need its length in that case.
    """

    audio: bytes
    segments: list[TTSTimestampSegment]
    duration: Optional[float] = None

    @property
    def headers(self) -> httpx.Headers:
        """Headers of the HTTP response, for example ``x-fish-trace-id``.

        Empty on a model that was created without a response.
        """
        return _get_response_headers(self)
