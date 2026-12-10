import asyncio
from collections.abc import AsyncGenerator, AsyncIterable, Generator, Iterable
from concurrent.futures import ThreadPoolExecutor

import httpx
import ormsgpack
from httpx_ws import WebSocketDisconnect, aconnect_ws, connect_ws

from fishaudio.core._ws_utils import drain_reader
from fishaudio.core.websocket_options import httpx_ws_kwargs

from .exceptions import WebSocketErr
from .io import LEGACY_USER_AGENT, _checked_api_key
from .schemas import Backends, CloseEvent, StartEvent, TextEvent, TTSRequest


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

    def tts(
        self,
        request: TTSRequest,
        text_stream: Iterable[str],
        backend: Backends = "speech-1.5",
    ) -> Generator[bytes, None, None]:
        with connect_ws(
            "/v1/tts/live",
            client=self._client,
            headers={"model": backend},
            # The API's audio messages exceed httpx-ws's own 64 KiB default.
            **httpx_ws_kwargs(None),
        ) as ws:

            def sender():
                ws.send_bytes(
                    ormsgpack.packb(
                        StartEvent(request=request).model_dump(),
                    )
                )
                for text in text_stream:
                    ws.send_bytes(
                        ormsgpack.packb(
                            TextEvent(text=text).model_dump(),
                        )
                    )
                ws.send_bytes(
                    ormsgpack.packb(
                        CloseEvent().model_dump(),
                    )
                )

            sender_future = self._executor.submit(sender)

            try:
                while True:
                    try:
                        message = ws.receive_bytes()
                        data = ormsgpack.unpackb(message)
                        event = data["event"]
                        if event == "audio":
                            yield data["audio"]
                        elif event == "finish":
                            if data["reason"] == "error":
                                raise WebSocketErr
                            elif data["reason"] == "stop":
                                break
                    except WebSocketDisconnect:
                        raise WebSocketErr

                sender_future.result()
            finally:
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
        async with aconnect_ws(
            "/v1/tts/live",
            client=self._client,
            headers={"model": backend},
            # The API's audio messages exceed httpx-ws's own 64 KiB default.
            **httpx_ws_kwargs(None),
        ) as ws:

            async def sender():
                await ws.send_bytes(
                    ormsgpack.packb(
                        StartEvent(request=request).model_dump(),
                    )
                )
                async for text in text_stream:
                    await ws.send_bytes(
                        ormsgpack.packb(
                            TextEvent(text=text).model_dump(),
                        )
                    )
                await ws.send_bytes(
                    ormsgpack.packb(
                        CloseEvent().model_dump(),
                    )
                )

            sender_future = asyncio.get_running_loop().create_task(sender())

            while True:
                try:
                    message = await ws.receive_bytes()
                    data = ormsgpack.unpackb(message)
                    event = data["event"]
                    if event == "audio":
                        yield data["audio"]
                    elif event == "finish":
                        if data["reason"] == "error":
                            raise WebSocketErr
                        elif data["reason"] == "stop":
                            break
                except WebSocketDisconnect:
                    raise WebSocketErr

            await sender_future
