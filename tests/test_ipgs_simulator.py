"""IPGS Independent Simulator Verification Suite.

Tests IPGS application in total isolation from merchant applications:
- Initiation, checkout rendering, customer actions (pay, reject, cancel)
- Server-to-server verification, repeat verification idempotency
- Server-to-server inquiry and simulated refund
- All fault injection and mismatch scenarios
"""

from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient

from ipgs.config import settings

MERCHANT_AUTH = {"Authorization": f"Bearer {settings.merchant_api_key.get_secret_value()}"}
ADMIN_AUTH = {"Authorization": f"Bearer {settings.admin_api_key.get_secret_value()}"}


@pytest.mark.asyncio
async def test_health_check(client: AsyncClient):
    res = await client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "healthy"


@pytest.mark.asyncio
async def test_request_payment_success_and_allowlist(client: AsyncClient):
    # 1. Unauthenticated request rejected
    payload = {
        "merchant_id": settings.merchant_id,
        "order_id": str(uuid.uuid4()),
        "order_code": "ORD-TEST-001",
        "amount": 500000,
        "currency": "toman",
        "callback_url": "http://localhost:8100/api/v1/payments/callback/ipgs",
    }
    unauth_res = await client.post("/api/v1/payment/request", json=payload)
    assert unauth_res.status_code == 401

    # 2. Invalid/disallowed callback URL rejected (SSRF protection)
    bad_payload = dict(payload, callback_url="http://evil-attacker.site/steal")
    bad_res = await client.post("/api/v1/payment/request", json=bad_payload, headers=MERCHANT_AUTH)
    assert bad_res.status_code == 400
    assert "not in the configured merchant allowlist" in bad_res.json()["detail"]

    # 3. Successful payment request
    res = await client.post("/api/v1/payment/request", json=payload, headers=MERCHANT_AUTH)
    assert res.status_code == 200
    data = res.json()
    assert data["code"] == 100
    assert data["authority"].startswith("IPGS-AUTH-")
    assert "/checkout/" in data["payment_url"]


@pytest.mark.asyncio
async def test_checkout_html_and_simulation_actions(client: AsyncClient):
    # 1. Initiate transaction
    init_res = await client.post(
        "/api/v1/payment/request",
        json={
            "merchant_id": settings.merchant_id,
            "order_id": str(uuid.uuid4()),
            "order_code": "ORD-TEST-HTML",
            "amount": 750000,
            "currency": "toman",
            "callback_url": "http://localhost:8100/api/v1/payments/callback/ipgs",
        },
        headers=MERCHANT_AUTH,
    )
    authority = init_res.json()["authority"]

    # 2. Render checkout page
    page_res = await client.get(f"/checkout/{authority}")
    assert page_res.status_code == 200
    html = page_res.text
    # Assert prominent permanent warning
    assert "آزمایشی — هیچ پول واقعی جابه‌جا نمی‌شود" in html
    # Assert Persian RTL direction
    assert 'dir="rtl"' in html
    # Assert masked fictional card UI
    assert "6037-9918-XXXX-1234" in html
    assert "750,000" in html
    assert "ORD-TEST-HTML" in html

    # 3. Simulate customer payment
    pay_res = await client.post(f"/checkout/{authority}/pay", follow_redirects=False)
    assert pay_res.status_code == 303
    redirect_loc = pay_res.headers["location"]
    assert "Status=OK" in redirect_loc
    assert f"Authority={authority}" in redirect_loc

    # 4. Verify server-to-server
    verify_res = await client.post(
        "/api/v1/payment/verify",
        json={
            "merchant_id": settings.merchant_id,
            "authority": authority,
            "amount": 750000,
            "currency": "toman",
        },
        headers=MERCHANT_AUTH,
    )
    assert verify_res.status_code == 200
    v_data = verify_res.json()
    assert v_data["code"] == 100
    assert v_data["is_paid"] is True
    assert v_data["ref_id"].startswith("IPGS-REF-")
    assert v_data["card_pan_masked"] == "502229******1234"
    assert v_data["mode"] == "test"

    # 5. Repeated verify returns code 101 with identical ref_id
    verify_again = await client.post(
        "/api/v1/payment/verify",
        json={
            "merchant_id": settings.merchant_id,
            "authority": authority,
            "amount": 750000,
            "currency": "toman",
        },
        headers=MERCHANT_AUTH,
    )
    assert verify_again.status_code == 200
    assert verify_again.json()["code"] == 101
    assert verify_again.json()["ref_id"] == v_data["ref_id"]


@pytest.mark.asyncio
async def test_checkout_reject_and_cancel_actions(client: AsyncClient):
    # Test reject action
    init_res_rej = await client.post(
        "/api/v1/payment/request",
        json={
            "merchant_id": settings.merchant_id,
            "order_id": str(uuid.uuid4()),
            "order_code": "ORD-REJECT",
            "amount": 100000,
            "currency": "toman",
            "callback_url": "http://localhost:8100/api/v1/payments/callback/ipgs",
        },
        headers=MERCHANT_AUTH,
    )
    auth_rej = init_res_rej.json()["authority"]

    rej_res = await client.post(f"/checkout/{auth_rej}/reject", follow_redirects=False)
    assert rej_res.status_code == 303
    assert "Status=NOK" in rej_res.headers["location"]

    verify_rej = await client.post(
        "/api/v1/payment/verify",
        json={
            "merchant_id": settings.merchant_id,
            "authority": auth_rej,
            "amount": 100000,
            "currency": "toman",
        },
        headers=MERCHANT_AUTH,
    )
    assert verify_rej.json()["is_paid"] is False
    assert verify_rej.json()["failure_code"] == "DECLINED"

    # Test cancel action
    init_res_can = await client.post(
        "/api/v1/payment/request",
        json={
            "merchant_id": settings.merchant_id,
            "order_id": str(uuid.uuid4()),
            "order_code": "ORD-CANCEL",
            "amount": 200000,
            "currency": "toman",
            "callback_url": "http://localhost:8100/api/v1/payments/callback/ipgs",
        },
        headers=MERCHANT_AUTH,
    )
    auth_can = init_res_can.json()["authority"]

    can_res = await client.post(f"/checkout/{auth_can}/cancel", follow_redirects=False)
    assert can_res.status_code == 303
    assert "Status=NOK" in can_res.headers["location"]

    verify_can = await client.post(
        "/api/v1/payment/verify",
        json={
            "merchant_id": settings.merchant_id,
            "authority": auth_can,
            "amount": 200000,
            "currency": "toman",
        },
        headers=MERCHANT_AUTH,
    )
    assert verify_can.json()["is_paid"] is False
    assert verify_can.json()["failure_code"] == "CANCELLED"


@pytest.mark.asyncio
async def test_inquiry_and_refund(client: AsyncClient):
    # 1. Create and pay transaction
    init_res = await client.post(
        "/api/v1/payment/request",
        json={
            "merchant_id": settings.merchant_id,
            "order_id": str(uuid.uuid4()),
            "order_code": "ORD-INQ-REF",
            "amount": 300000,
            "currency": "toman",
            "callback_url": "http://localhost:8100/api/v1/payments/callback/ipgs",
        },
        headers=MERCHANT_AUTH,
    )
    authority = init_res.json()["authority"]

    # Before payment inquiry is pending
    inq_pre = await client.post(
        "/api/v1/payment/inquiry",
        json={"merchant_id": settings.merchant_id, "authority": authority},
        headers=MERCHANT_AUTH,
    )
    assert inq_pre.json()["status"] == "pending"

    # Pay
    await client.post(f"/checkout/{authority}/pay")

    # After payment inquiry is verified_paid
    inq_post = await client.post(
        "/api/v1/payment/inquiry",
        json={"merchant_id": settings.merchant_id, "authority": authority},
        headers=MERCHANT_AUTH,
    )
    assert inq_post.json()["status"] == "verified_paid"
    assert inq_post.json()["ref_id"].startswith("IPGS-REF-")

    # Refund
    refund_res = await client.post(
        "/api/v1/payment/refund",
        json={
            "merchant_id": settings.merchant_id,
            "authority": authority,
            "amount": 300000,
            "reason": "Test refund simulation",
        },
        headers=MERCHANT_AUTH,
    )
    assert refund_res.status_code == 200
    assert refund_res.json()["is_refunded"] is True
    assert refund_res.json()["refund_reference"].startswith("IPGS-REFUND-")


@pytest.mark.asyncio
async def test_scenarios_and_fault_injection(client: AsyncClient):
    # 1. Timeout on request
    await client.post(
        "/api/v1/scenarios",
        json={"scenario_name": "timeout_request", "is_active": True},
        headers=ADMIN_AUTH,
    )
    res_timeout = await client.post(
        "/api/v1/payment/request",
        json={
            "merchant_id": settings.merchant_id,
            "order_id": str(uuid.uuid4()),
            "order_code": "ORD-TIMEOUT",
            "amount": 100000,
            "currency": "toman",
            "callback_url": "http://localhost:8100/api/v1/payments/callback/ipgs",
        },
        headers=MERCHANT_AUTH,
    )
    assert res_timeout.status_code == 504

    # Deactivate timeout_request
    await client.delete("/api/v1/scenarios", headers=ADMIN_AUTH)

    # 2. Corrupt amount scenario
    init_res = await client.post(
        "/api/v1/payment/request",
        json={
            "merchant_id": settings.merchant_id,
            "order_id": str(uuid.uuid4()),
            "order_code": "ORD-CORRUPT",
            "amount": 100000,
            "currency": "toman",
            "callback_url": "http://localhost:8100/api/v1/payments/callback/ipgs",
            "scenario_override": "corrupt_amount",
        },
        headers=MERCHANT_AUTH,
    )
    authority = init_res.json()["authority"]
    await client.post(f"/checkout/{authority}/pay")

    verify_corrupt = await client.post(
        "/api/v1/payment/verify",
        json={
            "merchant_id": settings.merchant_id,
            "authority": authority,
            "amount": 100000,
            "currency": "toman",
        },
        headers=MERCHANT_AUTH,
    )
    assert verify_corrupt.status_code == 200
    # Amount returned was corrupted by +100,000
    assert verify_corrupt.json()["amount"] == 200000
