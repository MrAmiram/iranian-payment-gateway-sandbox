"""IPGS (Iranian Payment Gateway Sandbox) Configuration.

Independent configuration for the standalone test payment gateway.
"""

from __future__ import annotations

from pydantic import AliasChoices, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

KNOWN_PLACEHOLDER_SECRETS = {
    "ipgs_secret_key_dev_test_998877",
    "ipgs_admin_scenario_secret_112233",
    "ipgs_admin_secret_scenario_control_key_112233",
    "ipgs_merchant_dev_sec_k9a2m8x4w7p1q5v3",
    "ipgs_admin_dev_sec_z8y3x7w2v6u1t5s4",
    "ipgs_merchant_test_sec_k9a2m8x4w7p1q5v3",
    "change_me",
    "changeme",
    "secret",
}

PLACEHOLDER_SUBSTRINGS = (
    "placeholder",
    "changeme",
    "change-me",
    "replace_with",
    "replace-with",
    "replace_me",
    "replace-me",
    "your_ipgs",
    "your_merchant",
    "your_admin",
)


class IPGSSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "IPGS - Iranian Payment Gateway Sandbox"
    app_env: str = "test"
    host: str = "0.0.0.0"
    port: int = 8200
    base_url: str = "http://localhost:8200"

    # Persistent store: isolated SQLite database file
    database_url: str = "sqlite+aiosqlite:///./data/ipgs.db"

    # Merchant Authentication credentials
    # Non-executable defaults: independently supplied secrets required at startup
    merchant_id: str = "ipgs_merchant_test_01"
    merchant_name: str = "فروشگاه آزمایشی IPGS"
    payment_ttl_seconds: int = Field(default=900, ge=30, le=86400)
    cors_origins: list[str] = Field(default=[])
    merchant_api_key: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("merchant_api_key", "ipgs_merchant_api_key"),
    )
    admin_api_key: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("admin_api_key", "ipgs_admin_api_key"),
    )

    # Exact callback origin/path allowlist; legacy variable name is retained.
    # Rejects arbitrary redirect targets from clients to prevent open redirects.
    allowed_callback_prefixes: list[str] = Field(
        default=[
            "http://localhost:8100/api/v1/payments/callback/ipgs",
            "http://127.0.0.1:8100/api/v1/payments/callback/ipgs",
            "http://localhost:8080/api/v1/payments/callback/ipgs",
            "http://backend_api:8000/api/v1/payments/callback/ipgs",
            "http://testserver/api/v1/payments/callback/ipgs",
            "https://merchant.test/api/v1/payments/callback/ipgs",
        ]
    )

    # Gateway behavioral defaults
    currency_unit: str = "toman"  # "toman" or "rial"
    mode: str = "test"  # Always test mode; live mode is strictly forbidden for IPGS

    @model_validator(mode="after")
    def validate_safety(self) -> "IPGSSettings":
        if self.app_env.strip().lower() in {"production", "prod", "live"}:
            raise ValueError("IPGS (Iranian Payment Gateway Sandbox) gateway cannot run in production.")
        if self.mode.strip().lower() != "test":
            raise ValueError("IPGS mode must be 'test'. Live mode is strictly forbidden.")
        from urllib.parse import urlsplit

        url = urlsplit(self.base_url)
        if (
            url.scheme not in {"http", "https"}
            or not url.hostname
            or url.query
            or url.fragment
            or url.username
            or url.password is not None
            or url.port == 0
            or url.path not in {"", "/"}
            or any(char.isspace() or char == "\\" for char in self.base_url)
        ):
            raise ValueError("BASE_URL must be an HTTP(S) origin without a path or credentials.")
        self.base_url = self.base_url.rstrip("/")
        if self.currency_unit not in {"toman", "rial"}:
            raise ValueError("CURRENCY_UNIT must be toman or rial.")
        return self

    @model_validator(mode="after")
    def validate_secrets(self) -> "IPGSSettings":
        m_val = self.merchant_api_key.get_secret_value().strip()
        a_val = self.admin_api_key.get_secret_value().strip()

        if not m_val:
            raise ValueError("IPGS merchant_api_key is required and cannot be empty.")
        if not a_val:
            raise ValueError("IPGS admin_api_key is required and cannot be empty.")

        if len(m_val) < 16:
            raise ValueError(
                f"IPGS merchant_api_key must be at least 16 characters, got length {len(m_val)}."
            )
        if len(a_val) < 16:
            raise ValueError(f"IPGS admin_api_key must be at least 16 characters, got length {len(a_val)}.")

        def is_placeholder(val: str) -> bool:
            v_lower = val.lower()
            if v_lower in KNOWN_PLACEHOLDER_SECRETS:
                return True
            return any(token in v_lower for token in PLACEHOLDER_SUBSTRINGS)

        if is_placeholder(m_val):
            raise ValueError(
                "IPGS merchant_api_key must be an independently supplied secret, not a placeholder."
            )
        if is_placeholder(a_val):
            raise ValueError(
                "IPGS admin_api_key must be an independently supplied secret, not a placeholder."
            )

        if m_val == a_val:
            raise ValueError("IPGS merchant_api_key and admin_api_key must not be identical.")

        if (
            m_val != self.merchant_api_key.get_secret_value()
            or a_val != self.admin_api_key.get_secret_value()
        ):
            raise ValueError("IPGS secrets must not contain surrounding whitespace.")

        return self


settings = IPGSSettings()
