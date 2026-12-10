"""Response models that accept whatever the API sends."""

import copy
from collections.abc import Iterator, Mapping
from typing import Any, Optional, TypeVar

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

from fishaudio.exceptions import APIError

HIDDEN = "**********"
"""How a credential in a response is shown when the model is printed."""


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
        # token, a secret): printing or logging the model shows it masked, and
        # the attribute, to_dict() and model_dump() keep the value.
        shown = dict(super().__repr_args__())
        for name, field in type(self).model_fields.items():
            if not field.repr:
                value = getattr(self, name, None)
                yield name, value if value is None else HIDDEN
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


def _unexpected(response: httpx.Response) -> APIError:
    return APIError(
        response.status_code,
        "The API did not answer with a JSON object. Check the client's "
        "base_url and any proxy in between; the answer is in `body`.",
        response.text,
        response.headers,
    )


def json_object(response: httpx.Response) -> dict[str, Any]:
    """The response's JSON object. Raises ``APIError`` for any other body."""
    try:
        data: Optional[Any] = response.json()
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        raise _unexpected(response)
    return data


def no_content(response: httpx.Response) -> None:
    """Check the answer of an operation without a result: no body, or JSON.
    Anything else, such as a proxy's sign-in page, is not the API's answer
    and raises ``APIError``."""
    if response.content.strip():
        try:
            response.json()
        except (ValueError, RecursionError):
            raise _unexpected(response) from None


def parse_items(
    response: httpx.Response, data: dict[str, Any], key: str, model: type[M]
) -> list[M]:
    """Each item of the list ``data[key]`` as ``model``; one that is not an
    object is kept. A page without that list is not the API's answer."""
    items = data.get(key)
    if not isinstance(items, list):
        request = response.request
        raise APIError(
            response.status_code,
            f"{request.method} {request.url.path} answered "
            f'{response.status_code} with no list in "{key}"',
            response.text,
            response.headers,
        )
    return [model.model_validate(i) if isinstance(i, dict) else i for i in items]


def parse(response: httpx.Response, model: type[M]) -> M:
    """The response's JSON object as ``model``."""
    return model.model_validate(json_object(response))
