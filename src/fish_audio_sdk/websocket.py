from collections.abc import AsyncGenerator, AsyncIterable, Generator, Iterable
from concurrent.futures import ThreadPoolExecutor

import httpx
import ormsgpack
from httpx_ws import HTTPXWSException, aconnect_ws, connect_ws

from fishaudio.core._ws_utils import SyncSession, drain_reader
from fishaudio.core.websocket_options import httpx_ws_kwargs
from fishaudio.exceptions import FishAudioError, WebSocketConnectionError
from fishaudio.resources.realtime import (
    AsyncTTSSession,
    SyncTTSSession,
    closing_after_outcome,
)

from .exceptions import WebSocketErr
from .io import LEGACY_USER_AGENT, _checked_api_key
from .schemas import Backends, StartEvent, TTSRequest


class _Legacy:
    """The two sessions below are those of the fishaudio package, which own how a
    call ends. This keeps what differs in this package: the classes of the errors
    the sessions build (an exception of the caller's own passes neither method),
    and a generator that outlives a lost connection."""

    _lost: "Exception | None"

    def _own(self, error: FishAudioError) -> Exception:
        failure = WebSocketErr(str(error))
        failure.__cause__ = error.__cause__
        return failure

    def _own_if_built(self, error: Exception) -> Exception:
        """httpx-ws's error reaches the caller as it is, unless the server
        closed the connection."""
        cause = error.__cause__
        if isinstance(error, WebSocketConnectionError) and isinstance(
            cause, HTTPXWSException
        ):
            return cause
        return self._own(error) if isinstance(error, FishAudioError) else error

    def _closes_generator(self) -> bool:
        # Lost connection: the caller may go on with the rest in another call.
        return self._lost is None


class _Session(_Legacy, SyncTTSSession):
    pass


class _AsyncSession(_Legacy, AsyncTTSSession):
    pass


def _start_message(request: TTSRequest) -> bytes:
    return ormsgpack.packb(StartEvent(request=request).model_dump())


class WebSocketSession:
    def __init__(
        self,
        apikey: str,
        *,
        base_url: str = "https://api.fish.audio",
        max_workers: int = 10,
    ):
        self._apikey = _checked_api_key(apikey)
        self._base_url = base_url
        self._executor = ThreadPoolExecutor(max_workers=max_workers)
        self._client = httpx.Client(
            base_url=self._base_url,
            headers={
                "Authorization": f"Bearer {self._apikey}",
                "User-Agent": LEGACY_USER_AGENT,
            },
        )

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def close(self):
        self._client.close()
        self._executor.shutdown(wait=False)

    def tts(
        self,
        request: TTSRequest,
        text_stream: Iterable[str],
        backend: Backends = "speech-1.5",
    ) -> Generator[bytes, None, None]:
        session = _Session(_start_message(request), text_stream, auto_flush=False)
        with closing_after_outcome(
            connect_ws(
                "/v1/tts/live",
                client=self._client,
                headers={"model": backend},
                session_class=SyncSession,
                # The API's audio messages exceed httpx-ws's own 64 KiB default.
                **httpx_ws_kwargs(None),
            )
        ) as ws:
            session.connected(ws)
            self._executor.submit(session.send, ws)
            try:
                yield from session.receive(ws)
            finally:
                session.record(None)  # the caller stopped, if nothing else ended it
                drain_reader(ws)


class AsyncWebSocketSession:
    def __init__(
        self,
        apikey: str,
        *,
        base_url: str = "https://api.fish.audio",
    ):
        self._apikey = _checked_api_key(apikey)
        self._base_url = base_url
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            headers={
                "Authorization": f"Bearer {self._apikey}",
                "User-Agent": LEGACY_USER_AGENT,
            },
        )

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        await self.close()

    async def close(self):
        await self._client.aclose()

    async def tts(
        self,
        request: TTSRequest,
        text_stream: AsyncIterable[str],
        backend: Backends = "speech-1.5",
    ) -> AsyncGenerator[bytes, None]:
        session = _AsyncSession(
            lambda: aconnect_ws(
                "/v1/tts/live",
                client=self._client,
                headers={"model": backend},
                # The API's audio messages exceed httpx-ws's own 64 KiB default.
                **httpx_ws_kwargs(None),
            ),
            _start_message(request),
            text_stream,
            auto_flush=False,
        )
        session.start()
        try:
            while (chunk := await session.next_audio()) is not None:
                yield chunk
        finally:
            await session.aclose()
