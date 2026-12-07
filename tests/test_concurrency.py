"""Separate file-backed SQLite connections exercise competing real transactions."""

import asyncio

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from ipgs.config import settings
from ipgs.db import get_ipgs_db
from ipgs.main import app
from ipgs.models import Base

AUTH = {"X-API-Key": settings.merchant_api_key.get_secret_value()}


@pytest_asyncio.fixture
async def concurrent_client(tmp_path):
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{(tmp_path / 'concurrent.db').as_posix()}", connect_args={"timeout": 20}
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def get_db():
        async with factory() as db:
            try:
                yield db
                await db.commit()
            except Exception:
                await db.rollback()
                raise

    original = app.dependency_overrides[get_ipgs_db]
    app.dependency_overrides[get_ipgs_db] = get_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client:
            yield client
    finally:
        app.dependency_overrides[get_ipgs_db] = original
        await engine.dispose()


async def initiate(client, headers=None):
    return await client.post(
        "/api/v1/payment/request",
        headers=headers or AUTH,
        json={
            "merchant_id": settings.merchant_id,
            "order_id": "order-1",
            "order_code": "ORDER-1",
            "amount": 250000,
            "currency": "toman",
            "callback_url": "http://localhost:8100/api/v1/payments/callback/ipgs",
        },
    )


async def test_concurrent_idempotency_creates_one_transaction(concurrent_client):
    client = concurrent_client
    results = await asyncio.gather(
        *(initiate(client, {**AUTH, "Idempotency-Key": "same-order"}) for _ in range(6))
    )
    assert all(result.status_code == 200 for result in results)
    assert len({result.json()["authority"] for result in results}) == 1
    listing = await client.get("/api/v1/payment/transactions", headers=AUTH)
    assert len(listing.json()["items"]) == 1


async def test_concurrent_checkout_verify_and_refund(concurrent_client):
    client = concurrent_client
    authority = (await initiate(client)).json()["authority"]
    results = await asyncio.gather(*(client.post(f"/checkout/{authority}/pay") for _ in range(6)))
    assert all(result.status_code == 303 for result in results)
    verify_payload = {
        "merchant_id": settings.merchant_id,
        "authority": authority,
        "amount": 250000,
        "currency": "toman",
    }
    results = await asyncio.gather(
        *(client.post("/api/v1/payment/verify", json=verify_payload, headers=AUTH) for _ in range(6))
    )
    assert sorted(result.json()["code"] for result in results) == [100, 101, 101, 101, 101, 101]
    assert len({result.json()["ref_id"] for result in results}) == 1
    payload = {
        "merchant_id": settings.merchant_id,
        "authority": authority,
        "amount": 250000,
        "reason": "test",
        "idempotency_key": "refund-1",
    }
    results = await asyncio.gather(
        *(client.post("/api/v1/payment/refund", json=payload, headers=AUTH) for _ in range(6))
    )
    assert all(result.status_code == 200 for result in results)
    assert sorted(result.json()["code"] for result in results) == [100, 101, 101, 101, 101, 101]
    assert len({result.json()["refund_reference"] for result in results}) == 1


async def test_competing_terminal_actions_preserve_one_result(concurrent_client):
    client = concurrent_client
    authority = (await initiate(client)).json()["authority"]
    results = await asyncio.gather(
        *(client.post(f"/checkout/{authority}/{action}") for action in ["pay", "cancel", "reject"] * 2)
    )
    assert len({result.headers["location"] for result in results}) == 1
    inquiry = await client.post(
        "/api/v1/payment/inquiry",
        json={"merchant_id": settings.merchant_id, "authority": authority},
        headers=AUTH,
    )
    final_status = inquiry.json()["status"]
    for action in ["pay", "cancel", "reject"]:
        await client.post(f"/checkout/{authority}/{action}")
    again = await client.post(
        "/api/v1/payment/inquiry",
        json={"merchant_id": settings.merchant_id, "authority": authority},
        headers=AUTH,
    )
    assert again.json()["status"] == final_status
