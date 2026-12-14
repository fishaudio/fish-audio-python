"""Types of ``client.auth``."""

import httpx
from pydantic import Field

from fishaudio.core.models import APIModel

from .shared import _get_response_headers


class EphemeralToken(APIModel):
    """A one-time ``ek-fish-`` token, minted for a browser, mobile or desktop
    client to connect to Fish Audio directly.

    The token is shown masked when the object is printed or logged; the
    ``token`` attribute holds the value to hand to the client.

    Attributes:
        token: The token (``ek-fish-...``). The API returns it once
        token_id: Identifier of the token (``etk_...``), not secret
        expires_at: When the token can no longer be redeemed (UTC, ISO 8601)
        expires_in: Seconds from minting until ``expires_at``
        scopes: The scopes the token carries
        single_use: Whether the token is used up by its first request or connection
        max_session_duration_seconds: How long a WebSocket session on the token can last
    """

    token: str = Field(repr=False)
    token_id: str
    expires_at: str
    expires_in: int
    scopes: list[str]
    single_use: bool
    max_session_duration_seconds: int

    @property
    def headers(self) -> httpx.Headers:
        """Headers of the HTTP response.

        Empty on a model that was created without a response.
        """
        return _get_response_headers(self)
