"""The message of an APIError built from an error body.

A string ``message`` or ``detail`` is the message as sent. A list of
validation entries gives each entry's ``loc`` and ``msg`` only: the ``input``
field of an entry is never copied into the message. (An entry's own ``msg``
can still quote a rejected value; Pydantic's do for some errors.) Any other shape gives a bounded JSON excerpt,
and a body with neither field gives its text, bounded the same way. The body
always keeps the response as received.
"""

import json
import pickle
from typing import Annotated, Literal, Union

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
        {"detail": {"code": 7, "reason": "café"}},
        '{"code":7,"reason":"café"}',
        id="object-excerpt",
    ),
    pytest.param({"detail": 42}, "42", id="number"),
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


def test_large_structure_is_cut_with_an_ellipsis():
    big = {"items": [{"input": "x" * 50} for _ in range(1000)]}
    error = _error({"detail": big})
    assert len(error.message) == _MESSAGE_LIMIT
    assert error.message == (
        json.dumps(big, ensure_ascii=False, separators=(",", ":"))[: _MESSAGE_LIMIT - 1]
        + "…"
    )
    assert json.loads(error.body) == {"detail": big}


def test_large_list_of_non_entries_is_cut():
    error = _error({"detail": [SECRET * 100]})
    assert len(error.message) == _MESSAGE_LIMIT
    assert error.message.endswith("…")


def test_cut_only_past_the_limit():
    # '{"k":"' + n characters + '"}' is n + 8 characters of JSON.
    exact = {"k": "z" * (_MESSAGE_LIMIT - 8)}
    assert (
        _error({"detail": exact}).message
        == '{"k":"' + "z" * (_MESSAGE_LIMIT - 8) + '"}'
    )
    over = {"k": "z" * (_MESSAGE_LIMIT - 7)}  # one character over
    message = _error({"detail": over}).message
    assert message == '{"k":"' + "z" * (_MESSAGE_LIMIT - 7) + "…"
    assert len(message) == _MESSAGE_LIMIT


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


def test_long_object_without_message_or_detail_is_cut():
    obj = {"other": [{"input": SECRET * 20}]}
    error = _error(obj)
    assert len(error.message) == _MESSAGE_LIMIT
    assert error.message.endswith("…")
    assert json.loads(error.body) == obj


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
import tracemalloc  # noqa: E402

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


def test_formatter_memory_is_bounded():
    body = _big_entries_body()
    text = json.dumps(body, ensure_ascii=False)
    assert len(text.encode()) > 300_000
    tracemalloc.start()
    try:
        message = client_wrapper._error_message(body, text, 422)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert len(message) <= _MESSAGE_LIMIT
    assert peak < 64 * 1024


def test_json_excerpt_memory_is_bounded():
    big = {"items": [{"k": i, "v": "x" * 20} for i in range(20_000)]}
    tracemalloc.start()
    try:
        message = client_wrapper._error_message({"detail": big}, "", 400)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert len(message) == _MESSAGE_LIMIT
    assert peak < 64 * 1024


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


def test_errors_that_are_not_entries_give_the_body_excerpt():
    # The live API's own errors items: field, in, code, message.
    body = {"status": 422, "errors": [{"field": "page_size", "code": "x"}]}
    error = _body_error(body)
    assert error.message == error.body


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
