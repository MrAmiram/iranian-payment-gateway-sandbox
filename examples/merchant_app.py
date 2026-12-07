"""Minimal merchant backend: trusted price, durable orders, verified callbacks.

Run on port 3000. Set DEMO_MERCHANT_ID and DEMO_API_KEY first.
This deliberately talks only HTTP to IPGS, without importing gateway internals.
"""

import sqlite3
import uuid
from contextlib import asynccontextmanager
from html import escape
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class DemoSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DEMO_", env_file=".env", extra="ignore")
    merchant_id: str
    api_key: SecretStr
    gateway_url: str = "http://localhost:8200"
    callback_url: str = "http://localhost:3000/callback"
    database: str = "./data/demo-shop.db"


config = DemoSettings()
# A price belongs to the merchant's server, never to a callback or browser form.
PRICE = 250000
CURRENCY = "toman"


def database():
    connection = sqlite3.connect(config.database, timeout=10)
    connection.row_factory = sqlite3.Row
    return connection


@asynccontextmanager
async def lifespan(app):
    Path(config.database).parent.mkdir(parents=True, exist_ok=True)
    with database() as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS orders (id TEXT PRIMARY KEY, authority TEXT UNIQUE, amount INTEGER NOT NULL, currency TEXT NOT NULL, status TEXT NOT NULL, ref_id TEXT UNIQUE)"
        )
    yield


app = FastAPI(title="IPGS Merchant Example", lifespan=lifespan)


def page(text):
    return HTMLResponse(
        '<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>فروشگاه نمونه IPGS</title><body><main><h1>فروشگاه نمونه</h1>"
        f'{text}<p><a href="/">بازگشت به فروشگاه</a></p></main></body></html>'
    )


async def gateway(operation, payload, idempotency_key=None):
    headers = {"X-API-Key": config.api_key.get_secret_value()}
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{config.gateway_url.rstrip('/')}/api/v1/payment/{operation}", json=payload, headers=headers
            )
            response.raise_for_status()
            return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        # Keep the order pending on uncertainty. Retrying verification is safe.
        raise HTTPException(
            502, "Gateway unavailable; keep order pending and retry verification/inquiry."
        ) from exc


@app.get("/")
async def home():
    return page(
        '<p>محصول نمونه: ۲۵۰٬۰۰۰ تومان</p><form action="/buy" method="post"><button>پرداخت آزمایشی</button></form>'
    )


@app.post("/buy")
async def buy():
    order_id = str(uuid.uuid4())
    with database() as db:
        db.execute(
            "INSERT INTO orders (id, amount, currency, status) VALUES (?, ?, ?, 'pending')",
            (order_id, PRICE, CURRENCY),
        )
    result = await gateway(
        "request",
        dict(
            merchant_id=config.merchant_id,
            order_id=order_id,
            order_code=order_id,
            amount=PRICE,
            currency=CURRENCY,
            callback_url=config.callback_url,
        ),
        order_id,
    )
    if result.get("code") != 100:
        raise HTTPException(502, "Payment initiation failed.")
    with database() as db:
        db.execute("UPDATE orders SET authority=? WHERE id=?", (result["authority"], order_id))
    return RedirectResponse(result["payment_url"], status_code=303)


@app.get("/callback")
async def callback(Authority: str, Status: str = "NOK"):
    with database() as db:
        order = db.execute("SELECT * FROM orders WHERE authority=?", (Authority,)).fetchone()
    if order is None:
        raise HTTPException(404, "Unknown payment authority.")
    # Status is untrusted. Always verify with credentials and stored order data.
    result = await gateway(
        "verify",
        dict(
            merchant_id=config.merchant_id,
            authority=Authority,
            amount=order["amount"],
            currency=order["currency"],
        ),
    )
    matches = (
        result.get("code") in {100, 101}
        and result.get("is_paid") is True
        and result.get("provider") == "ipgs"
        and result.get("mode") == "test"
        and result.get("merchant_id") == config.merchant_id
        and result.get("provider_authority") == order["authority"]
        and result.get("order_id") == order["id"]
        and result.get("order_code") == order["id"]
        and result.get("amount") == order["amount"]
        and result.get("currency") == order["currency"]
        and isinstance(result.get("ref_id"), str)
        and result["ref_id"].startswith("IPGS-REF-")
    )
    if not matches:
        return page("<p>پرداخت تأیید نشد. سفارش تحویل داده نمی‌شود.</p>")
    with database() as db:
        # Only the first valid callback may fulfill an order. Replays are harmless.
        changed = db.execute(
            "UPDATE orders SET status='paid', ref_id=? WHERE id=? AND status='pending'",
            (result["ref_id"], order["id"]),
        ).rowcount
    return page(
        f'<p>{"پرداخت تأیید شد" if changed else "این سفارش قبلاً تأیید شده است"}.</p><p dir="ltr">{escape(result["ref_id"])}</p>'
    )
