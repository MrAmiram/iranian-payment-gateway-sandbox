"""Credential scopes and exact callback URL validation."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit

from fastapi import Depends, HTTPException, Security
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ipgs.config import settings
from ipgs.db import get_ipgs_db
from ipgs.models import Merchant

bearer = HTTPBearer(auto_error=False, scheme_name="BearerAuth")
merchant_header = APIKeyHeader(name="X-API-Key", auto_error=False, scheme_name="MerchantKey")
admin_header = APIKeyHeader(name="X-Admin-Key", auto_error=False, scheme_name="AdminKey")


def hash_key(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def callback_identity(value: str) -> tuple:
    """Only an explicit HTTP(S) origin and exact path; queries may carry order state."""
    if re.search(r"[\s\\\x00-\x1f\x7f]", value):
        raise ValueError("Callback URL contains unsafe characters.")
    try:
        parts = urlsplit(value)
        if (
            parts.scheme not in {"http", "https"}
            or not parts.hostname
            or parts.username is not None
            or parts.password is not None
            or parts.fragment
        ):
            raise ValueError("Use an absolute HTTP(S) callback without credentials or fragments.")
        # Reject browser path normalization ambiguities and encoded separators.
        decoded = unquote(parts.path)
        if (
            "\\" in decoded
            or "//" in decoded
            or re.search(r"[\x00-\x20\x7f]", decoded)
            or any(segment in {".", ".."} for segment in decoded.split("/"))
            or "%" in decoded
            or decoded != parts.path
        ):
            raise ValueError("Use a plain callback path without encoded or relative segments.")
        port = parts.port if parts.port is not None else (443 if parts.scheme == "https" else 80)
        if port < 1:
            raise ValueError("Callback port must be between 1 and 65535.")
        return parts.scheme.lower(), parts.hostname.lower(), port, parts.path or "/"
    except (ValueError, UnicodeError) as exc:
        raise ValueError("Invalid callback URL.") from exc


def validate_callback_url(callback_url: str, allowed_urls: list[str]) -> None:
    try:
        identity = callback_identity(callback_url)
        if any(identity == callback_identity(url) for url in allowed_urls):
            return
    except ValueError:
        pass
    raise HTTPException(
        400, "Callback URL is not in the configured merchant allowlist (exact origin and path)."
    )


@dataclass(frozen=True)
class MerchantContext:
    merchant_id: str
    name: str
    callback_urls: list[str]


async def verify_merchant_auth(
    credentials: HTTPAuthorizationCredentials | None = Security(bearer),
    x_api_key: str | None = Security(merchant_header),
    db: AsyncSession = Depends(get_ipgs_db),
) -> MerchantContext:
    token = credentials.credentials if credentials else x_api_key
    if token:
        if hmac.compare_digest(token.encode(), settings.merchant_api_key.get_secret_value().encode()):
            return MerchantContext(
                settings.merchant_id, settings.merchant_name, settings.allowed_callback_prefixes
            )
        merchant = await db.scalar(select(Merchant).where(Merchant.api_key_hash == hash_key(token)))
        if merchant and merchant.is_active:
            return MerchantContext(
                merchant.merchant_id, merchant.name, json.loads(merchant.callback_urls_json)
            )
    raise HTTPException(
        401, "Invalid or missing merchant credentials.", headers={"WWW-Authenticate": "Bearer"}
    )


def verify_admin_auth(
    credentials: HTTPAuthorizationCredentials | None = Security(bearer),
    x_admin_key: str | None = Security(admin_header),
) -> None:
    token = credentials.credentials if credentials else x_admin_key
    if not token:
        raise HTTPException(401, "Admin credentials required.", headers={"WWW-Authenticate": "Bearer"})
    if not hmac.compare_digest(token.encode(), settings.admin_api_key.get_secret_value().encode()):
        raise HTTPException(403, "Admin credentials required.")


def require_merchant(merchant_id: str, context: MerchantContext) -> None:
    if merchant_id != context.merchant_id:
        raise HTTPException(403, "Merchant code does not belong to these API credentials.")
