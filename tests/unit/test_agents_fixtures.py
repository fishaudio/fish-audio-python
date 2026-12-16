"""Every generated method, sync and async, sends and returns what the fixtures
say. The TypeScript SDK runs the same file."""

import email
import inspect
import json
from pathlib import Path
from urllib.parse import parse_qsl

import httpx
import pytest

from fishaudio import AsyncFishAudio, FishAudio

CALLS = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "agents.json").read_text("utf-8")
)


def form(request: httpx.Request) -> dict:
    head = f"Content-Type: {request.headers['content-type']}\r\n\r\n".encode()
    return {
        part.get_param("name", header="content-disposition"): part.get_payload(
            decode=True
        ).decode()
        for part in email.message_from_bytes(head + request.content).get_payload()
    }


@pytest.mark.parametrize(
    ("sdk", "http"),
    [(FishAudio, httpx.Client), (AsyncFishAudio, httpx.AsyncClient)],
    ids=["sync", "async"],
)
@pytest.mark.parametrize("call", CALLS, ids=lambda call: call["name"])
async def test_call(call, sdk, http):
    requests = []
    body = call["response"].get("body")

    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        status = call["response"]["status"]
        if isinstance(body, str):
            return httpx.Response(status, text=body)
        return httpx.Response(status, json=body)

    method = sdk(
        api_key="key",
        httpx_client=http(
            base_url="https://api.test", transport=httpx.MockTransport(answer)
        ),
    )
    for name in call["name"].split("."):
        method = getattr(method, name)

    want = call["request"]
    files = {
        name: ("file.txt", value.encode())
        for name, value in want.get("form", {}).items()
        if value.startswith("content of ")
    }
    result = method(*call["path_params"], **{**call["arguments"], **files})
    if inspect.isawaitable(result):
        result = await result

    (request,) = requests
    assert request.method == want["method"]
    assert request.url.raw_path.split(b"?")[0].decode() == want["path"]
    assert dict(parse_qsl(request.url.query.decode())) == want["query"]
    if "json" in want:
        assert json.loads(request.content) == want["json"]
    elif "form" in want:
        assert form(request) == want["form"]
    else:
        assert request.content == b""

    if isinstance(body, str):
        assert result == body
        return
    assert (result.to_dict() if result else None) == body
    if items := call["response"].get("items"):
        assert [item.to_dict() for item in result.items] == body[items]
