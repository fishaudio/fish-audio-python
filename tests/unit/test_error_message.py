"""The message of an APIError built from an error body.

A string ``message`` or ``detail`` is the message as sent. A list of
validation entries gives each entry's location and ``msg`` only, never the
caller's submitted ``input``. Any other shape gives a bounded JSON excerpt,
and a body with neither field gives its text, bounded the same way. The body
always keeps the response as received.
"""

import json
import pickle

import httpx
import pytest

from fishaudio.core import AsyncClientWrapper, ClientWrapper
from fishaudio.core.client_wrapper import _EXCERPT_LIMIT, _raise_for_status
from fishaudio.exceptions import APIError

SECRET = "my private script text"

# (JSON object body, expected message)
CASES = [
    pytest.param(
        {
            "status": 422,
            "message": "page_size: Must be at least 1",
            "errors": [{"loc": ["page_size"], "msg": "x", "input": SECRET}],
        },
        "page_size: Must be at least 1",
        id="live-422-shape-string-message-wins",
    ),
    pytest.param(
        {"detail": [{"loc": ["page_size"], "msg": "Must be at least 1"}]},
        "page_size: Must be at least 1",
        id="one-entry",
    ),
    pytest.param(
        {
            "detail": [
                {
                    "type": "missing",
                    "loc": ["body", "text"],
                    "msg": "Field required",
                    "input": {"reference_id": SECRET},
                },
                {
                    "type": "greater_than_equal",
                    "loc": ["query", "page_size"],
                    "msg": "Input should be greater than or equal to 1",
                    "input": SECRET,
                    "ctx": {"ge": 1},
                },
            ]
        },
        "body.text: Field required; "
        "query.page_size: Input should be greater than or equal to 1",
        id="fastapi-entries-without-input",
    ),
    pytest.param(
        {"detail": [{"loc": ["body", "references", 0, "audio"], "msg": "bad"}]},
        "body.references.0.audio: bad",
        id="numeric-location",
    ),
    pytest.param(
        {"detail": [{"msg": "no location"}, {"loc": [], "msg": "empty location"}]},
        "no location; empty location",
        id="no-location",
    ),
    pytest.param(
        {"detail": [{"loc": "body.text", "msg": "a"}, {"loc": [{"x": 1}], "msg": "b"}]},
        "a; b",
        id="location-not-a-list-of-names",
    ),
    pytest.param(
        {"detail": [{"loc": [True], "msg": "a"}]},
        "a",
        id="boolean-is-not-a-location",
    ),
    pytest.param(
        {"message": [{"loc": ["voice"], "msg": "unknown"}]},
        "voice: unknown",
        id="entries-in-message",
    ),
    pytest.param(
        {"message": {"code": 7}, "detail": "from detail"},
        "from detail",
        id="string-detail-beats-structured-message",
    ),
    pytest.param(
        {"detail": {"code": 7, "reason": "café"}},
        '{"code":7,"reason":"café"}',
        id="object-excerpt",
    ),
    pytest.param({"detail": 42}, "42", id="number"),
    pytest.param(
        {"detail": [{"msg": "ok"}, "plain"]},
        '[{"msg":"ok"},"plain"]',
        id="list-not-all-entries-excerpt",
    ),
    pytest.param(
        {"detail": [{"loc": ["a"], "msg": 5}]},
        '[{"loc":["a"],"msg":5}]',
        id="msg-not-a-string-excerpt",
    ),
]


def _error(obj) -> APIError:
    response = httpx.Response(
        422, json=obj, request=httpx.Request("GET", "https://api.fish.audio/model")
    )
    with pytest.raises(APIError) as caught:
        _raise_for_status(response)
    return caught.value


@pytest.mark.parametrize("obj, message", CASES)
def test_message(obj, message):
    error = _error(obj)
    assert error.message == message
    assert str(error) == f"HTTP 422: {message}"
    assert json.loads(error.body) == obj


@pytest.mark.parametrize("obj, message", CASES)
def test_submitted_input_never_in_message(obj, message):
    error = _error(obj)
    assert SECRET not in error.message
    assert SECRET not in str(error)
    assert SECRET not in repr(error)


def test_large_structure_is_cut_with_an_ellipsis():
    big = {"items": [{"input": "x" * 50} for _ in range(1000)]}
    error = _error({"detail": big})
    assert len(error.message) == _EXCERPT_LIMIT + 1
    assert error.message.endswith("…")
    assert (
        error.message[:-1]
        == json.dumps(big, ensure_ascii=False, separators=(",", ":"))[:_EXCERPT_LIMIT]
    )
    assert json.loads(error.body) == {"detail": big}


def test_large_list_of_non_entries_is_cut():
    error = _error({"detail": [SECRET * 100]})
    assert len(error.message) == _EXCERPT_LIMIT + 1
    assert error.message.endswith("…")


def test_cut_only_past_the_limit():
    # '{"k":"' + n characters + '"}' is n + 8 characters of JSON.
    exact = {"k": "z" * (_EXCERPT_LIMIT - 8)}
    assert (
        _error({"detail": exact}).message
        == '{"k":"' + "z" * (_EXCERPT_LIMIT - 8) + '"}'
    )
    over = {"k": "z" * (_EXCERPT_LIMIT - 7)}  # one character over
    message = _error({"detail": over}).message
    assert message == '{"k":"' + "z" * (_EXCERPT_LIMIT - 7) + '"' + "…"
    assert len(message) == _EXCERPT_LIMIT + 1


def test_long_string_message_is_kept_whole():
    text = "m" * (_EXCERPT_LIMIT * 3)
    assert _error({"message": text}).message == text


@pytest.mark.parametrize(
    "obj",
    [{}, {"detail": []}, {"detail": {}}, {"message": None, "detail": ""}],
    ids=["no-fields", "empty-list", "empty-object", "empty-values"],
)
def test_empty_fields_fall_back_to_the_body_text(obj):
    error = _error(obj)
    assert error.message == error.body


def test_message_is_a_str_and_survives_pickle():
    error = _error({"detail": [{"loc": ["a"], "msg": "b", "input": SECRET}]})
    assert type(error.message) is str
    copy = pickle.loads(pickle.dumps(error))
    assert copy.message == "a: b"
    assert str(copy) == str(error)


VALIDATION_BODY = json.dumps(
    {"detail": [{"loc": ["body", "text"], "msg": "Field required", "input": SECRET}]}
).encode()


def _transport():
    return httpx.MockTransport(
        lambda request: httpx.Response(
            422, content=VALIDATION_BODY, headers={"content-type": "application/json"}
        )
    )


@pytest.mark.parametrize("stream", [False, True])
def test_sync_client(stream):
    client = ClientWrapper(
        api_key="k",
        httpx_client=httpx.Client(
            base_url="https://api.example", transport=_transport()
        ),
    )
    with pytest.raises(APIError) as caught:
        client.request("POST", "/v1/tts", stream=stream)
    assert caught.value.message == "body.text: Field required"
    assert caught.value.body == VALIDATION_BODY.decode()


@pytest.mark.parametrize("stream", [False, True])
async def test_async_client(stream):
    client = AsyncClientWrapper(
        api_key="k",
        httpx_client=httpx.AsyncClient(
            base_url="https://api.example", transport=_transport()
        ),
    )
    with pytest.raises(APIError) as caught:
        await client.request("POST", "/v1/tts", stream=stream)
    assert caught.value.message == "body.text: Field required"
    assert caught.value.body == VALIDATION_BODY.decode()


HTML_PAGE = (
    "<!DOCTYPE html><html><head><title>502 Bad Gateway</title></head><body>"
    + "<p>upstream connect error or disconnect/reset before headers</p>" * 200
    + "</body></html>"
)


def _raw_error(status: int, content: bytes, content_type: str) -> APIError:
    response = httpx.Response(
        status,
        content=content,
        headers={"content-type": content_type},
        request=httpx.Request("GET", "https://api.fish.audio/model"),
    )
    with pytest.raises(APIError) as caught:
        _raise_for_status(response)
    return caught.value


def test_long_html_body_is_cut_and_the_body_is_whole():
    error = _raw_error(502, HTML_PAGE.encode(), "text/html")
    assert error.message == HTML_PAGE[:_EXCERPT_LIMIT] + "…"
    assert str(error) == f"HTTP 502: {error.message}"
    assert error.body == HTML_PAGE


def test_short_plain_text_body_is_unchanged():
    error = _raw_error(503, b"upstream unavailable, try again", "text/plain")
    assert error.message == "upstream unavailable, try again"
    assert error.body == "upstream unavailable, try again"


def test_text_at_the_limit_is_not_cut():
    text = "a" * _EXCERPT_LIMIT
    assert _raw_error(400, text.encode(), "text/plain").message == text
    longer = text + "b"
    assert _raw_error(400, longer.encode(), "text/plain").message == text + "…"


def test_long_object_without_message_or_detail_is_cut():
    obj = {"errors": [{"input": SECRET * 20}]}
    error = _error(obj)
    assert len(error.message) == _EXCERPT_LIMIT + 1
    assert error.message.endswith("…")
    assert json.loads(error.body) == obj


def test_cut_keeps_whole_characters():
    # Four-byte characters in UTF-8: the cut is between characters.
    text = "\U0001f41f" * (_EXCERPT_LIMIT + 10)
    message = _raw_error(400, text.encode(), "text/plain; charset=utf-8").message
    assert message == "\U0001f41f" * _EXCERPT_LIMIT + "…"
    message.encode("utf-8")  # no lone surrogate


def test_cut_does_not_end_on_half_a_surrogate_pair():
    # unicode_escape decodes an escaped pair as two code points; a cut
    # between them would leave a lone high surrogate.
    escaped = b"a" * (_EXCERPT_LIMIT - 1) + b"\\ud83d\\udc1f" + b"z" * 10
    message = _raw_error(400, escaped, "text/plain; charset=unicode_escape").message
    assert message == "a" * (_EXCERPT_LIMIT - 1) + "…"


def test_empty_body_gives_the_status_phrase():
    assert _raw_error(503, b"", "text/plain").message == "Service Unavailable"
