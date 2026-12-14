"""Namespace resource clients."""

from .account import AccountClient, AsyncAccountClient
from .asr import ASRClient, AsyncASRClient
from .auth import AsyncAuthClient, AsyncAuthTokensClient, AuthClient, AuthTokensClient
from .duplex import AsyncDuplexClient, DuplexClient
from .tts import AsyncTTSClient, TTSClient
from .voices import AsyncVoicesClient, VoicesClient

__all__ = [  # noqa: RUF022 - grouped by topic
    # Sync clients
    "AccountClient",
    "ASRClient",
    "AuthClient",
    "AuthTokensClient",
    "DuplexClient",
    "TTSClient",
    "VoicesClient",
    # Async clients
    "AsyncAccountClient",
    "AsyncASRClient",
    "AsyncAuthClient",
    "AsyncAuthTokensClient",
    "AsyncDuplexClient",
    "AsyncTTSClient",
    "AsyncVoicesClient",
]
