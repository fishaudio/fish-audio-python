"""Tests for core components."""

from unittest.mock import patch

import httpx
import pytest

from fishaudio.core import (
    OMIT,
    AsyncClientWrapper,
    ClientWrapper,
    RequestOptions,
    WebSocketOptions,
)


class TestOMIT:
    """Test OMIT sentinel."""

    def test_omit_is_falsy(self):
        assert not OMIT

    def test_omit_repr(self):
        assert repr(OMIT) == "OMIT"

    def test_omit_identity(self):
        # OMIT should be a singleton-like value
        value = OMIT
        assert value is OMIT


class TestRequestOptions:
    """Test RequestOptions class."""

    def test_defaults(self):
        options = RequestOptions()
        assert options.timeout is None
        assert options.max_retries is None
        assert options.additional_headers == {}
        assert options.additional_query_params == {}

    def test_with_values(self):
        options = RequestOptions(
            timeout=30.0,
            max_retries=3,
            additional_headers={"X-Custom": "value"},
            additional_query_params={"param": "value"},
        )
        assert options.timeout == 30.0
        assert options.max_retries == 3
        assert options.additional_headers == {"X-Custom": "value"}
        assert options.additional_query_params == {"param": "value"}

    def test_get_timeout(self):
        options = RequestOptions(timeout=30.0)
        timeout = options.get_timeout()
        assert isinstance(timeout, httpx.Timeout)
        assert timeout.connect == 30.0


class TestWebSocketOptions:
    """Test WebSocketOptions class."""

    def test_to_httpx_ws_kwargs_all_options(self):
        """Test to_httpx_ws_kwargs with all options set."""
        options = WebSocketOptions(
            keepalive_ping_timeout_seconds=60.0,
            keepalive_ping_interval_seconds=30.0,
            max_message_size_bytes=131072,
            queue_size=1024,
        )
        kwargs = options.to_httpx_ws_kwargs()
        assert kwargs == {
            "keepalive_ping_timeout_seconds": 60.0,
            "keepalive_ping_interval_seconds": 30.0,
            "max_message_size_bytes": 131072,
            "queue_size": 1024,
        }

    def test_to_httpx_ws_kwargs_partial_options(self):
        """Test to_httpx_ws_kwargs with only some options set."""
        options = WebSocketOptions(keepalive_ping_timeout_seconds=60.0)
        kwargs = options.to_httpx_ws_kwargs()
        assert kwargs == {"keepalive_ping_timeout_seconds": 60.0}
        assert "keepalive_ping_interval_seconds" not in kwargs

    def test_to_httpx_ws_kwargs_does_not_add_defaults(self):
        """A caller merging the result over its own defaults keeps them."""
        merged = {
            "max_message_size_bytes": 90000,
            **WebSocketOptions(queue_size=2).to_httpx_ws_kwargs(),
        }
        assert merged == {"max_message_size_bytes": 90000, "queue_size": 2}

    def test_to_httpx_ws_kwargs_no_options(self):
        """Test to_httpx_ws_kwargs with no options set."""
        options = WebSocketOptions()
        assert options.to_httpx_ws_kwargs() == {}


class TestClientWrapper:
    """Test sync ClientWrapper."""

    def test_init_with_api_key(self, mock_api_key, mock_base_url):
        wrapper = ClientWrapper(
            api_key=mock_api_key, base_url=mock_base_url, timeout=60.0
        )
        assert wrapper.api_key == mock_api_key
        assert wrapper.base_url == mock_base_url

    def test_init_without_api_key_raises(self):
        with (
            patch.dict("os.environ", {}, clear=True),
            pytest.raises(ValueError, match="API key must be provided"),
        ):
            ClientWrapper()

    def test_init_with_env_var(self, mock_api_key):
        with patch.dict("os.environ", {"FISH_API_KEY": mock_api_key}):
            wrapper = ClientWrapper()
            assert wrapper.api_key == mock_api_key

    def test_get_headers(self, mock_api_key):
        wrapper = ClientWrapper(api_key=mock_api_key)
        headers = wrapper.get_headers()
        assert headers["Authorization"] == f"Bearer {mock_api_key}"
        assert "User-Agent" in headers

    def test_get_headers_with_additional(self, mock_api_key):
        wrapper = ClientWrapper(api_key=mock_api_key)
        headers = wrapper.get_headers({"X-Custom": "value"})
        assert headers["X-Custom"] == "value"
        assert headers["Authorization"] == f"Bearer {mock_api_key}"


class TestApiKeyWhitespace:
    """A key read from a file or the environment often ends with a newline."""

    @pytest.mark.parametrize("source", ["argument", "environment"])
    def test_whitespace_around_the_key_is_not_sent(self, monkeypatch, source):
        seen = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request.headers["authorization"])
            return httpx.Response(200, json={})

        http = httpx.Client(
            base_url="https://api.test", transport=httpx.MockTransport(handler)
        )
        if source == "argument":
            wrapper = ClientWrapper(api_key=" secret-key\r\n", httpx_client=http)
        else:
            monkeypatch.setenv("FISH_API_KEY", "secret-key\n")
            wrapper = ClientWrapper(httpx_client=http)
        wrapper.request("GET", "/x")
        assert seen == ["Bearer secret-key"]

    def test_a_key_of_only_whitespace_is_missing(self, monkeypatch):
        monkeypatch.delenv("FISH_API_KEY", raising=False)
        with pytest.raises(ValueError, match="API key must be provided"):
            ClientWrapper(api_key=" \n")


class TestRequestHeaders:
    """Headers passed by a method win over RequestOptions, whatever their case."""

    def test_explicit_header_replaces_additional_header_of_other_case(
        self, mock_api_key
    ):
        wrapper = ClientWrapper(api_key=mock_api_key)
        kwargs = {"headers": {"model": "transcribe-1-pro"}}
        wrapper._prepare_request_kwargs(
            RequestOptions(additional_headers={"Model": "transcribe-1"}), kwargs
        )
        models = {k: v for k, v in kwargs["headers"].items() if k.lower() == "model"}
        assert models == {"model": "transcribe-1-pro"}

    def test_additional_header_is_kept_without_an_explicit_one(self, mock_api_key):
        wrapper = ClientWrapper(api_key=mock_api_key)
        kwargs = {}
        wrapper._prepare_request_kwargs(
            RequestOptions(additional_headers={"Model": "transcribe-1-pro"}), kwargs
        )
        assert kwargs["headers"]["Model"] == "transcribe-1-pro"
        assert kwargs["headers"]["Authorization"] == f"Bearer {mock_api_key}"

    @pytest.mark.parametrize(
        "name", ["authorization", "AUTHORIZATION", "Authorization"]
    )
    def test_additional_header_replaces_the_sdk_header_of_other_case(
        self, mock_api_key, name
    ):
        # Sent through httpx, which would send two spellings as two headers.
        seen = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request.headers.get_list("authorization"))
            return httpx.Response(200, json={})

        http = httpx.Client(
            base_url="https://api.test", transport=httpx.MockTransport(handler)
        )
        wrapper = ClientWrapper(api_key=mock_api_key, httpx_client=http)
        wrapper.request(
            "GET",
            "/x",
            request_options=RequestOptions(additional_headers={name: "Bearer other"}),
        )
        wrapper.request("GET", "/x")
        assert seen == [["Bearer other"], [f"Bearer {mock_api_key}"]]

    @pytest.mark.parametrize(
        ("given", "expected"),
        [
            ({"Authorization": "Bearer a", "authorization": "Bearer b"}, "Bearer b"),
            ({"authorization": "Bearer b", "AUTHORIZATION": "Bearer a"}, "Bearer a"),
        ],
    )
    def test_authorization_in_two_spellings_is_sent_once_the_last_one_given(
        self, mock_api_key, given, expected
    ):
        seen = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request.headers.get_list("authorization"))
            return httpx.Response(200, json={})

        http = httpx.Client(
            base_url="https://api.test", transport=httpx.MockTransport(handler)
        )
        wrapper = ClientWrapper(api_key=mock_api_key, httpx_client=http)
        before = dict(given)
        wrapper.request(
            "GET", "/x", request_options=RequestOptions(additional_headers=given)
        )
        assert seen == [[expected]]
        assert given == before

    def test_additional_user_agent_is_sent_once_after_the_sdk_one(self, mock_api_key):
        wrapper = ClientWrapper(api_key=mock_api_key)
        headers = wrapper.get_headers({"user-agent": "mine"})
        sent = {k: v for k, v in headers.items() if k.lower() == "user-agent"}
        assert list(sent) == ["User-Agent"]
        assert sent["User-Agent"].startswith("fish-audio-python/")
        assert sent["User-Agent"].endswith(" mine")


class TestRequestQueryParams:
    """RequestOptions.additional_query_params reach the request URL."""

    @pytest.mark.parametrize(
        ("method_params", "expected"),
        [
            (None, {"extra": "1"}),
            ({"page_size": "10"}, {"page_size": "10", "extra": "1"}),
        ],
    )
    def test_additional_query_params_are_sent(
        self, mock_api_key, method_params, expected
    ):
        seen = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(dict(request.url.params))
            return httpx.Response(200, json={})

        http = httpx.Client(
            base_url="https://api.test", transport=httpx.MockTransport(handler)
        )
        wrapper = ClientWrapper(api_key=mock_api_key, httpx_client=http)
        kwargs = {} if method_params is None else {"params": method_params}
        wrapper.request(
            "GET",
            "/x",
            request_options=RequestOptions(additional_query_params={"extra": "1"}),
            **kwargs,
        )
        assert seen == [expected]


class TestAsyncClientWrapper:
    """Test async AsyncClientWrapper."""

    def test_init_with_api_key(self, mock_api_key, mock_base_url):
        wrapper = AsyncClientWrapper(
            api_key=mock_api_key, base_url=mock_base_url, timeout=60.0
        )
        assert wrapper.api_key == mock_api_key
        assert wrapper.base_url == mock_base_url

    def test_init_without_api_key_raises(self):
        with (
            patch.dict("os.environ", {}, clear=True),
            pytest.raises(ValueError, match="API key must be provided"),
        ):
            AsyncClientWrapper()

    def test_get_headers(self, mock_api_key):
        wrapper = AsyncClientWrapper(api_key=mock_api_key)
        headers = wrapper.get_headers()
        assert headers["Authorization"] == f"Bearer {mock_api_key}"
        assert "User-Agent" in headers
