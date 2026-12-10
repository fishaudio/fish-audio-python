"""Request-level options for API calls."""

from collections.abc import Mapping
from typing import Any, Optional, TypedDict, Union

import httpx


class RequestOptions:
    """
    Options that can be provided on a per-request basis to override client defaults.

    Every call that takes ``request_options`` also takes them as a plain dict
    with the same names, such as ``request_options={"timeout": 30}``.

    The ElevenLabs Python SDK names three of the options differently. They
    are accepted here too, as arguments and as dict keys, with the same
    effect: ``timeout_in_seconds`` for ``timeout``,
    ``additional_query_parameters`` for ``additional_query_params`` and
    ``additional_body_parameters`` for ``additional_body_params``. Both names
    of one option together raise ValueError; a dict key that is neither name
    of an option (such as ElevenLabs' ``chunk_size``) raises TypeError.

    Attributes:
        timeout: Override the client's default timeout (in seconds). It limits
            each wait of an attempt (to connect, to send, for the next bytes of
            the response), not the whole call
        max_retries: How many times to send the request again after a failed
            connection, a 408, a 429 or a 5xx. Only calls that are safe to
            repeat use it: the reads of ``client.agents``, its outbound call
            (with an idempotency key), ``account.get_package``,
            ``account.get_credits``, ``voices.list``, ``voices.get`` and
            ``client.request`` with GET. They
            default to 2. Every other call is sent once, whatever this says;
            to retry one, catch the error and call again, or pass the client
            an ``httpx_client`` whose transport retries, for example
            ``FishAudio(httpx_client=httpx.Client(timeout=240.0,
            transport=httpx.HTTPTransport(retries=3)))``; with
            ``AsyncFishAudio`` use ``httpx.AsyncClient`` and
            ``httpx.AsyncHTTPTransport``. A client you pass in keeps its own
            timeout, which is 5 seconds if you set none. httpx retries only failed
            connection attempts, not error responses.
        additional_headers: Additional headers to include in the request
        additional_query_params: Additional query parameters to include. They
            replace a parameter of the call with the same name
        additional_body_params: Additional top-level fields of the JSON or form
            body, such as one this version of the SDK does not have yet. They
            replace a field of the call with the same name

    Example:
        ```python
        client.tts.convert(text="Hello", request_options=RequestOptions(timeout=30))

        # The same, as a dict, with the ElevenLabs name
        client.tts.convert(text="Hello", request_options={"timeout_in_seconds": 30})
        ```
    """

    def __init__(
        self,
        *,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
        additional_headers: Optional[dict[str, str]] = None,
        additional_query_params: Optional[dict[str, Any]] = None,
        additional_body_params: Optional[dict[str, Any]] = None,
        timeout_in_seconds: Optional[float] = None,
        additional_query_parameters: Optional[dict[str, Any]] = None,
        additional_body_parameters: Optional[dict[str, Any]] = None,
    ):
        """
        Args:
            timeout: See the class
            max_retries: See the class
            additional_headers: See the class
            additional_query_params: See the class
            additional_body_params: See the class
            timeout_in_seconds: The ElevenLabs name of ``timeout``
            additional_query_parameters: The ElevenLabs name of
                ``additional_query_params``
            additional_body_parameters: The ElevenLabs name of
                ``additional_body_params``

        Raises:
            ValueError: If both names of one option are given
        """
        self.timeout = _one(
            "timeout", timeout, "timeout_in_seconds", timeout_in_seconds
        )
        self.max_retries = max_retries
        self.additional_headers = additional_headers or {}
        self.additional_query_params = (
            _one(
                "additional_query_params",
                additional_query_params,
                "additional_query_parameters",
                additional_query_parameters,
            )
            or {}
        )
        self.additional_body_params = (
            _one(
                "additional_body_params",
                additional_body_params,
                "additional_body_parameters",
                additional_body_parameters,
            )
            or {}
        )

    def get_timeout(self) -> Optional[httpx.Timeout]:
        """Convert timeout to httpx.Timeout if set."""
        if self.timeout is not None:
            return httpx.Timeout(self.timeout)
        return None


class RequestOptionsDict(TypedDict, total=False):
    """``RequestOptions`` as a plain dict, with our names or the ElevenLabs
    names (one of each pair), as every call that takes ``request_options``
    accepts it."""

    timeout: float
    max_retries: int
    additional_headers: dict[str, str]
    additional_query_params: dict[str, Any]
    additional_body_params: dict[str, Any]
    timeout_in_seconds: float
    additional_query_parameters: dict[str, Any]
    additional_body_parameters: dict[str, Any]


_NAMES = frozenset(RequestOptionsDict.__annotations__)


def _one(name: str, value: Any, alias: str, alias_value: Any) -> Any:
    """The value of an option given under one of its two names."""
    if value is not None and alias_value is not None:
        raise ValueError(
            f"request_options has both {name} and {alias}, which are the same "
            f"option: give only one"
        )
    return alias_value if value is None else value


def as_request_options(
    request_options: Optional[Union[RequestOptions, Mapping[str, Any]]],
) -> Optional[RequestOptions]:
    """``request_options`` as a ``RequestOptions``: a dict is converted, with
    our names or the ElevenLabs names.

    Raises:
        TypeError: For a key that is not an option, or a value that is neither
            a RequestOptions nor a dict
        ValueError: If both names of one option are given
    """
    if request_options is None or isinstance(request_options, RequestOptions):
        return request_options
    if not isinstance(request_options, Mapping):
        raise TypeError(
            "request_options must be a RequestOptions or a dict, not "
            f"{type(request_options).__name__}"
        )
    for key in request_options:
        if key not in _NAMES:
            raise TypeError(
                f"request_options has no option {key!r}; the options are "
                + ", ".join(sorted(_NAMES))
            )
    return RequestOptions(**request_options)
