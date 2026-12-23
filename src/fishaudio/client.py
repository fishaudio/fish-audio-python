"""Main Fish Audio client classes."""

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, Optional

import httpx

from .core import (
    AsyncClientWrapper,
    ClientWrapper,
    FileInput,
    RequestOptionsLike,
)
from .core._lost import OTHER
from .core._secret import secret as _secret
from .resources import (
    AccountClient,
    ASRClient,
    AsyncAccountClient,
    AsyncASRClient,
    AsyncAuthClient,
    AsyncDuplexClient,
    AsyncTTSClient,
    AsyncVoicesClient,
    AuthClient,
    DuplexClient,
    TTSClient,
    VoicesClient,
)

if TYPE_CHECKING:
    from .resources.agents import AgentsClient, AsyncAgentsClient


def _check_path(path: str) -> None:
    """The client sends the API key along, so only to its own base URL."""
    if not path.startswith("/") or path.startswith("//"):
        raise ValueError(f"path must start with one '/', such as '/model': {path!r}")
    if "?" in path:
        raise ValueError(f"Pass the query parameters of the path as query: {path!r}")


class FishAudio:
    """
    Synchronous Fish Audio API client.

    Example:
        ```python
        from fishaudio import FishAudio

        client = FishAudio(api_key="your_api_key")

        # Generate speech
        audio = client.tts.convert(text="Hello world")
        with open("output.mp3", "wb") as f:
            f.write(audio)

        # List voices
        voices = client.voices.list(page_size=20)
        print(f"{len(voices.items)} voices on this page")
        ```
    """

    def __init__(
        self,
        *,
        api_key: Optional[str] = None,
        base_url: str = "https://api.fish.audio",
        timeout: float = 240.0,
        httpx_client: Optional[httpx.Client] = None,
    ):
        """
        Initialize Fish Audio client.

        Args:
            api_key: API key (can also use FISH_API_KEY env var)
            base_url: API base URL
            timeout: Seconds to wait for a connection, or for the next bytes of
                a response
            httpx_client: Optional custom HTTP client. It keeps its own timeout,
                and its own base URL if it has one
        """
        api_key = _secret(api_key)  # not shown in the locals of a traceback
        self._client_wrapper = ClientWrapper(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            httpx_client=httpx_client,
        )

        # Lazy-loaded namespace clients
        self._tts: Optional[TTSClient] = None
        self._asr: Optional[ASRClient] = None
        self._duplex: Optional[DuplexClient] = None
        self._voices: Optional[VoicesClient] = None
        self._account: Optional[AccountClient] = None
        self._auth: Optional[AuthClient] = None
        self._agents: Optional[AgentsClient] = None

    @property
    def tts(self) -> TTSClient:
        """Access TTS (text-to-speech) operations."""
        if self._tts is None:
            self._tts = TTSClient(self._client_wrapper)
        return self._tts

    @property
    def asr(self) -> ASRClient:
        """Access ASR (speech-to-text) operations."""
        if self._asr is None:
            self._asr = ASRClient(self._client_wrapper)
        return self._asr

    @property
    def duplex(self) -> DuplexClient:
        """Access Duplex API Converse sessions."""
        if self._duplex is None:
            self._duplex = DuplexClient(self._client_wrapper)
        return self._duplex

    @property
    def voices(self) -> VoicesClient:
        """Access voice management operations."""
        if self._voices is None:
            self._voices = VoicesClient(self._client_wrapper)
        return self._voices

    @property
    def account(self) -> AccountClient:
        """Access account/billing operations."""
        if self._account is None:
            self._account = AccountClient(self._client_wrapper)
        return self._account

    @property
    def auth(self) -> AuthClient:
        """Access token operations: one-time tokens for browser and app clients."""
        if self._auth is None:
            self._auth = AuthClient(self._client_wrapper)
        return self._auth

    @property
    def agents(self) -> "AgentsClient":
        """Access voice agent operations."""
        if self._agents is None:
            # Imported on first use: its many types would slow `import fishaudio`.
            from .resources.agents import AgentsClient

            self._agents = AgentsClient(self._client_wrapper)
        return self._agents

    def request(
        self,
        method: str,
        path: str,
        *,
        query: Optional[Mapping[str, Any]] = None,
        body: Any = None,
        form: Optional[Mapping[str, Any]] = None,
        files: Optional[Mapping[str, FileInput]] = None,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> httpx.Response:
        """
        Call an endpoint of the API that this version of the SDK has no method
        for. It is authenticated and raises the same errors as any other call.

        Args:
            method: HTTP method
            path: Path of the endpoint, such as ``/v1/agent/agents``
            query: Query parameters
            body: JSON body. Not together with a form or files
            form: Form fields, sent as multipart/form-data
            files: Files to upload, by form field: a ``Path``, an open binary
                file with a file name, or a tuple of file name, content and
                optionally content type, such as ``("faq.md", stream)``. The API
                needs the file's name: content without one raises TypeError
            request_options: Request-level overrides. A GET is sent again up to
                ``max_retries`` times, anything else is sent once

        Returns:
            The successful response

        Example:
            ```python
            response = client.request("GET", "/v1/agent/llm-models")
            print(response.json())
            ```
        """
        _check_path(path)
        return self._client_wrapper.send(
            method,
            path,
            query=query,
            body=body,
            form=form,
            # Without a file a form is still multipart, as in the other SDKs:
            # some endpoints refuse a urlencoded one.
            files={} if form is not None and files is None else files,
            retry="read" if method.upper() == "GET" else "never",
            request_options=request_options,
            lost=OTHER,
        )

    def close(self) -> None:
        """Close the HTTP client. One you passed in stays open: close it yourself."""
        self._client_wrapper.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


class AsyncFishAudio:
    """
    Asynchronous Fish Audio API client.

    Example:
        ```python
        import asyncio

        from fishaudio import AsyncFishAudio

        async def main():
            client = AsyncFishAudio(api_key="your_api_key")

            # Generate speech
            audio = await client.tts.convert(text="Hello world")
            with open("output.mp3", "wb") as f:
                f.write(audio)

            # List voices
            voices = await client.voices.list(page_size=20)
            print(f"{len(voices.items)} voices on this page")

        asyncio.run(main())
        ```
    """

    def __init__(
        self,
        *,
        api_key: Optional[str] = None,
        base_url: str = "https://api.fish.audio",
        timeout: float = 240.0,
        httpx_client: Optional[httpx.AsyncClient] = None,
    ):
        """
        Initialize async Fish Audio client.

        Args:
            api_key: API key (can also use FISH_API_KEY env var)
            base_url: API base URL
            timeout: Seconds to wait for a connection, or for the next bytes of
                a response
            httpx_client: Optional custom async HTTP client. It keeps its own
                timeout, and its own base URL if it has one
        """
        api_key = _secret(api_key)  # not shown in the locals of a traceback
        self._client_wrapper = AsyncClientWrapper(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            httpx_client=httpx_client,
        )

        # Lazy-loaded namespace clients
        self._tts: Optional[AsyncTTSClient] = None
        self._asr: Optional[AsyncASRClient] = None
        self._duplex: Optional[AsyncDuplexClient] = None
        self._voices: Optional[AsyncVoicesClient] = None
        self._account: Optional[AsyncAccountClient] = None
        self._auth: Optional[AsyncAuthClient] = None
        self._agents: Optional[AsyncAgentsClient] = None

    @property
    def tts(self) -> AsyncTTSClient:
        """Access TTS (text-to-speech) operations."""
        if self._tts is None:
            self._tts = AsyncTTSClient(self._client_wrapper)
        return self._tts

    @property
    def asr(self) -> AsyncASRClient:
        """Access ASR (speech-to-text) operations."""
        if self._asr is None:
            self._asr = AsyncASRClient(self._client_wrapper)
        return self._asr

    @property
    def duplex(self) -> AsyncDuplexClient:
        """Access Duplex API Converse sessions."""
        if self._duplex is None:
            self._duplex = AsyncDuplexClient(self._client_wrapper)
        return self._duplex

    @property
    def voices(self) -> AsyncVoicesClient:
        """Access voice management operations."""
        if self._voices is None:
            self._voices = AsyncVoicesClient(self._client_wrapper)
        return self._voices

    @property
    def account(self) -> AsyncAccountClient:
        """Access account/billing operations."""
        if self._account is None:
            self._account = AsyncAccountClient(self._client_wrapper)
        return self._account

    @property
    def auth(self) -> AsyncAuthClient:
        """Access token operations: one-time tokens for browser and app clients."""
        if self._auth is None:
            self._auth = AsyncAuthClient(self._client_wrapper)
        return self._auth

    @property
    def agents(self) -> "AsyncAgentsClient":
        """Access voice agent operations."""
        if self._agents is None:
            # Imported on first use: its many types would slow `import fishaudio`.
            from .resources.agents import AsyncAgentsClient

            self._agents = AsyncAgentsClient(self._client_wrapper)
        return self._agents

    async def request(
        self,
        method: str,
        path: str,
        *,
        query: Optional[Mapping[str, Any]] = None,
        body: Any = None,
        form: Optional[Mapping[str, Any]] = None,
        files: Optional[Mapping[str, FileInput]] = None,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> httpx.Response:
        """
        Call an endpoint of the API that this version of the SDK has no method
        for. It is authenticated and raises the same errors as any other call.

        Args:
            method: HTTP method
            path: Path of the endpoint, such as ``/v1/agent/agents``
            query: Query parameters
            body: JSON body. Not together with a form or files
            form: Form fields, sent as multipart/form-data
            files: Files to upload, by form field: a ``Path``, an open binary
                file with a file name, or a tuple of file name, content and
                optionally content type, such as ``("faq.md", stream)``. The API
                needs the file's name: content without one raises TypeError
            request_options: Request-level overrides. A GET is sent again up to
                ``max_retries`` times, anything else is sent once

        Returns:
            The successful response

        Example:
            ```python
            response = await client.request("GET", "/v1/agent/llm-models")
            print(response.json())
            ```
        """
        _check_path(path)
        return await self._client_wrapper.send(
            method,
            path,
            query=query,
            body=body,
            form=form,
            # Without a file a form is still multipart, as in the other SDKs:
            # some endpoints refuse a urlencoded one.
            files={} if form is not None and files is None else files,
            retry="read" if method.upper() == "GET" else "never",
            request_options=request_options,
            lost=OTHER,
        )

    async def close(self) -> None:
        """Close the HTTP client. One you passed in stays open: close it yourself."""
        await self._client_wrapper.close()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()
