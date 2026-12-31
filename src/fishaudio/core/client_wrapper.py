"""HTTP client wrapper for managing requests and authentication."""

import codecs
import contextlib
import copy
import json
import os
import platform
import re
import sys
import time
import uuid
from collections.abc import (
    AsyncGenerator,
    Callable,
    Generator,
    Iterable,
    Iterator,
    Mapping,
    Sequence,
)
from pathlib import Path
from typing import IO, Any, NoReturn, Optional, TypeVar, Union
from urllib.parse import quote

import anyio
import httpx
import ormsgpack

from fishaudio._version import __version__
from fishaudio.exceptions import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    ConflictError,
    FishAudioError,
    NotFoundError,
    PaymentRequiredError,
    PermissionDeniedError,
    PermissionError,  # noqa: F401 - the older name; 1.23 code can import it from here
    RateLimitError,
    ServerError,
    UnprocessableEntityError,
    _also_catchable_as,
    _required_scope,
    _trace_id,
    _with_code,
)

from ._lost import OTHER, Lost, note, operation_of, tag
from ._secret import Secret as _Secret
from ._secret import secret as _secret
from .models import (
    _NOTES,
    M,
    _endpoint,
    _operation,
    _record_operation,
    json_object,
    parse_items,
)
from .omit import OMIT
from .pagination import AsyncPage, AsyncPager, Page
from .request_options import (
    RequestOptions,
    RequestOptionsLike,
    as_request_options,
    option_name,
)
from .retry import DEFAULT_MAX_RETRIES, Retry, retry_delay
from .websocket_options import WebSocketOptions

FileInput = Union[
    os.PathLike[str],
    IO[bytes],
    tuple[str, Union[bytes, IO[bytes]]],
    tuple[str, Union[bytes, IO[bytes]], str],
]
"""A file to upload: a ``Path``, an open binary file, or a tuple of file name,
content and optionally content type. The API needs the file's name."""

MsgpackField = Callable[[str, Any], Any]
"""Encodes one additional body field of a MessagePack body, by its name:
returns the value to send, or raises TypeError."""


Parts = Sequence[tuple[str, Any]]
"""The files of a multipart form for ``send(parts=...)``, as ``(field, file)``
pairs in order: a field may repeat and each file is sent as httpx takes it
(bytes without a name are sent as ``upload``). Only the SDK's own calls that
sent such a form before the shared core use it; ``files`` checks each file."""

_STATUS_ERRORS: dict[int, type[APIError]] = {
    400: BadRequestError,
    401: AuthenticationError,
    402: PaymentRequiredError,
    403: PermissionDeniedError,
    404: NotFoundError,
    409: ConflictError,
    422: UnprocessableEntityError,
    429: RateLimitError,
}


def _api_error(
    status: int,
    message: str,
    body: Optional[str] = None,
    headers: Optional[httpx.Headers] = None,
) -> APIError:
    """Build the exception that matches an HTTP error status.

    The one status table of the SDK: HTTP responses and refused WebSocket
    handshakes (``_handshake_error``) both come through here.
    """
    error_class = _STATUS_ERRORS.get(status, ServerError if status >= 500 else APIError)
    return error_class(status, message, body, headers)


def _handshake_error(response: httpx.Response) -> APIError:
    """The error for a WebSocket handshake the server refused (401, 402, 429, ...).

    The same class, status, headers and trace id as an HTTP call that got this
    response. httpx-ws closes the response before its body can be read, so
    ``body`` is None, the message is the status phrase, and the error code is
    the header's only. The error's text says what the lost body would have,
    as far as the status and the headers tell (``_REFUSED``).
    """
    error = _api_error(
        response.status_code, _status_phrase(response), None, response.headers
    )
    return _with_advice(error, _refused(error))


_KEYS_URL = "https://fish.audio/app/api-keys"

_CHECK_KEY = (
    "Check your API key: the SDK reads it from the api_key argument or the "
    f"FISH_API_KEY environment variable. Manage keys at {_KEYS_URL}"
)

_KEY_TEXTS = ("invalid token", "invalid cli access token")
"""The API's texts, in lower case, for a wrong API key over HTTP. The second is
that of the agents endpoints."""

_KEY_CODES = (None, "invalid_api_key", "missing_api_key", "unauthorized")
"""The error codes of a refused handshake's 401 that is about the API key.
Others are about something else, such as an ephemeral token already used."""

_NO_CREDIT = (
    "No API credit for this model. For text-to-speech, the model s3-pro-free "
    "is free under fair-use limits. Add API credit at "
    "https://fish.audio/app/developers/billing"
)
_BAD_TOKEN = (
    "The ephemeral token is invalid, expired or already used. "
    "Mint a new one for each connection."
)

_REFUSED = {
    "insufficient_balance": _NO_CREDIT,
    "api_key_spend_limit_exceeded": (
        "The API key reached its spend limit. A team owner or admin can raise or "
        f"reset it at {_KEYS_URL}"
    ),
    "invalid_ephemeral_token": _BAD_TOKEN,
    "ephemeral_token_already_used": _BAD_TOKEN,
    "ephemeral_token_expired": _BAD_TOKEN,
    "origin_not_allowed": (
        "The ephemeral token has allowed_origins, and this request's Origin is "
        "missing or not one of them. Outside a browser, use a token minted without "
        "allowed_origins."
    ),
}
"""What a refused WebSocket handshake with this error code means. An HTTP
response has the API's own sentence in its body."""


def _advice(error: APIError) -> Optional[str]:
    """What the caller can do about an HTTP response that says the key is wrong
    (a 401 with one of the API's texts for it; any other text, such as one about the
    account, says enough itself) or that a scope is missing (403)."""
    if error.status == 401 and error.message.lower() in _KEY_TEXTS:
        return _CHECK_KEY
    return _scope_advice(error)


def _scope_advice(error: APIError) -> Optional[str]:
    """The scope a 403 names in its header, and what to do about it."""
    if error.status == 403:
        scope = _required_scope(error.headers)
        if scope is not None:
            return (
                f"Missing scope: {scope}. Use a key or token that has it. "
                f"Edit a key's scopes at {_KEYS_URL}"
            )
    return None


def _refused(error: APIError) -> Optional[str]:
    """What the caller can do about a refused handshake, whose text is lost:
    by the status and the headers. A 401 without a code is taken as a wrong
    key, a 402 without one as no credit."""
    if error.status == 401 and error.error_code in _KEY_CODES:
        return _CHECK_KEY
    if error.status == 402 and error.error_code is None:
        return _NO_CREDIT
    return _scope_advice(error) or _REFUSED.get(error.error_code or "")


def _with_advice(error: APIError, advice: Optional[str]) -> APIError:
    """``error`` with ``advice`` at the end of its text, ``str(error)``.
    ``error.message`` stays what the API said."""
    if advice:
        text = str(error)
        stop = "" if text.endswith((".", "!", "?", "…")) else "."
        error.args = (f"{text}{stop} {advice}",)
    return error


def _describe(error: BaseException) -> str:
    """The error's text, or its class name when it has none (httpx raises
    some timeouts and resets with an empty message)."""
    return str(error) or type(error).__name__


def _transport_error(error: httpx.TransportError) -> APIConnectionError:
    """The error for a connection that failed or broke (not a response):
    ``APITimeoutError`` for a timeout, ``APIConnectionError`` otherwise. The
    caller raises it ``from error``."""
    mapped: APIConnectionError
    if isinstance(error, httpx.TimeoutException):
        mapped = APITimeoutError(f"Request timed out: {_describe(error)}")
    else:
        mapped = APIConnectionError(f"Connection failed: {_describe(error)}")
    # COMPAT(1.9): also an instance of error's class, so `except httpx.ConnectError`
    # (or ReadError, ConnectTimeout, ...) written for <= 1.9.x still catches.
    # On removal keep setting mapped.request = error.request: APIConnectionError
    # is an httpx.TransportError and must carry its request.
    return _also_catchable_as(mapped, error)


class _MappedConnect:
    """Wrap ``connect_ws(...)`` / ``aconnect_ws(...)``: a failure to connect
    raises ``_connect_error``'s error, as an HTTP call would. Only entering
    is mapped; anything raised inside the ``with`` block, such as an error of
    the caller's own text or audio source, passes through unchanged.

    ``upgrade_error_base`` (COMPAT(1.9), remove with it): a refused
    handshake's error is also an
    ``httpx_ws.WebSocketUpgradeError`` with ``.response``, as realtime text to
    speech raised before 1.10. Realtime speech to text raised the plain
    status class and passes False.
    """

    def __init__(self, connection: Any, *, upgrade_error_base: bool = True) -> None:
        self._connection = connection
        self._upgrade_error_base = upgrade_error_base

    def __enter__(self) -> Any:
        try:
            return self._connection.__enter__()
        except BaseException as e:
            mapped = _connect_error(e, upgrade_error_base=self._upgrade_error_base)
            if mapped is e:
                raise
            raise mapped from e

    def __exit__(self, *exc_info: object) -> Any:
        return self._connection.__exit__(*exc_info)

    async def __aenter__(self) -> Any:
        try:
            return await self._connection.__aenter__()
        except BaseException as e:
            mapped = _connect_error(e, upgrade_error_base=self._upgrade_error_base)
            if mapped is e:
                raise
            raise mapped from e

    async def __aexit__(self, *exc_info: object) -> Any:
        return await self._connection.__aexit__(*exc_info)


def _connect_error(
    error: BaseException, *, upgrade_error_base: bool = True
) -> BaseException:
    """What a failed WebSocket connect raises: the status class for a refused
    handshake, ``_transport_error`` for a network failure, else the error
    itself. The original is the ``__cause__``."""
    # Imported here: httpx-ws is only needed once a WebSocket is used.
    from httpx_ws import WebSocketUpgradeError

    if isinstance(error, WebSocketUpgradeError):
        mapped: BaseException = _handshake_error(error.response)
        if upgrade_error_base:
            # COMPAT(1.9): also a WebSocketUpgradeError with .response, so
            # `except WebSocketUpgradeError as e: e.response.status_code`
            # written for <= 1.9.x around tts.stream_websocket still catches.
            mapped = _also_catchable_as(mapped, error)
    elif isinstance(error, httpx.TransportError) and not isinstance(
        error, APIConnectionError
    ):
        mapped = _transport_error(error)
    else:
        return error
    mapped.__cause__ = error
    return mapped


def _read_error_body(response: httpx.Response) -> tuple[Any, str, bool]:
    """The parsed JSON, the text, and whether the JSON parsed, of an error
    response's body.

    The text is decoded with the response's charset; if that raises an
    exception, the body is decoded as UTF-8 with replacement characters, or is
    empty if it was never read. The JSON is None if parsing raises an exception.
    BaseExceptions such as KeyboardInterrupt and cancellation propagate.
    """
    try:
        text = response.text
    except Exception:  # noqa: BLE001 - an unreadable body becomes an empty text
        try:
            text = response.content.decode("utf-8", errors="replace")
        except Exception:  # noqa: BLE001 - an unreadable body becomes an empty text
            text = ""
    try:
        return response.json(), text, True
    except Exception:  # noqa: BLE001 - a body that is not JSON becomes None
        return None, text, False


_MESSAGE_LIMIT = 300
"""The most characters in an error's message built from a response body; the
body itself is kept whole in ``APIError.body``."""

_ESCAPES = {"\n": "\\n", "\r": "\\r", "\t": "\\t"}


def _escape(char: str) -> str:
    """``char``, or an escape for a character that would break a logged line
    or fail to encode as UTF-8: C0 and C1 controls, DEL, U+2028, U+2029 and
    surrogate code points."""
    code = ord(char)
    if code < 0x20 or 0x7F <= code <= 0x9F or code in (0x2028, 0x2029):
        return _ESCAPES.get(char) or f"\\u{code:04x}"
    if 0xD800 <= code <= 0xDFFF:
        return f"\\u{code:04x}"
    return char


def _pieces(chunks: Iterable[str], room: int) -> tuple[list[str], bool]:
    """Escape ``chunks`` into pieces of at most ``room`` characters in all.

    Returns the pieces (one per character, an escape kept whole) and whether
    all of the text fit. Work stops at the first character that does not
    fit, so a long value costs only what is shown.
    """
    pieces: list[str] = []
    used = 0
    for chunk in chunks:
        for char in chunk:
            piece = _escape(char)
            if used + len(piece) > room:
                return pieces, False
            pieces.append(piece)
            used += len(piece)
    return pieces, True


def _line(chunks: Iterable[str], room: int) -> tuple[str, bool]:
    """``_pieces`` joined: the escaped text and whether all of it fit."""
    pieces, whole = _pieces(chunks, room)
    return "".join(pieces), whole


def _fit(chunks: Iterable[str], room: int) -> str:
    """Escape ``chunks`` into at most ``room`` characters, ending with an
    ellipsis when they are cut. Whole pieces are dropped to make room for
    the ellipsis, so an escape is never split."""
    pieces, whole = _pieces(chunks, room)
    if whole:
        return "".join(pieces)
    used = sum(len(piece) for piece in pieces)
    while pieces and used > room - 1:
        used -= len(pieces.pop())
    return "".join(pieces) + "…"


def _is_entry(item: object) -> bool:
    """Whether ``item`` is a validation entry: an object with ``loc`` or
    ``msg``, as Pydantic and FastAPI write them."""
    return isinstance(item, dict) and ("loc" in item or "msg" in item)


def _location(entry: dict) -> Optional[list]:
    """The entry's ``loc`` if it is a non-empty list of strings and numbers
    that is not all blank strings; None otherwise."""
    loc = entry.get("loc")
    if not isinstance(loc, list) or not loc:
        return None
    if not all(
        isinstance(part, (str, int, float)) and not isinstance(part, bool)
        for part in loc
    ):
        return None
    return loc if any(not _blank(part) for part in loc) else None


_NON_SPACE = re.compile(r"\S")
"""A character that is not whitespace. For ``str`` patterns ``\\s`` is the
whitespace of ``str.isspace`` and ``str.strip``, so the three always agree
(a test checks every code point)."""


def _blank(value: object) -> bool:
    """Whether ``value`` is a string with nothing but whitespace, or empty.
    Copies nothing: isspace stops at the first other character."""
    return isinstance(value, str) and (not value or value.isspace())


def _text(value: object) -> Optional[str]:
    """The part of ``value`` that a message can show: from its first
    character that is not whitespace, at most ``_MESSAGE_LIMIT + 1``
    characters, without trailing whitespace when nothing but whitespace
    follows. None if ``value`` is not a string or is blank.

    This is ``value.strip()`` as far as any message reaches (a message shows
    at most ``_MESSAGE_LIMIT`` characters, and one more tells ``_fit`` to
    cut), without copying the rest: padding never takes the room of the
    text, and a long value costs only its first characters.
    """
    if not isinstance(value, str):
        return None
    first = _NON_SPACE.search(value)
    if first is None:
        return None
    end = first.start() + _MESSAGE_LIMIT + 1
    part = value[first.start() : end]
    return part if _NON_SPACE.search(value, end) else part.rstrip()


def _shows_something(entry: object) -> bool:
    """Whether a validation entry has a usable ``loc`` or a string ``msg``
    that is not blank. Checks only; builds and copies no text."""
    if not isinstance(entry, dict) or not _is_entry(entry):
        return False
    msg = entry.get("msg")
    return (isinstance(msg, str) and not _blank(msg)) or _location(entry) is not None


_LOCATION_LIMIT = 100
"""The most characters a location takes in an entry, so a long field name
never hides the reason after it."""


def _location_chunks(loc: list) -> Iterator[str]:
    """``loc``'s parts as text, with ``.`` between them."""
    for index, part in enumerate(loc):
        if index:
            yield "."
        yield part if isinstance(part, str) else str(part)


def _location_chunks_from_end(loc: list) -> Iterator[str]:
    """``_location_chunks`` in reverse order, produced lazily from the end of
    ``loc``, so a caller that stops early never reads the front."""
    for index in range(len(loc) - 1, -1, -1):
        part = loc[index]
        yield part if isinstance(part, str) else str(part)
        if index:
            yield "."


def _location_line(loc: list) -> str:
    """``loc`` joined with ``.`` and escaped, if that is at most
    ``_LOCATION_LIMIT`` characters; else ``…`` and its last characters, to
    that limit. The end of a location names the field, so it is the part
    kept. Only the characters shown are escaped, and only the parts they
    come from are read: the tail is taken walking ``loc`` from its end."""
    line, whole = _line(_location_chunks(loc), _LOCATION_LIMIT)
    if whole:
        return line
    tail: list[str] = []
    room = _LOCATION_LIMIT - 1
    for chunk in _location_chunks_from_end(loc):
        for char in reversed(chunk):
            piece = _escape(char)
            if len(piece) > room:
                return "…" + "".join(reversed(tail))
            tail.append(piece)
            room -= len(piece)
    return "…" + "".join(reversed(tail))


def _entry_chunks(entry: dict) -> Iterator[str]:
    """``loc`` (``_location_line``), ``": "``, ``msg``: the only two fields of
    an entry that are ever read. Produced lazily, so ``_line`` stops early."""
    loc = _location(entry)
    msg = _text(entry.get("msg"))
    if loc is not None:
        yield _location_line(loc)
        if msg is not None:
            yield ": "
    if msg is not None:
        yield msg


def _entries_line(entries: list) -> str:
    """The entries that show something, as ``loc: msg`` joined with ``"; "``,
    within ``_MESSAGE_LIMIT`` characters; ``""`` when none shows anything.

    Entries are rendered while they fit. Once one does not, it and the rest
    are only counted, and `` (and N more)`` is added, taking back whole
    entries if needed to make room. If not even the first fits, it is cut
    with an ellipsis.
    """
    usable = (entry for entry in entries if _shows_something(entry))
    first = None
    shown: list[str] = []
    used = 0
    for entry in usable:
        if first is None:
            first = entry
        sep = "; " if shown else ""
        text, whole = _line(_entry_chunks(entry), _MESSAGE_LIMIT - used - len(sep))
        if whole:
            shown.append(text)
            used += len(sep) + len(text)
            continue
        omitted = 1 + sum(1 for _ in usable)
        while shown:
            more = f" (and {omitted} more)"
            if used + len(more) <= _MESSAGE_LIMIT:
                return "; ".join(shown) + more
            used -= len(shown.pop()) + (2 if shown else 0)
            omitted += 1
        omitted -= 1  # the first entry is shown, cut
        more = f" (and {omitted} more)" if omitted else ""
        return _fit(_entry_chunks(first), _MESSAGE_LIMIT - len(more)) + more
    return "; ".join(shown)


_LOOKS_LIKE_JSON_TEXT = re.compile("[\\ufeff\\s]*[\\[{]")
_LOOKS_LIKE_JSON_BYTES = re.compile(rb"[ \t\r\n\x00]*[\[{]")
# Longest first: the UTF-32 LE mark starts with the UTF-16 LE one.
_BOMS = (
    codecs.BOM_UTF32_LE,
    codecs.BOM_UTF32_BE,
    codecs.BOM_UTF8,
    codecs.BOM_UTF16_LE,
    codecs.BOM_UTF16_BE,
)


_TOKEN = r"[!#$%&'*+.^_`|~0-9A-Za-z-]+"
_QUOTED_STRING = (
    r'"(?:[\t \x21\x23-\x5b\x5d-\x7e\x80-\xff]|\\[\t \x20-\x7e\x80-\xff])*"'
)
_ONE_MEDIA_TYPE = re.compile(
    rf"{_TOKEN}/{_TOKEN}(?:[ \t]*;[ \t]*{_TOKEN}=(?:{_TOKEN}|{_QUOTED_STRING}))*"
)
"""One ``media-type`` of RFC 9110 (sections 8.3.1 and 5.6): ``type/subtype``
and zero or more ``; name=value``, each value a token or a complete quoted
string. Used with ``fullmatch`` on the value without its outer whitespace:
a value that is not exactly this (a comma joining two types, a stray or
unclosed quote, a parameter without a value, an empty parameter such as
``;;`` or a trailing ``;``) is not one media type.

Matching is linear. Each parameter must consume a ``;`` and a ``name=``,
and the whitespace around a ``;`` belongs to that parameter alone, so a
position can start a parameter in only one way. The alternatives in a
quoted string start with different characters (a ``\\`` only starts an
escape), and a token never contains whitespace, ``;``, ``=`` or ``"``. When
a match fails, giving characters back to a token or a whitespace run fails
at the next character, so no other split of the value is ever tried."""

_MEDIA_TYPE_LIMIT = 256
"""The longest Content-Type value checked; a longer one is not one media
type. Real values are far shorter."""

_READABLE_TYPES = ("text/plain", "text/html")
"""The media types whose body may be shown as text: what people read, such
as a plain-text 404 or a proxy's HTML page. Structured text types such as
``text/event-stream`` are not among them: their content may hold an
``input`` field."""


def _declares_readable_text(response: httpx.Response) -> bool:
    """Whether the response has exactly one Content-Type header, holding
    exactly one media type by the RFC grammar (``_ONE_MEDIA_TYPE``, at most
    ``_MEDIA_TYPE_LIMIT`` characters), and
    that type is in ``_READABLE_TYPES``. Two headers, a comma-combined value
    or any value outside the grammar is ambiguous and never qualifies. Read
    from the raw header bytes, so a header the client cannot decode never
    raises."""
    values = [
        value for name, value in response.headers.raw if name.lower() == b"content-type"
    ]
    if len(values) != 1:
        return False
    value = values[0].decode("latin-1").strip(" \t")
    if len(value) > _MEDIA_TYPE_LIMIT or not _ONE_MEDIA_TYPE.fullmatch(value):
        return False
    media_type = value.split(";")[0].strip().lower()
    return media_type in _READABLE_TYPES


def _shown_text(response: httpx.Response, text: str) -> Optional[str]:
    """The text to show for a body that did not parse as JSON, or None.

    Shown only when the response declares a readable type
    (``_declares_readable_text``, checked first, before the body is
    touched), the text is not blank, and neither the text as it would be
    shown (``_text``) nor the raw bytes start like JSON
    (``_looks_like_json``). Every other body gives the status phrase.
    """
    if not _declares_readable_text(response):
        return None
    shown = _text(text)
    if shown is None or _looks_like_json(response, shown):
        return None
    return shown


def _looks_like_json(response: httpx.Response, shown: str) -> bool:
    """Whether the text as shown, or the raw bytes after an optional UTF-8,
    UTF-16 or UTF-32 BOM and whitespace, start with ``{`` or ``[``: JSON
    sent under a text type, which may hold an ``input`` field. The text is
    checked as it would be shown, so whitespace that ``_text`` strips
    (a form feed, a no-break space) never hides a ``{``; the bytes catch
    JSON in an encoding the text was not decoded with."""
    try:
        raw = response.content
    except Exception:  # noqa: BLE001 - a body that was never read is not JSON
        raw = b""
    start = next((len(bom) for bom in _BOMS if raw.startswith(bom)), 0)
    return bool(
        _LOOKS_LIKE_JSON_BYTES.match(raw, start) or _LOOKS_LIKE_JSON_TEXT.match(shown)
    )


def _status_phrase(response: httpx.Response) -> str:
    """The reason phrase the server sent, else the standard one for the
    status, else ``Error``: escaped and bounded like any message, never
    blank."""
    try:
        phrase = response.reason_phrase.strip()
    except Exception:  # noqa: BLE001 - an unreadable phrase falls back below
        phrase = ""
    phrase = phrase or httpx.codes.get_reason_phrase(response.status_code) or "Error"
    return _fit([phrase], _MESSAGE_LIMIT)


def _error_message(response: httpx.Response, data: Any, text: str, parsed: bool) -> str:
    """The message of an error response, exactly one of:

    1. the first field in ``_known_field`` that gives text: the API's
       own string fields, or validation entries as ``loc: msg``. Of an
       entry only ``loc`` and ``msg`` are read (``_entries_line``): its
       ``input`` field, which holds the value the caller sent, is never
       copied;
    2. for a body that did not parse as JSON and that declares one
       readable type, ``text/plain`` or ``text/html`` (``_shown_text``),
       its text, such as an HTML page from a proxy. Such text is shown as it
       is and can contain anything;
    3. the status phrase (``_status_phrase``): for every JSON body that no
       source matches, whether or not it parsed; for any other type
       (MessagePack, ``text/event-stream``), no type or an ambiguous one;
       and for a blank body.

    Every message is one line of at most ``_MESSAGE_LIMIT`` characters,
    with control characters and surrogates escaped and an ellipsis where it
    is cut. Text is escaped only as far as the message reaches. The SDK
    never shows JSON it does not recognize; ``APIError.body`` keeps it.

    Building the message never raises: on any failure of its own it is the
    status phrase, so the caller always gets the APIError.
    """
    try:
        return _compose_message(response, data, text, parsed)
    except Exception:  # noqa: BLE001 - the APIError must reach the caller
        try:
            return _status_phrase(response)
        except Exception:  # noqa: BLE001 - as above
            return "Error"


def _field(data: Any, *keys: str) -> Any:
    """``data[k1][k2]...`` through JSON objects only; None where a step is
    missing or is not an object. Never searches beyond the given path."""
    for key in keys:
        if not isinstance(data, dict):
            return None
        data = data.get(key)
    return data


def _string_at(data: Any, *keys: str) -> str:
    """The string at ``keys``, stripped and fitted; ``""`` if it is missing,
    not a string or blank."""
    value = _text(_field(data, *keys))
    return _fit([value], _MESSAGE_LIMIT) if value is not None else ""


def _validation_entries(data: Any) -> str:
    """Validation entries (``_entries_line``) from the
    body itself when it is a list, else from ``message``, ``detail`` and
    ``errors``, the first place that shows something."""
    places = (
        [data]
        if isinstance(data, list)
        else [
            _field(data, "message"),
            _field(data, "detail"),
            _field(data, "errors"),
        ]
    )
    for place in places:
        line = _entries_line(place) if isinstance(place, list) else ""
        if line:
            return line
    return ""


def _known_field(data: Any) -> str:
    """The message from a JSON error body's known fields, in this order;
    the first that gives text (not blank) wins, else ``""``.

    Each reads one fixed path, never a search, and never prints a structure
    it does not recognize. Validation entries come before any ``code``: a
    body that has both shows the field's problem, and the code stays in
    ``APIError.body``. ``code`` comes last: it is an identifier, while the
    others are sentences.
    """
    return (
        _string_at(data, "message")
        or _string_at(data, "detail")
        or _validation_entries(data)
        or _string_at(data, "detail", "message")
        or _string_at(data, "detail", "code")
        or _string_at(data, "error")
        or _string_at(data, "code")
    )


def _compose_message(
    response: httpx.Response, data: Any, text: str, parsed: bool
) -> str:
    """``_error_message`` without its guard."""
    line = _known_field(data)
    if line:
        return line
    shown = None if parsed else _shown_text(response, text)
    if shown is not None:
        return _fit([shown], _MESSAGE_LIMIT)
    return _status_phrase(response)


def _shown_location(location: str, request_url: httpx.URL) -> str:
    """A redirect's ``Location`` as a message shows it: resolved against the
    request's URL as httpx resolves a redirect; for http and https only the
    scheme, host, port and path, as the user info, query and fragment can
    hold credentials (signed URLs, tokens); ``a <scheme>: address`` for any
    other scheme; ``an address that is not a URL`` for one that does not
    resolve or has no host. At most 300 characters."""
    try:
        url = request_url.join(location)
        if url.scheme not in ("http", "https"):
            shown = f"a {url.scheme}: address"
        elif not url.host:
            shown = "an address that is not a URL"
        else:
            port = f":{url.port}" if url.port is not None else ""
            # The path as sent, still percent-encoded: decoding it would put
            # control characters in the message and change its meaning.
            path = url.raw_path.split(b"?", 1)[0].decode("ascii")
            shown = f"{url.scheme}://{url.host}{port}{path}"
    except Exception:  # noqa: BLE001 - any failure means it is no URL
        shown = "an address that is not a URL"
    return f"{shown[:299]}…" if len(shown) > 300 else shown


def _raise_for_status(response: httpx.Response) -> NoReturn:
    """Raise the APIError subclass for the response's status, whatever the body contains.

    A body that is cut short is read as none, so the status still counts. A body
    that fails to decompress raises before this is called.

    The message is ``_error_message``: one bounded line, from the API's own
    message, its validation entries' ``loc`` and ``msg``, the text of a
    plain-text or HTML body, or the status phrase. A redirect with a
    ``Location`` names the operation and where it goes instead: the SDK does
    not follow it. ``body`` is always the full text as received. The error's
    text adds what to do about a wrong key or a missing scope (``_advice``).
    """
    data, text, parsed = _read_error_body(response)
    location = response.headers.get("location")
    if 300 <= response.status_code < 400 and location is not None:
        # As in the Go and TypeScript SDKs.
        shown = _shown_location(location, response.request.url)
        message = (
            f"{_fit([_endpoint(response)], _MESSAGE_LIMIT)} is redirected to "
            f"{shown}, which the SDK does not follow. Check base_url."
        )
    else:
        message = _error_message(response, data, text, parsed)
    error = _with_code(
        _api_error(response.status_code, message, text, response.headers), data
    )
    raise _with_advice(error, _advice(error))


def _stamp_trace_id(error: BaseException, headers: httpx.Headers) -> None:
    """Give an SDK error raised during a response or WebSocket session the
    trace id of that response or handshake, unless it has one."""
    if isinstance(error, FishAudioError) and error.trace_id is None:
        error.trace_id = _trace_id(headers)


def _handshake_response(ws: Any) -> Optional[httpx.Response]:
    """The accepted handshake's response of an httpx-ws session, if it has one."""
    response = getattr(ws, "response", None)
    return response if isinstance(response, httpx.Response) else None


_SessionError = TypeVar("_SessionError", bound=FishAudioError)


def _session_error(
    error: _SessionError, handshake: Optional[httpx.Response]
) -> _SessionError:
    """``error``, which the SDK has just built during a WebSocket session, with
    that session's trace id. A lost connection (an ``APIConnectionError``,
    so an ``httpx.TransportError``) also gets the handshake's request, so
    ``e.request`` works as on any httpx error.

    Only for errors the SDK builds: an exception of the caller's own text or
    audio source reaches the caller as it was raised, never written to.
    """
    if handshake is None:
        return error
    error.trace_id = _trace_id(handshake.headers)
    if isinstance(error, APIConnectionError):
        with contextlib.suppress(RuntimeError):  # a response without a request
            error.request = handshake.request
    return error


def _body_error(
    error: httpx.TransportError, response: httpx.Response
) -> APIConnectionError:
    """The error for a connection that broke or timed out while the body of
    ``response`` was read: ``_transport_error``, with the response's trace
    id, and for a write the sentence of its kind of call (``_lost.note``), as
    a write whose body ``request()`` reads gets from ``send()``."""
    mapped = _transport_error(error)
    _stamp_trace_id(mapped, response.headers)
    request = response.request
    # A client that follows redirects answers with the last request's
    # response: the note is that of the first, as in ``_endpoint``.
    first = response.history[0].request if response.history else request
    advice = (
        _NOTES.get(request)
        or _NOTES.get(first)
        or note(OTHER, _endpoint(response), keyed=False)
    )
    # A 302 or 303 may turn the write into a GET: the first request says.
    _warn_if_processed(mapped, first.method, True, advice)
    return mapped


def _chunks(response: httpx.Response) -> Generator[bytes, None, None]:
    try:
        for chunk in response.iter_bytes():
            if chunk:
                yield chunk
    except httpx.TransportError as e:
        raise _body_error(e, response) from e
    finally:
        response.close()


async def _achunks(response: httpx.Response) -> AsyncGenerator[bytes, None]:
    try:
        async for chunk in response.aiter_bytes():
            if chunk:
                yield chunk
    except httpx.TransportError as e:
        raise _body_error(e, response) from e
    finally:
        await response.aclose()


class _Body:
    """The chunks of ``iter_body``. Not a generator, so that ``close()``
    before the first read also closes the response: a generator that never
    started skips its ``finally``."""

    def __init__(self, response: httpx.Response) -> None:
        self._response = response
        self._chunks = _chunks(response)

    def __iter__(self) -> "_Body":
        return self

    def __next__(self) -> bytes:
        return next(self._chunks)

    def close(self) -> None:
        try:
            self._chunks.close()
        finally:
            self._response.close()


class _AsyncBody:
    """The chunks of ``aiter_body``; ``aclose()`` as ``_Body.close()``."""

    def __init__(self, response: httpx.Response) -> None:
        self._response = response
        self._chunks = _achunks(response)

    def __aiter__(self) -> "_AsyncBody":
        return self

    async def __anext__(self) -> bytes:
        return await self._chunks.__anext__()

    async def aclose(self) -> None:
        try:
            await self._chunks.aclose()
        finally:
            await self._response.aclose()


def iter_body(response: httpx.Response) -> _Body:
    """The body of a response that ``send(stream=True)`` returned, each chunk
    as soon as httpx reads it (no empty chunk). The wait for the next bytes is
    limited by the read timeout of the request, not the whole body. A
    connection that breaks raises ``APIConnectionError``, one that times out
    ``APITimeoutError``; for a write whose request may have reached the API,
    the message ends with the sentence of its kind of call. The response
    is closed when the body ends, an error is raised, or the iterator is
    closed, also before its first read. An iterator that is dropped unread
    without ``close()`` leaves the response open, as before: closing it from a
    finalizer could take httpx's pool lock on a thread that already holds it."""
    return _Body(response)


def aiter_body(response: httpx.Response) -> _AsyncBody:
    """``iter_body`` for ``AsyncClientWrapper.send(stream=True)``, closed with
    ``aclose()``. A finalizer cannot await, so an unread iterator that is
    dropped leaves the response open."""
    return _AsyncBody(response)


PRODUCT = f"fish-audio-python/{__version__}"
"""The SDK's product, ``fish-audio-<language>/<version>``: the format every Fish
Audio SDK sends, so the API can tell which SDK and version made a request."""

_SAFE_PREFIX = re.compile(r"[A-Za-z0-9._+-]+")


def _comment_value(value: object) -> str:
    """Make a value safe inside an RFC 9110 comment.

    Keeps the leading run of letters, digits and ``._+-`` (at most 32
    characters) and drops the rest, so ``(``, ``)``, ``\\``, whitespace and
    control characters never reach the header. Returns ``unknown`` when
    nothing usable is left.
    """
    if not isinstance(value, str):
        return "unknown"
    match = _SAFE_PREFIX.match(value.strip())
    return match.group(0)[:32] if match else "unknown"


def _os_family(sys_platform: object) -> str:
    """The OS family as one short lowercase word: linux, darwin, windows, ..."""
    os_name = _comment_value(
        sys_platform.lower() if isinstance(sys_platform, str) else sys_platform
    )
    if os_name in ("win32", "cygwin", "msys"):
        return "windows"
    # sys.platform carries a version on some systems, e.g. freebsd14.
    return os_name.rstrip("0123456789") or "unknown"


def build_user_agent(python_version: object, sys_platform: object) -> str:
    """Return ``fish-audio-python/<version> (python <python version>; <os>)``.

    Only the runtime, its version and the OS family are included: nothing
    that identifies a person or machine.
    """
    return (
        f"{PRODUCT} (python {_comment_value(python_version)}; "
        f"{_os_family(sys_platform)})"
    )


USER_AGENT = build_user_agent(platform.python_version(), sys.platform)
"""The User-Agent the SDK sends, computed once at import, e.g.
``fish-audio-python/1.6.0 (python 3.12.1; linux)``."""

# What httpx sends when nobody set a User-Agent; only this exact value is ignored.
_HTTPX_DEFAULT_USER_AGENT = f"python-httpx/{httpx.__version__}"


def user_agent(caller: Optional[str] = None) -> str:
    """Return the User-Agent to send: the SDK's own, then ``caller`` if set.

    A caller's value is appended after the SDK's product and runtime comment
    rather than allowed to replace them, so an app can name itself without
    hiding which SDK made the request. A value that already starts with the
    SDK's User-Agent is not doubled.
    """
    value = (caller or "").strip()
    if value == USER_AGENT or value.startswith(f"{USER_AGENT} "):
        value = value[len(USER_AGENT) :].strip()
    return f"{USER_AGENT} {value}" if value else USER_AGENT


def _caller_user_agent(
    client: Union[httpx.Client, httpx.AsyncClient, None],
) -> Optional[str]:
    """The User-Agent on an httpx client, unless it is httpx's unchanged default.

    A customised value that merely starts with httpx's product, such as
    ``python-httpx/0.28.1 my-app/1.0``, is kept.
    """
    if client is None:
        return None
    value = client.headers.get("user-agent")
    if not value or value.strip() == _HTTPX_DEFAULT_USER_AGENT:
        return None
    return value


_HEADER_VALUE = re.compile(r"(?:[!-~](?:[\t -~]*[!-~])?)?")


def _check_headers(headers: Mapping[str, Any]) -> None:
    """Refuse a value that cannot be sent. The errors of httpx and h11 quote
    it, and it may be the API key."""
    for name, value in headers.items():
        if isinstance(value, str) and not _HEADER_VALUE.fullmatch(value):
            raise ValueError(
                f"The value of the {name} header cannot be sent: it has a line "
                "break, a space at an end, or a character that is not ASCII"
            )


def _sendable_api_key(api_key: str) -> str:
    """``api_key`` without the whitespace around it, as it can be sent. A key
    read from a file or an environment variable often ends with a newline;
    httpx and h11 refuse a value they cannot send with an error that prints
    the whole Authorization header."""
    api_key = _secret(api_key.strip())
    if not _HEADER_VALUE.fullmatch(api_key):
        raise ValueError(
            "The API key has a line break or a character that is not ASCII. "
            "Copy it again from https://fish.audio/app/api-keys"
        )
    return api_key


class BaseClientWrapper:
    """Base wrapper with shared logic for sync/async clients."""

    _owns_client = False

    def __init__(
        self,
        *,
        api_key: Optional[str] = None,
        base_url: str = "https://api.fish.audio",
    ):
        self.api_key = _secret((api_key or os.getenv("FISH_API_KEY") or "").strip())
        if not self.api_key:
            raise ValueError(
                "API key must be provided either as argument or via FISH_API_KEY environment variable"
            )
        self.api_key = _sendable_api_key(self.api_key)
        self.base_url = base_url

    @property
    def client(self) -> Union[httpx.Client, httpx.AsyncClient]:
        raise NotImplementedError

    def url(self, path: str) -> str:
        """``path`` as the httpx client takes it: with ``base_url`` in front if
        the client is a supplied one that has no base URL of its own."""
        if self.client.base_url.host:
            return path
        return self.base_url.rstrip("/") + path

    def get_headers(
        self, additional_headers: Optional[dict[str, str]] = None
    ) -> dict[str, str]:
        """Build headers including authentication and user agent.

        A name in ``additional_headers`` replaces the SDK's header of that
        name whatever its case, so the two are never sent side by side. The
        exception is ``User-Agent``: one in ``additional_headers`` (any
        casing), or else one set on a user-supplied httpx client, is appended
        to the SDK's own. ``Authorization`` and ``User-Agent`` are each sent
        once: given in two spellings, the last one given is used.
        """
        # A Secret: the dicts of headers stay in the frames of a traceback.
        headers: dict[str, str] = {"Authorization": _Secret(f"Bearer {self.api_key}")}
        # Read from the client on every call, so a User-Agent changed on a
        # supplied httpx client after construction is used. The SDK's own
        # client carries USER_AGENT, which user_agent() does not double.
        caller = _caller_user_agent(getattr(self, "_client", None))
        extra = {}
        for name, value in (additional_headers or {}).items():
            lowered = name.lower()
            if lowered == "user-agent":
                caller = value
                continue
            if value is None:
                # Not given, as in the ElevenLabs SDK: also not under
                # another spelling given before it.
                for given in [k for k in extra if k.lower() == lowered]:
                    del extra[given]
                continue
            if lowered == "authorization":
                # Sent once: with two spellings, the last one given wins,
                # as for User-Agent.
                for given in [k for k in extra if k.lower() == lowered]:
                    del extra[given]
                value = _secret(value)
            extra[name] = value
        replaced = {name.lower() for name in extra}
        headers = {k: v for k, v in headers.items() if k.lower() not in replaced}
        headers.update(extra)
        headers["User-Agent"] = user_agent(caller)
        _check_headers(headers)
        return headers

    def _prepare_request_kwargs(
        self,
        request_options: Optional[RequestOptions],
        kwargs: dict[str, Any],
        method: str = "",
    ) -> None:
        """Merge the request options into the arguments of httpx."""
        # Merge headers
        headers = self.get_headers(
            request_options.additional_headers if request_options else None
        )
        # Headers set by the calling method win, whatever the case of the name:
        # {"Model": ...} from request options must not travel next to {"model": ...}.
        explicit = kwargs.get("headers", {})
        _check_headers(explicit)
        explicit_names = {name.lower() for name in explicit}
        kwargs["headers"] = {
            **{k: v for k, v in headers.items() if k.lower() not in explicit_names},
            **{
                k: _secret(v) if k.lower() == "authorization" else v
                for k, v in explicit.items()
            },
        }

        # Apply timeout override if provided
        if request_options and request_options.timeout is not None:
            kwargs["timeout"] = httpx.Timeout(request_options.timeout)

        # Add query params override if provided
        if request_options and request_options.additional_query_params:
            params = kwargs.get("params", {})
            if isinstance(params, dict):
                # None leaves a parameter out, as in the ElevenLabs SDK.
                kwargs["params"] = _query_params(
                    {**params, **request_options.additional_query_params}
                )

        if "msgpack" in kwargs:
            # A MessagePack body: the additional fields replace the top-level
            # fields of the same name, each encoded by ``msgpack_field``.
            kwargs["content"] = _msgpack_body(
                kwargs.pop("msgpack"),
                kwargs.pop("msgpack_field", None),
                request_options,
            )
        elif request_options and request_options.additional_body_params:
            if "content" in kwargs or method.upper() in _READS:
                name = option_name(request_options, "additional_body_params")
                raise TypeError(f"This call does not take {name}")
            extra = request_options.additional_body_params
            part = "data" if "data" in kwargs or "files" in kwargs else "json"
            body = kwargs.get(part)
            if body is None or isinstance(body, Mapping):
                kwargs[part] = {**(body or {}), **extra}
            # else a JSON body that is not an object, such as a list, is sent
            # unchanged, as in the ElevenLabs SDK.
            if part == "data":
                # A form leaves None out; a field replaces a file of its name.
                kwargs["data"] = _form_fields(kwargs["data"])
                files = kwargs.get("files")
                if isinstance(files, dict):
                    kwargs["files"] = {n: f for n, f in files.items() if n not in extra}
                elif isinstance(files, list):
                    kwargs["files"] = [f for f in files if f[0] not in extra]

        if kwargs.get("files") in ({}, []):
            # Without a file httpx would send the form urlencoded, so its fields
            # become parts without a file name, which is the same multipart form.
            kwargs["files"] = _field_parts(kwargs.pop("data", {}))
        if kwargs.get("files") is not None:
            # Named here, so that a Content-Type of a supplied client does not
            # label the form; httpx takes the boundary from it.
            boundary = uuid.uuid4().hex
            kwargs["headers"] = {
                **{
                    k: v
                    for k, v in kwargs["headers"].items()
                    if k.lower() != "content-type"
                },
                "Content-Type": f"multipart/form-data; boundary={boundary}",
            }
            if not kwargs["files"] and not kwargs.get("data"):
                # httpx sends no body for a form without parts.
                del kwargs["files"]
                kwargs.pop("data", None)
                kwargs["content"] = f"--{boundary}--\r\n".encode()

        if _sends_json(kwargs):
            # httpx 0.27 would send the tokens NaN and Infinity, which are not
            # JSON; the body itself still goes to httpx as json=.
            _check_finite(kwargs["json"])

    def _lost_note(
        self,
        method: str,
        template: str,
        lost: Optional[Lost],
        idempotency_key: Optional[str],
        request_options: Optional[RequestOptions],
    ) -> str:
        """The sentence for a lost connection on the write ``method
        template``: of ``lost``, else of the operation's tag."""
        lost = lost or tag(method, template)
        keyed = lost.kind == "keyed" and (
            _caller_idempotency_key(
                idempotency_key,
                request_options,
                self.client.headers.get("Idempotency-Key"),
            )
            is not None
        )
        return note(lost, operation_of(method, template), keyed)

    def _prepare_send(
        self,
        path: str,
        *,
        path_params: Optional[Mapping[str, Union[str, int]]],
        query: Optional[Mapping[str, Any]],
        body: Any,
        form: Optional[Mapping[str, Any]],
        files: Optional[Mapping[str, Any]],
        parts: Optional[Parts],
        msgpack: Optional[Mapping[str, Any]],
        msgpack_field: Optional[MsgpackField],
        headers: Optional[Mapping[str, str]],
        retry: Retry,
        idempotency_key: Optional[str],
        timeout: Optional[float],
        default_timeout: httpx.Timeout,
        request_options: Optional[RequestOptions],
    ) -> tuple[str, dict[str, Any]]:
        """The path and the ``request`` arguments of every attempt of a
        ``send``."""
        if body is OMIT:
            body = None
        if files is not None and not isinstance(files, Mapping):
            raise TypeError(
                "files takes a mapping of form field to file, such as "
                '{"source": ("faq.md", content)}'
            )
        kinds = [
            body is not None,
            form is not None or files is not None or parts is not None,
        ]
        if sum(kinds) + (msgpack is not None) > 1:
            raise TypeError("A request has one body: JSON, a form or MessagePack")
        operation_headers: dict[str, str] = {}
        kwargs: dict[str, Any] = {}
        params = _query_params(query)
        if params:
            # Without params httpx keeps a query in the client's base_url, as
            # request() does.
            kwargs["params"] = params
        if body is not None:
            kwargs["json"] = _given(body) if isinstance(body, dict) else body
        if form is not None:
            kwargs["data"] = _form_fields(form)
        if files is not None:
            kwargs["files"] = {
                name: _file_part(file)
                for name, file in _given(files, none=False).items()
            }
        elif parts is not None:
            # Parts in order, a name may repeat; each file as httpx takes it.
            kwargs["files"] = list(parts)
        if msgpack is not None:
            # Packed by request(), with the additional body fields over its
            # top-level fields, each encoded by ``msgpack_field``. Known limit:
            # packed again for each attempt, so with a retry class other than
            # "never" a file among those fields would be read again (empty).
            # No caller sends MessagePack with resends today.
            kwargs["msgpack"] = dict(msgpack)
            kwargs["msgpack_field"] = msgpack_field
            operation_headers["Content-Type"] = "application/msgpack"
        for name, value in (headers or {}).items():
            if name.lower() == "authorization":
                value = _secret(value)
            _set_header(operation_headers, name, value)
        if retry == "idempotency":
            key = _idempotency_key(
                idempotency_key,
                request_options,
                self.client.headers.get("Idempotency-Key"),
            )
            _set_header(operation_headers, "Idempotency-Key", key)
        if operation_headers:
            kwargs["headers"] = operation_headers
        if timeout is not None:
            # For an operation slower than the client's default; never shorter.
            limits = default_timeout.as_dict()
            if limits["read"] is not None and limits["read"] < timeout:
                kwargs["timeout"] = httpx.Timeout(**{**limits, "read": timeout})
        return _fill_path(path, path_params or {}), kwargs


def _set_header(headers: dict[str, str], name: str, value: str) -> None:
    """Set ``name`` in ``headers``, replacing it in any spelling: one value
    per name."""
    for given in [k for k in headers if k.lower() == name.lower()]:
        del headers[given]
    headers[name] = value


def _given(values: Optional[Mapping[str, Any]], *, none: bool = True) -> dict[str, Any]:
    """``values`` without those not given, and without None unless ``none``."""
    return {
        name: value
        for name, value in (values or {}).items()
        if value is not OMIT and (none or value is not None)
    }


def _query_params(query: Optional[Mapping[str, Any]]) -> dict[str, Any]:
    """``query`` without what is not given. A query has no null, so None is not
    sent, in a list either; a list with nothing else is no parameter."""
    params = _given(query, none=False)
    for name, value in list(params.items()):
        if isinstance(value, (list, tuple)):
            params[name] = [item for item in value if item is not None]
            if not params[name]:
                del params[name]
    return params


_ONE_PER_VOICE = frozenset({"texts", "voice_design_signatures"})
"""The form fields the API pairs with the voices by position."""


def _form_fields(form: Mapping[str, Any]) -> dict[str, Any]:
    """``form`` without what is not given. A form has no null, so None is not
    sent, in a list either; in a list with one item per voice it is sent blank,
    so that the others keep their places."""
    fields = _given(form, none=False)
    for name, value in fields.items():
        if isinstance(value, (list, tuple)):
            if name in _ONE_PER_VOICE:
                fields[name] = ["" if item is None else item for item in value]
            else:
                fields[name] = [item for item in value if item is not None]
    return fields


Only = Mapping[str, Sequence[str]]
"""The fields one method of a shared endpoint may send, for ``send(only=...)``:
``require``, the fields it must send, not blank, and ``refuse``, those of the
endpoint's other method, which its signature already leaves out. A method
with ``only`` sends no file."""

_ONLY_CALLS: dict[tuple[str, str], tuple[str, str]] = {
    ("POST", "/v1/agent/knowledge-sources"): (
        "create_from_url",
        "to upload a file use create",
    ),
}
"""The name of the method that passes ``only``, and where its refused fields
belong instead, by operation, for the message."""


def _is_file(value: Any) -> bool:
    """Whether a form value is a file (``FileInput`` or bytes), which a field
    of text does not take."""
    if isinstance(value, list):
        return any(_is_file(item) for item in value)
    return isinstance(
        value, (bytes, bytearray, memoryview, os.PathLike, tuple)
    ) or callable(getattr(value, "read", None))


def _check_only(
    method: str,
    operation: str,
    only: Only,
    form: Optional[Mapping[str, Any]],
    files: Optional[Mapping[str, Any]],
) -> None:
    """Refuse, before any attempt, a call of a method with ``only`` whose typed
    fields leave out a required field or send a file.

    Only the method's own arguments are checked. The additional body fields
    of ``RequestOptions`` are sent as on every other method: a caller who
    overrides fields owns the result."""
    name, instead = _ONLY_CALLS.get((method.upper(), operation), ("This call", ""))
    fields = _given({**(form or {}), **(files or {})}, none=False)
    for field in only.get("require", ()):
        value = fields.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            raise ValueError(f"{field} is required and cannot be blank")
    # ``refuse`` needs no check: the method's signature has no refused field.
    advice = f"; {instead}" if instead else ""
    for field, value in fields.items():
        if _is_file(value):
            raise TypeError(f"{name} takes no file in {field}{advice}")


def _sends_json(kwargs: Mapping[str, Any]) -> bool:
    """Whether httpx sends ``kwargs["json"]``: it does only without content,
    files and form fields."""
    data = kwargs.get("data")
    return (
        kwargs.get("json") is not None
        and kwargs.get("content") is None
        and not kwargs.get("files")
        and (data is None or (isinstance(data, Mapping) and not data))
    )


def _check_finite(body: Any) -> None:
    """Refuse a JSON body that holds NaN or Infinity, before it is sent. Other
    errors are left to httpx or a supplied client, as before: a supplied client
    may encode a value json cannot, such as a date. Such a value is checked as
    null and such a key is skipped, so a NaN after it is still found; the
    output is thrown away."""
    try:
        with contextlib.suppress(TypeError, RecursionError):
            json.dumps(body, allow_nan=False, default=lambda _: None, skipkeys=True)
    except ValueError as error:
        if str(error).startswith("Out of range float values"):
            raise ValueError(_NON_FINITE) from None


_NON_FINITE = (
    "The request body contains NaN or Infinity, which JSON cannot carry; "
    "this attempt was not sent."
)


def _field_text(value: Any) -> Union[str, bytes]:
    if isinstance(value, bytes):
        return value
    return str(value).lower() if isinstance(value, bool) else str(value)


def _field_parts(fields: Mapping[str, Any]) -> list[tuple[str, Any]]:
    """Form fields as httpx takes files, with the text httpx gives a field."""
    return [
        (name, (None, _field_text(item)))
        for name, value in fields.items()
        for item in (value if isinstance(value, (list, tuple)) else [value])
        # None is no value, in a list too.
        if item is not None
    ]


def _file_part(file: FileInput) -> Any:
    """``file`` as httpx takes it, with its content type if httpx would not
    know it: Python learned about Markdown in 3.14, and the API refuses a
    Markdown file that is sent as ``application/octet-stream``."""
    if isinstance(file, str):
        raise TypeError("To upload a file by its path, pass pathlib.Path(path)")
    if isinstance(file, os.PathLike):
        path = Path(file)
        file = (path.name, path.read_bytes())
    if isinstance(file, tuple):
        name, content, *content_type = file
    else:
        name, content, content_type = getattr(file, "name", None), file, []
    if not isinstance(name, str):
        raise TypeError(
            'A file needs its name, which the API checks: pass ("faq.md", content)'
        )
    if (
        not content_type
        and isinstance(name, str)
        and name.lower().endswith((".md", ".markdown"))
    ):
        return Path(name).name, content, "text/markdown"
    return file


def _fill_path(path: str, params: Mapping[str, Union[str, int]]) -> str:
    """``path`` with each ``{name}`` replaced by its percent-encoded value. An
    empty id would address another resource (the whole collection)."""
    for name, value in params.items():
        text = str(value) if isinstance(value, (str, int)) else ""
        if text.strip() in ("", ".", ".."):
            raise ValueError(f"{name} must be an id, not {value!r}")
        path = path.replace(f"{{{name}}}", quote(text, safe=""))
    return path


def _msgpack_body(
    payload: dict[str, Any],
    encode: Optional[MsgpackField],
    request_options: Optional[RequestOptions],
) -> bytes:
    """``payload`` packed, with the additional body fields of
    ``request_options`` over its top-level fields."""
    extra = request_options.additional_body_params if request_options else None
    if not extra:
        return ormsgpack.packb(payload)
    option = option_name(request_options, "additional_body_params")
    payload = dict(payload)
    for name, value in extra.items():
        try:
            if encode is not None:
                value = encode(name, value)
            ormsgpack.packb(value)
        except (TypeError, ValueError, ormsgpack.MsgpackEncodeError) as e:
            raise TypeError(f"{option}: field {name!r} cannot be sent: {e}") from e
        payload[name] = value
    return ormsgpack.packb(payload)


def _caller_idempotency_key(
    key: Optional[str],
    request_options: Optional[RequestOptions],
    client_key: Optional[str],
) -> Optional[str]:
    """The caller's key, as an argument, a header of the call or of the
    client, if there is one."""
    if key is OMIT:
        key = None
    if key is None and request_options:
        for name, value in request_options.additional_headers.items():
            if name.lower() == "idempotency-key":
                key = value
    if key is None:
        key = client_key
    return key


def _idempotency_key(
    key: Optional[str],
    request_options: Optional[RequestOptions],
    client_key: Optional[str],
) -> str:
    """The caller's key, as an argument, a header of the call or of the client,
    or else a new one."""
    key = _caller_idempotency_key(key, request_options, client_key)
    if key is None:
        return str(uuid.uuid4())
    if not key.strip():
        # The API takes a blank key for none, and a resend would act twice.
        raise ValueError("idempotency_key must not be empty; omit it to get a new one")
    return key


def _max_retries(request_options: Optional[RequestOptions]) -> int:
    if request_options and request_options.max_retries is not None:
        return request_options.max_retries
    return DEFAULT_MAX_RETRIES


_NOT_SENT = (
    httpx.ConnectError,
    httpx.ConnectTimeout,
    httpx.PoolTimeout,
    httpx.ProxyError,
    # The URL has no scheme httpx can send to: no connection is opened.
    httpx.UnsupportedProtocol,
    # The client refused to send what it built, such as a header name that
    # is not one. The request line and headers go first, so the API cannot
    # have a whole request; only a body longer than its declared length,
    # which the SDK's own bodies are not, fails after it is written.
    httpx.LocalProtocolError,
)
"""The httpx errors for an attempt that did not reach the API. Every other
TransportError (ReadError, WriteError, CloseError, RemoteProtocolError,
ReadTimeout, WriteTimeout) may follow a request the API received."""


def _without_body(response: httpx.Response) -> httpx.Response:
    """``response`` with its status and headers, and no body."""
    return httpx.Response(
        response.status_code,
        headers=[
            (name, value)
            for name, value in response.headers.raw
            if name.lower() not in (b"content-encoding", b"content-length")
        ],
        request=response.request,
    )


def _reached(error: FishAudioError) -> bool:
    """Whether the attempt that failed with ``error`` may have reached the API."""
    return not (
        isinstance(error, APIConnectionError) and isinstance(error.__cause__, _NOT_SENT)
    )


_READS = ("GET", "HEAD", "OPTIONS")


def _warn_if_processed(
    error: FishAudioError, method: str, reached: bool, advice: str
) -> None:
    """Add ``advice`` (``_lost.note``) to the message of a lost connection:
    the write may have been done. Not for a read, nor when no attempt
    reached the API."""
    if (
        isinstance(error, APIConnectionError)
        and reached
        and method.upper() not in _READS
    ):
        error.args = (f"{str(error).rstrip('.')}. {advice}",)


def _list_options(
    query: Optional[Mapping[str, Any]], request_options: Optional[RequestOptions]
) -> tuple[dict[str, Any], Optional[RequestOptions]]:
    """``query`` with a ``cursor`` or ``page`` of the additional query
    parameters, and the options without it: it says where a list starts, and
    must not be sent again for every page."""
    start = dict(query or {})
    if request_options is None:
        return start, None
    options = copy.copy(request_options)
    options.additional_query_params = dict(options.additional_query_params)
    for name in ("cursor", "page"):
        if name in options.additional_query_params:
            start[name] = options.additional_query_params.pop(name)
    return start, options


def _page_query(query: Mapping[str, Any], cursor: Optional[str]) -> dict[str, Any]:
    """``query`` for the first page, or for the page at ``cursor``, which
    excludes ``page``."""
    if cursor is None:
        return dict(query)
    return {**query, "cursor": cursor, "page": OMIT}


def _first_cursor(query: Mapping[str, Any]) -> Optional[str]:
    cursor = query.get("cursor")
    return None if cursor is None or cursor is OMIT else str(cursor)


class _HandshakeHeaders(dict):
    """The headers of a handshake: a dict, so that an error tracker shows the
    API key as its Secret's repr (``httpx.Headers`` gives it back as a str).
    ``update``, which httpx-ws calls to add its own handshake headers,
    replaces a name in any casing, as ``httpx.Headers.update`` does."""

    def update(self, other: Any = (), /, **kwargs: Any) -> None:
        for name, value in dict(other, **kwargs).items():
            for given in [k for k in self if k.lower() == name.lower()]:
                del self[given]
            self[name] = value


def _handshake_headers(
    client_wrapper: BaseClientWrapper,
    model: Optional[str],
    ws_options: Optional[WebSocketOptions],
) -> dict[str, str]:
    """Build the headers of a WebSocket handshake, as for an HTTP call.

    ``ws_options.additional_headers`` go through ``get_headers()``: an
    ``Authorization`` there replaces the API key and a ``User-Agent`` is
    appended to the SDK's own, in any casing. ``model`` is the method's
    argument, whatever the additional headers say; None sends no ``model``.
    """
    additional = {
        name: value
        for name, value in (
            (ws_options.additional_headers if ws_options else None) or {}
        ).items()
        if name.lower() != "model"
    }
    if model is not None:
        additional["model"] = model
    return _HandshakeHeaders(client_wrapper.get_headers(additional))


class ClientWrapper(BaseClientWrapper):
    """Wrapper for httpx.Client that handles authentication and error handling."""

    def __init__(
        self,
        *,
        api_key: Optional[str] = None,
        base_url: str = "https://api.fish.audio",
        timeout: float = 240.0,
        httpx_client: Optional[httpx.Client] = None,
    ):
        api_key = _secret(api_key)  # not shown in the locals of a traceback
        super().__init__(api_key=api_key, base_url=base_url)

        if httpx_client is not None:
            self._client = httpx_client
        else:
            self._owns_client = True
            self._client = httpx.Client(
                base_url=base_url,
                timeout=httpx.Timeout(timeout),
                headers=self.get_headers(),
            )

    def request(
        self,
        method: str,
        path: str,
        *,
        request_options: Optional[RequestOptionsLike] = None,
        stream: bool = False,
        **kwargs: Any,
    ) -> httpx.Response:
        """
        Make an HTTP request with error handling.

        Args:
            method: HTTP method (GET, POST, etc.)
            path: API endpoint path
            request_options: Optional request-level overrides
            stream: If True, return as soon as the response headers arrive and
                leave the body unread. The caller must consume it with
                `iter_bytes()` and then call `close()` on the response.
            **kwargs: Additional arguments to pass to httpx.request

        Returns:
            httpx.Response object

        Raises:
            APIError: On non-2xx responses (the subclass for the status)
            APIConnectionError: If the connection fails, breaks or times out
                (APITimeoutError)
        """
        options = as_request_options(request_options)
        self._prepare_request_kwargs(options, kwargs, method)
        url = self.url(path)

        timeout = kwargs.pop("timeout", httpx.USE_CLIENT_DEFAULT)
        try:
            http_request = self._client.build_request(
                method, url, timeout=timeout, **kwargs
            )
            _record_operation(http_request, path)
            response = self._client.send(http_request, stream=True)
        except httpx.TransportError as e:
            raise _transport_error(e) from e

        if response.is_success:
            if not stream:
                try:
                    response.read()
                except httpx.TransportError as e:
                    raise _transport_error(e) from e
                finally:
                    response.close()
            return response

        # The status counts, also when the body is cut short.
        try:
            response.read()
        except httpx.TransportError:
            response.close()
            response = _without_body(response)
        finally:
            response.close()
        _raise_for_status(response)

    def send(
        self,
        method: str,
        path: str,
        *,
        path_params: Optional[Mapping[str, Union[str, int]]] = None,
        query: Optional[Mapping[str, Any]] = None,
        body: Any = None,
        form: Optional[Mapping[str, Any]] = None,
        files: Optional[Mapping[str, Any]] = None,
        parts: Optional[Parts] = None,
        msgpack: Optional[Mapping[str, Any]] = None,
        msgpack_field: Optional[MsgpackField] = None,
        headers: Optional[Mapping[str, str]] = None,
        retry: Retry = "never",
        idempotency_key: Optional[str] = None,
        timeout: Optional[float] = None,
        request_options: Optional[RequestOptionsLike] = None,
        stream: bool = False,
        lost: Optional[Lost] = None,
        only: Optional[Only] = None,
    ) -> httpx.Response:
        """
        Send one operation of the API, again if ``retry`` allows it.

        Args:
            method: HTTP method
            path: Path, with its ids as ``{name}``
            path_params: The ids, by name
            query: Query parameters. OMIT and None are not sent
            body: JSON body. At its top level OMIT is not sent; None is null
            form: Form fields. OMIT and None are not sent; a list is sent
                as one field per item
            files: Files of a multipart form, by field, each with its name
            parts: Files of a multipart form in order (``Parts``)
            msgpack: MessagePack body, with the additional body fields of
                ``request_options`` over its top-level fields
            msgpack_field: Encodes one additional field of ``msgpack``
            headers: Headers of the operation, such as ``model``; they win
                over those of ``request_options``
            retry: When the request is sent again
            idempotency_key: The caller's key, for ``retry="idempotency"``
            timeout: Seconds, for an operation slower than the client's default
            request_options: Request-level overrides
            stream: Return once the response headers arrive and leave the
                body for ``iter_body`` to read, which closes the response.
                An error status still reads its body and raises here, so
                ``retry`` resends it as without ``stream``. Once a 2xx has
                arrived, ``send`` has returned: a break while the body is
                read raises from ``iter_body`` and is never sent again
            lost: Internal SDK override for connection error advice when a
                write may have reached the API. ``None`` selects the tag by
                HTTP method and path template. For ``agents.calls.create()``,
                the message says to reuse your own idempotency key within
                24 hours. If the SDK generated the key for that call, or the
                write is unknown, it says to check before retrying.
                Other writes keep their tag's advice regardless of the key.
            only: For one method of a shared endpoint (``Only``): its own
                fields are checked before any attempt; additional body
                fields are not

        Raises:
            APIError: As ``request``, for the last attempt
            APIConnectionError: As ``request``, for the last attempt
        """
        options = as_request_options(request_options)
        operation = path
        if only is not None:
            _check_only(method, operation, only, form, files)
        path, kwargs = self._prepare_send(
            path,
            path_params=path_params,
            query=query,
            body=body,
            form=form,
            files=files,
            parts=parts,
            msgpack=msgpack,
            msgpack_field=msgpack_field,
            headers=headers,
            retry=retry,
            idempotency_key=idempotency_key,
            timeout=timeout,
            default_timeout=self._client.timeout,
            request_options=options,
        )
        advice = self._lost_note(method, operation, lost, idempotency_key, options)
        resent = 0
        reached = False
        while True:
            try:
                with _operation(operation, advice):
                    return self.request(
                        method, path, request_options=options, stream=stream, **kwargs
                    )
            except (APIError, APIConnectionError) as error:
                reached = reached or _reached(error)
                delay = retry_delay(error, retry, resent)
                if delay is None or resent >= _max_retries(options):
                    _warn_if_processed(error, method, reached, advice)
                    raise
            time.sleep(delay)
            resent += 1

    def send_list(
        self,
        path: str,
        *,
        items: str,
        model: type[M],
        path_params: Optional[Mapping[str, Union[str, int]]] = None,
        query: Optional[Mapping[str, Any]] = None,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> Page[M]:
        """GET a list. ``items`` is the field of the response that holds the
        items, each a ``model``."""
        start, options = _list_options(query, as_request_options(request_options))

        def fetch(cursor: Optional[str]) -> Page[M]:
            response = self.send(
                "GET",
                path,
                path_params=path_params,
                query=_page_query(start, cursor),
                retry="read",
                request_options=options,
            )
            data = json_object(response)
            return Page(
                data,
                items=parse_items(response, data, items, model),
                items_key=items,
                cursor=cursor or _first_cursor(start),
                fetch=fetch,
            )

        return fetch(None)

    @property
    def client(self) -> httpx.Client:
        """Get underlying httpx.Client for advanced usage (e.g., WebSockets)."""
        return self._client

    def close(self) -> None:
        """Close the HTTP client, unless it was supplied."""
        if self._owns_client:
            self._client.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


class AsyncClientWrapper(BaseClientWrapper):
    """Wrapper for httpx.AsyncClient that handles authentication and error handling."""

    def __init__(
        self,
        *,
        api_key: Optional[str] = None,
        base_url: str = "https://api.fish.audio",
        timeout: float = 240.0,
        httpx_client: Optional[httpx.AsyncClient] = None,
    ):
        api_key = _secret(api_key)  # not shown in the locals of a traceback
        super().__init__(api_key=api_key, base_url=base_url)

        if httpx_client is not None:
            self._client = httpx_client
        else:
            self._owns_client = True
            self._client = httpx.AsyncClient(
                base_url=base_url,
                timeout=httpx.Timeout(timeout),
                headers=self.get_headers(),
            )

    async def request(
        self,
        method: str,
        path: str,
        *,
        request_options: Optional[RequestOptionsLike] = None,
        stream: bool = False,
        **kwargs: Any,
    ) -> httpx.Response:
        """
        Make an async HTTP request with error handling.

        Args:
            method: HTTP method (GET, POST, etc.)
            path: API endpoint path
            request_options: Optional request-level overrides
            stream: If True, return as soon as the response headers arrive and
                leave the body unread. The caller must consume it with
                `aiter_bytes()` and then call `aclose()` on the response.
            **kwargs: Additional arguments to pass to httpx.request

        Returns:
            httpx.Response object

        Raises:
            APIError: On non-2xx responses (the subclass for the status)
            APIConnectionError: If the connection fails, breaks or times out
                (APITimeoutError)
        """
        options = as_request_options(request_options)
        self._prepare_request_kwargs(options, kwargs, method)
        url = self.url(path)

        timeout = kwargs.pop("timeout", httpx.USE_CLIENT_DEFAULT)
        try:
            http_request = self._client.build_request(
                method, url, timeout=timeout, **kwargs
            )
            _record_operation(http_request, path)
            response = await self._client.send(http_request, stream=True)
        except httpx.TransportError as e:
            raise _transport_error(e) from e

        if response.is_success:
            if not stream:
                try:
                    await response.aread()
                except httpx.TransportError as e:
                    raise _transport_error(e) from e
                finally:
                    await response.aclose()
            return response

        # The status counts, also when the body is cut short.
        try:
            await response.aread()
        except httpx.TransportError:
            await response.aclose()
            response = _without_body(response)
        finally:
            await response.aclose()
        _raise_for_status(response)

    async def send(
        self,
        method: str,
        path: str,
        *,
        path_params: Optional[Mapping[str, Union[str, int]]] = None,
        query: Optional[Mapping[str, Any]] = None,
        body: Any = None,
        form: Optional[Mapping[str, Any]] = None,
        files: Optional[Mapping[str, Any]] = None,
        parts: Optional[Parts] = None,
        msgpack: Optional[Mapping[str, Any]] = None,
        msgpack_field: Optional[MsgpackField] = None,
        headers: Optional[Mapping[str, str]] = None,
        retry: Retry = "never",
        idempotency_key: Optional[str] = None,
        timeout: Optional[float] = None,
        request_options: Optional[RequestOptionsLike] = None,
        stream: bool = False,
        lost: Optional[Lost] = None,
        only: Optional[Only] = None,
    ) -> httpx.Response:
        """
        Send one operation of the API, again if ``retry`` allows it.

        Args:
            method: HTTP method
            path: Path, with its ids as ``{name}``
            path_params: The ids, by name
            query: Query parameters. OMIT and None are not sent
            body: JSON body. At its top level OMIT is not sent; None is null
            form: Form fields. OMIT and None are not sent; a list is sent
                as one field per item
            files: Files of a multipart form, by field, each with its name
            parts: Files of a multipart form in order (``Parts``)
            msgpack: MessagePack body, with the additional body fields of
                ``request_options`` over its top-level fields
            msgpack_field: Encodes one additional field of ``msgpack``
            headers: Headers of the operation, such as ``model``; they win
                over those of ``request_options``
            retry: When the request is sent again
            idempotency_key: The caller's key, for ``retry="idempotency"``
            timeout: Seconds, for an operation slower than the client's default
            request_options: Request-level overrides
            stream: Return once the response headers arrive and leave the
                body for ``aiter_body`` to read, which closes the response.
                An error status still reads its body and raises here, so
                ``retry`` resends it as without ``stream``. Once a 2xx has
                arrived, ``send`` has returned: a break while the body is
                read raises from ``aiter_body`` and is never sent again
            lost: Internal SDK override for connection error advice when a
                write may have reached the API. ``None`` selects the tag by
                HTTP method and path template. For ``agents.calls.create()``,
                the message says to reuse your own idempotency key within
                24 hours. If the SDK generated the key for that call, or the
                write is unknown, it says to check before retrying.
                Other writes keep their tag's advice regardless of the key.
            only: For one method of a shared endpoint (``Only``): its own
                fields are checked before any attempt; additional body
                fields are not

        Raises:
            APIError: As ``request``, for the last attempt
            APIConnectionError: As ``request``, for the last attempt
        """
        options = as_request_options(request_options)
        operation = path
        if only is not None:
            _check_only(method, operation, only, form, files)
        path, kwargs = self._prepare_send(
            path,
            path_params=path_params,
            query=query,
            body=body,
            form=form,
            files=files,
            parts=parts,
            msgpack=msgpack,
            msgpack_field=msgpack_field,
            headers=headers,
            retry=retry,
            idempotency_key=idempotency_key,
            timeout=timeout,
            default_timeout=self._client.timeout,
            request_options=options,
        )
        advice = self._lost_note(method, operation, lost, idempotency_key, options)
        resent = 0
        reached = False
        while True:
            try:
                with _operation(operation, advice):
                    return await self.request(
                        method, path, request_options=options, stream=stream, **kwargs
                    )
            except (APIError, APIConnectionError) as error:
                reached = reached or _reached(error)
                delay = retry_delay(error, retry, resent)
                if delay is None or resent >= _max_retries(options):
                    _warn_if_processed(error, method, reached, advice)
                    raise
            await anyio.sleep(delay)
            resent += 1

    def send_list(
        self,
        path: str,
        *,
        items: str,
        model: type[M],
        path_params: Optional[Mapping[str, Union[str, int]]] = None,
        query: Optional[Mapping[str, Any]] = None,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> AsyncPager[M]:
        """GET a list. ``items`` is the field of the response that holds the
        items, each a ``model``."""
        start, options = _list_options(query, as_request_options(request_options))

        async def fetch(cursor: Optional[str]) -> AsyncPage[M]:
            response = await self.send(
                "GET",
                path,
                path_params=path_params,
                query=_page_query(start, cursor),
                retry="read",
                request_options=options,
            )
            data = json_object(response)
            return AsyncPage(
                data,
                items=parse_items(response, data, items, model),
                items_key=items,
                cursor=cursor or _first_cursor(start),
                fetch=fetch,
            )

        return AsyncPager(lambda: fetch(None))

    @property
    def client(self) -> httpx.AsyncClient:
        """Get underlying httpx.AsyncClient for advanced usage (e.g., WebSockets)."""
        return self._client

    async def close(self) -> None:
        """Close the HTTP client, unless it was supplied."""
        if self._owns_client:
            await self._client.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()
