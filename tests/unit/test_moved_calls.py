"""The older calls that now go through ``send()``. Each sends on the wire what
it sent through ``request()`` before the move, and reads are sent again as
``client.agents`` reads are."""

from __future__ import annotations

from typing import Any, Callable, Optional

import httpx
import pytest

from fishaudio import (
    APIConnectionError,
    APITimeoutError,
    AsyncFishAudio,
    BadRequestError,
    FishAudio,
    ServerError,
)
from fishaudio.core import RequestOptions

PACKAGE = {
    "_id": "p",
    "user_id": "u",
    "type": "standard",
    "total": 10,
    "balance": 5,
    "created_at": "2026-01-01T00:00:00Z",
    "updated_at": "2026-01-01T00:00:00Z",
    "finished_at": None,
}

Answer = Callable[[httpx.Request], httpx.Response]


def _clients(answer: Answer) -> tuple[list[httpx.Request], FishAudio, AsyncFishAudio]:
    sent: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return answer(request)

    transport = httpx.MockTransport(record)
    sync = FishAudio(
        api_key="k",
        httpx_client=httpx.Client(transport=transport, base_url="https://x/base"),
    )
    a = AsyncFishAudio(
        api_key="k",
        httpx_client=httpx.AsyncClient(transport=transport, base_url="https://x/base"),
    )
    return sent, sync, a


def _wire(request: httpx.Request) -> tuple[Any, ...]:
    """What reaches the API: method, URL, every header, body."""
    return (
        request.method,
        str(request.url),
        sorted(request.headers.multi_items()),
        request.read(),
    )


OPTIONS = [
    None,
    RequestOptions(
        timeout=5.0,
        additional_headers={"X-Extra": "1", "model": "s1"},
        additional_query_params={"q": "1"},
    ),
]

# The moved call, and the request() it made before the move.
MOVED: dict[str, tuple[Callable[..., Any], Callable[..., Any], str]] = {
    "account.get_package": (
        lambda c, o: c.account.get_package(request_options=o),
        lambda w, o: w.request("GET", "/wallet/self/package", request_options=o),
        "/wallet/self/package",
    ),
}


async def _run(result: Any) -> Any:
    return await result if hasattr(result, "__await__") else result


@pytest.mark.parametrize("options", OPTIONS, ids=["plain", "options"])
@pytest.mark.parametrize("call", MOVED)
async def test_a_moved_call_sends_what_it_sent_before(
    call: str, options: Optional[RequestOptions]
) -> None:
    new, old, _ = MOVED[call]
    sent, sync, a = _clients(lambda r: httpx.Response(200, json=PACKAGE))
    for client in (sync, a):
        await _run(old(client._client_wrapper, options))
        await _run(new(client, options))
    assert len(sent) == 4
    assert _wire(sent[0]) == _wire(sent[1])
    assert _wire(sent[2]) == _wire(sent[3])
    assert _wire(sent[0]) == _wire(sent[2])


def _sequence(*replies: Any) -> Answer:
    """Answer with ``replies`` in turn; an exception is raised instead."""
    queue = list(replies)

    def answer(request: httpx.Request) -> httpx.Response:
        reply = queue.pop(0)
        if isinstance(reply, Exception):
            raise reply
        # A fresh copy: a response is read once, by a sync or an async client.
        return httpx.Response(
            reply.status_code, headers=reply.headers, content=reply.content
        )

    return answer


AGAIN = {"Retry-After": "0"}


@pytest.mark.parametrize(
    "failure",
    [
        httpx.Response(503, headers=AGAIN),
        httpx.Response(500, headers=AGAIN),
        httpx.Response(429, headers=AGAIN),
        httpx.Response(408, headers=AGAIN),
        httpx.ReadError("Server disconnected"),
    ],
    ids=["503", "500", "429", "408", "lost connection"],
)
@pytest.mark.parametrize("call", MOVED)
async def test_a_moved_read_is_sent_again(call: str, failure: Any) -> None:
    new, _, path = MOVED[call]
    for make in ("sync", "async"):
        sent, sync, a = _clients(
            _sequence(failure, failure, httpx.Response(200, json=PACKAGE))
        )
        await _run(new(sync if make == "sync" else a, None))
        assert [r.url.path for r in sent] == ["/base" + path] * 3


@pytest.mark.parametrize("call", MOVED)
async def test_a_moved_read_honours_max_retries(call: str) -> None:
    new, _, _ = MOVED[call]
    for make in ("sync", "async"):
        sent, sync, a = _clients(lambda _: httpx.Response(503, headers=AGAIN))
        client = sync if make == "sync" else a
        with pytest.raises(ServerError):
            await _run(new(client, RequestOptions(max_retries=0)))
        assert len(sent) == 1
        sent.clear()
        with pytest.raises(ServerError):
            await _run(new(client, None))
        assert len(sent) == 3  # two resends by default


@pytest.mark.parametrize(
    ("failure", "error"),
    [
        (httpx.Response(400), BadRequestError),
        (httpx.ReadTimeout("slow"), APITimeoutError),
        (httpx.Response(503, headers={"Retry-After": "61"}), ServerError),
    ],
    ids=["400", "timeout", "Retry-After over 60 s"],
)
@pytest.mark.parametrize("call", MOVED)
async def test_a_moved_read_is_not_sent_again_after(
    call: str, failure: Any, error: type
) -> None:
    new, _, _ = MOVED[call]
    for make in ("sync", "async"):
        sent, sync, a = _clients(_sequence(failure, httpx.Response(200, json=PACKAGE)))
        with pytest.raises(error):
            await _run(new(sync if make == "sync" else a, None))
        assert len(sent) == 1


@pytest.mark.parametrize("method", ["GET", "HEAD"])
async def test_a_read_sent_once_does_not_say_it_may_have_been_processed(
    method: str,
) -> None:
    _, sync, a = _clients(_sequence(httpx.ReadError("gone"), httpx.ReadError("gone")))
    with pytest.raises(APIConnectionError) as caught:
        sync._client_wrapper.send(method, "/r", retry="never")
    assert "may have processed" not in str(caught.value)
    with pytest.raises(APIConnectionError) as caught:
        await a._client_wrapper.send(method, "/r", retry="never")
    assert "may have processed" not in str(caught.value)


async def test_a_lost_write_says_it_may_have_been_processed_once() -> None:
    lost = httpx.ReadError("Server disconnected.")
    _, sync, a = _clients(_sequence(lost, lost))
    expected = (
        "Connection failed: Server disconnected. The API may have processed "
        "the request: check before you send it again."
    )
    with pytest.raises(APIConnectionError) as caught:
        sync._client_wrapper.send("POST", "/w", body={})
    assert str(caught.value) == expected
    with pytest.raises(APIConnectionError) as caught:
        await a._client_wrapper.send("POST", "/w", body={})
    assert str(caught.value) == expected
