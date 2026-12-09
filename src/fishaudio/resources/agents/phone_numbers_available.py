# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.phone_numbers.available``."""

from typing import Literal, Optional, Union

from fishaudio.core import (
    OMIT,
    APIModel,
    AsyncClientWrapper,
    AsyncPager,
    ClientWrapper,
    Page,
    RequestOptions,
)


class AgentsPhoneNumbersAvailableClient:
    """Synchronous operations of ``client.agents.phone_numbers.available``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        country_code: str = OMIT,
        area_code: str = OMIT,
        number_type: Union[Literal["local", "toll_free"], str] = OMIT,
        provider: Literal["twilio"] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> Page[APIModel]:
        """
        Search the purchasable number inventory. Buy an entry with `POST
        /v1/agent/phone-numbers`; availability is not a reservation, so a listed number
        can still be claimed by someone else first.

        Args:
            country_code: ISO 3166-1 alpha-2 country code; `US` or `CA`.
            area_code: Restrict to one area code, e.g. 415.
            number_type: The managed inventory is US/CA local numbers only;
                `toll_free` currently returns 400.
            provider: Inventory to search. Only the managed `twilio` inventory
                (call-transfer support) is available; the parameter is kept so importing
                your own numbers can extend it later.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/available-phone-numbers",
            items="available_phone_numbers",
            model=APIModel,
            query={
                "country_code": country_code,
                "area_code": area_code,
                "number_type": number_type,
                "provider": provider,
            },
            request_options=request_options,
        )


class AsyncAgentsPhoneNumbersAvailableClient:
    """Asynchronous operations of ``client.agents.phone_numbers.available``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        country_code: str = OMIT,
        area_code: str = OMIT,
        number_type: Union[Literal["local", "toll_free"], str] = OMIT,
        provider: Literal["twilio"] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncPager[APIModel]:
        """
        Search the purchasable number inventory. Buy an entry with `POST
        /v1/agent/phone-numbers`; availability is not a reservation, so a listed number
        can still be claimed by someone else first.

        Args:
            country_code: ISO 3166-1 alpha-2 country code; `US` or `CA`.
            area_code: Restrict to one area code, e.g. 415.
            number_type: The managed inventory is US/CA local numbers only;
                `toll_free` currently returns 400.
            provider: Inventory to search. Only the managed `twilio` inventory
                (call-transfer support) is available; the parameter is kept so importing
                your own numbers can extend it later.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/available-phone-numbers",
            items="available_phone_numbers",
            model=APIModel,
            query={
                "country_code": country_code,
                "area_code": area_code,
                "number_type": number_type,
                "provider": provider,
            },
            request_options=request_options,
        )
