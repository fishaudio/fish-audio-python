"""Tests for client.account.get_billing_usage()."""

import asyncio
from decimal import Decimal
from typing import Any

import httpx
import pytest

from fishaudio import AsyncFishAudio, FishAudio, PermissionError, ServerError
from fishaudio.core import RequestOptions
from fishaudio.types import BillingUsage

# The shape of a live response (2026-12-20): a ledger day, a legacy day with
# no funding breakdown, an unavailable day, and a product roll-up item.
REPORT: dict[str, Any] = {
    "schema_version": "1",
    "team_id": "team_1",
    "from": "2026-12-14",
    "to": "2026-12-16",
    "timezone": "UTC",
    "invoice_timezone": "UTC",
    "currency": "USD",
    "amount_unit": "dollars",
    "pricing_basis": {
        "discounts": "after_discounts",
        "credits": "broken_out",
        "invoice_authoritative": True,
        "description": "cost_usd is metered usage valued at your effective rates.",
    },
    "as_of": "2026-12-16T23:10:00Z",
    "summary": {
        "cost_usd": "12.038940266667",
        "covered_by_credits_usd": None,
        "paid_from_balance_usd": None,
        "overage_usd": None,
        "net_of_credits_usd": None,
    },
    "days": [
        {
            "date": "2026-12-14",
            "available": False,
            "source": None,
            "is_partial": False,
            "last_changed_at": None,
            "cost_usd": None,
            "covered_by_credits_usd": None,
            "paid_from_balance_usd": None,
            "overage_usd": None,
            "net_of_credits_usd": None,
            "items": [],
        },
        {
            "date": "2026-12-15",
            "available": True,
            "source": "legacy_stats",
            "is_partial": False,
            "last_changed_at": "2026-12-16T00:31:04Z",
            "cost_usd": "0.0144",
            "covered_by_credits_usd": None,
            "paid_from_balance_usd": None,
            "overage_usd": None,
            "net_of_credits_usd": None,
            "items": [
                {
                    "product": "asr",
                    "model": "transcribe-1",
                    "category": None,
                    "sku": "asr:transcribe-1",
                    "unit": "seconds",
                    "pricing": "metered",
                    "quantity": "144",
                    "cost_usd": "0.0144",
                    "covered_by_credits_usd": None,
                    "paid_from_balance_usd": None,
                    "overage_usd": None,
                    "net_of_credits_usd": None,
                }
            ],
        },
        {
            "date": "2026-12-16",
            "available": True,
            "source": "ledger",
            "is_partial": True,
            "last_changed_at": "2026-12-16T23:10:00Z",
            "cost_usd": "12.024540266667",
            "covered_by_credits_usd": "0.58822475",
            "paid_from_balance_usd": "11.436315516667",
            "overage_usd": "0",
            "net_of_credits_usd": "11.436315516667",
            "items": [
                {
                    "product": "tts",
                    "model": None,
                    "category": None,
                    "sku": None,
                    "unit": "bytes",
                    "pricing": "included_free",
                    "quantity": "1518",
                    "cost_usd": "0",
                    "covered_by_credits_usd": "0",
                    "paid_from_balance_usd": "0",
                    "overage_usd": "0",
                    "net_of_credits_usd": "0",
                },
                {
                    "product": "tts",
                    "model": None,
                    "category": None,
                    "sku": None,
                    "unit": "bytes",
                    "pricing": "metered",
                    "quantity": "80166935.123456789012345678",
                    "cost_usd": "12.024540266667",
                    "covered_by_credits_usd": "0.58822475",
                    "paid_from_balance_usd": "11.436315516667",
                    "overage_usd": "0",
                    "net_of_credits_usd": "11.436315516667",
                },
            ],
        },
    ],
}


def _call(is_async: bool, body: Any, **params: Any) -> tuple[Any, httpx.Request]:
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, json=body)

    transport = httpx.MockTransport(handler)
    if is_async:

        async def run() -> Any:
            async with AsyncFishAudio(
                api_key="sk-fish-test",
                httpx_client=httpx.AsyncClient(
                    base_url="https://api.example", transport=transport
                ),
            ) as client:
                return await client.account.get_billing_usage(**params)

        return asyncio.run(run()), sent[0]
    with FishAudio(
        api_key="sk-fish-test",
        httpx_client=httpx.Client(base_url="https://api.example", transport=transport),
    ) as client:
        return client.account.get_billing_usage(**params), sent[0]


@pytest.mark.parametrize("is_async", [False, True])
def test_sends_no_query_by_default(is_async: bool) -> None:
    _, request = _call(is_async, REPORT)
    assert request.method == "GET"
    assert request.url.path == "/v1/billing/usage"
    assert request.url.query == b""


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize(
    "params, query",
    [
        (
            {"group_by": "sku", "include_empty_days": True},
            {"group_by": "sku", "include_empty_days": "true"},
        ),
        ({"include_empty_days": False}, {"include_empty_days": "false"}),
        ({"product": "asr"}, {"product": "asr"}),
        ({"model": "transcribe-2"}, {"model": "transcribe-2"}),
        ({"from_": "2026-11-02"}, {"from": "2026-11-02"}),
        ({"to": "2026-11-03"}, {"to": "2026-11-03"}),
        ({"group_by": "product"}, {"group_by": "product"}),
        ({"include_empty_days": True}, {"include_empty_days": "true"}),
        ({"team_id": "team_1"}, {"team_id": "team_1"}),
    ],
)
def test_sends_each_filter_alone(
    is_async: bool, params: dict[str, Any], query: dict[str, str]
) -> None:
    _, request = _call(is_async, REPORT, **params)
    # multi_items, so a parameter sent twice fails too.
    assert sorted(request.url.params.multi_items()) == sorted(query.items())


@pytest.mark.parametrize("is_async", [False, True])
def test_returns_every_field_as_the_api_sent_it(is_async: bool) -> None:
    usage, _ = _call(is_async, REPORT)
    # Decimals serialize back to the same strings, so nothing was rounded,
    # renamed or dropped.
    assert usage.model_dump(mode="json", by_alias=True) == REPORT


@pytest.mark.parametrize("is_async", [False, True])
def test_keeps_values_this_version_does_not_know(is_async: bool) -> None:
    ledger = REPORT["days"][2]
    future = {
        **REPORT,
        "days": [
            {
                **ledger,
                "source": "future_source",
                "items": [{**ledger["items"][1], "pricing": "future_pricing"}],
            }
        ],
    }
    usage, _ = _call(is_async, future)
    assert usage.days[0].source == "future_source"
    assert usage.days[0].items[0].pricing == "future_pricing"


@pytest.mark.parametrize("is_async", [False, True])
def test_a_key_without_billing_read_raises_permission_error(is_async: bool) -> None:
    error, sent = _replies(
        is_async,
        [
            httpx.Response(
                403,
                json={
                    "code": "api_key_scope_forbidden",
                    "required_scope": "billing:read",
                    "message": "This API key is missing required scope: billing:read.",
                },
            )
        ],
    )
    assert isinstance(error, PermissionError)
    assert error.status == 403
    assert error.reason == "api_key_scope_forbidden"
    assert len(sent) == 1


@pytest.mark.parametrize("is_async", [False, True])
def test_sends_every_parameter_by_its_wire_name(is_async: bool) -> None:
    _, request = _call(
        is_async,
        REPORT,
        from_="2026-12-01",
        to="2026-12-16",
        group_by="product",
        product="tts,asr",
        model="s3-pro,s2-pro",
        include_empty_days=False,
        team_id="team_1",
    )
    assert dict(request.url.params) == {
        "from": "2026-12-01",
        "to": "2026-12-16",
        "group_by": "product",
        "product": "tts,asr",
        "model": "s3-pro,s2-pro",
        "include_empty_days": "false",
        "team_id": "team_1",
    }


# Every value differs from its default; funding totals are nonzero and
# finer than a float; one item has no unit or quantity (mixed units).
OTHER_REPORT: dict[str, Any] = {
    "schema_version": "2",
    "team_id": "team_2",
    "from": "2026-12-16",
    "to": "2026-12-16",
    "timezone": "Etc/UTC",
    "invoice_timezone": "Asia/Tokyo",
    "currency": "EUR",
    "amount_unit": "cents",
    "pricing_basis": {
        "discounts": "before_discounts",
        "credits": "netted",
        "invoice_authoritative": False,
        "description": "e",
    },
    "as_of": "2026-12-16T23:10:00.123456789Z",
    "summary": {
        "cost_usd": "123456.789012345678000003",
        "covered_by_credits_usd": "1.000000000000000001",
        "paid_from_balance_usd": "123455.539012345678000001",
        "overage_usd": "0.250000000000000001",
        "net_of_credits_usd": "123455.789012345678000002",
    },
    "days": [
        {
            "date": "2026-12-16",
            "available": True,
            "source": "ledger",
            "is_partial": False,
            "last_changed_at": "2026-12-16T23:00:00.123456789Z",
            "cost_usd": "123456.789012345678000003",
            "covered_by_credits_usd": "1.000000000000000001",
            "paid_from_balance_usd": "123455.539012345678000001",
            "overage_usd": "0.250000000000000001",
            "net_of_credits_usd": "123455.789012345678000002",
            "items": [
                {
                    "product": "tts",
                    "model": "s3-pro",
                    "category": "voice",
                    "sku": "tts:s3-pro",
                    "unit": "characters",
                    "pricing": "deferred_to_invoice",
                    "quantity": "1200",
                    "cost_usd": "0",
                    "covered_by_credits_usd": "0",
                    "paid_from_balance_usd": "0",
                    "overage_usd": "0",
                    "net_of_credits_usd": "0",
                },
                {
                    "product": "agent",
                    "model": "agent-1",
                    "category": None,
                    "sku": "agent:agent-1",
                    "unit": None,
                    "pricing": "metered",
                    "quantity": None,
                    "cost_usd": "123456.789012345678000003",
                    "covered_by_credits_usd": "1.000000000000000001",
                    "paid_from_balance_usd": "123455.539012345678000001",
                    "overage_usd": "0.250000000000000001",
                    "net_of_credits_usd": "123455.789012345678000002",
                },
            ],
        }
    ],
}


@pytest.mark.parametrize("is_async", [False, True])
def test_values_that_differ_from_defaults_arrive_exact(is_async: bool) -> None:
    usage, _ = _call(is_async, OTHER_REPORT)
    assert usage.model_dump(mode="json", by_alias=True) == OTHER_REPORT
    assert usage.invoice_timezone == "Asia/Tokyo"
    assert usage.summary.cost_usd == Decimal("123456.789012345678000003")
    assert usage.summary.covered_by_credits_usd == Decimal("1.000000000000000001")
    assert usage.summary.paid_from_balance_usd == Decimal("123455.539012345678000001")
    assert usage.summary.overage_usd == Decimal("0.250000000000000001")
    assert usage.summary.net_of_credits_usd == Decimal("123455.789012345678000002")
    deferred, mixed = usage.days[0].items
    assert deferred.category == "voice"
    assert deferred.cost_usd == Decimal(0) and deferred.quantity == Decimal(1200)
    assert mixed.unit is None and mixed.quantity is None


@pytest.mark.parametrize("is_async", [False, True])
def test_nested_fields_the_api_may_leave_out_are_none(is_async: bool) -> None:
    sparse = {
        **OTHER_REPORT,
        "pricing_basis": {},
        "days": [
            {"date": "2026-12-16", "available": False, "is_partial": False},
            {
                "date": "2026-12-17",
                "available": True,
                "is_partial": True,
                "items": [{"product": "tts", "pricing": "metered", "cost_usd": "1"}],
            },
        ],
    }
    usage, _ = _call(is_async, sparse)
    assert usage.pricing_basis is not None
    assert usage.pricing_basis.model_dump() == {
        "discounts": "after_discounts",
        "credits": "broken_out",
        "invoice_authoritative": True,
        "description": None,
    }
    empty, partial = usage.days
    assert empty.items == []
    funding = [
        "cost_usd",
        "covered_by_credits_usd",
        "paid_from_balance_usd",
        "overage_usd",
        "net_of_credits_usd",
    ]
    day_left_out = ["source", "last_changed_at", *funding]
    assert empty.model_dump(include=set(day_left_out)) == dict.fromkeys(day_left_out)
    item = partial.items[0]
    item_left_out = ["model", "category", "sku", "unit", "quantity", *funding[1:]]
    assert item.model_dump(include=set(item_left_out)) == dict.fromkeys(item_left_out)


@pytest.mark.parametrize("is_async", [False, True])
def test_parses_amounts_as_exact_decimals_and_keeps_nulls(is_async: bool) -> None:
    usage, _ = _call(is_async, REPORT)
    assert isinstance(usage, BillingUsage)
    assert usage.from_ == "2026-12-14"
    assert usage.to == "2026-12-16"
    assert usage.pricing_basis is not None
    assert usage.pricing_basis.invoice_authoritative is True
    assert usage.summary.cost_usd == Decimal("12.038940266667")
    assert usage.summary.covered_by_credits_usd is None

    unavailable, legacy, ledger = usage.days
    assert unavailable.available is False
    assert unavailable.cost_usd is None
    assert unavailable.source is None
    assert unavailable.items == []

    assert legacy.source == "legacy_stats"
    assert legacy.cost_usd == Decimal("0.0144")
    assert legacy.paid_from_balance_usd is None
    assert legacy.items[0].sku == "asr:transcribe-1"
    assert legacy.items[0].quantity == Decimal(144)
    assert legacy.items[0].overage_usd is None

    assert ledger.is_partial is True
    assert ledger.net_of_credits_usd == Decimal("11.436315516667")
    rolled_up = ledger.items[0]
    assert rolled_up.pricing == "included_free"
    assert rolled_up.model is None
    assert rolled_up.sku is None
    assert rolled_up.cost_usd == Decimal(0)
    assert sum(item.cost_usd for item in ledger.items) == ledger.cost_usd


@pytest.mark.parametrize("is_async", [False, True])
def test_fields_the_api_may_leave_out_have_defaults(is_async: bool) -> None:
    usage, _ = _call(
        is_async,
        {
            "team_id": "team_1",
            "from": "2026-12-16",
            "to": "2026-12-16",
            "as_of": "2026-12-16T23:10:00Z",
            "summary": {
                "cost_usd": None,
                "covered_by_credits_usd": None,
                "paid_from_balance_usd": None,
                "overage_usd": None,
                "net_of_credits_usd": None,
            },
        },
    )
    assert usage.days == []
    assert (usage.schema_version, usage.invoice_timezone) == ("1", "UTC")
    assert usage.pricing_basis is None
    assert usage.summary.model_dump() == dict.fromkeys(
        [
            "cost_usd",
            "covered_by_credits_usd",
            "paid_from_balance_usd",
            "overage_usd",
            "net_of_credits_usd",
        ]
    )
    assert (usage.currency, usage.amount_unit, usage.timezone) == (
        "USD",
        "dollars",
        "UTC",
    )


def _replies(
    is_async: bool, replies: list[httpx.Response], **params: Any
) -> tuple[Any, list[httpx.Request]]:
    """Answer with ``replies`` in turn; return the result or the error raised."""
    sent: list[httpx.Request] = []
    queue = list(replies)

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        reply = queue.pop(0)
        return httpx.Response(
            reply.status_code, headers=reply.headers, content=reply.content
        )

    transport = httpx.MockTransport(handler)

    async def run_async() -> Any:
        async with AsyncFishAudio(
            api_key="sk-fish-test",
            httpx_client=httpx.AsyncClient(
                base_url="https://api.example", transport=transport
            ),
        ) as client:
            return await client.account.get_billing_usage(**params)

    def run_sync() -> Any:
        with FishAudio(
            api_key="sk-fish-test",
            httpx_client=httpx.Client(
                base_url="https://api.example", transport=transport
            ),
        ) as client:
            return client.account.get_billing_usage(**params)

    try:
        result = asyncio.run(run_async()) if is_async else run_sync()
    except Exception as error:  # noqa: BLE001 - the test looks at it
        result = error
    return result, sent


AGAIN = {"Retry-After": "0"}


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("status", [408, 429, 500, 503])
def test_is_sent_again_after_a_retryable_status(is_async: bool, status: int) -> None:
    usage, sent = _replies(
        is_async,
        [httpx.Response(status, headers=AGAIN), httpx.Response(200, json=REPORT)],
    )
    assert isinstance(usage, BillingUsage)
    assert len(sent) == 2


@pytest.mark.parametrize("is_async", [False, True])
def test_max_retries_limits_the_resends(is_async: bool) -> None:
    error, sent = _replies(
        is_async,
        [httpx.Response(503, headers=AGAIN)] * 3,
    )
    assert isinstance(error, ServerError)
    assert len(sent) == 3  # two resends by default

    error, sent = _replies(
        is_async,
        [httpx.Response(503, headers=AGAIN)],
        request_options=RequestOptions(max_retries=0),
    )
    assert isinstance(error, ServerError)
    assert len(sent) == 1
