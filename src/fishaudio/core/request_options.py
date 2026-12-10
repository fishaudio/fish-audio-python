"""Request-level options for API calls."""

from typing import Any, Optional

import httpx


class RequestOptions:
    """
    Options that can be provided on a per-request basis to override client defaults.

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
        additional_query_params: Additional query parameters to include
        additional_body_params: Additional top-level fields of the JSON or form
            body, such as one this version of the SDK does not have yet
    """

    def __init__(
        self,
        *,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
        additional_headers: Optional[dict[str, str]] = None,
        additional_query_params: Optional[dict[str, str]] = None,
        additional_body_params: Optional[dict[str, Any]] = None,
    ):
        self.timeout = timeout
        self.max_retries = max_retries
        self.additional_headers = additional_headers or {}
        self.additional_query_params = additional_query_params or {}
        self.additional_body_params = additional_body_params or {}

    def get_timeout(self) -> Optional[httpx.Timeout]:
        """Convert timeout to httpx.Timeout if set."""
        if self.timeout is not None:
            return httpx.Timeout(self.timeout)
        return None
