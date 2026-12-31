"""An older exception name is the same class as the name that replaced it."""

from __future__ import annotations

import builtins

import httpx
import pytest

import fishaudio
from fishaudio import FishAudio, exceptions
from fishaudio.core import client_wrapper


def _failed_call(answer: int | type[httpx.TransportError]) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        if isinstance(answer, int):
            return httpx.Response(answer, json={"status": answer, "message": "no"})
        raise answer("no", request=request)

    transport = httpx.MockTransport(respond)
    with httpx.Client(transport=transport, base_url="https://api.test") as http:
        # A call that is sent once, whatever the answer.
        FishAudio(api_key="k", httpx_client=http).tts.convert(text="hi")


@pytest.mark.parametrize("module", [fishaudio, exceptions, client_wrapper])
@pytest.mark.parametrize("name", ["PermissionDeniedError", "PermissionError"])
def test_a_403_is_caught_by_the_new_and_the_older_name(module, name):
    try:
        _failed_call(403)
    except getattr(module, name) as error:
        assert type(error) is fishaudio.PermissionDeniedError
        assert type(error).__name__ == "PermissionDeniedError"
        assert error.status == 403
    else:
        pytest.fail("the call did not fail")


# The Python column of the table in docs/dev/responses/status-errors.md.
@pytest.mark.parametrize(
    ("answer", "name"),
    [
        (400, "BadRequestError"),
        (401, "AuthenticationError"),
        (402, "PaymentRequiredError"),
        (403, "PermissionDeniedError"),
        (404, "NotFoundError"),
        (409, "ConflictError"),
        (418, "APIError"),
        (422, "UnprocessableEntityError"),
        (425, "APIError"),
        (429, "RateLimitError"),
        (500, "ServerError"),
        (503, "ServerError"),
        (httpx.ConnectError, "APIConnectionError"),
        (httpx.ReadTimeout, "APITimeoutError"),
    ],
)
def test_an_error_has_the_documented_class_name(answer, name):
    with pytest.raises(fishaudio.FishAudioError) as caught:
        _failed_call(answer)
    assert type(caught.value).__name__ == name


def test_a_star_import_brings_the_older_name():
    # Without it, ``except PermissionError`` would silently mean the builtin.
    assert {"PermissionDeniedError", "PermissionError"} <= set(fishaudio.__all__)
    assert fishaudio.PermissionError is not builtins.PermissionError
