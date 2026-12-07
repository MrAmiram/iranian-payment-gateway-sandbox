"""Public sandbox checkout with atomic, irreversible terminal transitions."""

import uuid
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ipgs.config import settings
from ipgs.db import get_ipgs_db
from ipgs.models import IPGSTransaction, Merchant, utcnow
from ipgs.payments import expire_transaction, expires_at
from ipgs.views import templates

router = APIRouter(prefix="/checkout", tags=["checkout"])


def append_callback_params(callback_url: str, params: dict[str, str]) -> str:
    scheme, netloc, path, query, fragment = urlsplit(callback_url)
    pairs = [(k, v) for k, v in parse_qsl(query, keep_blank_values=True) if k not in params]
    pairs.extend(params.items())
    return urlunsplit((scheme, netloc, path, urlencode(pairs), fragment))


async def find_transaction(authority, db):
    tx = await db.scalar(select(IPGSTransaction).where(IPGSTransaction.authority == authority))
    if not tx:
        raise HTTPException(404, "Authority not found at payment gateway.")
    merchant = await db.get(Merchant, tx.merchant_id)
    if merchant and not merchant.is_active:
        raise HTTPException(403, "This sandbox merchant has been disabled.")
    await expire_transaction(db, tx)
    return tx, merchant


@router.get("/{authority}", response_class=HTMLResponse)
async def render_checkout_page(authority: str, db: AsyncSession = Depends(get_ipgs_db)):
    tx, merchant = await find_transaction(authority, db)
    return HTMLResponse(
        templates.get_template("checkout.html").render(
            tx=tx,
            merchant_name=merchant.name if merchant else settings.merchant_name,
            formatted_amount=f"{tx.amount:,}",
            currency_label="تومان" if tx.currency == "toman" else "ریال",
            expires_at=expires_at(tx).isoformat(),
            callback_url=append_callback_params(
                tx.callback_url, {"Authority": tx.authority, "Status": "OK" if tx.status == "paid" else "NOK"}
            ),
            states={
                "paid": "پرداخت انجام شده",
                "cancelled": "پرداخت لغو شده",
                "declined": "تراکنش رد شده",
                "expired": "زمان پرداخت تمام شده",
                "refunded": "مبلغ بازگشت داده شده",
            },
        )
    )


async def transition(authority: str, target: str, db: AsyncSession):
    tx, _ = await find_transaction(authority, db)
    values = {"status": target, "updated_at": utcnow()}
    if target == "paid":
        values.update(
            ref_id=f"IPGS-REF-{uuid.uuid4().hex.upper()}",
            card_pan_masked="502229******1234",
            card_hash=f"ipgs_hash_{uuid.uuid4().hex}",
            rrn=f"IPGS-RRN-{uuid.uuid4().hex[:12].upper()}",
        )
    await db.execute(
        update(IPGSTransaction)
        .where(IPGSTransaction.authority == authority, IPGSTransaction.status == "initiated")
        .values(**values)
    )
    await db.commit()
    await db.refresh(tx)
    # Repeated and competing actions return the actual final result, never overwrite it.
    return RedirectResponse(
        append_callback_params(
            tx.callback_url, {"Authority": tx.authority, "Status": "OK" if tx.status == "paid" else "NOK"}
        ),
        status_code=303,
    )


@router.post("/{authority}/pay")
async def simulate_pay(authority: str, db: AsyncSession = Depends(get_ipgs_db)):
    return await transition(authority, "paid", db)


@router.post("/{authority}/reject")
async def simulate_reject(authority: str, db: AsyncSession = Depends(get_ipgs_db)):
    return await transition(authority, "declined", db)


@router.post("/{authority}/cancel")
async def simulate_cancel(authority: str, db: AsyncSession = Depends(get_ipgs_db)):
    return await transition(authority, "cancelled", db)
