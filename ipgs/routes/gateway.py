"""Authenticated merchant API; checkout callbacks alone never prove payment."""

from __future__ import annotations

import hashlib
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ipgs.config import settings
from ipgs.db import get_ipgs_db
from ipgs.models import IPGSTransaction, PaymentRequestKey, utcnow
from ipgs.payments import FAILURES, expire_transaction, expires_at, fail_scenario, receipt, scenarios_for
from ipgs.schemas import (
    PaymentInquiryInput,
    PaymentInquiryResponse,
    PaymentRefundInput,
    PaymentRefundResponse,
    PaymentRequestInput,
    PaymentRequestResponse,
    PaymentVerifyInput,
    PaymentVerifyResponse,
)
from ipgs.security import MerchantContext, require_merchant, validate_callback_url, verify_merchant_auth

router = APIRouter(prefix="/api/v1/payment", tags=["gateway"])


def request_response(tx: IPGSTransaction) -> PaymentRequestResponse:
    return PaymentRequestResponse(
        authority=tx.authority,
        payment_url=f"{settings.base_url}/checkout/{tx.authority}",
        expires_at=expires_at(tx).isoformat(),
    )


async def owned_transaction(db, context, authority=None, ref_id=None):
    stmt = select(IPGSTransaction).where(IPGSTransaction.merchant_id == context.merchant_id)
    if authority:
        stmt = stmt.where(IPGSTransaction.authority == authority)
    if ref_id:
        stmt = stmt.where(IPGSTransaction.ref_id == ref_id)
    return await db.scalar(stmt)


@router.post("/request", response_model=PaymentRequestResponse)
async def request_payment(
    payload: PaymentRequestInput,
    db: AsyncSession = Depends(get_ipgs_db),
    context: MerchantContext = Depends(verify_merchant_auth),
    x_ipgs_scenario: str | None = Header(default=None),
    idempotency_key: str | None = Header(default=None, min_length=1, max_length=128),
):
    require_merchant(payload.merchant_id, context)
    validate_callback_url(
        payload.callback_url, context.callback_urls + [f"{settings.base_url}/demo/callback"]
    )
    scenario = x_ipgs_scenario or payload.scenario_override
    active = await scenarios_for(db, None, scenario)
    fail_scenario(active, "request")
    fingerprint = hashlib.sha256(
        payload.model_copy(update={"scenario_override": scenario}).model_dump_json().encode()
    ).hexdigest()

    async def replay():
        previous = await db.scalar(
            select(PaymentRequestKey).where(
                PaymentRequestKey.merchant_id == context.merchant_id, PaymentRequestKey.key == idempotency_key
            )
        )
        if previous:
            if previous.fingerprint != fingerprint:
                raise HTTPException(409, "Idempotency-Key was already used with a different request.")
            tx = await owned_transaction(db, context, previous.authority)
            if tx:
                return request_response(tx)
            raise HTTPException(409, "Original payment no longer exists.")
        return None

    if idempotency_key:
        existing = await replay()
        if existing:
            return existing
    tx = IPGSTransaction(
        authority=f"IPGS-AUTH-{uuid.uuid4().hex.upper()}",
        merchant_id=context.merchant_id,
        merchant_order_id=payload.order_id,
        merchant_order_code=payload.order_code,
        amount=payload.amount,
        currency=payload.currency,
        callback_url=payload.callback_url,
        description=payload.description,
        status="initiated",
        scenario_override=scenario,
    )
    try:
        db.add(tx)
        await db.flush()
        if idempotency_key:
            db.add(
                PaymentRequestKey(
                    merchant_id=context.merchant_id,
                    key=idempotency_key,
                    fingerprint=fingerprint,
                    authority=tx.authority,
                )
            )
        await db.commit()
    except IntegrityError:
        await db.rollback()
        if idempotency_key:
            result = await replay()
            if result:
                return result
        raise
    return request_response(tx)


@router.post("/verify", response_model=PaymentVerifyResponse)
async def verify_payment(
    payload: PaymentVerifyInput,
    db: AsyncSession = Depends(get_ipgs_db),
    context: MerchantContext = Depends(verify_merchant_auth),
    x_ipgs_scenario: str | None = Header(default=None),
):
    require_merchant(payload.merchant_id, context)
    tx = await owned_transaction(db, context, payload.authority)
    if tx is None:
        return PaymentVerifyResponse(
            code=-11,
            is_paid=False,
            failure_code="AUTHORITY_NOT_FOUND",
            failure_reason="Authority not found at gateway.",
        )
    if payload.amount != tx.amount or payload.currency != tx.currency:
        return PaymentVerifyResponse(
            code=-13,
            is_paid=False,
            failure_code="AMOUNT_OR_CURRENCY_MISMATCH",
            failure_reason="Amount and currency must match the original request.",
        )
    active = await scenarios_for(db, tx.authority, x_ipgs_scenario or tx.scenario_override)
    fail_scenario(active, "verify")
    await expire_transaction(db, tx)
    verified = await db.execute(
        update(IPGSTransaction)
        .where(IPGSTransaction.authority == tx.authority, IPGSTransaction.status == "paid")
        .values(
            verification_count=IPGSTransaction.verification_count + 1,
            verified_at=func.coalesce(IPGSTransaction.verified_at, utcnow()),
        )
        .returning(IPGSTransaction.verification_count)
    )
    count = verified.scalar_one_or_none()
    await db.refresh(tx)
    if count is not None:
        return PaymentVerifyResponse(
            code=100 if count == 1 else 101,
            is_paid=True,
            verified_at=tx.verified_at.isoformat(),
            **receipt(tx, active),
        )
    code, failure, reason = FAILURES[tx.status]
    return PaymentVerifyResponse(
        code=code, is_paid=False, failure_code=failure, failure_reason=reason, **receipt(tx, set())
    )


@router.post("/inquiry", response_model=PaymentInquiryResponse)
async def inquire_payment(
    payload: PaymentInquiryInput,
    db: AsyncSession = Depends(get_ipgs_db),
    context: MerchantContext = Depends(verify_merchant_auth),
    x_ipgs_scenario: str | None = Header(default=None),
):
    require_merchant(payload.merchant_id, context)
    tx = await owned_transaction(db, context, payload.authority)
    if tx is None:
        return PaymentInquiryResponse(code=-11, status="failed", failure_code="AUTHORITY_NOT_FOUND")
    active = await scenarios_for(db, tx.authority, x_ipgs_scenario or tx.scenario_override)
    fail_scenario(active, "inquiry")
    await expire_transaction(db, tx)
    if tx.status in {"paid", "refunded"}:
        return PaymentInquiryResponse(
            code=100, status="verified_paid" if tx.status == "paid" else "refunded", **receipt(tx, active)
        )
    code, failure, reason = FAILURES[tx.status]
    return PaymentInquiryResponse(
        code=code,
        status="pending" if tx.status == "initiated" else tx.status,
        failure_code=failure,
        failure_reason=reason,
        **receipt(tx, set()),
    )


@router.post("/refund", response_model=PaymentRefundResponse)
async def refund_payment(
    payload: PaymentRefundInput,
    db: AsyncSession = Depends(get_ipgs_db),
    context: MerchantContext = Depends(verify_merchant_auth),
    x_ipgs_scenario: str | None = Header(default=None),
):
    require_merchant(payload.merchant_id, context)
    if not payload.authority and not payload.ref_id:
        raise HTTPException(400, "Either authority or ref_id must be provided for refund.")
    tx = await owned_transaction(db, context, payload.authority, payload.ref_id)
    if tx is None:
        return PaymentRefundResponse(code=-11, is_refunded=False, failure_reason="Transaction not found.")
    if payload.amount != tx.amount:
        return PaymentRefundResponse(
            code=-13,
            is_refunded=False,
            failure_reason="Only a full refund of the original amount is supported.",
        )
    if tx.status == "refunded":
        if payload.idempotency_key != tx.refund_idempotency_key or payload.reason != tx.refund_reason:
            raise HTTPException(409, "Refund already exists with another idempotency key.")
        return PaymentRefundResponse(code=101, is_refunded=True, refund_reference=tx.refund_ref)
    if tx.status != "paid":
        return PaymentRefundResponse(
            code=-20, is_refunded=False, failure_reason="Only paid transactions can be refunded."
        )
    active = await scenarios_for(db, tx.authority, x_ipgs_scenario or tx.scenario_override)
    fail_scenario(active, "refund")
    if "refund_rejected" in active:
        return PaymentRefundResponse(code=-50, is_refunded=False, failure_reason="Refund refused by bank.")
    ref = f"IPGS-REFUND-{uuid.uuid4().hex.upper()}"
    changed = await db.execute(
        update(IPGSTransaction)
        .where(IPGSTransaction.authority == tx.authority, IPGSTransaction.status == "paid")
        .values(
            status="refunded",
            is_refunded=1,
            refund_ref=ref,
            refund_amount=payload.amount,
            refund_reason=payload.reason,
            refund_idempotency_key=payload.idempotency_key,
            refunded_at=utcnow(),
        )
    )
    await db.commit()
    if not changed.rowcount:
        await db.refresh(tx)
        if (
            tx.status != "refunded"
            or tx.refund_idempotency_key != payload.idempotency_key
            or tx.refund_reason != payload.reason
        ):
            raise HTTPException(409, "Transaction changed during refund. Inquire before retrying.")
        return PaymentRefundResponse(code=101, is_refunded=True, refund_reference=tx.refund_ref)
    if "timeout_refund_success" in active:
        raise HTTPException(504, "Gateway simulated refund timeout after execution. Use inquiry to recover.")
    return PaymentRefundResponse(code=100, is_refunded=True, refund_reference=ref)


@router.get("/transactions")
async def list_transactions(
    db: AsyncSession = Depends(get_ipgs_db),
    context: MerchantContext = Depends(verify_merchant_auth),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    rows = (
        await db.scalars(
            select(IPGSTransaction)
            .where(IPGSTransaction.merchant_id == context.merchant_id)
            .order_by(IPGSTransaction.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    for tx in rows:
        await expire_transaction(db, tx)
    return {
        "items": [
            {
                **receipt(tx, set()),
                "status": tx.status,
                "created_at": tx.created_at.isoformat(),
                "expires_at": expires_at(tx).isoformat(),
            }
            for tx in rows
        ],
        "limit": limit,
        "offset": offset,
    }
