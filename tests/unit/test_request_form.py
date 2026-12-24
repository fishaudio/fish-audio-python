"""``client.request(form=...)`` sends multipart/form-data, with or without a
file, as the TypeScript and Go SDKs do: ``POST /v1/tts`` refuses a urlencoded
form with a 415.

The tests run the real client against a local HTTP server and read the bytes
it received.
"""

import asyncio
import contextlib
import threading
from email.parser import BytesParser
from email.policy import HTTP
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

from fishaudio import AsyncFishAudio, FishAudio, RequestOptions


class _Record(BaseHTTPRequestHandler):
    """Keeps the Content-Type and the body of each request; answers 200."""

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("content-length", 0)))
        self.server.received.append((self.headers.get("content-type"), body))
        self.send_response(200)
        self.send_header("content-length", "0")
        self.end_headers()

    do_PATCH = do_POST

    def log_message(self, *args):
        pass


@contextlib.contextmanager
def recording_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Record)
    server.daemon_threads = True
    server.received = []
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", server.received
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def send(kind, url, *, client_headers=None, **kwargs):
    """``request("POST", "/v1/tts", **kwargs)`` on a sync or async client."""
    if kind == "sync":
        http = httpx.Client(base_url=url, headers=client_headers)
        with FishAudio(api_key="k", httpx_client=http) as client:
            client.request("POST", "/v1/tts", **kwargs)
        http.close()
        return

    async def call():
        async with httpx.AsyncClient(base_url=url, headers=client_headers) as http:
            client = AsyncFishAudio(api_key="k", httpx_client=http)
            await client.request("POST", "/v1/tts", **kwargs)

    asyncio.run(call())


def fields(content_type, body):
    """The (name, text) parts of a multipart body, framed by its own
    Content-Type."""
    assert content_type.startswith("multipart/form-data; boundary=")
    message = BytesParser(policy=HTTP).parsebytes(
        f"Content-Type: {content_type}\r\n\r\n".encode() + body
    )
    assert message.is_multipart()
    return [
        (part.get_param("name", header="content-disposition"), part.get_content())
        for part in message.iter_parts()
    ]


KINDS = ["sync", "async"]


@pytest.mark.parametrize("kind", KINDS)
def test_a_form_without_files_is_sent_as_multipart(kind):
    with recording_server() as (url, received):
        send(kind, url, form={"text": "Hi."})
    content_type, body = received[0]
    assert fields(content_type, body) == [("text", "Hi.")]
    # Each part is a field, not a file.
    assert b"filename" not in body


@pytest.mark.parametrize("kind", KINDS)
def test_values_are_sent_as_the_other_sdks_send_them(kind):
    with recording_server() as (url, received):
        send(
            kind,
            url,
            form={
                "text": "Hi.",
                "left_out": None,
                "tags": ["a", None, "b"],
                "count": 3,
                "speed": 1.5,
                "normalize": True,
                "latency": False,
            },
        )
    assert fields(*received[0]) == [
        ("text", "Hi."),
        ("tags", "a"),
        ("tags", "b"),
        ("count", "3"),
        ("speed", "1.5"),
        ("normalize", "true"),
        ("latency", "false"),
    ]


@pytest.mark.parametrize("kind", KINDS)
def test_an_empty_form_is_an_empty_multipart_form(kind):
    with recording_server() as (url, received):
        send(kind, url, form={"left_out": None})
    content_type, body = received[0]
    boundary = content_type.split("boundary=")[1]
    assert content_type.startswith("multipart/form-data")
    assert body == f"--{boundary}--\r\n".encode()


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("where", ["request", "client"])
@pytest.mark.parametrize(
    "given",
    [
        "multipart/form-data",
        "application/x-www-form-urlencoded",
        "application/json",
    ],
)
def test_a_content_type_of_the_caller_does_not_label_another_body(kind, where, given):
    headers = {"Content-Type": given}
    with recording_server() as (url, received):
        if where == "request":
            options = RequestOptions(additional_headers=headers)
            send(kind, url, form={"text": "Hi."}, request_options=options)
        else:
            send(kind, url, form={"text": "Hi."}, client_headers=headers)
    # The header names the boundary that frames the body.
    assert fields(*received[0]) == [("text", "Hi.")]


@pytest.mark.parametrize("kind", KINDS)
def test_additional_body_fields_join_the_multipart_form(kind):
    options = RequestOptions(additional_body_params={"format": "mp3", "text": None})
    with recording_server() as (url, received):
        send(
            kind,
            url,
            form={"text": "Hi.", "latency": "normal"},
            request_options=options,
        )
    assert fields(*received[0]) == [("latency", "normal"), ("format", "mp3")]
