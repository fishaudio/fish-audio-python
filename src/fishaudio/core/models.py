"""Response models that accept whatever the API sends."""

import copy
from collections.abc import Generator, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Optional, TypeVar, get_args, get_origin
from weakref import WeakKeyDictionary

import httpx
from pydantic import (
    BaseModel,
    ConfigDict,
    PlainValidator,
    PrivateAttr,
    ValidationError,
    ValidatorFunctionWrapHandler,
    field_validator,
    model_validator,
)
from typing_extensions import Self

from fishaudio.exceptions import APIError, _with_code

HIDDEN = "**********"
"""How a credential in a response is shown when the model is printed."""


def _masked(value: Any, annotation: Any) -> Any:
    # A field declared as a map (header values) keeps its names; any other
    # credential is hidden whole, even when the API sends an object instead.
    if value is None:
        return None
    if isinstance(value, Mapping) and _is_map(annotation):
        return dict.fromkeys(value, HIDDEN)
    return HIDDEN


def _is_map(annotation: Any) -> bool:
    origin = get_origin(annotation)
    if origin in (dict, Mapping):
        return True
    return any(_is_map(arg) for arg in get_args(annotation)) if origin else False


class APIModel(BaseModel):
    """A response object of the API.

    The API can add fields and values at any time, so nothing it sends is
    refused: a field this version of the SDK does not know is an attribute
    too, a value of another type than declared is kept as it was sent, and a
    missing field is None.
    """

    model_config = ConfigDict(
        extra="allow", populate_by_name=True, protected_namespaces=()
    )

    _body: dict[str, Any] = PrivateAttr(default_factory=dict)

    def __repr_args__(self) -> Iterator[tuple[Optional[str], Any]]:
        # A field declared with repr=False holds a credential (a signed URL, a
        # token, a secret, or a map of header values): printing or logging the
        # model shows it masked, each value of a map with its name, and the
        # attribute, to_dict() and model_dump() keep the value.
        shown = dict(super().__repr_args__())
        for name, field in type(self).model_fields.items():
            if not field.repr:
                yield name, _masked(getattr(self, name, None), field.annotation)
            elif name in shown:
                yield name, shown.pop(name)
        yield from shown.items()

    def to_dict(self) -> dict[str, Any]:
        """The JSON object exactly as the API sent it, as a new dict."""
        return copy.deepcopy(self._body)

    @model_validator(mode="wrap")
    @classmethod
    def _keep_body(cls, data: Any, handler: ValidatorFunctionWrapHandler) -> Self:
        if not isinstance(data, dict):
            return handler(data)
        missing: dict[str, Any] = {
            field.alias or name: None
            for name, field in cls.model_fields.items()
            if field.is_required() and name not in data and field.alias not in data
        }
        # The copy keeps a change to an attribute out of to_dict().
        model = handler({**missing, **copy.deepcopy(data)})
        model._body = data
        return model

    @field_validator("*", mode="wrap")
    @classmethod
    def _keep_unexpected(cls, value: Any, handler: ValidatorFunctionWrapHandler) -> Any:
        try:
            parsed = handler(value)
        except ValidationError:
            if isinstance(value, list) and len(value) > 1:
                # One unexpected item does not change the others.
                return [cls._one(item, handler) for item in value]
            return value
        # pydantic would turn "12" and True into the numbers 12 and 1.
        if isinstance(parsed, (str, int, float)) and type(parsed) is not type(value):
            return value
        return parsed

    @staticmethod
    def _one(item: Any, handler: ValidatorFunctionWrapHandler) -> Any:
        """``item`` of a list field, parsed if it is what the field declares."""
        try:
            return handler([item])[0]
        except ValidationError:
            return item


M = TypeVar("M", bound=APIModel)


def one_of(key: str, models: Mapping[str, type[APIModel]]) -> PlainValidator:
    """Validate an object as the model that its ``key`` field names. An object
    of a kind this version does not know becomes a plain ``APIModel``."""

    def choose(value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        kind = value.get(key)
        model = models.get(kind) if isinstance(kind, str) else None
        return (model or APIModel).model_validate(value)

    return PlainValidator(choose)


_TEMPLATE: ContextVar[Optional[str]] = ContextVar("fishaudio_template", default=None)
"""The path of the operation being sent, with its ids as ``{name}``, as the
API reference writes it. ``send()`` sets it around ``request()``."""

_OPERATIONS: "WeakKeyDictionary[httpx.Request, str]" = WeakKeyDictionary()
"""The operation of each request the SDK sent, such as
``GET /v1/agent/agents/{agent_id}``, for error messages: without the base
URL's own path, the ids, a query or a fragment, it reads as the reference
does."""


_NOTE: ContextVar[Optional[str]] = ContextVar("fishaudio_lost_note", default=None)
"""The sentence for a lost connection on the write being sent (``_lost``).
``send()`` sets it around ``request()``."""

_NOTES: "WeakKeyDictionary[httpx.Request, str]" = WeakKeyDictionary()
"""The sentence of ``_NOTE`` for each request sent while it was set, for a
break while the body of its response is read."""


@contextmanager
def _operation(
    template: str, note: Optional[str] = None
) -> Generator[None, None, None]:
    """Name the requests sent inside by their path ``template``, and give
    them ``note`` for a lost connection."""
    token = _TEMPLATE.set(template)
    note_token = _NOTE.set(note)
    try:
        yield
    finally:
        _NOTE.reset(note_token)
        _TEMPLATE.reset(token)


def _record_operation(request: httpx.Request, path: str) -> None:
    """Record the operation of ``request``, sent to ``path``: the template
    of ``_operation`` if one is set, else ``path``; and its note, if set."""
    template = _TEMPLATE.get() or path
    template = template.split("#", 1)[0].split("?", 1)[0]
    _OPERATIONS[request] = f"{request.method} {template}"
    note = _NOTE.get()
    if note is not None:
        _NOTES[request] = note


def _endpoint(response: httpx.Response) -> str:
    """The operation ``response`` answers (``_OPERATIONS``). For a request
    the SDK did not send, its method and path."""
    try:
        request = response.request
    except RuntimeError:  # a response built without its request
        return "The API"
    # A client that follows redirects answers with the last request's
    # response: the operation is that of the first.
    first = response.history[0].request if response.history else request
    operation = _OPERATIONS.get(request) or _OPERATIONS.get(first)
    if operation is not None:
        return operation
    return f"{request.method} {request.url.path}"


def _unexpected(response: httpx.Response, problem: str, data: Any = None) -> APIError:
    """The error for a body that is not the API's answer; ``data`` is what it was
    parsed to, if it was."""
    error = APIError(
        response.status_code,
        f"{_endpoint(response)} answered {response.status_code} with {problem}.",
        response.text,
        response.headers,
    )
    return _with_code(error, data)


def json_object(response: httpx.Response) -> dict[str, Any]:
    """The response's JSON object. Raises ``APIError`` for any other body."""
    try:
        data: Optional[Any] = response.json()
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        raise _unexpected(response, "a body that is not a JSON object")
    return data


def no_content(response: httpx.Response) -> None:
    """Check the answer of an operation without a result: no body, or JSON.
    Anything else, such as a proxy's sign-in page, is not the API's answer
    and raises ``APIError``."""
    if response.content.strip():
        try:
            response.json()
        except (ValueError, RecursionError):
            raise _unexpected(response, "a body that is not JSON") from None


def parse_items(
    response: httpx.Response, data: dict[str, Any], key: str, model: type[M]
) -> list[M]:
    """Each item of the list ``data[key]`` as ``model``; one that is not an
    object is kept. A page without that list is not the API's answer."""
    items = data.get(key)
    if not isinstance(items, list):
        raise _unexpected(response, f'no list in "{key}"', data)
    return [model.model_validate(i) if isinstance(i, dict) else i for i in items]


def parse(response: httpx.Response, model: type[M]) -> M:
    """The response's JSON object as ``model``."""
    return model.model_validate(json_object(response))
