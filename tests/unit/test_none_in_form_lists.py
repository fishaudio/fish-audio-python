"""A ``None`` inside a list of a form is not sent, with a file as without one.

``texts`` of a new voice is the exception: the API wants one text per voice and
refuses a shorter list, so a ``None`` there keeps its place as a blank text.

The tests run the real clients against a local HTTP server and read the bytes
it received.
"""

import asyncio
import contextlib
import sys
from urllib.parse import parse_qsl

import pytest

from fishaudio import AsyncFishAudio, FishAudio, RequestOptions

from .test_request_form import fields, recording_server


def _received(kind, call):
    """What the server got from ``call(client)`` on a sync or async client. The
    server's empty answer is no voice, so the call may raise after sending."""
    with recording_server() as (url, received):
        if kind == "sync":
            with FishAudio(api_key="k", base_url=url) as client:
                _ignore_answer(lambda: call(client))
        else:

            async def run():
                async with AsyncFishAudio(api_key="k", base_url=url) as client:
                    await call(client)

            _ignore_answer(lambda: asyncio.run(run()))
    assert len(received) == 1
    return received[0]


def _ignore_answer(send):
    with contextlib.suppress(Exception):
        send()


def _values(request, name):
    return [value for field, value in fields(*request) if field == name]


KINDS = ["sync", "async"]
FILE = ("a.txt", b"x")

WITH_A_FILE = {
    "request": lambda tags: (
        lambda c: c.request("POST", "/x", form={"tags": tags}, files={"file": FILE})
    ),
    "request, additional fields": lambda tags: (
        lambda c: c.request(
            "POST",
            "/x",
            files={"file": FILE},
            request_options=RequestOptions(additional_body_params={"tags": tags}),
        )
    ),
    "voices.create": lambda tags: (
        lambda c: c.voices.create(title="t", voices=[b"x"], tags=tags)
    ),
    "voices.update": lambda tags: (
        lambda c: c.voices.update("id", cover_image=b"x", tags=tags)
    ),
}


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("name", WITH_A_FILE)
@pytest.mark.parametrize(
    ("tags", "sent"),
    [(["a", None, "b"], ["a", "b"]), ([None], []), (["a", ""], ["a", ""])],
)
def test_none_in_a_list_is_left_out_next_to_a_file(kind, name, tags, sent):
    request = _received(kind, WITH_A_FILE[name](tags))
    assert b"filename=" in request[1]
    assert _values(request, "tags") == sent


@pytest.mark.parametrize("kind", KINDS)
def test_none_in_the_tags_of_an_update_without_a_cover_is_left_out(kind):
    content_type, body = _received(
        kind, lambda c: c.voices.update("id", tags=["a", None, "b"])
    )
    assert content_type == "application/x-www-form-urlencoded"
    sent = parse_qsl(body.decode(), keep_blank_values=True)
    assert sent == [("tags", "a"), ("tags", "b")]


@pytest.mark.parametrize("kind", KINDS)
def test_none_in_texts_keeps_its_place(kind):
    request = _received(
        kind,
        lambda c: c.voices.create(title="t", voices=[b"x", b"y"], texts=[None, "two"]),
    )
    assert _values(request, "texts") == ["", "two"]


def _legacy(call):
    from fish_audio_sdk import Session

    with recording_server() as (url, received), Session("k", base_url=url) as session:
        _ignore_answer(lambda: call(session))
    assert len(received) == 1
    return received[0]


@pytest.mark.skipif(
    sys.version_info < (3, 10), reason="fish_audio_sdk needs Python 3.10"
)
def test_the_older_package_sends_the_same():
    created = _legacy(
        lambda s: s.create_model(
            title="t", voices=[b"x", b"y"], texts=[None, "two"], tags=["a", None]
        )
    )
    assert _values(created, "tags") == ["a"]
    assert _values(created, "texts") == ["", "two"]
    updated = _legacy(
        lambda s: s.update_model("id", cover_image=b"x", tags=["a", None])
    )
    assert _values(updated, "tags") == ["a"]
