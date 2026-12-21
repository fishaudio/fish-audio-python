"""A JSON body cannot hold NaN or Infinity.

httpx 0.27 sends the tokens NaN and Infinity, which are not JSON; httpx 0.28
raises a ValueError that does not name the field. The SDK refuses such a body
with a ValueError that names the field, on any httpx version, and does not
send that attempt. An explicit None is still sent as null.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
import pytest

from fishaudio import AsyncFishAudio, FishAudio, RequestOptions
from fishaudio.core import client_wrapper

NAN = float("nan")
INF = float("inf")
VALUES = [("NaN", NAN), ("Infinity", INF), ("-Infinity", -INF)]
TAIL = "; a JSON body cannot hold NaN or Infinity. This attempt was not sent."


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


def _body_refused(is_async: bool, body: Any) -> str:
    async def call_async(client: AsyncFishAudio) -> None:
        await client.request("POST", "/v1/x", body=body)

    def call_sync(client: FishAudio) -> None:
        client.request("POST", "/v1/x", body=body)

    return _refused(is_async, call_async if is_async else call_sync)


def _nested(value: Any, depth: int) -> Any:
    for _ in range(depth):
        value = [value]
    return value


def test_a_deep_body_is_sent_and_checked_as_before(is_async: bool) -> None:
    # Sent: deep enough to matter, within what json itself encodes on every
    # Python (the pure-Python encoder that coverage uses on 3.10 recurses).
    body = _nested(1, 200)

    async def call_async(client: AsyncFishAudio) -> None:
        await client.request("POST", "/v1/x", body=body)

    def call_sync(client: FishAudio) -> None:
        client.request("POST", "/v1/x", body=body)

    recorder = _run(is_async, call_async if is_async else call_sync)
    assert recorder.bodies == [b"[" * 200 + b"1" + b"]" * 200]
    # Checked without recursion: far deeper than the recursion limit, the
    # NaN is found and refused before json is asked to encode anything.
    message = _body_refused(is_async, _nested(NAN, 5000))
    assert message == f"{'[0]' * 5000} is NaN{TAIL}"


def test_a_cycle_is_refused_by_json_as_before(is_async: bool) -> None:
    body: list[Any] = [1]
    body.append(body)
    assert _body_refused(is_async, {"a": body}) == "Circular reference detected"


@pytest.mark.parametrize(("shown", "key"), VALUES)
def test_a_non_finite_key_is_refused(is_async: bool, shown: str, key: float) -> None:
    message = _body_refused(is_async, {"rates": {key: 1}})
    assert message == f"rates has a key that is {shown}{TAIL}"


class _Key:
    def __str__(self) -> str:
        return "a key"


@pytest.mark.parametrize(
    ("body", "path"),
    [
        ({"a.b": NAN}, '["a.b"]'),
        ({"a": {"b": NAN}}, "a.b"),
        ({"": NAN}, '[""]'),
        ({"a": {"x y": [NAN]}}, 'a["x y"][0]'),
        ({1: NAN}, '["1"]'),
        # A key json cannot write is shown as text.
        ({_Key(): NAN}, '["a key"]'),
    ],
)
def test_a_key_that_is_not_a_plain_name_is_quoted(
    is_async: bool, body: Any, path: str
) -> None:
    assert _body_refused(is_async, body) == f"{path} is NaN{TAIL}"


@pytest.mark.parametrize(
    "other",
    [{"data": {"a": "yes"}}, {"content": b"raw"}, {"files": {"f": b"x"}}],
    ids=["data", "content", "files"],
)
def test_json_that_httpx_does_not_send_is_not_checked(other: dict[str, Any]) -> None:
    """``ClientWrapper.request`` passes httpx arguments on; with a form or
    content httpx leaves ``json`` out, so it is not checked."""
    recorder = Recorder()
    sync_client, _ = _clients(recorder)
    sync_client._client_wrapper.request("POST", "/v1/x", json={"n": INF}, **other)
    assert len(recorder.bodies) == 1
    assert b"Infinity" not in recorder.bodies[0]


def test_a_retry_names_only_its_own_attempt(monkeypatch: pytest.MonkeyPatch) -> None:
    """A value changed to NaN after the first attempt was sent: the second
    attempt is refused, and the message does not say that nothing was sent."""
    monkeypatch.setattr(client_wrapper.time, "sleep", lambda _: None)
    variables = {"v": 1.0}
    bodies: list[bytes] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(request.content)
        variables["v"] = NAN
        return httpx.Response(503, json={"detail": "busy"})

    client = FishAudio(
        api_key="k",
        httpx_client=httpx.Client(
            base_url="https://api.example", transport=httpx.MockTransport(handler)
        ),
    )
    with pytest.raises(ValueError) as info:
        client.agents.campaigns.create(
            name="n",
            agent_id="a",
            phone_number_ids=["p"],
            calling_hours={},  # type: ignore[typeddict-item]
            default_dynamic_variables=variables,
            request_options=RequestOptions(max_retries=1),
        )
    assert len(bodies) == 1
    assert str(info.value) == f"default_dynamic_variables.v is NaN{TAIL}"
