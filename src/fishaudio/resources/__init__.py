"""Namespace resource clients."""

from .account import AccountClient, AsyncAccountClient
from .asr import ASRClient, AsyncASRClient
from .auth import AsyncAuthClient, AsyncAuthTokensClient, AuthClient, AuthTokensClient
from .tts import AsyncTTSClient, TTSClient
from .voices import AsyncVoicesClient, VoicesClient

__all__ = [  # noqa: RUF022 - grouped by topic
    # Sync clients
    "AccountClient",
    "ASRClient",
    "AuthClient",
    "AuthTokensClient",
    "TTSClient",
    "VoicesClient",
    # Async clients
    "AsyncAccountClient",
    "AsyncASRClient",
    "AsyncAuthClient",
    "AsyncAuthTokensClient",
    "AsyncTTSClient",
    "AsyncVoicesClient",
]
