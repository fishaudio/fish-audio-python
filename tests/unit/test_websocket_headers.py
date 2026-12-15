"""WebSocketOptions.additional_headers, checked on the handshake each path sends."""

import httpx
import pytest

from fishaudio import AsyncFishAudio, FishAudio
from fishaudio.core import WebSocketOptions
from fishaudio.core.client_wrapper import USER_AGENT

from .realtime_server import WS_PATHS, consume, open_stream, ws_server

TRACEPARENT = "00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01"


def handshake(path, ws_options=None):
    """The handshake's headers, in order, as the test server reports them."""
    with ws_server(path) as (server, client):
        consume(open_stream(client, path, ws_options))
    return server.stop().header_list


def values(header_list, name):
    return [value for key, value in header_list if key == name]


@pytest.mark.parametrize("path", WS_PATHS)
def test_additional_headers_are_sent_on_the_handshake(path):
    extra = {"traceparent": TRACEPARENT, "X-Request-Source": "test"}

    sent = handshake(path, WebSocketOptions(additional_headers=extra))

    assert values(sent, "traceparent") == [TRACEPARENT]
    assert values(sent, "x-request-source") == ["test"]
    assert extra == {"traceparent": TRACEPARENT, "X-Request-Source": "test"}


@pytest.mark.parametrize("path", WS_PATHS)
def test_an_authorization_in_additional_headers_replaces_the_key_in_any_casing(
    path,
):
    sent = handshake(
        path, WebSocketOptions(additional_headers={"AUTHORIZATION": "Bearer other"})
    )

    assert values(sent, "authorization") == ["Bearer other"]


@pytest.mark.parametrize("path", WS_PATHS)
def test_an_authorization_in_two_spellings_is_sent_once_the_last_one_given(path):
    extra = {"Authorization": "Bearer old", "authorization": "Bearer new"}

    sent = handshake(path, WebSocketOptions(additional_headers=extra))

    assert values(sent, "authorization") == ["Bearer new"]
    assert extra == {"Authorization": "Bearer old", "authorization": "Bearer new"}

    reversed_order = {"authorization": "Bearer new", "Authorization": "Bearer old"}
    sent = handshake(path, WebSocketOptions(additional_headers=reversed_order))

    assert values(sent, "authorization") == ["Bearer old"]


@pytest.mark.parametrize("path", WS_PATHS)
def test_model_is_the_methods_argument_whatever_the_additional_headers_say(path):
    default = handshake(path)

    sent = handshake(path, WebSocketOptions(additional_headers={"Model": "other"}))

    assert values(sent, "model") == values(default, "model")


@pytest.mark.parametrize("path", WS_PATHS)
def test_an_authorization_on_a_supplied_httpx_client_does_not_replace_the_key(
    path,
):
    def make_client(url, is_async):
        headers = {"Authorization": "Bearer client"}
        if is_async:
            http = httpx.AsyncClient(base_url=url, headers=headers)
            return AsyncFishAudio(api_key="test-key", httpx_client=http)
        http = httpx.Client(base_url=url, headers=headers)
        return FishAudio(api_key="test-key", httpx_client=http)

    with ws_server(path, make_client) as (server, client):
        consume(open_stream(client, path))

    assert values(server.stop().header_list, "authorization") == ["Bearer test-key"]


@pytest.mark.parametrize("path", WS_PATHS)
def test_a_user_agent_in_additional_headers_is_appended_to_the_sdks(path):
    assert values(handshake(path), "user-agent") == [USER_AGENT]

    sent = handshake(
        path, WebSocketOptions(additional_headers={"user-agent": "my-app/1.0"})
    )

    assert values(sent, "user-agent") == [f"{USER_AGENT} my-app/1.0"]


@pytest.mark.parametrize("path", WS_PATHS)
def test_the_last_of_two_spellings_of_user_agent_is_the_one_appended(path):
    extra = {"User-Agent": "base/1", "user-agent": "override/2"}

    sent = handshake(path, WebSocketOptions(additional_headers=extra))

    assert values(sent, "user-agent") == [f"{USER_AGENT} override/2"]
    assert extra == {"User-Agent": "base/1", "user-agent": "override/2"}


@pytest.mark.parametrize("path", WS_PATHS)
def test_default_options_send_the_same_header_names(path):
    without_options = handshake(path)
    with_default_options = handshake(path, WebSocketOptions())

    names = [name for name, _ in without_options]
    assert [name for name, _ in with_default_options] == names
    assert {"authorization", "user-agent", "model"} <= set(names)


@pytest.mark.parametrize("path", WS_PATHS)
def test_the_default_handshake_headers(path):
    """What a call without ws_options sends, written out."""
    sent = handshake(path)

    model = "transcribe-stream-2" if "asr" in path else "s3-pro"
    assert [name for name, _ in sent] == [
        "accept",
        "accept-encoding",
        "authorization",
        "model",
        "user-agent",
        "connection",
        "upgrade",
        "sec-websocket-key",
        "sec-websocket-version",
    ]
    assert values(sent, "authorization") == ["Bearer test-key"]
    assert values(sent, "model") == [model]
    assert values(sent, "user-agent") == [USER_AGENT]


@pytest.mark.parametrize("path", WS_PATHS)
def test_a_handshake_header_in_additional_headers_is_replaced_by_the_handshakes(
    path,
):
    extra = {"Sec-WebSocket-Version": "13"}

    sent = handshake(path, WebSocketOptions(additional_headers=extra))

    assert values(sent, "sec-websocket-version") == ["13"]
