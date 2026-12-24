"""Verify the requests Fish Audio sends to your server.

Three kinds of request arrive from a voice agent, all signed the same way:

- webhooks (``call.ended``, ``call.analyzed``, ...) and inbound-call requests
  (``call.inbound``): pass them to ``unwrap()``;
- webhook-tool requests, whose body is your own template: pass them to
  ``verify()``.

No client and no API key are needed, only the signing secret of the endpoint
or the tool.
"""

import hashlib
import hmac
import json
import re
import time
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal, Optional, Protocol, Union

from typing_extensions import TypedDict

from .core._secret import secret as _secret
from .core.models import APIModel
from .exceptions import FishAudioError
from .types.agents import (
    AgentSessionOverridesParam,
    CallAnalyzedEvent,
    CallEndedEvent,
    CallInboundEvent,
    CallLlmFallbackEvent,
    PhoneCallDialFinishedEvent,
)

__all__ = [
    "InboundCallResponse",
    "WebhookError",
    "WebhookEvent",
    "WebhookKind",
    "WebhookPayloadError",
    "WebhookSignatureError",
    "unwrap",
    "verify",
]

_HEADER = "X-Fish-Webhook-Signature"
_TOLERANCE_SECONDS = 300

WebhookKind = Union[
    Literal[
        "call.ended",
        "call.analyzed",
        "phone_call.dial_finished",
        "call.llm_fallback",
        "call.inbound",
    ],
    str,
]


class WebhookError(FishAudioError):
    """Base of the errors a received request can cause."""


class WebhookSignatureError(WebhookError):
    """The request is not proven to come from Fish Audio: the signature is
    missing, malformed or wrong, or its time is more than 5 minutes off this
    server's clock. Do not use the request; answer 401."""


class WebhookPayloadError(WebhookError):
    """The signature is right, but the body is not what the function reads:
    not JSON, or for ``unwrap()`` not an event."""


@dataclass(frozen=True)
class WebhookEvent:
    """A verified webhook or inbound-call request.

    Attributes:
        kind: The event's name, ``payload.event``. The platform can add
            new events, so ignore the ones you do not handle.
        payload: The body as the model of its event: ``CallEndedEvent``,
            ``CallAnalyzedEvent``, ``PhoneCallDialFinishedEvent``,
            ``CallLlmFallbackEvent`` or ``CallInboundEvent``. An event this version of the SDK has no model
            for is a plain ``APIModel``. Check the type with ``isinstance()``.
            A field or a value the model does not know is kept:
            ``payload.to_dict()`` is the body exactly as it was sent.
    """

    kind: WebhookKind
    payload: Union[
        CallEndedEvent,
        CallAnalyzedEvent,
        PhoneCallDialFinishedEvent,
        CallLlmFallbackEvent,
        CallInboundEvent,
        APIModel,
    ]


# The events of the API reference. Hand-written, so that an event without a
# model here still arrives, as a plain APIModel.
_MODELS: dict[str, type[APIModel]] = {
    "call.ended": CallEndedEvent,
    "call.analyzed": CallAnalyzedEvent,
    "phone_call.dial_finished": PhoneCallDialFinishedEvent,
    "call.llm_fallback": CallLlmFallbackEvent,
    "call.inbound": CallInboundEvent,
}


class InboundCallResponse(TypedDict, total=False):
    """What to answer to a ``call.inbound`` request, as JSON with status 200.

    Every field is optional and sets something for this call only. The platform
    leaves out what it cannot use and still connects the call;
    ``init_webhook_ignored`` of the session (``client.agents.sessions.get()``)
    lists what it left out and why.
    """

    dynamic_variables: dict[str, Union[str, int, float, bool]]
    """Values for the ``{{placeholders}}`` in the agent's prompt and first message."""
    overrides: Optional[AgentSessionOverridesParam]
    """Changes to the agent's config for this call, in the shape of ``overrides``
    in ``client.agents.sessions.create()``, such as
    ``{"prompt": {"first_message": "Welcome back."}}``. A section with a value
    that is not valid is left out whole."""
    end_user_id: Optional[str]
    """Your identifier for the caller, up to 256 characters. Find the caller's
    sessions with ``client.agents.sessions.list(end_user_id=...)``."""
    metadata: Optional[Mapping[str, Any]]
    """Your own key-value object, kept with the session, up to 16 KB."""
    llm_extra_body: Optional[Mapping[str, Any]]
    """A JSON object, up to 16 KB, forwarded to your custom LLM endpoint."""


class _Headers(Protocol):
    """The headers object of any framework, or a dict."""

    def items(self) -> Iterable[tuple[str, str]]: ...


def unwrap(
    body: Union[bytes, str], headers: _Headers, *, secret: Union[str, Sequence[str]]
) -> WebhookEvent:
    """Verify a webhook or an inbound-call request and return its event.

    Args:
        body: The raw request body, before any JSON parsing.
        headers: The request's headers, as your framework gives them.
        secret: The signing secret of this endpoint, or a list of secrets of which
            one must match: the new and the old one while you rotate it.

    Raises:
        WebhookSignatureError: The request is not proven to come from Fish Audio.
        WebhookPayloadError: The signature is right, but the body is not an event.
        TypeError: ``body`` is not the raw body, or ``headers`` not the headers.
        ValueError: ``secret`` is empty, or one in the list is.
    """
    secret = _hidden(secret)
    raw = _verified(body, headers, secret)
    payload = _parse(raw)
    event = payload.get("event") if isinstance(payload, dict) else None
    if not isinstance(event, str):
        raise WebhookPayloadError(
            "The signature is right, but the body is not an event: it has no "
            '"event" name. For a webhook-tool request, use verify().'
        )
    model = _MODELS.get(event, APIModel)
    return WebhookEvent(kind=event, payload=model.model_validate(payload))


def verify(
    body: Union[bytes, str], headers: _Headers, *, secret: Union[str, Sequence[str]]
) -> Any:
    """Verify a webhook-tool request and return its body.

    The signature covers the body only, not the URL or the method. A value that
    the tool puts in the URL is not protected by it, and a GET request has no
    body at all.

    Args:
        body: The raw request body, before any JSON parsing. Empty for GET.
        headers: The request's headers, as your framework gives them.
        secret: The signing secret of the tool, or a list of secrets of which
            one must match: the new and the old one while you rotate it.

    Returns:
        The parsed JSON; None for an empty body; the text if the request's
        Content-Type is not JSON.

    Raises:
        WebhookSignatureError: The request is not proven to come from Fish Audio.
        WebhookPayloadError: The signature is right, but the body is not the
            JSON its Content-Type says.
        TypeError: ``body`` is not the raw body, or ``headers`` not the headers.
        ValueError: ``secret`` is empty, or one in the list is.
    """
    secret = _hidden(secret)
    raw = _verified(body, headers, secret)
    if not raw:
        return None
    media_type = _header(headers, "Content-Type").split(";")[0].strip().lower()
    if media_type in ("", "application/json") or media_type.endswith("+json"):
        return _parse(raw)
    return _text(raw)


def _hidden(secret: Any) -> Any:
    """``secret``, or each one in a list, as a Secret: a failed check raises
    through these frames, and an error tracker that records their local
    variables shows a Secret as '[redacted]'. Anything else is left for
    ``_verified`` to refuse."""
    if isinstance(secret, Sequence) and not isinstance(secret, (str, bytes)):
        return [_secret(s) for s in secret]
    return _secret(secret)


def _verified(
    body: Union[bytes, str], headers: _Headers, secret: Union[str, Sequence[str]]
) -> bytes:
    """The body's bytes, once the signature is proven right."""
    secrets = [secret] if isinstance(secret, str) else secret
    if (
        not isinstance(secrets, Sequence)
        or not secrets
        or not all(isinstance(s, str) and s.strip() for s in secrets)
    ):
        raise ValueError(
            "secret is empty, or one in the list is. Pass the signing secret of this "
            "endpoint or tool; if it comes from an environment variable, check that "
            "it is set."
        )
    if isinstance(body, str):
        raw = body.encode()
    elif isinstance(body, (bytes, bytearray, memoryview)):
        raw = bytes(body)
    else:
        raise TypeError(
            "body must be the raw request body (bytes), not "
            f"{type(body).__name__}: the signature covers the exact bytes that "
            "were sent, so it cannot be checked on parsed JSON. Use `await "
            "request.body()` in FastAPI and Starlette, `request.get_data()` in "
            "Flask, `request.body` in Django."
        )
    if not hasattr(headers, "items"):
        raise TypeError(
            "headers must be the request's headers (request.headers, or a dict), "
            f"not {type(headers).__name__}."
        )

    header = _header(headers, _HEADER)
    if not header:
        raise WebhookSignatureError(
            f"The request has no {_HEADER} header. Fish Audio signs a request only "
            "when the endpoint or tool has a signing secret."
        )
    elements = [element.strip().partition("=") for element in header.split(",")]
    times = [value for name, _, value in elements if name == "t"]
    # One per active secret: there are two while a secret is being rotated.
    signatures = [
        value
        for name, _, value in elements
        if name == "v1" and re.fullmatch("[0-9a-f]{64}", value)
    ]
    if len(times) != 1 or not re.fullmatch("[0-9]{1,12}", times[0]) or not signatures:
        raise WebhookSignatureError(
            f"The {_HEADER} header is malformed: expected t=<unix time>,v1=<hex>."
        )

    signed = times[0].encode() + b"." + raw
    expected = [
        hmac.new(s.encode(), signed, hashlib.sha256).hexdigest() for s in secrets
    ]
    if not any(hmac.compare_digest(e, value) for e in expected for value in signatures):
        raise WebhookSignatureError(
            "The signature does not match. Check that secret is the one of this "
            "endpoint or tool, and that body is the raw request body, not JSON "
            "that was parsed and serialized again."
        )
    if abs(time.time() - int(times[0])) > _TOLERANCE_SECONDS:
        raise WebhookSignatureError(
            "The request was signed more than 5 minutes from this server's time: "
            "it is a replay, or the server's clock is wrong."
        )
    return raw


def _header(headers: _Headers, name: str) -> str:
    # Frameworks differ in the case of names, and a plain dict is case-sensitive.
    return ",".join(v for k, v in headers.items() if k.lower() == name.lower())


def _text(raw: bytes) -> str:
    try:
        return raw.decode()
    except UnicodeDecodeError as e:
        raise WebhookPayloadError(
            "The signature is right, but the body is not UTF-8 text."
        ) from e


def _parse(raw: bytes) -> Any:
    try:
        return json.loads(_text(raw))
    except ValueError as e:
        raise WebhookPayloadError(
            "The signature is right, but the body is not JSON. For a webhook-tool "
            "request, use verify() and check the tool's body template and content type."
        ) from e
