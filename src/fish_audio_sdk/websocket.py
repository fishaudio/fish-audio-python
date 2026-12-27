import asyncio
import queue
import time
from collections.abc import AsyncGenerator, AsyncIterable, Generator, Iterable
from concurrent.futures import Future, ThreadPoolExecutor

import httpx
import ormsgpack
from httpx_ws import (
    HTTPXWSException,
    WebSocketDisconnect,
    aconnect_ws,
    connect_ws,
)

from fishaudio.core._ws_utils import drain_reader
from fishaudio.core.websocket_options import httpx_ws_kwargs

from .exceptions import WebSocketErr
from .io import LEGACY_USER_AGENT, _checked_api_key
from .schemas import Backends, CloseEvent, StartEvent, TextEvent, TTSRequest

# How often a blocked sync receive wakes up to check whether the sender has
# failed, and how long both sessions still wait for audio once it has.
_POLL_SECONDS = 0.25
# After that wait, messages are still taken while each follows the last within
# this time, for a caller that reads slower than the audio arrives.
_ARRIVED_SECONDS = 0.05


def _time_left(deadline: float) -> float:
    return max(deadline - time.monotonic(), _ARRIVED_SECONDS)


def _sender_failure(
    sender: "Future[None] | asyncio.Task[None]",
) -> "BaseException | None":
    """Why the sender ended early, or None while it runs or once it has succeeded.

    Without it the caller would wait forever: the server gets no more text and
    no stop event, so it sends nothing either.
    """
    if not sender.done():
        return None
    if sender.cancelled():  # the text stream raised CancelledError
        # Not raised as it is: it would look as if the caller had been cancelled.
        return WebSocketErr("text_stream was cancelled")
    return sender.exception()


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
        with connect_ws(
            "/v1/tts/live",
            client=self._client,
            headers={"model": backend},
            # The API's audio messages exceed httpx-ws's own 64 KiB default.
            **httpx_ws_kwargs(None),
        ) as ws:
            # Failed writes. The connection is gone then, and what the receiver
            # reads (the server's close) says why; an error of the text stream
            # is the caller's own.
            lost: list[BaseException] = []

            def send(message: bytes) -> None:
                try:
                    ws.send_bytes(message)
                except Exception as e:
                    lost.append(e)
                    raise

            def sender() -> None:
                send(
                    ormsgpack.packb(
                        StartEvent(request=request).model_dump(),
                    )
                )
                for text in text_stream:
                    send(
                        ormsgpack.packb(
                            TextEvent(text=text).model_dump(),
                        )
                    )
                send(
                    ormsgpack.packb(
                        CloseEvent().model_dump(),
                    )
                )

            sender_future = self._executor.submit(sender)

            def text_failure() -> "BaseException | None":
                failure = _sender_failure(sender_future)
                return None if failure in lost else failure

            # Set once: audio that arrives now and then must not postpone the error.
            deadline: float | None = None
            try:
                while True:
                    failure = _sender_failure(sender_future)
                    if failure is not None and deadline is None:
                        deadline = time.monotonic() + _POLL_SECONDS
                    message = closed = None
                    try:
                        message = ws.receive_bytes(
                            timeout=_POLL_SECONDS
                            if deadline is None
                            else _time_left(deadline)
                        )
                    except (queue.Empty, TimeoutError) as e:  # httpx-ws < 0.10 / 0.10
                        if not isinstance(e, queue.Empty) and not isinstance(
                            e.__cause__, queue.Empty
                        ):
                            raise  # the caller's own, from a signal handler
                        if failure is None:
                            continue
                    except HTTPXWSException as e:
                        closed = e
                    if message is None:
                        own = text_failure()
                        if own is not None:
                            raise own
                        if closed is not None and not isinstance(
                            closed, WebSocketDisconnect
                        ):
                            raise closed
                        raise WebSocketErr from (closed or failure)
                    data = ormsgpack.unpackb(message)
                    event = data["event"]
                    if event == "audio":
                        yield data["audio"]
                    elif event == "finish":
                        if data["reason"] == "error":
                            own = text_failure()
                            if own is not None:
                                raise own
                            raise WebSocketErr
                        elif data["reason"] == "stop":
                            break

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
        error: BaseException | None = None
        async with aconnect_ws(
            "/v1/tts/live",
            client=self._client,
            headers={"model": backend},
            # The API's audio messages exceed httpx-ws's own 64 KiB default.
            **httpx_ws_kwargs(None),
        ) as ws:
            # Failed writes. The connection is gone then, and what the receiver
            # reads (the server's close) says why; an error of the text stream
            # is the caller's own.
            lost: list[BaseException] = []

            async def send(message: bytes) -> None:
                try:
                    await ws.send_bytes(message)
                except Exception as e:
                    lost.append(e)
                    raise

            async def sender() -> None:
                await send(
                    ormsgpack.packb(
                        StartEvent(request=request).model_dump(),
                    )
                )
                async for text in text_stream:
                    await send(
                        ormsgpack.packb(
                            TextEvent(text=text).model_dump(),
                        )
                    )
                await send(
                    ormsgpack.packb(
                        CloseEvent().model_dump(),
                    )
                )

            sender_future = asyncio.get_running_loop().create_task(sender())

            def text_failure() -> "BaseException | None":
                failure = _sender_failure(sender_future)
                return None if failure in lost else failure

            # Set once: audio that arrives now and then must not postpone the error.
            deadline: float | None = None

            async def receive() -> "bytes | None":
                """The next message, or None once the sender has failed and no
                more arrives. The receive itself has no timeout: when one runs
                out, AnyIO can lose a message or the caller's cancellation."""
                nonlocal deadline
                receiving = asyncio.ensure_future(ws.receive_bytes())
                try:
                    await asyncio.wait(
                        {receiving, sender_future},
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    if _sender_failure(sender_future) is not None:
                        if deadline is None:
                            deadline = time.monotonic() + _POLL_SECONDS
                        await asyncio.wait({receiving}, timeout=_time_left(deadline))
                        if not receiving.done():
                            return None
                    return await receiving
                finally:
                    receiving.cancel()

            # An exception that crosses the connection block arrives wrapped in an
            # ExceptionGroup, so it is raised below, once the block is left.
            try:
                while True:
                    message = closed = None
                    try:
                        message = await receive()
                    except HTTPXWSException as e:
                        closed = e
                    if message is None:
                        own = text_failure()
                        if own is not None:
                            raise own
                        if closed is not None and not isinstance(
                            closed, WebSocketDisconnect
                        ):
                            raise closed
                        raise WebSocketErr from (
                            closed or _sender_failure(sender_future)
                        )
                    data = ormsgpack.unpackb(message)
                    event = data["event"]
                    if event == "audio":
                        yield data["audio"]
                    elif event == "finish":
                        if data["reason"] == "error":
                            own = text_failure()
                            if own is not None:
                                raise own
                            raise WebSocketErr
                        elif data["reason"] == "stop":
                            await sender_future
                            break
            except Exception as e:  # noqa: BLE001 - raised below
                error = e

        if error is not None:
            raise error
