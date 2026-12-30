import pytest

from fishaudio.core.retry import retry_delay
from fishaudio.exceptions import APIConnectionError


@pytest.mark.parametrize(
    ("resent", "delay"),
    [(0, 0.5), (3, 4.0), (4, 8.0), (5, 8.0), (1024, 8.0)],
)
def test_retry_backoff_stops_doubling_at_eight_seconds(
    resent: int, delay: float
) -> None:
    actual = retry_delay(APIConnectionError("offline"), "read", resent)
    assert actual is not None
    assert 0.75 * delay <= actual <= delay
