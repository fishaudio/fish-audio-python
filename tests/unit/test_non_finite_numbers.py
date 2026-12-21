"""A JSON body cannot hold NaN or Infinity.

httpx 0.27 sends the tokens NaN and Infinity, which are not JSON; httpx 0.28
raises a ValueError that does not name the field. The SDK refuses such a body
with a ValueError that names the field, on any httpx version, and sends
nothing. An explicit None is still sent as null.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
import pytest

from fishaudio import AsyncFishAudio, FishAudio, RequestOptions

NAN = float("nan")
INF = float("inf")
VALUES = [("NaN", NAN), ("Infinity", INF), ("-Infinity", -INF)]
TAIL = "; a JSON body cannot hold NaN or Infinity. Nothing was sent."


class Recorder:
    def __init__(self) -> None:
        self.bodies: list[bytes] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.bodies.append(request.content)
        return httpx.Response(200, json={"id": "c"})


def _clients(recorder: Recorder) -> tuple[FishAudio, AsyncFishAudio]:
    transport = httpx.MockTransport(recorder)
    return (
        FishAudio(
            api_key="k",
            httpx_client=httpx.Client(
                base_url="https://api.example", transport=transport
            ),
        ),
        AsyncFishAudio(
            api_key="k",
            httpx_client=httpx.AsyncClient(
                base_url="https://api.example", transport=transport
            ),
        ),
    )


def _run(is_async: bool, call: Any) -> Any:
    """``call(client)`` on a sync or an async client; returns the recorder."""
    recorder = Recorder()
    sync_client, async_client = _clients(recorder)
    if is_async:
        asyncio.run(call(async_client))
    else:
        call(sync_client)
    return recorder


def _refused(is_async: bool, call: Any) -> str:
    recorder = Recorder()
    sync_client, async_client = _clients(recorder)
    with pytest.raises(ValueError) as info:
        if is_async:
            asyncio.run(call(async_client))
        else:
            call(sync_client)
    assert recorder.bodies == []
    return str(info.value)


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def is_async(request: pytest.FixtureRequest) -> bool:
    return request.param


@pytest.mark.parametrize(("shown", "value"), VALUES)
def test_top_level_is_refused_naming_the_field(
    is_async: bool, shown: str, value: float
) -> None:
    async def call_async(client: AsyncFishAudio) -> None:
        await client.agents.campaigns.update("c", max_concurrency=value)  # type: ignore[arg-type]

    def call_sync(client: FishAudio) -> None:
        client.agents.campaigns.update("c", max_concurrency=value)  # type: ignore[arg-type]

    message = _refused(is_async, call_async if is_async else call_sync)
    assert message == f"max_concurrency is {shown}{TAIL}"


def test_a_retention_shaped_body_is_refused(is_async: bool) -> None:
    """``{"hours": NaN}``, as from ``float(os.environ.get("UNSET", "nan"))``."""
    path = "/v1/agent/agents/a/data-retention"

    async def call_async(client: AsyncFishAudio) -> None:
        await client.request("PATCH", path, body={"hours": NAN})

    def call_sync(client: FishAudio) -> None:
        client.request("PATCH", path, body={"hours": NAN})

    message = _refused(is_async, call_async if is_async else call_sync)
    assert message == f"hours is NaN{TAIL}"


@pytest.mark.parametrize(("shown", "value"), VALUES)
def test_nested_is_refused_with_its_path(
    is_async: bool, shown: str, value: float
) -> None:
    body = {"tools": [{"name": "a"}, {"limits": {"scores": (1, value)}}]}

    async def call_async(client: AsyncFishAudio) -> None:
        await client.request("POST", "/v1/x", body=body)

    def call_sync(client: FishAudio) -> None:
        client.request("POST", "/v1/x", body=body)

    message = _refused(is_async, call_async if is_async else call_sync)
    assert message == f"tools[1].limits.scores[1] is {shown}{TAIL}"


def test_additional_body_params_and_a_whole_body_are_checked(is_async: bool) -> None:
    options = RequestOptions(additional_body_params={"llm": {"temperature": NAN}})

    async def extra_async(client: AsyncFishAudio) -> None:
        await client.agents.campaigns.update("c", name="n", request_options=options)

    def extra_sync(client: FishAudio) -> None:
        client.agents.campaigns.update("c", name="n", request_options=options)

    message = _refused(is_async, extra_async if is_async else extra_sync)
    assert message == f"llm.temperature is NaN{TAIL}"

    for body, expected in [(INF, "The body is Infinity"), ([INF], "[0] is Infinity")]:

        async def whole_async(client: AsyncFishAudio, body: Any = body) -> None:
            await client.request("POST", "/v1/x", body=body)

        def whole_sync(client: FishAudio, body: Any = body) -> None:
            client.request("POST", "/v1/x", body=body)

        message = _refused(is_async, whole_async if is_async else whole_sync)
        assert message == f"{expected}{TAIL}"


def test_explicit_none_is_still_sent_as_null(is_async: bool) -> None:
    async def call_async(client: AsyncFishAudio) -> None:
        await client.agents.campaigns.update("c", max_concurrency=None)
        await client.request("PATCH", "/v1/x", body={"hours": None})

    def call_sync(client: FishAudio) -> None:
        client.agents.campaigns.update("c", max_concurrency=None)
        client.request("PATCH", "/v1/x", body={"hours": None})

    recorder = _run(is_async, call_async if is_async else call_sync)
    assert [json.loads(b) for b in recorder.bodies] == [
        {"max_concurrency": None},
        {"hours": None},
    ]


def test_normal_numbers_are_sent_unchanged(is_async: bool) -> None:
    body = {"a": 0, "b": -1.5, "c": [1, {"d": 1e308}], "e": "NaN", "f": None, "g": True}

    async def call_async(client: AsyncFishAudio) -> None:
        await client.agents.campaigns.update("c", max_concurrency=3)
        await client.request("POST", "/v1/x", body=body)

    def call_sync(client: FishAudio) -> None:
        client.agents.campaigns.update("c", max_concurrency=3)
        client.request("POST", "/v1/x", body=body)

    recorder = _run(is_async, call_async if is_async else call_sync)
    assert [json.loads(b) for b in recorder.bodies] == [{"max_concurrency": 3}, body]
