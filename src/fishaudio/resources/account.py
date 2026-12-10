"""Account namespace client for billing and credits."""

from typing import Optional, Union

from fishaudio.core import (
    OMIT,
    AsyncClientWrapper,
    ClientWrapper,
    RequestOptions,
    RequestOptionsDict,
)
from fishaudio.core.models import json_object
from fishaudio.types import Credits, Package


class AccountClient:
    """Synchronous account operations."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def get_credits(
        self,
        *,
        check_free_credit: Optional[bool] = OMIT,
        request_options: Optional[Union[RequestOptions, RequestOptionsDict]] = None,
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
        request_options: Optional[Union[RequestOptions, RequestOptionsDict]] = None,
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


class AsyncAccountClient:
    """Asynchronous account operations."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    async def get_credits(
        self,
        *,
        check_free_credit: Optional[bool] = OMIT,
        request_options: Optional[Union[RequestOptions, RequestOptionsDict]] = None,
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
        request_options: Optional[Union[RequestOptions, RequestOptionsDict]] = None,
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
