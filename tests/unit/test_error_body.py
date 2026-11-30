"""Every error response raises the APIError subclass for its status.

The body may be anything a gateway or proxy sends: not an object, not JSON, not
valid text.
"""

from typing import Optional

import httpx
import pytest

from fishaudio.core import AsyncClientWrapper, ClientWrapper
from fishaudio.exceptions import APIError, ServerError

UTF16_NO_BOM = '{"message": "bad"}'.encode("utf-16-be")

# (body, content type, expected message, expected body text)
BODIES = [
    pytest.param(b"null", "application/json", "null", "null", id="null"),
    pytest.param(b"[]", "application/json", "[]", "[]", id="empty-list"),
    pytest.param(
        b'["bad", "request"]',
        "application/json",
        '["bad", "request"]',
        '["bad", "request"]',
        id="list",
    ),
    pytest.param(
        b'"quota exceeded"',
        "application/json",
        '"quota exceeded"',
        '"quota exceeded"',
        id="string",
    ),
    pytest.param(b"42", "application/json", "42", "42", id="number"),
    pytest.param(b"true", "application/json", "true", "true", id="boolean"),
    # Not valid UTF-8: httpx replaces the byte in the text.
    pytest.param(b"\xff", "application/json", "\ufffd", "\ufffd", id="invalid-utf8"),
    pytest.param(
        b"\x80not utf-8",
        "text/plain",
        "\ufffdnot utf-8",
        "\ufffdnot utf-8",
        id="invalid-utf8-text",
    ),
    # Declared UTF-16 without a byte order mark: decoding the text raises
    # UnicodeError, while the JSON itself still parses.
    pytest.param(
        UTF16_NO_BOM,
        "application/json; charset=utf-16",
        "bad",
        UTF16_NO_BOM.decode("utf-8", errors="replace"),
        id="utf16-without-bom",
    ),
    # Empty body: the status phrase.
    pytest.param(b"", "text/plain", None, "", id="empty"),
]

# (JSON object body, expected message)
OBJECTS = [
    ({"message": "bad voice"}, "bad voice"),
    ({"detail": "bad voice"}, "bad voice"),
    ({"message": "from message", "detail": "from detail"}, "from message"),
    ({"message": "", "detail": "from detail"}, "from detail"),
    ({"status": 400}, '{"status":400}'),
]


def _transport(status: int, body: bytes, content_type: str) -> httpx.MockTransport:
    return httpx.MockTransport(
        lambda request: httpx.Response(
            status, content=body, headers={"content-type": content_type}
        )
    )


def _sync_error(status: int, body: bytes, content_type: str, stream: bool) -> APIError:
    client = ClientWrapper(
        api_key="test-key",
        httpx_client=httpx.Client(
            base_url="https://api.example",
            transport=_transport(status, body, content_type),
        ),
    )
    with pytest.raises(APIError) as exc:
        client.request("GET", "/v1/anything", stream=stream)
    return exc.value


async def _async_error(
    status: int, body: bytes, content_type: str, stream: bool
) -> APIError:
    client = AsyncClientWrapper(
        api_key="test-key",
        httpx_client=httpx.AsyncClient(
            base_url="https://api.example",
            transport=_transport(status, body, content_type),
        ),
    )
    with pytest.raises(APIError) as exc:
        await client.request("GET", "/v1/anything", stream=stream)
    return exc.value


def _check(
    error: APIError,
    error_class: type,
    status: int,
    message: Optional[str],
    body_text: str,
) -> None:
    assert type(error) is error_class
    assert error.status == status
    assert error.message == (
        message if message is not None else httpx.codes.get_reason_phrase(status)
    )
    assert error.body == body_text


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("body,content_type,message,body_text", BODIES)
def test_sync_any_body_raises_api_error(body, content_type, message, body_text, stream):
    error = _sync_error(400, body, content_type, stream)
    _check(error, APIError, 400, message, body_text)


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("body,content_type,message,body_text", BODIES)
async def test_async_any_body_raises_api_error(
    body, content_type, message, body_text, stream
):
    error = await _async_error(503, body, content_type, stream)
    _check(error, ServerError, 503, message, body_text)


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("obj,message", OBJECTS)
def test_object_body_message_then_detail(obj, message, stream):
    body = httpx.Response(400, json=obj).content
    error = _sync_error(400, body, "application/json", stream)
    _check(error, APIError, 400, message, body.decode())
