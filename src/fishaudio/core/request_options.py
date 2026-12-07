"""Request-level options for API calls."""

from typing import Optional

import httpx


class RequestOptions:
    """
    Options that can be provided on a per-request basis to override client defaults.

    Attributes:
        timeout: Override the client's default timeout (in seconds)
        max_retries: Not used. The SDK does not retry requests, and the client
            has no retry setting, so this value is stored but ignored. To retry,
            catch the error and call again, or pass the client an
            ``httpx_client`` whose transport retries, for example
            ``FishAudio(httpx_client=httpx.Client(base_url="https://api.fish.audio",
            timeout=240.0, transport=httpx.HTTPTransport(retries=3)))``; with
            ``AsyncFishAudio`` use ``httpx.AsyncClient`` and
            ``httpx.AsyncHTTPTransport``. A client you pass in is used as it is,
            so give it the base URL and timeout. httpx retries only failed
            connection attempts, not error responses.
        additional_headers: Additional headers to include in the request
        additional_query_params: Additional query parameters to include
    """

    def __init__(
        self,
        *,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
        additional_headers: Optional[dict[str, str]] = None,
        additional_query_params: Optional[dict[str, str]] = None,
    ):
        self.timeout = timeout
        self.max_retries = max_retries
        self.additional_headers = additional_headers or {}
        self.additional_query_params = additional_query_params or {}

    def get_timeout(self) -> Optional[httpx.Timeout]:
        """Convert timeout to httpx.Timeout if set."""
        if self.timeout is not None:
            return httpx.Timeout(self.timeout)
        return None
