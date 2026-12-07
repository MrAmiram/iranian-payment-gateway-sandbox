"""Shared payment state and deterministic scenario behavior."""

from datetime import timedelta, timezone
from typing import get_args

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ipgs.config import settings
from ipgs.models import IPGSScenarioSetting, IPGSTransaction, utcnow
from ipgs.schemas import Scenario


def expires_at(tx: IPGSTransaction):
    created = tx.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    return created + timedelta(seconds=settings.payment_ttl_seconds)


async def expire_transaction(db: AsyncSession, tx: IPGSTransaction) -> None:
    if tx.status == "initiated" and expires_at(tx) <= utcnow():
        await db.execute(
            update(IPGSTransaction)
            .where(IPGSTransaction.authority == tx.authority, IPGSTransaction.status == "initiated")
            .values(status="expired")
        )
        await db.refresh(tx)


async def scenarios_for(db: AsyncSession, authority: str | None, override: str | None) -> set[str]:
    if override and override not in get_args(Scenario):
        raise HTTPException(400, "Unknown X-IPGS-Scenario value.")
    rows = (await db.scalars(select(IPGSScenarioSetting).where(IPGSScenarioSetting.is_active == 1))).all()
    active = {s.scenario_name for s in rows if s.target_authority is None or s.target_authority == authority}
    if override:
        active.add(override)
    return active


def fail_scenario(active: set[str], operation: str):
    if f"timeout_{operation}" in active:
        raise HTTPException(504, f"Gateway simulated {operation} timeout.")
    if "server_error" in active:
        raise HTTPException(503, "Gateway simulated temporary service error.")


def receipt(tx: IPGSTransaction, active: set[str]) -> dict:
    data = dict(
        ref_id=tx.ref_id,
        amount=tx.amount,
        currency=tx.currency,
        provider="ipgs",
        merchant_id=tx.merchant_id,
        mode="test",
        provider_authority=tx.authority,
        order_id=tx.merchant_order_id,
        order_code=tx.merchant_order_code,
        card_pan_masked=tx.card_pan_masked,
        card_hash=tx.card_hash,
        rrn=tx.rrn,
        is_refunded=bool(tx.is_refunded),
        refund_reference=tx.refund_ref,
        refund_amount=tx.refund_amount,
    )
    if "corrupt_amount" in active:
        data["amount"] += 100_000
    if "corrupt_currency" in active:
        data["currency"] = "rial" if tx.currency == "toman" else "toman"
    if "corrupt_merchant" in active:
        data["merchant_id"] = "attacker-merchant"
    if "corrupt_mode" in active:
        data["mode"] = "live"
    if "corrupt_authority" in active:
        data["provider_authority"] = "FORGED-AUTHORITY"
    if "corrupt_order" in active:
        data.update(order_id="FORGED-ORDER", order_code="FORGED-ORDER")
    return data


FAILURES = {
    "initiated": (-3, "NOT_PAID", "Transaction has not been paid."),
    "declined": (-1, "DECLINED", "Transaction was declined by the bank."),
    "cancelled": (-2, "CANCELLED", "Customer cancelled payment."),
    "expired": (-4, "EXPIRED", "Payment session has expired."),
    "refunded": (-21, "REFUNDED", "Transaction has been refunded."),
}
