"""Regression coverage for ownership, lifecycle, validation and uncertain outcomes."""

from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from sqlalchemy import select

from ipgs.config import settings
from ipgs.models import IPGSTransaction, utcnow
from tests.conftest import ipgs_test_session_factory

AUTH = {"X-API-Key": settings.merchant_api_key.get_secret_value()}
ADMIN = {"X-Admin-Key": settings.admin_api_key.get_secret_value()}


def payment(**changes):
    return dict(
        merchant_id=settings.merchant_id,
        order_id="order-1",
        order_code="ORDER-1",
        amount=250000,
        currency="toman",
        callback_url="http://localhost:8100/api/v1/payments/callback/ipgs",
        **changes,
    )


async def create(client, **changes):
    payload = payment()
    payload.update(changes)
    response = await client.post("/api/v1/payment/request", json=payload, headers=AUTH)
    assert response.status_code == 200, response.text
    return response.json()["authority"]


async def verify(client, authority, **changes):
    payload = dict(merchant_id=settings.merchant_id, authority=authority, amount=250000, currency="toman")
    payload.update(changes)
    return await client.post("/api/v1/payment/verify", json=payload, headers=AUTH)


@pytest.mark.parametrize(
    "changes",
    [
        {"amount": True},
        {"amount": "100"},
        {"amount": 0},
        {"amount": 1.1},
        {"amount": 10**15},
        {"currency": "usd"},
        {"scenario_override": "typo"},
        {"order_code": " "},
        {"description": "x" * 256},
    ],
)
async def test_input_contract(client, changes):
    payload = payment()
    payload.update(changes)
    assert (await client.post("/api/v1/payment/request", json=payload, headers=AUTH)).status_code == 422


@pytest.mark.parametrize(
    "callback",
    [
        "http://localhost:8100/api/v1/payments/callback/ipgs-evil",
        "http://localhost:8100.evil.test/api/v1/payments/callback/ipgs",
        "http://localhost:8100@evil.test/api/v1/payments/callback/ipgs",
        "http://localhost:8100/api/v1/payments/callback/ipgs/../evil",
        "http://localhost:8100/api/v1/payments/callback/ipgs%2f..%2fevil",
        "http://localhost:8100/api/v1/payments/callback/ipgs#fragment",
        "javascript:alert(1)",
        "http://localhost:8100\\@evil.test/api/v1/payments/callback/ipgs",
    ],
)
async def test_callback_exact_match(client, callback):
    payload = payment()
    payload["callback_url"] = callback
    assert (await client.post("/api/v1/payment/request", json=payload, headers=AUTH)).status_code == 400


async def test_callback_query_preserved_and_reserved_fields_replaced(client):
    authority = await create(
        client, callback_url=payment()["callback_url"] + "?tag=a&tag=b&blank=&Status=forged&Authority=forged"
    )
    res = await client.post(f"/checkout/{authority}/pay")
    query = parse_qs(urlsplit(res.headers["location"]).query, keep_blank_values=True)
    assert query == {"tag": ["a", "b"], "blank": [""], "Status": ["OK"], "Authority": [authority]}


async def test_amount_currency_must_match_without_consuming_first_verify(client):
    authority = await create(client)
    await client.post(f"/checkout/{authority}/pay")
    for changes in [{"amount": 1}, {"currency": "rial"}]:
        result = (await verify(client, authority, **changes)).json()
        assert result["code"] == -13 and not result["is_paid"]
    assert (await verify(client, authority)).json()["code"] == 100
    assert (await verify(client, authority)).json()["code"] == 101


@pytest.mark.parametrize("first", ["pay", "reject", "cancel"])
async def test_checkout_terminal_state_cannot_change(client, first):
    authority = await create(client)
    await client.post(f"/checkout/{authority}/{first}")
    original = (await verify(client, authority)).json()
    for action in ["pay", "reject", "cancel", "pay"]:
        response = await client.post(f"/checkout/{authority}/{action}")
        assert ("Status=OK" in response.headers["location"]) == (first == "pay")
        current = (await verify(client, authority)).json()
        assert current["is_paid"] == original["is_paid"]
        assert current["ref_id"] == original["ref_id"]


async def test_expired_payment_cannot_be_paid(client):
    authority = await create(client)
    async with ipgs_test_session_factory() as db:
        tx = await db.scalar(select(IPGSTransaction).where(IPGSTransaction.authority == authority))
        tx.created_at = utcnow() - timedelta(days=2)
        await db.commit()
    response = await client.post(f"/checkout/{authority}/pay")
    assert "Status=NOK" in response.headers["location"]
    assert (await verify(client, authority)).json()["failure_code"] == "EXPIRED"
    html = (await client.get(f"/checkout/{authority}")).text
    assert "زمان پرداخت تمام شده" in html and 'id="checkout-actions"' not in html


async def test_idempotent_requests_and_conflicting_payload(client):
    headers = {**AUTH, "Idempotency-Key": "test-order-attempt-1"}
    first = await client.post("/api/v1/payment/request", json=payment(), headers=headers)
    second = await client.post("/api/v1/payment/request", json=payment(), headers=headers)
    assert first.json() == second.json()
    conflict = payment()
    conflict["amount"] = 1
    assert (await client.post("/api/v1/payment/request", json=conflict, headers=headers)).status_code == 409
    assert len((await client.get("/api/v1/payment/transactions", headers=AUTH)).json()["items"]) == 1


async def provision(client, name="پذیرنده تست"):
    result = await client.post(
        "/api/v1/merchants",
        json={"name": name, "callback_urls": ["http://localhost:3000/callback"]},
        headers=ADMIN,
    )
    assert result.status_code == 201
    data = result.json()
    return data["merchant_id"], {"X-API-Key": data["api_key"]}


async def test_merchants_are_isolated_and_keys_can_be_revoked(client):
    original = await create(client)
    await client.post(f"/checkout/{original}/pay")
    merchant, headers = await provision(client)
    payload = payment()
    payload["merchant_id"] = merchant
    payload["callback_url"] = "http://localhost:3000/callback"
    other = (await client.post("/api/v1/payment/request", json=payload, headers=headers)).json()["authority"]
    forged = dict(payload, merchant_id=settings.merchant_id)
    assert (await client.post("/api/v1/payment/request", json=forged, headers=headers)).status_code == 403
    for path, body in [
        ("verify", {"amount": 250000, "currency": "toman"}),
        ("inquiry", {}),
        ("refund", {"amount": 250000, "reason": "test"}),
    ]:
        result = await client.post(
            f"/api/v1/payment/{path}",
            json={"merchant_id": merchant, "authority": original, **body},
            headers=headers,
        )
        assert result.json()["code"] == -11
    listing = (await client.get("/api/v1/payment/transactions", headers=headers)).json()["items"]
    assert len(listing) == 1 and listing[0]["provider_authority"] == other
    admin_list = (await client.get("/api/v1/merchants", headers=ADMIN)).json()
    assert "api_key" not in str(admin_list) and "api_key_hash" not in str(admin_list)
    assert (
        await client.get("/api/v1/merchants", headers={"Authorization": f"Bearer {headers['X-API-Key']}"})
    ).status_code == 403
    rotated = await client.post(f"/api/v1/merchants/{merchant}/rotate-key", headers=ADMIN)
    assert (await client.get("/api/v1/payment/transactions", headers=headers)).status_code == 401
    new_headers = {"X-API-Key": rotated.json()["api_key"]}
    assert (await client.get("/api/v1/payment/transactions", headers=new_headers)).status_code == 200
    await client.patch(f"/api/v1/merchants/{merchant}", json={"is_active": False}, headers=ADMIN)
    assert (await client.get("/api/v1/payment/transactions", headers=new_headers)).status_code == 401
    assert (await client.post(f"/checkout/{other}/pay")).status_code == 403


async def test_refund_amount_replay_and_refunded_checkout(client):
    authority = await create(client)
    await client.post(f"/checkout/{authority}/pay")
    payload = dict(
        merchant_id=settings.merchant_id, authority=authority, amount=1, reason="test", idempotency_key="r1"
    )
    assert (await client.post("/api/v1/payment/refund", json=payload, headers=AUTH)).json()["code"] == -13
    payload["amount"] = 250000
    first = (await client.post("/api/v1/payment/refund", json=payload, headers=AUTH)).json()
    again = (await client.post("/api/v1/payment/refund", json=payload, headers=AUTH)).json()
    assert again["code"] == 101 and first["refund_reference"] == again["refund_reference"]
    conflicting = {**payload, "reason": "changed reason"}
    assert (await client.post("/api/v1/payment/refund", json=conflicting, headers=AUTH)).status_code == 409
    assert (await verify(client, authority)).json()["failure_code"] == "REFUNDED"
    response = await client.post(f"/checkout/{authority}/pay")
    assert "Status=NOK" in response.headers["location"]
    payload["idempotency_key"] = "r2"
    assert (await client.post("/api/v1/payment/refund", json=payload, headers=AUTH)).status_code == 409


async def test_timeout_after_refund_can_be_recovered(client):
    authority = await create(client, scenario_override="timeout_refund_success")
    payload = dict(
        merchant_id=settings.merchant_id,
        authority=authority,
        amount=250000,
        reason="test",
        idempotency_key="r1",
    )
    assert (await client.post("/api/v1/payment/refund", json=payload, headers=AUTH)).json()["code"] == -20
    await client.post(f"/checkout/{authority}/pay")
    assert (await client.post("/api/v1/payment/refund", json=payload, headers=AUTH)).status_code == 504
    inq = (
        await client.post(
            "/api/v1/payment/inquiry",
            json={"merchant_id": settings.merchant_id, "authority": authority},
            headers=AUTH,
        )
    ).json()
    assert inq["status"] == "refunded" and inq["refund_amount"] == 250000
    replay = (await client.post("/api/v1/payment/refund", json=payload, headers=AUTH)).json()
    assert replay["refund_reference"] == inq["refund_reference"]


@pytest.mark.parametrize(
    "scenario,field",
    [
        ("corrupt_amount", "amount"),
        ("corrupt_currency", "currency"),
        ("corrupt_merchant", "merchant_id"),
        ("corrupt_mode", "mode"),
        ("corrupt_authority", "provider_authority"),
        ("corrupt_order", "order_id"),
    ],
)
async def test_corrupt_receipts_consistent_on_verify_and_inquiry(client, scenario, field):
    authority = await create(client, scenario_override=scenario)
    await client.post(f"/checkout/{authority}/pay")
    verified = (await verify(client, authority)).json()
    inquiry = (
        await client.post(
            "/api/v1/payment/inquiry",
            json={"merchant_id": settings.merchant_id, "authority": authority},
            headers=AUTH,
        )
    ).json()
    assert verified[field] == inquiry[field]
    listing = (await client.get("/api/v1/payment/transactions", headers=AUTH)).json()["items"][0]
    assert verified[field] != listing[field]


async def test_checkout_html_escaped_and_terminal_ui(client):
    authority = await create(
        client,
        order_code='<script>alert("x")</script>',
        description="{{ tx.authority }}<img src=x onerror=alert(1)>",
    )
    page = (await client.get(f"/checkout/{authority}")).text
    assert "<script>alert(" not in page and "&lt;script&gt;" in page
    assert "&lt;img" in page and "{{ tx.authority }}" in page
    await client.post(f"/checkout/{authority}/pay")
    assert 'id="checkout-actions"' not in (await client.get(f"/checkout/{authority}")).text


async def test_openapi_auth_and_static_assets(client):
    schema = (await client.get("/openapi.json")).json()
    assert schema["paths"]["/api/v1/payment/request"]["post"]["security"]
    for path in [
        "/",
        "/demo/callback",
        "/static/app.css",
        "/static/dashboard.js",
        "/static/checkout.js",
        "/static/Vazirmatn.woff2",
    ]:
        response = await client.get(path)
        assert response.status_code == 200
        assert response.headers["referrer-policy"] == "no-referrer"
    assert (
        await client.get("/api/v1/payment/transactions", headers=AUTH, params={"limit": 101})
    ).status_code == 422


async def test_unknown_scenario_header_rejected(client):
    result = await client.post(
        "/api/v1/payment/request", json=payment(), headers={**AUTH, "X-IPGS-Scenario": "typo"}
    )
    assert result.status_code == 400
