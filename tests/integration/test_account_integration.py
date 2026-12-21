"""Integration tests for Account functionality."""

from decimal import Decimal

import pydantic
import pytest

from fishaudio.exceptions import APIError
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
        usage = client.account.get_billing_usage(
            from_="2026-12-10", to="2026-12-16", group_by="product"
        )

        assert isinstance(usage, BillingUsage)
        assert (usage.from_, usage.to) == ("2026-12-10", "2026-12-16")
        assert usage.currency == "USD"
        assert usage.days[0].date == "2026-12-10"
        assert len(usage.days) == 7
        for day in usage.days:
            for item in day.items:
                assert item.sku is None
                assert isinstance(item.cost_usd, Decimal)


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
