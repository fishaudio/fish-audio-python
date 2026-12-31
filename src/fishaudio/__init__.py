"""
Fish Audio Python SDK.

A professional Python SDK for Fish Audio's text-to-speech and voice cloning API.

Example:
    ```python
    from fishaudio import FishAudio, play, save

    # Initialize client
    client = FishAudio(api_key="your_api_key")

    # Generate speech
    audio = client.tts.convert(text="Hello, world!")

    # Play it
    play(audio)

    # Or save it
    save(audio, "output.mp3")

    # List available voices
    voices = client.voices.list()
    for voice in voices.items:
        print(f"{voice.title}: {voice.id}")
    ```
"""

from ._version import __version__
from .client import AsyncFishAudio, FishAudio
from .core.iterators import (
    AsyncAudioStream,
    AsyncTTSTimestampStream,
    AudioStream,
    TTSTimestampStream,
)
from .core.omit import OMIT
from .core.request_options import RequestOptions, RequestOptionsDict, RequestOptionsLike
from .core.websocket_options import WebSocketOptions
from .exceptions import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    ASRRealtimeError,
    AuthenticationError,
    BadRequestError,
    BatchTimeoutError,
    ConflictError,
    DependencyError,
    DuplexError,
    FishAudioError,
    NotFoundError,
    PaymentRequiredError,
    PermissionDeniedError,
    PermissionError,
    PlaybackError,
    RateLimitError,
    ServerError,
    TTSStreamError,
    UnprocessableEntityError,
    ValidationError,
    WebSocketConnectionError,
    WebSocketError,
)
from .resources.asr_realtime import ASRRealtimeStream, AsyncASRRealtimeStream
from .resources.duplex import AsyncDuplexStream, DuplexStream
from .types import (
    ASRContext,
    ASRContextItem,
    ASRFinalizeEvent,
    ASRRealtimeConfig,
    ASRResults,
    ASRTurnDetection,
    DuplexAudioConfig,
    DuplexBackchannel,
    DuplexPlayback,
    DuplexTurns,
    DuplexVoice,
    FlushEvent,
    ReferenceAudio,
    TextEvent,
    TTSAlignment,
    TTSConfig,
    TTSTimestampEvent,
    TTSTimestampResult,
    TTSTimestampSegment,
)
from .utils import play, save, stream

# Main exports
__all__ = [  # noqa: RUF022 - grouped by topic
    # Main clients
    "FishAudio",
    "AsyncFishAudio",
    # Utilities
    "play",
    "save",
    "stream",
    # Audio streams
    "AudioStream",
    "AsyncAudioStream",
    "TTSTimestampStream",
    "AsyncTTSTimestampStream",
    # Realtime speech-to-text sessions
    "ASRRealtimeStream",
    "AsyncASRRealtimeStream",
    # Duplex API Converse sessions
    "DuplexStream",
    "AsyncDuplexStream",
    # Configuration
    "ASRContext",
    "ASRRealtimeConfig",
    "ASRResults",
    "ASRTurnDetection",
    "DuplexAudioConfig",
    "DuplexBackchannel",
    "DuplexPlayback",
    "DuplexTurns",
    "DuplexVoice",
    "RequestOptions",
    "RequestOptionsDict",
    "RequestOptionsLike",
    "OMIT",
    "TTSConfig",
    "WebSocketOptions",
    # Types
    "ASRContextItem",
    "ASRFinalizeEvent",
    "FlushEvent",
    "ReferenceAudio",
    "TextEvent",
    "TTSAlignment",
    "TTSTimestampEvent",
    "TTSTimestampResult",
    "TTSTimestampSegment",
    # Exceptions
    "APIConnectionError",
    "APIError",
    "APITimeoutError",
    "ASRRealtimeError",
    "AuthenticationError",
    "BadRequestError",
    "BatchTimeoutError",
    "ConflictError",
    "DependencyError",
    "DuplexError",
    "FishAudioError",
    "NotFoundError",
    "PaymentRequiredError",
    "PermissionDeniedError",
    "PermissionError",
    "PlaybackError",
    "RateLimitError",
    "ServerError",
    "TTSStreamError",
    "UnprocessableEntityError",
    "ValidationError",
    "WebSocketConnectionError",
    "WebSocketError",
    # Version
    "__version__",
]
