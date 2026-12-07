"""IPGS Gateway Request and Response Schemas."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Currency = Literal["toman", "rial"]
Scenario = Literal[
    "timeout_request",
    "timeout_verify",
    "timeout_inquiry",
    "timeout_refund",
    "timeout_refund_success",
    "corrupt_amount",
    "corrupt_currency",
    "corrupt_merchant",
    "corrupt_mode",
    "corrupt_authority",
    "corrupt_order",
    "server_error",
    "refund_rejected",
]
Identifier = Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[^\s].*$")]
Amount = Annotated[int, Field(strict=True, gt=0, le=1_000_000_000_000)]


class PaymentRequestInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    merchant_id: Identifier
    order_id: Identifier
    order_code: Identifier
    amount: Amount
    currency: Currency
    callback_url: str = Field(..., min_length=1, max_length=512)
    description: str | None = Field(default=None, max_length=255)
    scenario_override: Scenario | None = None


class PaymentRequestResponse(BaseModel):
    code: int = 100
    authority: str
    payment_url: str
    fee: int = 0
    message: str = "Operation was successful."
    expires_at: str | None = None


class PaymentVerifyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    merchant_id: Identifier
    authority: Identifier
    amount: Amount
    currency: Currency


class PaymentVerifyResponse(BaseModel):
    code: int
    is_paid: bool
    ref_id: str | None = None
    amount: int | None = None
    currency: str | None = None
    provider: str = "ipgs"
    merchant_id: str | None = None
    mode: str = "test"
    provider_authority: str | None = None
    order_id: str | None = None
    order_code: str | None = None
    card_pan_masked: str | None = None
    card_hash: str | None = None
    rrn: str | None = None
    is_refunded: bool | None = None
    refund_reference: str | None = None
    refund_amount: int | None = None
    failure_code: str | None = None
    failure_reason: str | None = None
    verified_at: str | None = None


class PaymentInquiryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    merchant_id: Identifier
    authority: Identifier


class PaymentInquiryResponse(BaseModel):
    code: int
    status: str
    ref_id: str | None = None
    amount: int | None = None
    currency: str | None = None
    provider: str = "ipgs"
    merchant_id: str | None = None
    mode: str = "test"
    provider_authority: str | None = None
    order_id: str | None = None
    order_code: str | None = None
    card_pan_masked: str | None = None
    card_hash: str | None = None
    rrn: str | None = None
    is_refunded: bool | None = None
    refund_reference: str | None = None
    refund_amount: int | None = None
    failure_code: str | None = None
    failure_reason: str | None = None


class PaymentRefundInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    merchant_id: Identifier
    authority: Identifier | None = None
    ref_id: Identifier | None = None
    amount: Amount
    reason: str = Field(..., min_length=1, max_length=255)
    idempotency_key: Identifier | None = None


class PaymentRefundResponse(BaseModel):
    code: int
    is_refunded: bool
    refund_reference: str | None = None
    failure_reason: str | None = None


class ScenarioControlInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_name: Scenario
    is_active: bool = True
    target_authority: Identifier | None = None
    params: dict[str, Any] | None = None


class ScenarioStatusResponse(BaseModel):
    active_scenarios: list[str]
    message: str


class MerchantCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=128)
    callback_urls: list[str] = Field(min_length=1, max_length=20)

    @field_validator("callback_urls")
    @classmethod
    def valid_callbacks(cls, values: list[str]) -> list[str]:
        from ipgs.security import callback_identity

        for value in values:
            if len(value) > 512:
                raise ValueError("Callback URL is too long.")
            callback_identity(value)
        return list(dict.fromkeys(values))


class MerchantUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_active: bool
