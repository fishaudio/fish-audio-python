"""Account-related types (credits, packages, billing usage)."""

import decimal
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class Credits(BaseModel):
    """User's API credit balance.

    Attributes:
        id: Unique credits record identifier
        user_id: User identifier
        credit: Current credit balance (decimal for precise accounting)
        created_at: Timestamp when the credits record was created
        updated_at: Timestamp when the credits were last updated
        has_phone_sha256: Whether the user has a verified phone number. Optional
        has_free_credit: Whether the user has received free credits. Optional
    """

    model_config = ConfigDict(populate_by_name=True)

    id: str = Field(alias="_id")
    user_id: str
    credit: decimal.Decimal
    created_at: str
    updated_at: str
    has_phone_sha256: Optional[bool] = None
    has_free_credit: Optional[bool] = None


class Package(BaseModel):
    """User's prepaid package information.

    Attributes:
        id: Unique package identifier
        user_id: User identifier
        type: Package type identifier
        total: Total units in the package
        balance: Remaining units in the package
        created_at: Timestamp when the package was purchased
        updated_at: Timestamp when the package was last updated
        finished_at: Timestamp when the package was fully consumed. None if still active
    """

    model_config = ConfigDict(populate_by_name=True)

    id: str = Field(alias="_id")
    user_id: str
    type: str
    total: int
    balance: int
    created_at: str
    updated_at: str
    finished_at: Optional[str] = None


# Breakdown of each day of a billing usage report.
BillingUsageGroupBy = Literal["sku", "product"]


class BillingUsagePricingBasis(BaseModel):
    """How the amounts of a billing usage report are valued.

    Attributes:
        discounts: ``after_discounts``: amounts are after refunds and rate discounts
        credits: ``broken_out``: credit packages are shown in their own fields
        invoice_authoritative: Always ``True``: the invoice is authoritative
        description: The rules above in words. None when the API leaves
            it out (the schema's default text is not copied)
    """

    discounts: str = "after_discounts"
    credits: str = "broken_out"
    invoice_authoritative: bool = True
    description: Optional[str] = None


class BillingUsageSummary(BaseModel):
    """Totals of a billing usage report, in USD dollars.

    A field is ``None`` when no requested day has data; the four funding
    fields are also ``None`` when an available day in the range has no funding
    breakdown (``source="legacy_stats"``).

    Attributes:
        cost_usd: Metered usage cost after discounts, before credits or balance
        covered_by_credits_usd: Part of ``cost_usd`` covered by credit packages
        paid_from_balance_usd: Part of ``cost_usd`` debited from prepaid balance
        overage_usd: Usage beyond credit packages and prepaid balance
        net_of_credits_usd: ``paid_from_balance_usd + overage_usd``
    """

    cost_usd: Optional[decimal.Decimal]
    covered_by_credits_usd: Optional[decimal.Decimal]
    paid_from_balance_usd: Optional[decimal.Decimal]
    overage_usd: Optional[decimal.Decimal]
    net_of_credits_usd: Optional[decimal.Decimal]


class BillingUsageItem(BaseModel):
    """One product, model or SKU of one day of billing usage.

    Attributes:
        product: Product, such as ``tts`` or ``asr``
        model: Canonical model, such as ``s3-pro``. None with ``group_by="product"``
        category: Optional category. None when the SKU has none
        sku: SKU, such as ``tts:s3-pro``. None with ``group_by="product"``
        unit: Unit of ``quantity``, such as ``bytes`` or ``seconds``. Optional
        pricing: ``metered``, ``included_free`` or ``deferred_to_invoice``
        quantity: Refund-adjusted quantity in ``unit``, exact. None when
            unavailable or mixed across units
        cost_usd: Metered usage cost in USD dollars
        covered_by_credits_usd: Part covered by credit packages. Optional
        paid_from_balance_usd: Part debited from prepaid balance. Optional
        overage_usd: Usage beyond credits and balance. Optional
        net_of_credits_usd: ``paid_from_balance_usd + overage_usd``. Optional
    """

    product: str
    model: Optional[str] = None
    category: Optional[str] = None
    sku: Optional[str] = None
    unit: Optional[str] = None
    pricing: str
    quantity: Optional[decimal.Decimal] = None
    cost_usd: decimal.Decimal
    covered_by_credits_usd: Optional[decimal.Decimal] = None
    paid_from_balance_usd: Optional[decimal.Decimal] = None
    overage_usd: Optional[decimal.Decimal] = None
    net_of_credits_usd: Optional[decimal.Decimal] = None


class BillingUsageDay(BaseModel):
    """Billing usage of one UTC day.

    Attributes:
        date: UTC date, ``YYYY-MM-DD``
        available: Whether data exists for the day. When ``False`` the amounts are None
        source: ``ledger`` or ``legacy_stats`` (no funding breakdown). Optional
        is_partial: ``True`` only for the current UTC day
        last_changed_at: When the day last changed; compare it to detect restatements. Optional
        cost_usd: Metered usage cost in USD dollars. Optional
        covered_by_credits_usd: Part covered by credit packages. Optional
        paid_from_balance_usd: Part debited from prepaid balance. Optional
        overage_usd: Usage beyond credits and balance. Optional
        net_of_credits_usd: ``paid_from_balance_usd + overage_usd``. Optional
        items: Breakdown by SKU or product. Empty on a day with no usage
    """

    date: str
    available: bool
    source: Optional[str] = None
    is_partial: bool
    last_changed_at: Optional[str] = None
    cost_usd: Optional[decimal.Decimal] = None
    covered_by_credits_usd: Optional[decimal.Decimal] = None
    paid_from_balance_usd: Optional[decimal.Decimal] = None
    overage_usd: Optional[decimal.Decimal] = None
    net_of_credits_usd: Optional[decimal.Decimal] = None
    items: list[BillingUsageItem] = Field(default_factory=list)


class BillingUsage(BaseModel):
    """Daily billing usage of the whole team, across all API keys.

    Amounts are exact decimals in USD dollars. Invoices are authoritative.
    A field the API leaves out gets the schema's default; to keep only the
    fields the API sent, use ``model_dump(mode="json", by_alias=True,
    exclude_unset=True)``.

    Attributes:
        schema_version: Response schema version, ``"1"``
        team_id: Team whose usage is returned
        from_: First UTC date of the report, ``YYYY-MM-DD`` (``from`` on the wire)
        to: Last UTC date of the report, ``YYYY-MM-DD``
        timezone: Day boundary timezone, ``UTC``
        invoice_timezone: Timezone of the team's contract invoices
        currency: ``USD``
        amount_unit: ``dollars``
        pricing_basis: How the amounts are valued. Optional
        as_of: When the report was made, ISO 8601
        summary: Totals over the requested days
        days: One entry per UTC day of the range; with
            ``include_empty_days=False``, days with no usage are left out
    """

    model_config = ConfigDict(populate_by_name=True)

    schema_version: str = "1"
    team_id: str
    from_: str = Field(alias="from")
    to: str
    timezone: str = "UTC"
    invoice_timezone: str = "UTC"
    currency: str = "USD"
    amount_unit: str = "dollars"
    pricing_basis: Optional[BillingUsagePricingBasis] = None
    as_of: str
    summary: BillingUsageSummary
    days: list[BillingUsageDay] = Field(default_factory=list)
