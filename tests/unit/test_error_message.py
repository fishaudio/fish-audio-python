"""The message of an APIError built from an error body.

The message is exactly one of: the API's string ``message`` or ``detail``;
validation entries as ``loc: msg`` (the ``input`` field of an entry is never
copied into the message; an entry's own ``msg`` can still quote a rejected
value, as Pydantic's do for some errors); the text of a body that is not
JSON; or the status phrase, for every other JSON body. Each is one line of at
most 300 characters. The body always keeps the response as received.
"""

import codecs
import json
import pickle
from typing import Annotated, Literal, Optional, Union

import httpx
import pytest

from fishaudio.core import AsyncClientWrapper, ClientWrapper
from fishaudio.core.client_wrapper import _MESSAGE_LIMIT, _raise_for_status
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
        {"detail": {"code": 7, "reason": "café", "input": SECRET}},
        "Unprocessable Entity",
        id="unrecognized-object-status-phrase",
    ),
    pytest.param({"detail": 42}, "Unprocessable Entity", id="number"),
    pytest.param(
        {"detail": [{"msg": "ok"}, "plain", {"input": SECRET}]},
        "ok",
        id="items-that-are-not-entries-left-out",
    ),
    pytest.param(
        {"detail": [{"loc": ["a"], "msg": 5, "input": SECRET}]},
        "a",
        id="msg-not-a-string-location-only",
    ),
    pytest.param(
        {"detail": [{"loc": ["a\nb", 0], "msg": "x\r\ny\u001b[31m\u2028z"}]},
        "a\\nb.0: x\\r\\ny\\u001b[31m\\u2028z",
        id="control-characters-escaped",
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
def test_input_field_never_in_message(obj, message):
    error = _error(obj)
    assert SECRET not in error.message
    assert SECRET not in str(error)
    assert SECRET not in repr(error)


def test_long_string_message_is_cut():
    text = "m" * (_MESSAGE_LIMIT * 3)
    error = _error({"message": text})
    assert error.message == "m" * (_MESSAGE_LIMIT - 1) + "…"
    assert json.loads(error.body) == {"message": text}


def test_string_message_with_line_breaks_stays_on_one_line():
    error = _body_error({"detail": "first line\nsecond\u2028third\ud800"}, 400)
    assert error.message == "first line\\nsecond\\u2028third\\ud800"
    assert len(str(error).splitlines()) == 1


@pytest.mark.parametrize(
    "obj",
    [{}, {"detail": []}, {"detail": {}}, {"message": None, "detail": ""}],
    ids=["no-fields", "empty-list", "empty-object", "empty-values"],
)
def test_empty_fields_give_the_status_phrase(obj):
    error = _error(obj)
    assert error.message == "Unprocessable Entity"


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
    page = "<html>\n<body>\n" + HTML_PAGE
    error = _raw_error(502, page.encode(), "text/html")
    assert error.message == (
        "<html>\\n<body>\\n" + HTML_PAGE[: _MESSAGE_LIMIT - 1 - 16] + "…"
    )
    assert len(error.message) == _MESSAGE_LIMIT
    assert len(str(error).splitlines()) == 1
    assert error.body == page


def test_short_plain_text_body_is_unchanged():
    error = _raw_error(503, b"upstream unavailable, try again", "text/plain")
    assert error.message == "upstream unavailable, try again"
    assert error.body == "upstream unavailable, try again"


def test_text_at_the_limit_is_not_cut():
    text = "a" * _MESSAGE_LIMIT
    assert _raw_error(400, text.encode(), "text/plain").message == text
    longer = text + "b"
    assert _raw_error(400, longer.encode(), "text/plain").message == (text[:-1] + "…")


def test_cut_keeps_whole_characters():
    # Four-byte characters in UTF-8: the cut is between characters.
    text = "\U0001f41f" * (_MESSAGE_LIMIT + 10)
    message = _raw_error(400, text.encode(), "text/plain; charset=utf-8").message
    assert message == "\U0001f41f" * (_MESSAGE_LIMIT - 1) + "…"
    message.encode("utf-8")


def test_surrogates_are_escaped_and_never_split():
    # unicode_escape decodes an escaped pair as two code points. Each is
    # escaped, and an escape that does not fit is left out whole.
    escaped = b"a" * (_MESSAGE_LIMIT - 1) + b"\\ud83d\\udc1f" + b"z" * 10
    message = _raw_error(400, escaped, "text/plain; charset=unicode_escape").message
    assert message == "a" * (_MESSAGE_LIMIT - 1) + "…"
    short = _raw_error(400, b"x\\ud83d", "text/plain; charset=unicode_escape")
    assert short.message == "x\\ud83d"


def test_empty_body_gives_the_status_phrase():
    assert _raw_error(503, b"", "text/plain").message == "Service Unavailable"


# Bodies written by Pydantic itself, as a server's validation handler sends them.

from pydantic import (  # noqa: E402
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str
    page_size: int


def _pydantic_entries(adapter, value) -> list:
    with pytest.raises(ValidationError) as caught:
        adapter.validate_python(value)
    return json.loads(caught.value.json())


def _body_error(body: object, status: int = 422) -> APIError:
    response = httpx.Response(
        status,
        content=json.dumps(body).encode(),
        headers={"content-type": "application/json"},
        request=httpx.Request("POST", "https://api.fish.audio/v1/tts"),
    )
    with pytest.raises(APIError) as caught:
        _raise_for_status(response)
    return caught.value


def _input_free(error: APIError) -> None:
    for text in (error.message, str(error), repr(error)):
        assert SECRET not in text


def test_pydantic_top_level_list():
    entries = _pydantic_entries(
        TypeAdapter(_Strict), {"page_size": SECRET, "extra": SECRET}
    )
    assert any(entry.get("input") == SECRET for entry in entries)
    error = _body_error(entries)
    assert error.message == (
        "text: Field required; "
        "page_size: Input should be a valid integer, unable to parse string as an "
        "integer; extra: Extra inputs are not permitted"
    )
    _input_free(error)
    assert json.loads(error.body) == entries


def test_pydantic_list_under_detail():
    entries = _pydantic_entries(TypeAdapter(_Strict), {"text": 1, "page_size": 1})
    error = _body_error({"detail": entries})
    assert error.message == "text: Input should be a valid string"


@pytest.mark.parametrize("where", ["top-level", "detail"])
def test_entries_with_nothing_to_show_give_the_status_phrase(where):
    entries = _pydantic_entries(TypeAdapter(_Strict), {"page_size": SECRET})
    for entry in entries:
        entry["loc"] = []
        entry["msg"] = ""
    error = _body_error(entries if where == "top-level" else {"detail": entries})
    assert error.message == "Unprocessable Entity"
    _input_free(error)
    assert json.loads(error.body) == (
        entries if where == "top-level" else {"detail": entries}
    )


def test_entries_without_loc_or_msg_values_give_the_status_phrase():
    error = _body_error([{"loc": None, "msg": None, "input": SECRET}])
    assert error.message == "Unprocessable Entity"
    _input_free(error)


def test_field_name_with_a_newline_stays_on_one_line():
    entries = _pydantic_entries(
        TypeAdapter(_Strict), {"text": "t", "page_size": 1, "two\nlines": SECRET}
    )
    error = _body_error({"detail": entries})
    assert error.message == "two\\nlines: Extra inputs are not permitted"
    assert len(str(error).splitlines()) == 1
    _input_free(error)


def test_a_thousand_entries_are_bounded():
    entries = _pydantic_entries(TypeAdapter(list[int]), [SECRET] * 1000)
    assert len(entries) == 1000
    error = _body_error({"detail": entries})
    one = "Input should be a valid integer, unable to parse string as an integer"
    shown = error.message.split(" (and ")[0].split("; ")
    assert shown[0] == f"0: {one}"
    assert error.message.endswith(f" (and {1000 - len(shown)} more)")
    assert len(error.message) <= _MESSAGE_LIMIT
    _input_free(error)
    assert json.loads(error.body) == {"detail": entries}


def test_one_long_entry_is_cut_and_counts_the_rest():
    entries = [{"loc": ["a"], "msg": "m" * 1000}, {"loc": ["b"], "msg": "short"}]
    message = _body_error(entries).message
    assert message.endswith("… (and 1 more)")
    assert message.startswith("a: mmm")
    assert len(message) == _MESSAGE_LIMIT


def test_entries_that_fit_are_all_shown():
    entries = [{"loc": [f"f{i}"], "msg": "bad"} for i in range(5)]
    assert _body_error(entries).message == "; ".join(f"f{i}: bad" for i in range(5))


def test_pydantic_msg_can_quote_a_rejected_value():
    # The promise covers the input field only: Pydantic's own msg quotes a
    # discriminator value it does not know, and the message keeps msg as sent.
    class Cat(BaseModel):
        kind: Literal["cat"]

    class Dog(BaseModel):
        kind: Literal["dog"]

    adapter = TypeAdapter(Annotated[Union[Cat, Dog], Field(discriminator="kind")])
    entries = _pydantic_entries(adapter, {"kind": "fish-secret"})
    error = _body_error({"detail": entries})
    assert "fish-secret" in entries[0]["msg"]
    assert "fish-secret" in error.message


# Round 2: work done, what fits, where entries are found, logging.

import logging  # noqa: E402

from fishaudio.core import client_wrapper  # noqa: E402


def _big_entries_body() -> dict:
    # About 300 KB: a short first entry, a long Unicode msg second, then
    # thousands of ordinary entries, each with an input field.
    entries = [{"loc": ["a"], "msg": "short", "input": SECRET}]
    entries.append({"loc": ["b"], "msg": "é你" * 60_000, "input": SECRET})
    entries += [
        {"loc": ["body", i], "msg": "Field required", "input": SECRET}
        for i in range(2_000)
    ]
    return {"detail": entries}


def test_escaping_stops_once_the_message_is_full(monkeypatch):
    calls = []
    real = client_wrapper._escape
    monkeypatch.setattr(
        client_wrapper, "_escape", lambda char: calls.append(1) or real(char)
    )
    body = _big_entries_body()
    error = _body_error(body)
    # The second entry does not fit, so it and the 2,000 after it are counted.
    assert error.message == "a: short (and 2001 more)"
    # Only text that can reach the message is escaped.
    assert len(calls) <= 2 * _MESSAGE_LIMIT
    assert json.loads(error.body) == body


def test_counter_reserved_only_when_something_is_left_out():
    entries = [{"msg": "m" * 288}, {"msg": "y"}]
    message = _body_error(entries).message
    assert message == "m" * 288 + "; y"
    assert len(message) == 291


def test_counter_takes_back_whole_entries_to_fit():
    entries = [{"msg": "m" * 285}, {"msg": "n" * 5}, {"msg": "z" * 400}]
    # "m"*285 + "; nnnnn" is 292; the counter does not fit after it, so the
    # second entry is taken back and counted.
    assert _body_error(entries).message == "m" * 285 + " (and 2 more)"


def test_empty_entries_in_message_fall_through_to_detail():
    good = _pydantic_entries(TypeAdapter(_Strict), {"text": "t"})
    body = {"message": [{"loc": [], "msg": "", "input": SECRET}], "detail": good}
    error = _body_error(body)
    assert error.message == "page_size: Field required"
    _input_free(error)


def test_status_phrase_only_when_no_place_shows_anything():
    body = {
        "message": [{"loc": [], "msg": ""}],
        "detail": [{"msg": None, "input": SECRET}],
        "errors": [{"loc": [""], "input": SECRET}],
    }
    error = _body_error(body)
    assert error.message == "Unprocessable Entity"
    _input_free(error)


def test_entries_under_errors():
    entries = _pydantic_entries(TypeAdapter(_Strict), {"page_size": SECRET})
    error = _body_error({"status": 422, "errors": entries})
    assert error.message.startswith("text: Field required; page_size: ")
    _input_free(error)


def test_string_message_wins_over_errors_entries():
    body = {"message": "page_size: Must be at least 1", "errors": [{"msg": "x"}]}
    assert _body_error(body).message == "page_size: Must be at least 1"


def test_errors_that_are_not_entries_give_the_status_phrase():
    # The live API's own errors items: field, in, code, message.
    body = {"status": 422, "errors": [{"field": "page_size", "code": "x"}]}
    error = _body_error(body)
    assert error.message == "Unprocessable Entity"
    assert json.loads(error.body) == body


def test_lone_surrogates_are_escaped_and_log_as_utf8(tmp_path):
    body = [{"loc": ["f\ud800"], "msg": "bad \udc00 value", "input": SECRET}]
    raw = json.dumps(body).encode("ascii")  # \ud800 as a JSON escape
    response = httpx.Response(
        422,
        content=raw,
        headers={"content-type": "application/json"},
        request=httpx.Request("POST", "https://api.fish.audio/v1/tts"),
    )
    with pytest.raises(APIError) as caught:
        _raise_for_status(response)
    error = caught.value
    assert error.message == "f\\ud800: bad \\udc00 value"
    str(error).encode("utf-8")

    log_file = tmp_path / "errors.log"
    handler = logging.FileHandler(log_file, encoding="utf-8")
    failures = []
    handler.handleError = lambda record: failures.append(record)
    logger = logging.getLogger("fishaudio-test-utf8")
    logger.addHandler(handler)
    logger.propagate = False
    try:
        logger.error("request failed: %s", error)
    finally:
        logger.removeHandler(handler)
        handler.close()
    assert failures == []
    assert log_file.read_text(encoding="utf-8") == (
        "request failed: HTTP 422: f\\ud800: bad \\udc00 value\n"
    )


def test_ellipsis_never_splits_an_escape():
    # The escape fits the limit, but not with the ellipsis after it.
    text = "a" * (_MESSAGE_LIMIT - 6) + "\x1b" + "zz"
    message = _body_error({"detail": text}, 400).message
    assert message == "a" * (_MESSAGE_LIMIT - 6) + "…"
    # In an entry: "\\n" ends exactly at the limit and more follows.
    entries = [{"msg": "a" * (_MESSAGE_LIMIT - 2) + "\n" + "zz"}]
    assert _body_error(entries).message == "a" * (_MESSAGE_LIMIT - 2) + "…"


# Round 3: JSON the SDK does not recognize is never shown.


def _response_error(
    status: int,
    content: bytes,
    content_type: str,
    reason: Optional[bytes] = None,
) -> APIError:
    extensions = {} if reason is None else {"reason_phrase": reason}
    response = httpx.Response(
        status,
        content=content,
        headers={"content-type": content_type},
        extensions=extensions,
        request=httpx.Request("POST", "https://api.fish.audio/v1/tts"),
    )
    with pytest.raises(APIError) as caught:
        _raise_for_status(response)
    return caught.value


LATIN1_MARKER = "café-marker"


def _latin1_entries() -> list:
    entries = _pydantic_entries(TypeAdapter(_Strict), {"page_size": LATIN1_MARKER})
    assert any(entry.get("input") == LATIN1_MARKER for entry in entries)
    return entries


def test_pydantic_422_declared_latin1_utf8_bytes():
    # UTF-8 bytes under a Latin-1 label: the JSON still parses from the bytes.
    raw = json.dumps(_latin1_entries(), ensure_ascii=False).encode("utf-8")
    error = _response_error(422, raw, "application/json; charset=latin-1")
    assert error.message.startswith("text: Field required; page_size: ")
    assert LATIN1_MARKER not in error.message
    assert LATIN1_MARKER not in str(error)


@pytest.mark.parametrize(
    "content_type",
    ["application/json; charset=latin-1", "text/plain; charset=latin-1"],
)
def test_pydantic_422_in_latin1_that_does_not_parse(content_type):
    # Latin-1 bytes: not valid JSON text, so parsing fails. The body is JSON by
    # its type or its first byte, so the message is the status phrase, never
    # the decoded text with its input field.
    raw = json.dumps(_latin1_entries(), ensure_ascii=False).encode("latin-1")
    error = _response_error(422, raw, content_type)
    assert error.message == "Unprocessable Entity"
    assert "marker" not in str(error)
    assert LATIN1_MARKER in error.body


@pytest.mark.parametrize("lead", [b"", b"\xef\xbb\xbf", b" \r\n\t"])
def test_body_that_starts_like_json_is_not_shown(lead):
    error = _response_error(400, lead + b'{"input": "x", broken', "text/plain")
    assert error.message == "Bad Request"


@pytest.mark.parametrize(
    "content_type", ["application/problem+json", "Application/JSON; charset=utf-8"]
)
def test_declared_json_that_does_not_parse_is_not_shown(content_type):
    error = _response_error(400, b"input=x; not json", content_type)
    assert error.message == "Bad Request"


def test_text_that_is_not_json_is_still_shown():
    error = _response_error(502, b"<html>bad gateway</html>", "text/html")
    assert error.message == "<html>bad gateway</html>"


def test_custom_reason_phrase():
    body = json.dumps([{"loc": [], "msg": ""}]).encode()
    error = _response_error(529, body, "application/json", b"Upstream overloaded")
    assert error.message == "Upstream overloaded"
    assert str(error) == "HTTP 529: Upstream overloaded"
    error = _response_error(
        529, b'{"x": 1}', "application/json", b"Upstream overloaded"
    )
    assert error.message == "Upstream overloaded"


@pytest.mark.parametrize(
    "status, reason, message",
    [
        (529, b"", "Error"),
        (529, b"   ", "Error"),
        (529, None, "Error"),
        (503, b"", "Service Unavailable"),
        (503, None, "Service Unavailable"),
        (400, b"Bad\tThing", "Bad\\tThing"),
        (400, b"x" * 400, "x" * (_MESSAGE_LIMIT - 1) + "…"),
    ],
    ids=[
        "empty-unknown",
        "blank-unknown",
        "none-unknown",
        "empty-known",
        "none-known",
        "escaped",
        "bounded",
    ],
)
def test_status_phrase_is_never_blank_and_is_bounded(status, reason, message):
    error = _response_error(status, b"{}", "application/json", reason)
    assert error.message == message
    assert len(str(error).splitlines()) == 1


def test_megabyte_string_in_unrecognized_detail(monkeypatch):
    calls = []
    real = client_wrapper._escape
    monkeypatch.setattr(
        client_wrapper, "_escape", lambda char: calls.append(1) or real(char)
    )
    body = {"detail": {"note": "\n" * (1 << 20), "input": SECRET}}
    error = _body_error(body)
    assert error.message == "Unprocessable Entity"
    assert len(calls) <= len("Unprocessable Entity")
    assert json.loads(error.body) == body


def test_megabyte_string_message_escapes_only_what_is_shown(monkeypatch):
    calls = []
    real = client_wrapper._escape
    monkeypatch.setattr(
        client_wrapper, "_escape", lambda char: calls.append(1) or real(char)
    )
    error = _body_error({"message": "\x01" * (1 << 20)}, 400)
    assert error.message == "\\u0001" * ((_MESSAGE_LIMIT - 1) // 6) + "…"
    assert len(calls) <= _MESSAGE_LIMIT


# Round 4: never raise, code, byte order marks, known costs.


def _ascii_header_client(status: int, content: bytes, content_type: bytes):
    # A custom client that decodes headers as ASCII, with a non-ASCII
    # Content-Type parameter: reading the header the usual way raises
    # UnicodeDecodeError.
    def hook(response):
        response.headers.encoding = "ascii"

    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            status, content=content, headers=[(b"content-type", content_type)]
        )
    )
    return ClientWrapper(
        api_key="k",
        httpx_client=httpx.Client(
            base_url="https://api.example",
            transport=transport,
            event_hooks={"response": [hook]},
        ),
    )


@pytest.mark.parametrize(
    "content, content_type, message",
    [
        (
            b"upstream unavailable",
            b'text/plain; note="caf\xc3\xa9"',
            "upstream unavailable",
        ),
        (b"{broken", b"text/plain; note=caf\xc3\xa9", "Service Unavailable"),
        (
            b'{"code": "account_pending_closure"}',
            b"application/json; note=caf\xc3\xa9",
            "account_pending_closure",
        ),
        (b"\xff\xfeoops", b"application/json; note=caf\xc3\xa9", "Service Unavailable"),
    ],
    ids=["text", "starts-like-json", "json", "declared-json"],
)
def test_undecodable_content_type_still_raises_api_error(
    content, content_type, message
):
    client = _ascii_header_client(503, content, content_type)
    with pytest.raises(APIError) as caught:
        client.request("GET", "/wallet/credit")
    assert type(caught.value).__name__ == "ServerError"
    assert caught.value.message == message


def test_building_the_message_never_raises(monkeypatch):
    def broken(*args):
        raise RuntimeError("formatter bug")

    monkeypatch.setattr(client_wrapper, "_compose_message", broken)
    assert _body_error({"message": "x"}, 503).message == "Service Unavailable"
    monkeypatch.setattr(client_wrapper, "_status_phrase", broken)
    assert _body_error({"message": "x"}, 503).message == "Error"


@pytest.mark.parametrize(
    "body, message",
    [
        ({"code": "account_pending_closure"}, "account_pending_closure"),
        ({"code": "plan_empty", "message": "No plan"}, "No plan"),
        ({"code": "plan_empty", "detail": "No plan"}, "No plan"),
        ({"code": "", "detail": ""}, "Forbidden"),
        ({"code": 4031}, "Forbidden"),
        ({"code": "line\nbreak"}, "line\\nbreak"),
        ({"code": "c" * 400}, "c" * (_MESSAGE_LIMIT - 1) + "…"),
    ],
    ids=[
        "code-alone",
        "message-first",
        "detail-first",
        "empty",
        "not-a-string",
        "escaped",
        "bounded",
    ],
)
def test_code_is_the_api_identifier(body, message):
    error = _body_error(body, 403)
    assert error.message == message
    assert json.loads(error.body) == body


@pytest.mark.parametrize(
    "encoding", ["utf-8-sig", "utf-16-le", "utf-16-be", "utf-32-le", "utf-32-be"]
)
def test_truncated_json_after_any_bom_is_not_shown(encoding):
    bom = {
        "utf-8-sig": b"",  # the codec writes the mark itself
        "utf-16-le": codecs.BOM_UTF16_LE,
        "utf-16-be": codecs.BOM_UTF16_BE,
        "utf-32-le": codecs.BOM_UTF32_LE,
        "utf-32-be": codecs.BOM_UTF32_BE,
    }[encoding]
    raw = bom + '{"detail": [{"input": "x"'.encode(encoding)
    error = _response_error(400, raw, "text/plain")
    assert error.message == "Bad Request"
    assert error.body  # kept, as decoded


def test_utf32be_truncated_json_labelled_text_plain():
    raw = codecs.BOM_UTF32_BE + '{"message": "never shown'.encode("utf-32-be")
    error = _response_error(502, raw, "text/plain")
    assert error.message == "Bad Gateway"


def test_plain_text_starting_with_a_bracket_gives_the_status_phrase():
    # A known cost of the rule: text that starts like JSON is treated as JSON.
    # The text is in body.
    text = "[upstream] queue is full; retry after 10 s"
    error = _response_error(503, text.encode(), "text/plain")
    assert error.message == "Service Unavailable"
    assert error.body == text


def test_a_dictionary_key_can_appear_in_loc():
    # The promise is about the input field: a key the caller chose is part of
    # the location Pydantic reports, and the message shows it.
    entries = _pydantic_entries(TypeAdapter(dict[str, int]), {"my-key": "x"})
    error = _body_error({"detail": entries})
    assert error.message.startswith("my-key: ")
    assert "'x'" not in error.message


# Round 5: one ordered list of sources.


def test_error_field():
    error = _body_error({"error": "audio_too_long"}, 400)
    assert error.message == "audio_too_long"


def test_detail_object_message_then_code():
    body = {"detail": {"code": "audio_too_long", "message": "Maximum 10 hours"}}
    assert _body_error(body, 400).message == "Maximum 10 hours"
    assert _body_error({"detail": {"code": "audio_too_long"}}, 400).message == (
        "audio_too_long"
    )


def test_entries_come_before_code():
    entries = _pydantic_entries(TypeAdapter(_Strict), {"text": "t", "page_size": "x"})
    error = _body_error({"detail": entries, "code": "invalid_request"})
    assert error.message.startswith("page_size: Input should be a valid integer")


def test_sources_read_fixed_paths_only():
    # Nothing is searched for: a message nested anywhere else is not shown.
    body = {"data": {"message": "deep"}, "detail": {"inner": {"message": "deeper"}}}
    assert _body_error(body, 400).message == "Bad Request"
    # A non-string at a source's path is skipped, not printed.
    body = {"error": {"message": "openai-style", "input": SECRET}}
    error = _body_error(body, 400)
    assert error.message == "Bad Request"
    _input_free(error)


def test_source_order_is_the_documented_one():
    # Each earlier source wins over every later one.
    bodies = [
        {"message": "m", "detail": "d", "error": "e", "code": "c"},
        {"detail": "d", "error": "e", "code": "c"},
        {"detail": [{"msg": "v"}], "error": "e", "code": "c"},
        {"detail": {"message": "dm", "code": "dc"}, "error": "e", "code": "c"},
        {"detail": {"code": "dc"}, "error": "e", "code": "c"},
        {"error": "e", "code": "c"},
        {"code": "c"},
    ]
    assert [_body_error(b, 400).message for b in bodies] == [
        "m",
        "d",
        "v",
        "dm",
        "dc",
        "e",
        "c",
    ]


# One case per error body shape the API is known to send (rows of the
# inventory of error body shapes). WebSocket frames and handshake refusals
# take other paths and are not here.

INVENTORY = [
    pytest.param(
        401,
        b'{"status":401,"message":"Invalid token"}',
        "application/json",
        "Invalid token",
        id="1-status-message",
    ),
    pytest.param(
        500,
        b'{"status":500,"message":"Internal Server Error"}',
        "application/json",
        "Internal Server Error",
        id="2-unhandled",
    ),
    pytest.param(
        422,
        json.dumps(
            {
                "status": 422,
                "message": "limit: Must be an integer (and 1 more)",
                "errors": [
                    {
                        "field": "limit",
                        "in": "query",
                        "code": "invalid_type",
                        "message": "Must be an integer",
                    },
                    {
                        "field": "page",
                        "in": "query",
                        "code": "out_of_range",
                        "message": "Must be at least 1",
                    },
                ],
            }
        ).encode(),
        "application/json",
        "limit: Must be an integer (and 1 more)",
        id="3-validation-with-message",
    ),
    pytest.param(
        403,
        b'{"code":"api_key_scope_forbidden","message":"This API key is limited'
        b' to its scopes and cannot call this endpoint."}',
        "application/json",
        "This API key is limited to its scopes and cannot call this endpoint.",
        id="4-code-message",
    ),
    pytest.param(
        403,
        b'{"code":"account_pending_closure"}',
        "application/json",
        "account_pending_closure",
        id="4b-code-alone",
    ),
    pytest.param(
        400,
        b'{"code":"protected_name","message":"\\"X\\" is a protected trademark.'
        b' Rename your voice.","name":"X"}',
        "application/json",
        '"X" is a protected trademark. Rename your voice.',
        id="5-code-message-name",
    ),
    pytest.param(
        401,
        b"No permission -- see authorization schemes",
        "text/plain; charset=utf-8",
        "No permission -- see authorization schemes",
        id="6-plain-text",
    ),
    pytest.param(405, b"", "text/plain", "Method Not Allowed", id="7-empty"),
    pytest.param(
        404,
        b'{"status":404,"message":"no route serves this path"}',
        "application/json",
        "no route serves this path",
        id="8-gateway",
    ),
    pytest.param(
        400,
        b'{"error":"audio_too_long"}',
        "application/json",
        "audio_too_long",
        id="upstream-error",
    ),
    pytest.param(
        400,
        b'{"detail":{"code":"audio_too_long","message":"Maximum 10 hours"}}',
        "application/json",
        "Maximum 10 hours",
        id="upstream-detail-object",
    ),
    pytest.param(
        422,
        b'{"detail":[{"loc":["body","text"],"msg":"Field required",'
        b'"input":{"secret":1}}]}',
        "application/json",
        "body.text: Field required",
        id="pydantic-detail-list",
    ),
    pytest.param(
        524,
        b"<!DOCTYPE html>\n<html><head><title>524: A timeout occurred</title>",
        "text/html; charset=UTF-8",
        "<!DOCTYPE html>\\n<html><head><title>524: A timeout occurred</title>",
        id="cdn-html",
    ),
    pytest.param(
        404,
        b"Nothing matches the given URI",
        "text/plain; charset=utf-8",
        "Nothing matches the given URI",
        id="L11-live-plain-text",
    ),
    pytest.param(405, b"", "text/html", "Method Not Allowed", id="L13-live-empty-html"),
]


@pytest.mark.parametrize("status, content, content_type, message", INVENTORY)
def test_inventory_shape(status, content, content_type, message):
    error = _response_error(status, content, content_type)
    assert error.message == message
    assert error.body == content.decode()


# Round 6: only declared text is shown; blank candidates are skipped.

MSGPACK_MARKER = "msgpack-input-marker"


def _msgpack_validation_body() -> bytes:
    # A Pydantic 422 as MessagePack (map, array and str headers written by
    # hand), with the submitted value in its input field.
    def s(text: str) -> bytes:
        raw = text.encode()
        return bytes([0xD9, len(raw)]) + raw

    entry = (
        bytes([0x83])
        + s("loc")
        + bytes([0x92])
        + s("body")
        + s("text")
        + s("msg")
        + s("Input should be a valid string")
        + s("input")
        + s(MSGPACK_MARKER)
    )
    return bytes([0x81]) + s("detail") + bytes([0x91]) + entry


@pytest.mark.parametrize(
    "content_type",
    ["application/msgpack", "application/x-msgpack", "application/octet-stream"],
)
def test_binary_error_body_is_not_shown(content_type):
    raw = _msgpack_validation_body()
    error = _response_error(422, raw, content_type)
    assert error.message == "Unprocessable Entity"
    assert MSGPACK_MARKER not in str(error)
    assert MSGPACK_MARKER in error.body


def _msgpack_transport():
    raw = _msgpack_validation_body()
    return httpx.MockTransport(
        lambda request: httpx.Response(
            422, content=raw, headers={"content-type": "application/msgpack"}
        )
    )


@pytest.mark.parametrize("stream", [False, True])
def test_binary_error_body_is_not_shown_by_the_sync_client(stream):
    client = ClientWrapper(
        api_key="k",
        httpx_client=httpx.Client(
            base_url="https://api.example", transport=_msgpack_transport()
        ),
    )
    with pytest.raises(APIError) as caught:
        client.request("POST", "/v1/tts", stream=stream)
    assert caught.value.message == "Unprocessable Entity"
    assert MSGPACK_MARKER not in str(caught.value)


@pytest.mark.parametrize("stream", [False, True])
async def test_binary_error_body_is_not_shown_by_the_async_client(stream):
    client = AsyncClientWrapper(
        api_key="k",
        httpx_client=httpx.AsyncClient(
            base_url="https://api.example", transport=_msgpack_transport()
        ),
    )
    with pytest.raises(APIError) as caught:
        await client.request("POST", "/v1/tts", stream=stream)
    assert caught.value.message == "Unprocessable Entity"
    assert MSGPACK_MARKER not in str(caught.value)


def test_body_without_a_content_type_is_not_shown():
    response = httpx.Response(
        502,
        content=b"upstream said: input=secret",
        request=httpx.Request("GET", "https://api.fish.audio/model"),
    )
    assert "content-type" not in response.headers
    with pytest.raises(APIError) as caught:
        _raise_for_status(response)
    assert caught.value.message == "Bad Gateway"
    assert caught.value.body == "upstream said: input=secret"


@pytest.mark.parametrize(
    "content_type",
    [
        "text/plain",
        "text/plain; charset=utf-8",
        "text/html; charset=UTF-8",
        "TEXT/Plain",
    ],
)
def test_declared_text_is_shown(content_type):
    error = _response_error(503, b"upstream unavailable", content_type)
    assert error.message == "upstream unavailable"


@pytest.mark.parametrize(
    "body, message",
    [
        ({"detail": {"message": "  ", "code": "audio_too_long"}}, "audio_too_long"),
        ({"message": " \n\t", "detail": "No plan"}, "No plan"),
        ({"detail": "   ", "error": "audio_too_long"}, "audio_too_long"),
        ({"error": " ", "code": "c"}, "c"),
        ({"message": "\u3000", "code": "c"}, "c"),
        ({"code": "  "}, "Bad Request"),
        ({"detail": [{"msg": "  "}], "code": "c"}, "c"),
        ({"detail": [{"loc": [" "], "msg": " "}], "code": "c"}, "c"),
        ({"detail": [{"loc": ["body", "text"], "msg": "  "}]}, "body.text"),
        ({"detail": [{"msg": " "}, {"msg": "Field required"}]}, "Field required"),
    ],
    ids=[
        "detail-message",
        "message",
        "detail",
        "error",
        "unicode-space",
        "code",
        "entry-msg",
        "entry-loc-and-msg",
        "entry-loc-kept",
        "entry-skipped",
    ],
)
def test_blank_candidates_are_skipped(body, message):
    assert _body_error(body, 400).message == message


def test_blank_text_body_gives_the_status_phrase():
    error = _response_error(503, b" \r\n\t ", "text/plain")
    assert error.message == "Service Unavailable"


def test_json_in_a_declared_legacy_charset_gives_the_status_phrase():
    # A known cost: httpx parses JSON from the bytes as UTF-8, so Latin-1
    # JSON does not parse even though the text decodes. It is not parsed
    # again from the text; body keeps it.
    raw = '{"message":"Crédit épuisé"}'.encode("latin-1")
    error = _response_error(402, raw, "application/json; charset=latin-1")
    assert error.message == "Payment Required"
    assert error.body == '{"message":"Crédit épuisé"}'


# Round 7: only one plain-text or HTML type is shown; candidates are stripped.


def _headers_error(status: int, content: bytes, headers: list) -> APIError:
    response = httpx.Response(
        status,
        content=content,
        headers=headers,
        request=httpx.Request("POST", "https://api.fish.audio/v1/tts"),
    )
    with pytest.raises(APIError) as caught:
        _raise_for_status(response)
    return caught.value


@pytest.mark.parametrize(
    "headers",
    [
        [(b"content-type", b"text/plain"), (b"content-type", b"application/msgpack")],
        [(b"content-type", b"application/msgpack"), (b"content-type", b"text/plain")],
        [(b"content-type", b"text/plain"), (b"content-type", b"text/plain")],
        [(b"content-type", b"text/plain, application/msgpack")],
        [(b"content-type", b"text/html; charset=utf-8, application/msgpack")],
    ],
    ids=["text-first", "msgpack-first", "same-twice", "combined", "combined-params"],
)
def test_ambiguous_content_type_is_not_shown(headers):
    raw = _msgpack_validation_body()
    error = _headers_error(422, raw, headers)
    assert error.message == "Unprocessable Entity"
    assert MSGPACK_MARKER not in str(error)
    assert MSGPACK_MARKER in error.body


def test_ambiguous_content_type_through_the_client():
    raw = _msgpack_validation_body()
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            422,
            content=raw,
            headers=[
                (b"content-type", b"text/plain"),
                (b"content-type", b"application/msgpack"),
            ],
        )
    )
    client = ClientWrapper(
        api_key="k",
        httpx_client=httpx.Client(base_url="https://api.example", transport=transport),
    )
    with pytest.raises(APIError) as caught:
        client.request("POST", "/v1/tts")
    assert caught.value.message == "Unprocessable Entity"
    assert MSGPACK_MARKER not in str(caught.value)


def test_event_stream_error_is_not_shown():
    entries = [{"loc": ["body", "text"], "msg": "Field required", "input": SECRET}]
    raw = ("event: error\ndata: " + json.dumps({"detail": entries}) + "\n\n").encode()
    error = _response_error(422, raw, "text/event-stream")
    assert error.message == "Unprocessable Entity"
    _input_free(error)
    assert error.body == raw.decode()


@pytest.mark.parametrize(
    "content_type", ["text/csv", "text/xml", "text/markdown", "text/plainx"]
)
def test_other_text_types_are_not_shown(content_type):
    error = _response_error(400, b"input=x", content_type)
    assert error.message == "Bad Request"


@pytest.mark.parametrize(
    "body, message",
    [
        ({"message": " " * 310 + "Insufficient credit"}, "Insufficient credit"),
        ({"message": "Insufficient credit" + " " * 310}, "Insufficient credit"),
        ({"detail": "\n\t No plan \r\n"}, "No plan"),
        ({"detail": {"message": " " * 400 + "Maximum 10 hours"}}, "Maximum 10 hours"),
        ({"error": "  audio_too_long  "}, "audio_too_long"),
        ({"code": "　c　"}, "c"),
        (
            {
                "detail": [
                    {"loc": ["body", "text"], "msg": " " * 400 + "Field required"}
                ]
            },
            "body.text: Field required",
        ),
        ({"message": "  two  words  "}, "two  words"),
    ],
    ids=[
        "leading",
        "trailing",
        "detail",
        "detail-message",
        "error",
        "code",
        "entry-msg",
        "inner-kept",
    ],
)
def test_candidates_are_stripped_before_bounding(body, message):
    assert _body_error(body, 402).message == message


def test_plain_text_is_stripped_before_bounding():
    text = " \r\n" * 200 + "upstream unavailable" + "\n" * 50
    error = _response_error(503, text.encode(), "text/plain")
    assert error.message == "upstream unavailable"
    assert error.body == text


# Round 8: the JSON check sees the text as shown; nothing is copied whole;
# quoted commas; long locations.

from fishaudio.core.client_wrapper import _NON_SPACE  # noqa: E402

LEADS = [
    "\n",
    "\f",
    "\v",
    "\x1c",
    " ",
    " ",
    " ",
    "　",
    "\f \n",
    "  \f\r\n　",
    "﻿\f",
    "\f﻿ ",
]


def _text_plain_client(content: bytes, content_type: str = "text/plain"):
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            422, content=content, headers={"content-type": content_type}
        )
    )
    return ClientWrapper(
        api_key="k",
        httpx_client=httpx.Client(base_url="https://api.example", transport=transport),
    )


@pytest.mark.parametrize("lead", LEADS, ids=[repr(lead) for lead in LEADS])
@pytest.mark.parametrize("content_type", ["text/plain", "text/html; charset=utf-8"])
def test_whitespace_before_json_never_shows_input(lead, content_type):
    entries = _pydantic_entries(
        TypeAdapter(_Strict), {"text": [SECRET], "page_size": 1}
    )
    content = (lead + json.dumps({"detail": entries})).encode()
    client = _text_plain_client(content, content_type)
    with pytest.raises(APIError) as caught:
        client.request("GET", "/wallet/self/api-credit")
    _input_free(caught.value)
    assert caught.value.message in (
        "Unprocessable Entity",
        "text: Input should be a valid string",
    )
    assert SECRET in caught.value.body


def test_regex_whitespace_is_str_whitespace():
    # _text strips with \s and the JSON check skips \s; both must be the
    # whitespace of str.isspace and str.strip, for every code point.
    wrong = [
        code
        for code in range(0x110000)
        if (_NON_SPACE.match(chr(code)) is None) != chr(code).isspace()
        or (chr(code).strip() == "") != chr(code).isspace()
    ]
    assert wrong == []


_ALLOCATION_SCRIPT = r"""
import json, sys, tracemalloc
import httpx
from fishaudio.core.client_wrapper import _error_message, _read_error_body

big = "x" * (8 << 20)
padded = " " + big + " "
cases = {
    "message": (402, {"message": padded}, "application/json"),
    "detail-message": (400, {"detail": {"message": padded}}, "application/json"),
    "counted-entries": (
        422,
        {"detail": [{"msg": "short"}, {"msg": padded}, {"msg": padded}]},
        "application/json",
    ),
    "shown-entry": (
        422, {"detail": [{"loc": ["body", "text"], "msg": padded}]}, "application/json"
    ),
    "long-location": (
        422, {"detail": [{"loc": [" " * 350 + big], "msg": "bad"}]}, "application/json"
    ),
    "many-location-parts": (
        422, {"detail": [{"loc": ["part"] * 100000, "msg": "bad"}]}, "application/json"
    ),
    "plain-text": (503, padded, "text/plain"),
    "trailing-spaces": (503, "short" + " " * (8 << 20), "text/plain"),
    "leading-spaces": (503, " " * (8 << 20) + "short", "text/plain"),
    "binary": (422, big, "application/msgpack"),
}
result = {}
for name, (status, body, content_type) in cases.items():
    content = (body if isinstance(body, str) else json.dumps(body)).encode()
    response = httpx.Response(
        status,
        content=content,
        headers={"content-type": content_type},
        request=httpx.Request("GET", "https://api.example/x"),
    )
    data, text, parsed = _read_error_body(response)
    tracemalloc.start()
    message = _error_message(response, data, text, parsed)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    result[name] = [peak, message[:24], len(message)]
    del response, data, text, content
print(json.dumps(result))
"""


def test_formatting_never_copies_a_long_field():
    # Run in a child process: tracemalloc is global, and a test must not
    # start or stop a caller's tracing. Decoding and parsing happen before
    # tracing starts; only the formatter is measured.
    import subprocess
    import sys

    run = subprocess.run(
        [sys.executable, "-I", "-c", _ALLOCATION_SCRIPT],
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    result = json.loads(run.stdout)
    messages = {name: message for name, (_, message, _) in result.items()}
    assert messages["counted-entries"] == "short (and 2 more)"
    assert messages["message"].startswith("xxx")
    assert messages["long-location"].startswith("…")
    assert messages["many-location-parts"].startswith("…")
    assert messages["trailing-spaces"] == "short"
    assert messages["leading-spaces"] == "short"
    assert messages["binary"] == "Unprocessable Entity"
    for name, (peak, _, length) in result.items():
        assert length <= _MESSAGE_LIMIT, name
        assert peak < 64 * 1024, (name, peak)


@pytest.mark.parametrize(
    "content_type",
    [
        'text/plain; note="west,east"',
        'text/plain; note="a\\",b"',
        'text/html; charset=utf-8; note=",,"',
        'text/plain; note=""',
        "text/plain ; charset=utf-8 ",
        'text/plain; a=b ;c="d"',
    ],
)
def test_comma_inside_a_quoted_parameter_is_one_type(content_type):
    error = _response_error(503, b"Queue full. Retry in 10 seconds.", content_type)
    assert error.message == "Queue full. Retry in 10 seconds."


@pytest.mark.parametrize(
    "content_type",
    [
        'text/plain; note="west", application/msgpack',
        'text/plain; note="a\\"", application/msgpack',
        'text/plain; note="never closed, application/msgpack',
        "text/plain, text/html",
        'text/plain; note=west", application/json, east"',
        'text/plain; note=we"st',
        'text/plain; note="a"b"',
        "text/plain; note=",
        "text/plain; =x",
        "text/plain; note",
        "text/plain; charset = utf-8",
        "text/plain/x",
        "text",
        "",
        "text/plain;;charset=utf-8",
        "text/plain;",
        "text/plain; ;",
        'text/plain; note="' + "a" * 300 + '"',
    ],
    ids=[
        "comma-after-quoted",
        "comma-after-escaped-quote",
        "unclosed-quote",
        "two-types",
        "review-stray-quote-comma",
        "stray-quote",
        "text-after-quoted",
        "empty-value",
        "empty-name",
        "no-value",
        "spaces-around-equals",
        "three-parts",
        "no-subtype",
        "empty",
        "empty-parameter",
        "trailing-semicolon",
        "blank-parameter",
        "over-the-length-limit",
    ],
)
def test_outside_the_media_type_grammar_is_not_shown(content_type):
    error = _response_error(503, b"Queue full.", content_type)
    assert error.message == "Service Unavailable"


def test_long_location_keeps_its_end_and_the_reason():
    key = " " * 350 + "credits"
    entries = _pydantic_entries(TypeAdapter(dict[str, int]), {key: "many"})
    error = _body_error({"detail": entries})
    loc = ".".join(str(part) for part in entries[0]["loc"])
    assert (
        error.message == ("…" + loc[-99:] + ": " + entries[0]["msg"])[:_MESSAGE_LIMIT]
    )
    assert "Input should be a valid integer" in error.message
    assert error.message.startswith("…" + " " * (99 - len(loc.lstrip())))


@pytest.mark.parametrize(
    "loc, shown",
    [
        (["a" * 100], "a" * 100),
        (["a" * 101], "…" + "a" * 99),
        (["body", "b" * 200], "…" + "b" * 99),
        (["x" * 98, 7], "x" * 98 + ".7"),
        (["x" * 99, 7], "…" + "x" * 97 + ".7"),
        (["\x01" * 100], "…" + "\\u0001" * 16),
    ],
    ids=["at-limit", "one-over", "end-kept", "number-fits", "number-kept", "escapes"],
)
def test_location_rule(loc, shown):
    error = _body_error({"detail": [{"loc": loc, "msg": "bad"}]})
    assert error.message == shown + ": bad"


# PR review: the media-type check is linear.

_MEDIA_TYPE_TIMING_SCRIPT = r"""
import json, time
import httpx
from fishaudio.core.client_wrapper import _ONE_MEDIA_TYPE, _declares_readable_text

n = 20000
shapes = {
    "review": "text/plain" + "; " * 40 + "@",
    "semicolon-space": "text/plain" + "; " * n + "@",
    "semicolon-quote": "text/plain" + ';"' * n,
    "escaped-quotes": 'text/plain; a="' + '\\"' * n,
    "escaped-quotes-then-junk": 'text/plain; a="' + '\\"' * n + '"@',
    "spaced-parameters": "text/plain" + " ; a=b" * n + " @",
    "long-token": "text/plain; a=" + "b" * n + " @",
}
result = {}
for name, value in shapes.items():
    # The pattern itself, without the length limit, on long inputs.
    start = time.perf_counter()
    matched = _ONE_MEDIA_TYPE.fullmatch(value)
    seconds = time.perf_counter() - start
    response = httpx.Response(200, headers={"content-type": value})
    result[name] = [seconds, bool(matched), _declares_readable_text(response)]
print(json.dumps(result))
"""


def test_media_type_check_is_linear_on_adversarial_values():
    # In a child process with a timeout: a pattern that backtracks would
    # hang the test run rather than fail it.
    import subprocess
    import sys

    run = subprocess.run(
        [sys.executable, "-I", "-c", _MEDIA_TYPE_TIMING_SCRIPT],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    result = json.loads(run.stdout)
    assert set(result) == {
        "review",
        "semicolon-space",
        "semicolon-quote",
        "escaped-quotes",
        "escaped-quotes-then-junk",
        "spaced-parameters",
        "long-token",
    }
    for name, (seconds, matched, readable) in result.items():
        assert not matched, name
        assert not readable, name
        # Linear work on up to 120,000 characters takes a few milliseconds;
        # the backtracking pattern took 0.4 s on 22 repeats of "; ".
        assert seconds < 0.25, (name, seconds)
