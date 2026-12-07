"""Administrator-only provisioning; return a new API secret exactly once."""

import json
import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ipgs.db import get_ipgs_db
from ipgs.models import Merchant
from ipgs.schemas import MerchantCreate, MerchantUpdate
from ipgs.security import hash_key, verify_admin_auth

router = APIRouter(prefix="/api/v1/merchants", tags=["merchants"], dependencies=[Depends(verify_admin_auth)])


def public_merchant(merchant):
    return {
        "merchant_id": merchant.merchant_id,
        "name": merchant.name,
        "callback_urls": json.loads(merchant.callback_urls_json),
        "is_active": bool(merchant.is_active),
    }


@router.post("", status_code=201)
async def create_merchant(payload: MerchantCreate, db: AsyncSession = Depends(get_ipgs_db)):
    key = "ipgs_sk_" + secrets.token_urlsafe(32)
    merchant = Merchant(
        merchant_id=str(uuid.uuid4()),
        name=payload.name,
        api_key_hash=hash_key(key),
        callback_urls_json=json.dumps(payload.callback_urls),
        is_active=1,
    )
    db.add(merchant)
    await db.commit()
    return {
        **public_merchant(merchant),
        "api_key": key,
        "message": "Save this key now. It will not be shown again.",
    }


@router.get("")
async def list_merchants(db: AsyncSession = Depends(get_ipgs_db)):
    rows = (await db.scalars(select(Merchant).order_by(Merchant.created_at.desc()))).all()
    return {"items": [public_merchant(m) for m in rows]}


@router.patch("/{merchant_id}")
async def update_merchant(merchant_id: str, payload: MerchantUpdate, db: AsyncSession = Depends(get_ipgs_db)):
    merchant = await db.get(Merchant, merchant_id)
    if not merchant:
        raise HTTPException(404, "Merchant not found. The environment merchant is configured in .env.")
    merchant.is_active = int(payload.is_active)
    await db.commit()
    return public_merchant(merchant)


@router.post("/{merchant_id}/rotate-key")
async def rotate_key(merchant_id: str, db: AsyncSession = Depends(get_ipgs_db)):
    merchant = await db.get(Merchant, merchant_id)
    if not merchant:
        raise HTTPException(404, "Merchant not found.")
    key = "ipgs_sk_" + secrets.token_urlsafe(32)
    merchant.api_key_hash = hash_key(key)
    await db.commit()
    return {"merchant_id": merchant_id, "api_key": key, "message": "Old key revoked. Save the new key now."}
