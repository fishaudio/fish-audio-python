"""Integration tests for Account functionality."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pydantic
import pytest

from fishaudio.exceptions import APIError, PermissionError
from fishaudio.types import BillingUsage, Credits, Package


class TestAccountIntegration:
    """Test Account with real API."""

    def test_get_credits(self, client):
        """Test getting API credits."""
        credits = client.account.get_credits()

        assert isinstance(credits, Credits)
        assert isinstance(credits.credit, Decimal)
        assert credits.user_id
        assert credits.id

    def test_get_package(self, client):
        """Test getting package information."""
        try:
            package = client.account.get_package()
        except (APIError, pydantic.ValidationError):
            # User might not have a package
            pytest.skip("No package available for this account")

        assert isinstance(package, Package)
        assert package.total >= 0
        assert package.balance >= 0
        assert package.user_id

    def test_get_billing_usage(self, client):
        """Test reading the team's billing usage (needs billing:read)."""
        # The last 7 completed UTC days: the API reads at most 730 days back.
        last = datetime.now(timezone.utc).date() - timedelta(days=1)
        first = last - timedelta(days=6)
        usage = client.account.get_billing_usage(
            from_=first.isoformat(), to=last.isoformat(), group_by="product"
        )

        assert isinstance(usage, BillingUsage)
        assert (usage.from_, usage.to) == (first.isoformat(), last.isoformat())
        assert usage.currency == "USD"
        assert usage.days[0].date == first.isoformat()
        assert len(usage.days) == 7
        for day in usage.days:
            for item in day.items:
                assert item.sku is None
                assert isinstance(item.cost_usd, Decimal)

        # team_id asserts the key's own team; another team is refused.
        today = datetime.now(timezone.utc).date().isoformat()
        own = client.account.get_billing_usage(
            from_=today, to=today, team_id=usage.team_id
        )
        assert own.team_id == usage.team_id
        with pytest.raises(PermissionError) as refused:
            client.account.get_billing_usage(
                from_=today, to=today, team_id=usage.team_id + "-other"
            )
        assert refused.value.reason == "team_mismatch"


class TestAsyncAccountIntegration:
    """Test async Account with real API."""

    @pytest.mark.asyncio
    async def test_async_get_credits(self, async_client):
        """Test getting credits async."""
        credits = await async_client.account.get_credits()

        assert isinstance(credits, Credits)
        assert isinstance(credits.credit, Decimal)
        assert credits.user_id

    @pytest.mark.asyncio
    async def test_async_get_package(self, async_client):
        """Test getting package async."""
        try:
            package = await async_client.account.get_package()
        except (APIError, pydantic.ValidationError):
            pytest.skip("No package available for this account")

        assert isinstance(package, Package)
        assert package.total >= 0
        assert package.balance >= 0
