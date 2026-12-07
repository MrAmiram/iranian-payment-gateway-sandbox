"""IPGS Configuration & Security Test Suite.

Verifies:
- Rejection of missing, empty, or whitespace secrets
- Rejection of known examples and placeholder strings
- Rejection of identical merchant and admin keys
- Rejection of production environment or live mode
- Strict authentication on scenario controls (401 unauthenticated, 403 merchant token, 200 admin token)
- Strict separation between merchant gateway and admin scenario endpoints
"""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr

from ipgs.config import IPGSSettings, settings
from ipgs.main import app


class TestIPGSConfigurationSafety:
    """Tests Pydantic validation rules on IPGSSettings."""

    def test_missing_merchant_key_rejected(self):
        with pytest.raises(ValueError, match="IPGS merchant_api_key is required"):
            IPGSSettings(
                merchant_api_key=SecretStr(""),
                admin_api_key=SecretStr("ipgs_admin_sec_valid_key_12345678"),
            )

    def test_missing_admin_key_rejected(self):
        with pytest.raises(ValueError, match="IPGS admin_api_key is required"):
            IPGSSettings(
                merchant_api_key=SecretStr("ipgs_merch_sec_valid_key_12345678"),
                admin_api_key=SecretStr(""),
            )

    def test_too_short_keys_rejected(self):
        with pytest.raises(ValueError, match="must be at least 16 characters"):
            IPGSSettings(
                merchant_api_key=SecretStr("short_key_123"),
                admin_api_key=SecretStr("ipgs_admin_sec_valid_key_12345678"),
            )

        with pytest.raises(ValueError, match="must be at least 16 characters"):
            IPGSSettings(
                merchant_api_key=SecretStr("ipgs_merch_sec_valid_key_12345678"),
                admin_api_key=SecretStr("short_admin"),
            )

    @pytest.mark.parametrize(
        "placeholder",
        [
            "ipgs_secret_key_dev_test_998877",
            "ipgs_merchant_dev_sec_k9a2m8x4w7p1q5v3",
            "ipgs_merchant_test_sec_k9a2m8x4w7p1q5v3",
            "replace_with_ipgs_merchant_secret_key_min32chars",
            "your_ipgs_merchant_key_here_123456",
            "changeme_now_secret_1234567890",
            "placeholder_key_for_testing_12345",
        ],
    )
    def test_placeholder_merchant_key_rejected(self, placeholder: str):
        with pytest.raises(ValueError, match="not a placeholder"):
            IPGSSettings(
                merchant_api_key=SecretStr(placeholder),
                admin_api_key=SecretStr("ipgs_admin_sec_valid_key_12345678"),
            )

    @pytest.mark.parametrize(
        "placeholder",
        [
            "ipgs_admin_scenario_secret_112233",
            "ipgs_admin_secret_scenario_control_key_112233",
            "ipgs_admin_dev_sec_z8y3x7w2v6u1t5s4",
            "replace_with_ipgs_admin_secret_key_min32chars",
            "your_admin_secret_key_1234567890",
            "change-me-secret-key-1234567890",
        ],
    )
    def test_placeholder_admin_key_rejected(self, placeholder: str):
        with pytest.raises(ValueError, match="not a placeholder"):
            IPGSSettings(
                merchant_api_key=SecretStr("ipgs_merch_sec_valid_key_12345678"),
                admin_api_key=SecretStr(placeholder),
            )

    def test_identical_merchant_and_admin_keys_rejected(self):
        shared_key = "ipgs_shared_secret_key_1234567890"
        with pytest.raises(ValueError, match="must not be identical"):
            IPGSSettings(
                merchant_api_key=SecretStr(shared_key),
                admin_api_key=SecretStr(shared_key),
            )

    def test_production_environment_rejected(self):
        with pytest.raises(ValueError, match="cannot run in production"):
            IPGSSettings(
                app_env="production",
                merchant_api_key=SecretStr("ipgs_merch_sec_valid_key_12345678"),
                admin_api_key=SecretStr("ipgs_admin_sec_valid_key_12345678"),
            )

    def test_live_mode_rejected(self):
        with pytest.raises(ValueError, match="Live mode is strictly forbidden"):
            IPGSSettings(
                mode="live",
                merchant_api_key=SecretStr("ipgs_merch_sec_valid_key_12345678"),
                admin_api_key=SecretStr("ipgs_admin_sec_valid_key_12345678"),
            )

    def test_valid_distinct_keys_accepted(self):
        cfg = IPGSSettings(
            merchant_api_key=SecretStr("ipgs_merch_sec_valid_key_12345678"),
            admin_api_key=SecretStr("ipgs_admin_sec_valid_key_87654321"),
        )
        assert cfg.merchant_api_key.get_secret_value() == "ipgs_merch_sec_valid_key_12345678"
        assert cfg.admin_api_key.get_secret_value() == "ipgs_admin_sec_valid_key_87654321"


@pytest.mark.asyncio
class TestIPGSEndpointAccessControls:
    """Tests authentication and role separation on IPGS HTTP endpoints."""

    async def test_scenario_controls_unauthenticated_rejected(self):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            res = await client.post(
                "/api/v1/scenarios",
                json={"scenario_name": "timeout_verify", "is_active": True},
            )
            assert res.status_code == 401
            assert "Admin credentials required" in res.json()["detail"]

    async def test_scenario_controls_invalid_token_rejected(self):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            res = await client.post(
                "/api/v1/scenarios",
                json={"scenario_name": "timeout_verify", "is_active": True},
                headers={"Authorization": "Bearer invalid_secret_token_123456"},
            )
            assert res.status_code == 403
            assert "Admin credentials required" in res.json()["detail"]

    async def test_scenario_controls_merchant_token_strictly_forbidden(self):
        """A valid merchant key MUST NOT grant access to scenario controls."""
        merchant_key = settings.merchant_api_key.get_secret_value()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            res = await client.post(
                "/api/v1/scenarios",
                json={"scenario_name": "timeout_verify", "is_active": True},
                headers={"Authorization": f"Bearer {merchant_key}"},
            )
            assert res.status_code == 403
            assert "Admin credentials required" in res.json()["detail"]

    async def test_scenario_controls_admin_token_accepted(self):
        admin_key = settings.admin_api_key.get_secret_value()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            res = await client.post(
                "/api/v1/scenarios",
                json={"scenario_name": "timeout_verify", "is_active": True},
                headers={"Authorization": f"Bearer {admin_key}"},
            )
            assert res.status_code == 200
            assert res.json()["active_scenarios"] == ["timeout_verify"]

            # Clean up
            del_res = await client.delete(
                "/api/v1/scenarios",
                headers={"Authorization": f"Bearer {admin_key}"},
            )
            assert del_res.status_code == 200

    async def test_merchant_gateway_rejects_admin_token(self):
        """Admin scenario key MUST NOT be usable as a merchant credential."""
        admin_key = settings.admin_api_key.get_secret_value()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            res = await client.post(
                "/api/v1/payment/request",
                json={
                    "merchant_id": "ipgs_merchant_test_01",
                    "amount": 2800000,
                    "currency": "toman",
                    "order_id": "test-order-01",
                    "order_code": "ORD-01",
                    "callback_url": "http://localhost:8100/api/v1/payments/callback/ipgs",
                },
                headers={"Authorization": f"Bearer {admin_key}"},
            )
            assert res.status_code == 401
            assert "Invalid or missing merchant credentials" in res.json()["detail"]

    async def test_merchant_gateway_accepts_merchant_token(self):
        merchant_key = settings.merchant_api_key.get_secret_value()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            res = await client.post(
                "/api/v1/payment/request",
                json={
                    "merchant_id": "ipgs_merchant_test_01",
                    "amount": 2800000,
                    "currency": "toman",
                    "order_id": "test-order-02",
                    "order_code": "ORD-02",
                    "callback_url": "http://localhost:8100/api/v1/payments/callback/ipgs",
                },
                headers={"Authorization": f"Bearer {merchant_key}"},
            )
            assert res.status_code == 200
            assert res.json()["code"] == 100
            assert "authority" in res.json()

    async def test_old_disclosed_merchant_key_rejected_with_401(self):
        """Disclosed legacy merchant key must no longer authenticate."""
        old_disclosed_merchant_key = "ipgs_merchant_dev_sec_k9a2m8x4w7p1q5v3"
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            res = await client.post(
                "/api/v1/payment/request",
                json={
                    "merchant_id": "ipgs_merchant_test_01",
                    "amount": 2800000,
                    "currency": "toman",
                    "order_id": "test-order-disclosed",
                    "order_code": "ORD-DISCLOSED",
                    "callback_url": "http://localhost:8100/api/v1/payments/callback/ipgs",
                },
                headers={"Authorization": f"Bearer {old_disclosed_merchant_key}"},
            )
            assert res.status_code == 401
            assert "Invalid or missing merchant credentials" in res.json()["detail"]

    async def test_old_disclosed_admin_key_rejected_with_403(self):
        """Disclosed legacy admin key must no longer authenticate for scenarios."""
        old_disclosed_admin_key = "ipgs_admin_dev_sec_z8y3x7w2v6u1t5s4"
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            res = await client.post(
                "/api/v1/scenarios",
                json={"scenario_name": "timeout_verify", "is_active": True},
                headers={"Authorization": f"Bearer {old_disclosed_admin_key}"},
            )
            assert res.status_code == 403
            assert "Admin credentials required" in res.json()["detail"]
