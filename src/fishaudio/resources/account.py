"""Account namespace client for billing and credits."""

from typing import Optional

from fishaudio.core import (
    OMIT,
    AsyncClientWrapper,
    ClientWrapper,
    RequestOptionsLike,
)
from fishaudio.core.models import json_object
from fishaudio.types import BillingUsage, BillingUsageGroupBy, Credits, Package


class AccountClient:
    """Synchronous account operations."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def get_credits(
        self,
        *,
        check_free_credit: Optional[bool] = OMIT,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> Credits:
        """
        Get API credit balance.

        Sent again after a lost connection, 408, 429 or 5xx, at most
        ``request_options.max_retries`` times (2 by default).

        Args:
            check_free_credit: Whether to check free credit availability
            request_options: Request-level overrides

        Returns:
            Credits information

        Example:
            ```python
            from fishaudio import FishAudio

            client = FishAudio(api_key="...")
            credits = client.account.get_credits()
            print(f"Available credits: {float(credits.credit)}")

            # Check free credit availability
            credits = client.account.get_credits(check_free_credit=True)
            if credits.has_free_credit:
                print("Free credits available!")
            ```
        """
        params = {}
        if check_free_credit is not OMIT:
            # None is sent as an empty value, as before the move.
            params["check_free_credit"] = (
                "" if check_free_credit is None else check_free_credit
            )

        response = self._client.send(
            "GET",
            "/wallet/self/api-credit",
            query=params,
            retry="read",
            request_options=request_options,
        )
        return Credits.model_validate(json_object(response))

    def get_package(
        self,
        *,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> Package:
        """
        Get package information.

        Sent again after a lost connection, 408, 429 or 5xx, at most
        ``request_options.max_retries`` times (2 by default).

        Args:
            request_options: Request-level overrides

        Returns:
            Package information

        Example:
            ```python
            from fishaudio import FishAudio

            client = FishAudio(api_key="...")
            package = client.account.get_package()
            print(f"Balance: {package.balance}/{package.total}")
            ```
        """
        response = self._client.send(
            "GET",
            "/wallet/self/package",
            retry="read",
            request_options=request_options,
        )
        return Package.model_validate(json_object(response))

    def get_billing_usage(
        self,
        *,
        from_: str = OMIT,
        to: str = OMIT,
        group_by: BillingUsageGroupBy = OMIT,
        product: str = OMIT,
        model: str = OMIT,
        include_empty_days: bool = OMIT,
        team_id: str = OMIT,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> BillingUsage:
        """
        Get daily billing usage and cost of the whole team, across all API
        keys.

        Needs a key with the ``billing:read`` scope, or a Classic key of a team
        owner, admin or billing member. Days are UTC; amounts are exact
        ``Decimal`` values in USD dollars. Past days can be restated: re-read
        the trailing 7 days and compare ``last_changed_at``.

        Sent again after a lost connection, 408, 429 or 5xx, at most
        ``request_options.max_retries`` times (2 by default).

        Args:
            from_: First UTC date, ``YYYY-MM-DD`` (``from`` on the wire). The
                API's default is 29 days before ``to``
            to: Last UTC date, ``YYYY-MM-DD``. The API's default is today.
                At most 90 days in all, and 730 days back
            group_by: ``sku`` (the API's default) or ``product``
            product: Comma-separated product filter, such as ``tts,asr``
            model: Comma-separated model filter, such as ``s3-pro,s2-pro``
            include_empty_days: Whether a day with no usage is returned as a
                zero-cost day. The API's default is ``True``
            team_id: Optional team assertion. An API key always reads its own
                team; passing a different ``team_id`` returns
                ``403 team_mismatch``
            request_options: Request-level overrides

        Returns:
            The usage report

        Example:
            ```python
            from fishaudio import FishAudio

            client = FishAudio(api_key="...")  # a key with billing:read
            usage = client.account.get_billing_usage()  # 30 UTC days up to today
            if usage.summary.cost_usd is not None:
                print(f"Total: ${usage.summary.cost_usd}")
            for day in usage.days:
                print(day.date, day.cost_usd, len(day.items))
            ```
        """
        response = self._client.send(
            "GET",
            "/v1/billing/usage",
            query={
                "from": from_,
                "to": to,
                "group_by": group_by,
                "product": product,
                "model": model,
                "include_empty_days": include_empty_days,
                "team_id": team_id,
            },
            retry="read",
            request_options=request_options,
        )
        return BillingUsage.model_validate(json_object(response))


class AsyncAccountClient:
    """Asynchronous account operations."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    async def get_credits(
        self,
        *,
        check_free_credit: Optional[bool] = OMIT,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> Credits:
        """
        Get API credit balance (async).

        Sent again after a lost connection, 408, 429 or 5xx, at most
        ``request_options.max_retries`` times (2 by default).

        Args:
            check_free_credit: Whether to check free credit availability
            request_options: Request-level overrides

        Returns:
            Credits information

        Example:
            ```python
            from fishaudio import AsyncFishAudio

            client = AsyncFishAudio(api_key="...")
            credits = await client.account.get_credits()
            print(f"Available credits: {float(credits.credit)}")

            # Check free credit availability
            credits = await client.account.get_credits(check_free_credit=True)
            if credits.has_free_credit:
                print("Free credits available!")
            ```
        """
        params = {}
        if check_free_credit is not OMIT:
            # None is sent as an empty value, as before the move.
            params["check_free_credit"] = (
                "" if check_free_credit is None else check_free_credit
            )

        response = await self._client.send(
            "GET",
            "/wallet/self/api-credit",
            query=params,
            retry="read",
            request_options=request_options,
        )
        return Credits.model_validate(json_object(response))

    async def get_package(
        self,
        *,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> Package:
        """
        Get package information (async).

        Sent again after a lost connection, 408, 429 or 5xx, at most
        ``request_options.max_retries`` times (2 by default).

        Args:
            request_options: Request-level overrides

        Returns:
            Package information

        Example:
            ```python
            from fishaudio import AsyncFishAudio

            client = AsyncFishAudio(api_key="...")
            package = await client.account.get_package()
            print(f"Balance: {package.balance}/{package.total}")
            ```
        """
        response = await self._client.send(
            "GET",
            "/wallet/self/package",
            retry="read",
            request_options=request_options,
        )
        return Package.model_validate(json_object(response))

    async def get_billing_usage(
        self,
        *,
        from_: str = OMIT,
        to: str = OMIT,
        group_by: BillingUsageGroupBy = OMIT,
        product: str = OMIT,
        model: str = OMIT,
        include_empty_days: bool = OMIT,
        team_id: str = OMIT,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> BillingUsage:
        """
        Get daily billing usage and cost of the whole team, across all API
        keys (async).

        Needs a key with the ``billing:read`` scope, or a Classic key of a team
        owner, admin or billing member. Days are UTC; amounts are exact
        ``Decimal`` values in USD dollars. Past days can be restated: re-read
        the trailing 7 days and compare ``last_changed_at``.

        Sent again after a lost connection, 408, 429 or 5xx, at most
        ``request_options.max_retries`` times (2 by default).

        Args:
            from_: First UTC date, ``YYYY-MM-DD`` (``from`` on the wire). The
                API's default is 29 days before ``to``
            to: Last UTC date, ``YYYY-MM-DD``. The API's default is today.
                At most 90 days in all, and 730 days back
            group_by: ``sku`` (the API's default) or ``product``
            product: Comma-separated product filter, such as ``tts,asr``
            model: Comma-separated model filter, such as ``s3-pro,s2-pro``
            include_empty_days: Whether a day with no usage is returned as a
                zero-cost day. The API's default is ``True``
            team_id: Optional team assertion. An API key always reads its own
                team; passing a different ``team_id`` returns
                ``403 team_mismatch``
            request_options: Request-level overrides

        Returns:
            The usage report

        Example:
            ```python
            from fishaudio import AsyncFishAudio

            client = AsyncFishAudio(api_key="...")  # a key with billing:read
            usage = await client.account.get_billing_usage()  # 30 UTC days up to today
            if usage.summary.cost_usd is not None:
                print(f"Total: ${usage.summary.cost_usd}")
            for day in usage.days:
                print(day.date, day.cost_usd, len(day.items))
            ```
        """
        response = await self._client.send(
            "GET",
            "/v1/billing/usage",
            query={
                "from": from_,
                "to": to,
                "group_by": group_by,
                "product": product,
                "model": model,
                "include_empty_days": include_empty_days,
                "team_id": team_id,
            },
            retry="read",
            request_options=request_options,
        )
        return BillingUsage.model_validate(json_object(response))
