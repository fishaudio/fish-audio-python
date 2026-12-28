"""Request-level options for API calls."""

from collections.abc import Mapping
from typing import Any, Optional, TypedDict, Union, cast

import httpx

from .omit import OMIT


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
    of one option together raise ValueError, also when one is None; a dict
    key that is neither name of an option (such as ElevenLabs'
    ``chunk_size``) raises TypeError.

    Attributes:
        timeout: Override the client's default timeout (in seconds). It limits
            each wait of an attempt (to connect, to send, for the next bytes of
            the response), not the whole call
        max_retries: How many times to send the request again after a failed
            connection, a 408, a 429 or a 5xx. Only calls that are safe to
            repeat use it: the reads of ``client.agents``, its outbound call
            and campaign create (each with an idempotency key), ``account.get_package``,
            ``account.get_credits``, ``account.get_billing_usage``, ``voices.list``, ``voices.get`` and
            ``client.request`` with GET. The outbound call and campaign
            create are also sent again on a 409 whose reason is
            ``idempotency_key_conflict``. For all of these it defaults to 2. Every other call is sent once, whatever this says;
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
        additional_body_params: Additional top-level fields of the JSON, form
            or MessagePack body, such as one this version of the SDK does not
            have yet. They replace a field of the call with the same name. On
            the MessagePack calls (``tts.convert``, ``tts.stream``,
            ``tts.convert_with_timestamps``, ``tts.stream_with_timestamps``
            and ``asr.transcribe``), TTS ``references`` are encoded as the
            ``references`` argument is, so audio stays binary; an ASR field is
            bytes or a binary file (sent as binary), or a str, int, float or
            bool. A value that cannot be sent raises TypeError before the
            request, naming the field. A GET takes none: it raises TypeError

    Example:
        ```python
        from fishaudio import FishAudio, RequestOptions

        client = FishAudio()  # reads FISH_API_KEY

        client.tts.convert(text="Hello", request_options=RequestOptions(timeout=30))

        # The same, as a dict, with the ElevenLabs name
        client.tts.convert(text="Hello", request_options={"timeout_in_seconds": 30})
        ```
    """

    def __init__(
        self,
        *,
        timeout: Optional[float] = OMIT,
        max_retries: Optional[int] = None,
        additional_headers: Optional[dict[str, str]] = None,
        additional_query_params: Optional[dict[str, str]] = OMIT,
        additional_body_params: Optional[dict[str, Any]] = OMIT,
        timeout_in_seconds: Optional[float] = OMIT,
        additional_query_parameters: Optional[dict[str, Any]] = OMIT,
        additional_body_parameters: Optional[dict[str, Any]] = OMIT,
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
            ValueError: If both names of one option are given, None included
        """
        # The name the caller gave each option under, for error messages.
        self._names = {
            ours: theirs
            for ours, theirs, given in (
                ("timeout", "timeout_in_seconds", timeout_in_seconds),
                (
                    "additional_query_params",
                    "additional_query_parameters",
                    additional_query_parameters,
                ),
                (
                    "additional_body_params",
                    "additional_body_parameters",
                    additional_body_parameters,
                ),
            )
            if given is not OMIT
        }
        self.timeout: Optional[float] = _one(
            "timeout", timeout, "timeout_in_seconds", timeout_in_seconds
        )
        self.max_retries = max_retries
        self.additional_headers = additional_headers or {}
        self.additional_query_params: dict[str, str] = (
            _one(
                "additional_query_params",
                additional_query_params,
                "additional_query_parameters",
                additional_query_parameters,
            )
            or {}
        )
        self.additional_body_params: dict[str, Any] = (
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

    timeout: Optional[float]
    max_retries: Optional[int]
    additional_headers: Optional[dict[str, str]]
    additional_query_params: Optional[dict[str, str]]
    additional_body_params: Optional[dict[str, Any]]
    timeout_in_seconds: Optional[float]
    additional_query_parameters: Optional[dict[str, Any]]
    additional_body_parameters: Optional[dict[str, Any]]


_NAMES = frozenset(RequestOptionsDict.__annotations__)

RequestOptionsLike = Union[RequestOptions, RequestOptionsDict, Mapping[str, Any]]
"""What a ``request_options`` argument takes: a ``RequestOptions``, or a dict
with our names or the ElevenLabs names. ``RequestOptionsDict`` lists the keys
for autocomplete; any mapping, such as a dict stored in a variable or one
typed with the ElevenLabs ``RequestOptions``, is accepted too."""


def _one(name: str, value: Any, alias: str, alias_value: Any) -> Any:
    """The value of an option given under one of its two names, or None. An
    explicit None counts as given."""
    if value is not OMIT and alias_value is not OMIT:
        raise ValueError(
            f"request_options has both {name} and {alias}, which are the same "
            f"option: give only one"
        )
    if value is not OMIT:
        return value
    return None if alias_value is OMIT else alias_value


def as_request_options(
    request_options: Optional[RequestOptionsLike],
) -> Optional[RequestOptions]:
    """``request_options`` as a ``RequestOptions``: a mapping is converted, with
    our names or the ElevenLabs names. Anything else is returned as it is.

    Raises:
        TypeError: For a key of a mapping that is not an option
        ValueError: If both names of one option are given
    """
    if not isinstance(request_options, Mapping):
        # A RequestOptions, None, or an object with the same attributes.
        return cast("Optional[RequestOptions]", request_options)
    for key in request_options:
        if key not in _NAMES:
            raise TypeError(
                f"request_options has no option {key!r}; the options are "
                + ", ".join(sorted(_NAMES))
            )
    return RequestOptions(**request_options)


def option_name(options: Any, option: str) -> str:
    """The name the caller gave ``option`` of ``options`` under: ours or the
    ElevenLabs one."""
    names = getattr(options, "_names", None)
    return names.get(option, option) if isinstance(names, dict) else option
