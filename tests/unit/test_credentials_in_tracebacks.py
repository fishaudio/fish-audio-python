"""The API key and a webhook signing secret are not shown in the local
variables of a traceback, which error trackers such as Sentry record: each
variable by its repr, and a mapping, list or tuple item by item."""

from __future__ import annotations

import asyncio
import collections
import socket
from collections.abc import Mapping
from typing import Any

import httpx
import pytest

from fishaudio import (
    APIConnectionError,
    AsyncFishAudio,
    AuthenticationError,
    FishAudio,
    webhooks,
)

from .realtime_server import RealtimeServer

KEY = "sk-fish-LEAKTEST-0123456789"
WEBHOOK_SECRET = "whsec_LEAKTEST_secret"


def _shown(value: Any, depth: int = 0) -> str:
    """``value`` as an error tracker records a local variable."""
    if depth < 6 and isinstance(value, Mapping):
        return " ".join(
            _shown(k, depth + 1) + _shown(v, depth + 1) for k, v in value.items()
        )
    if depth < 6 and isinstance(value, (list, tuple, set)):
        return " ".join(_shown(v, depth + 1) for v in value)
    return repr(value)


def _locals_shown(error: BaseException) -> str:
    """The local variables of every frame of ``error`` and of the errors it
    was raised from, as an error tracker records them; this file's own frames,
    which hold the test values, left out."""
    shown, seen, pending = [], set(), [error]
    while pending:
        e = pending.pop()
        if e is None or id(e) in seen:
            continue
        seen.add(id(e))
        tb = e.__traceback__
        while tb is not None:
            if tb.tb_frame.f_code.co_filename != __file__:
                shown += [_shown(v) for v in tb.tb_frame.f_locals.values()]
            tb = tb.tb_next
        pending += [e.__cause__, e.__context__]
    return "\n".join(shown)


def _closed_port_url() -> str:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return f"http://127.0.0.1:{s.getsockname()[1]}"


def _refusing(request: httpx.Request) -> httpx.Response:
    return httpx.Response(401, json={"status": 401, "message": "Invalid token"})


def _http_error(is_async: bool, refused: bool) -> BaseException:
    url = _closed_port_url() if refused else "https://api.test"

    async def go_async() -> None:
        transport = None if refused else httpx.MockTransport(_refusing)
        async with httpx.AsyncClient(transport=transport, trust_env=False) as http:
            client = AsyncFishAudio(api_key=KEY, base_url=url, httpx_client=http)
            await client.voices.list()

    def go() -> None:
        transport = None if refused else httpx.MockTransport(_refusing)
        with httpx.Client(transport=transport, trust_env=False) as http:
            FishAudio(api_key=KEY, base_url=url, httpx_client=http).voices.list()

    expected = APIConnectionError if refused else AuthenticationError
    with pytest.raises(expected) as caught:
        asyncio.run(go_async()) if is_async else go()
    return caught.value


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("refused", [False, True], ids=["status", "connection"])
def test_the_api_key_is_not_in_the_locals_of_a_failed_call(is_async, refused):
    error = _http_error(is_async, refused)

    assert KEY not in _locals_shown(error)


async def _agen(*items: Any) -> Any:
    for item in items:
        yield item


@pytest.mark.parametrize("is_async", [False, True])
def test_the_api_key_is_not_in_the_locals_of_a_refused_handshake(is_async):
    server = RealtimeServer(lambda conn: None, reject_status=401)
    cls = AsyncFishAudio if is_async else FishAudio
    client: Any = cls(api_key=KEY, base_url=server.url)
    try:
        if is_async:

            async def go() -> None:
                async for _ in client.tts.stream_websocket(_agen("hi")):
                    pass

            with pytest.raises(AuthenticationError) as caught:
                asyncio.run(asyncio.wait_for(go(), 10))
        else:
            with pytest.raises(AuthenticationError) as caught:
                for _ in client.tts.stream_websocket(["hi"]):
                    pass
    finally:
        if is_async:
            asyncio.run(client.close())
        else:
            client.close()
        server.close()

    assert KEY not in _locals_shown(caught.value)


@pytest.mark.parametrize("client_class", [FishAudio, AsyncFishAudio])
@pytest.mark.parametrize("from_env", [False, True])
def test_a_malformed_api_key_is_not_in_the_locals_of_its_error(
    client_class, from_env, monkeypatch
):
    malformed = KEY + "\u200b"
    if from_env:
        monkeypatch.setenv("FISH_API_KEY", malformed)
    with pytest.raises(ValueError) as caught:
        client_class() if from_env else client_class(api_key=malformed)

    assert KEY not in _locals_shown(caught.value)
    # A tracker that lists an object's attributes sees the half-built client's.
    tb = caught.value.__traceback__
    while tb is not None:
        owner = tb.tb_frame.f_locals.get("self")
        if owner is not None and hasattr(owner, "__dict__"):
            assert KEY not in _shown(vars(owner))
        tb = tb.tb_next


@pytest.mark.parametrize(
    "secret",
    [
        WEBHOOK_SECRET,
        ["old", WEBHOOK_SECRET],
        collections.deque(["old", WEBHOOK_SECRET]),
    ],
)
def test_the_signing_secret_is_not_in_the_locals_of_a_failed_check(secret):
    headers = {"X-Fish-Webhook-Signature": "t=1,v1=" + "0" * 64}

    for check in (webhooks.unwrap, webhooks.verify):
        with pytest.raises(webhooks.WebhookSignatureError) as caught:
            check(b"{}", headers, secret=secret)

        assert WEBHOOK_SECRET not in _locals_shown(caught.value)


def test_a_str_enum_key_and_secret_are_sent_as_their_value():
    import enum
    import hashlib
    import hmac
    import time

    class Key(str, enum.Enum):
        A = KEY

    client = FishAudio(api_key=Key.A, base_url="https://api.test")
    assert client._client_wrapper.get_headers()["Authorization"] == f"Bearer {KEY}"

    t = str(int(time.time()))
    mac = hmac.new(KEY.encode(), t.encode() + b".{}", hashlib.sha256).hexdigest()
    headers = {"X-Fish-Webhook-Signature": f"t={t},v1={mac}"}
    assert webhooks.verify(b"{}", headers, secret=Key.A) == {}


def test_the_sdks_copy_of_an_operations_authorization_is_hidden():
    def refusing(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401)

    with httpx.Client(transport=httpx.MockTransport(refusing), trust_env=False) as http:
        client = FishAudio(api_key="k", base_url="https://api.test", httpx_client=http)
        with pytest.raises(AuthenticationError) as caught:
            client._client_wrapper.send(
                "GET", "/v1", headers={"Authorization": f"Bearer {KEY}"}
            )

    # The caller's own dict stays in send()'s headers argument; the copy the
    # SDK sends from is a Secret.
    tb = caught.value.__traceback__
    while tb.tb_frame.f_code.co_name != "send":
        tb = tb.tb_next
    assert KEY not in _shown(tb.tb_frame.f_locals["kwargs"])
