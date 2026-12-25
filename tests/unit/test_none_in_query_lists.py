"""A ``None`` inside a list of the query is not sent, as a ``None`` on its own.

The API reads an empty ``tag`` as a tag no voice has, so one ``None`` in the
list gave an empty page. The tests run the real clients against a local HTTP
server and read the query it received.
"""

import asyncio
import contextlib
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlsplit

import pytest

from fishaudio import AsyncFishAudio, FishAudio, RequestOptions


@pytest.fixture
def server():
    """The URL of a server that answers ``{}``, and the paths it was asked."""
    paths = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            paths.append(self.path)
            self.send_response(200)
            self.send_header("content-length", "2")
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    httpd.daemon_threads = True
    thread = threading.Thread(target=httpd.serve_forever, args=(0.01,), daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_port}", paths
    httpd.shutdown()
    httpd.server_close()
    thread.join()


def _sent(server, kind, call):
    """The query of ``call(client)``. ``{}`` is no page, so the call may raise
    after sending."""
    url, paths = server
    with contextlib.suppress(Exception):
        if kind == "sync":
            with FishAudio(api_key="k", base_url=url) as client:
                call(client)
        else:

            async def run():
                async with AsyncFishAudio(api_key="k", base_url=url) as client:
                    await call(client)

            asyncio.run(run())
    assert len(paths) == 1
    return parse_qsl(urlsplit(paths[0]).query, keep_blank_values=True)


def _extra(values):
    return RequestOptions(additional_query_params={"tag": values})


ROUTES = {
    "voices.list, tags": ("tag", lambda c, v: c.voices.list(tags=v)),
    "voices.list, language": ("language", lambda c, v: c.voices.list(language=v)),
    "voices.list, title_language": (
        "title_language",
        lambda c, v: c.voices.list(title_language=v),
    ),
    "additional_query_params": (
        "tag",
        lambda c, v: c.voices.list(tags="named", request_options=_extra(v)),
    ),
    "agents list": ("status", lambda c, v: c.agents.sessions.list(status=v)),
    "request": ("tag", lambda c, v: c.request("GET", "/x", query={"tag": v})),
}


@pytest.mark.parametrize("kind", ["sync", "async"])
@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize(
    ("values", "sent"),
    [(["a", None, "", "b"], ["a", "", "b"]), (("a", None), ["a"]), ([None], [])],
)
def test_none_in_a_list_is_left_out_of_the_query(server, kind, route, values, sent):
    name, call = ROUTES[route]
    query = _sent(server, kind, lambda c: call(c, values))
    assert [value for key, value in query if key == name] == sent


@pytest.mark.skipif(
    sys.version_info < (3, 10), reason="fish_audio_sdk needs Python 3.10"
)
def test_the_older_package_sends_the_same(server):
    from fish_audio_sdk import Session

    url, paths = server
    with Session("k", base_url=url) as session, contextlib.suppress(Exception):
        session.list_models(tag=["a", None, ""], language=[None])
    query = parse_qsl(urlsplit(paths[0]).query, keep_blank_values=True)
    assert [value for key, value in query if key == "tag"] == ["a", ""]
    assert "language" not in dict(query)
