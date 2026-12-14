"""Integration test for minting a one-time token.

Minting needs a Scoped API key with ``tokens:mint`` and ``stt:write``, in
``FISH_MINT_API_KEY``; a Classic key, such as the usual ``FISH_API_KEY``,
is refused with 403. Without it the test is skipped.
"""

import os

import pytest

from fishaudio import FishAudio
from fishaudio.types import EphemeralToken


@pytest.fixture
def mint_client():
    key = os.getenv("FISH_MINT_API_KEY")
    if not key:
        pytest.skip("No Scoped key with tokens:mint (set FISH_MINT_API_KEY)")
    with FishAudio(api_key=key) as client:
        yield client


def test_mint_a_token(mint_client):
    minted = mint_client.auth.tokens.create(scopes=["stt:write"], ttl_seconds=30)

    assert isinstance(minted, EphemeralToken)
    # Booleans first: a failed assert shows its operands, here the token.
    looks_right = minted.token.startswith("ek-fish-")
    assert looks_right, "the token does not start with ek-fish-"
    assert minted.token_id
    assert minted.expires_in == 30
    assert minted.scopes == ["stt:write"]
    assert minted.single_use is True
    assert minted.max_session_duration_seconds == 3600
    hidden = minted.token not in repr(minted)
    assert hidden, "repr shows the token"
