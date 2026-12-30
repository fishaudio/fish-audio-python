"""When a request that failed is sent again."""

import random
from typing import Literal, Optional

from fishaudio.exceptions import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    FishAudioError,
)

Retry = Literal["never", "read", "idempotency"]
"""How an operation may be resent.

- ``never``: sent once.
- ``read``: resent when the connection fails and on 408, 429 and 5xx.
- ``idempotency``: as ``read``, with one ``Idempotency-Key`` on every attempt,
  and also while the API still works on the first attempt (409).
"""

DEFAULT_MAX_RETRIES = 2

MAX_RETRY_AFTER = 60.0
"""The longest ``Retry-After`` the SDK waits for, in seconds. A longer one is
left to the caller, who gets it as ``error.retry_after``."""


def retry_delay(error: FishAudioError, retry: Retry, resent: int) -> Optional[float]:
    """Seconds to wait before sending the request again, or None to raise
    ``error``. ``resent`` is how often it was sent again already."""
    if not _may_resend(error, retry):
        return None
    if isinstance(error, APIError) and error.retry_after is not None:
        return error.retry_after if error.retry_after <= MAX_RETRY_AFTER else None
    # The delay reaches 8 seconds after four doublings. Cap the exponent
    # before converting a potentially huge integer to a float.
    delay = 0.5 * 2 ** min(resent, 4)
    return delay * random.uniform(0.75, 1)


def _may_resend(error: FishAudioError, retry: Retry) -> bool:
    if retry == "never":
        return False
    if isinstance(error, APIError):
        if error.status == 409:
            # The other 409s and the 422 for a reused key are final.
            return retry == "idempotency" and error.reason == "idempotency_key_conflict"
        return error.status in (408, 429) or error.status >= 500
    return isinstance(error, APIConnectionError) and not isinstance(
        error, APITimeoutError
    )
