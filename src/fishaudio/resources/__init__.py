"""Namespace resource clients."""

from .account import AccountClient, AsyncAccountClient
from .asr import ASRClient, AsyncASRClient
from .duplex import AsyncDuplexClient, DuplexClient
from .tts import AsyncTTSClient, TTSClient
from .voices import AsyncVoicesClient, VoicesClient

__all__ = [  # noqa: RUF022 - grouped by topic
    # Sync clients
    "AccountClient",
    "ASRClient",
    "DuplexClient",
    "TTSClient",
    "VoicesClient",
    # Async clients
    "AsyncAccountClient",
    "AsyncASRClient",
    "AsyncDuplexClient",
    "AsyncTTSClient",
    "AsyncVoicesClient",
]
