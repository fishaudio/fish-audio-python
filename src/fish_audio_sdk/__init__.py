import warnings

from .apis import Session
from .exceptions import HttpCodeErr, WebSocketErr
from .schemas import (
    APICreditEntity,
    ASRRequest,
    CloseEvent,
    ModelEntity,
    PaginatedResponse,
    Prosody,
    ReferenceAudio,
    StartEvent,
    TextEvent,
    TTSRequest,
)
from .websocket import AsyncWebSocketSession, WebSocketSession

warnings.warn(
    "fish_audio_sdk is deprecated: use the fishaudio package, which the same "
    "fish-audio-sdk install provides (from fishaudio import FishAudio). "
    "Migration guide: https://docs.fish.audio/archive/python-sdk-legacy/migration-guide",
    DeprecationWarning,
    stacklevel=2,
)

__all__ = [
    "APICreditEntity",
    "ASRRequest",
    "AsyncWebSocketSession",
    "CloseEvent",
    "HttpCodeErr",
    "ModelEntity",
    "PaginatedResponse",
    "Prosody",
    "ReferenceAudio",
    "Session",
    "StartEvent",
    "TTSRequest",
    "TextEvent",
    "WebSocketErr",
    "WebSocketSession",
]
