"""IPGS Independent Database Store and Models.

Completely isolated persistent SQLite store.
Never imports merchant models or connects to a merchant database.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import declarative_base

Base = declarative_base()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class IPGSTransaction(Base):
    """Authoritative persistent record of a payment transaction at IPGS."""

    __tablename__ = "ipgs_transactions"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    authority = Column(String(128), unique=True, nullable=False, index=True)
    merchant_id = Column(String(128), nullable=False, index=True)
    merchant_order_id = Column(String(128), nullable=False, index=True)
    merchant_order_code = Column(String(128), nullable=False)
    amount = Column(Integer, nullable=False)  # Stored integer amount in transaction currency
    currency = Column(String(20), nullable=False, default="toman")
    callback_url = Column(String(512), nullable=False)
    description = Column(String(255), nullable=True)

    # Status: initiated | paid | declined | cancelled | expired | refunded
    status = Column(String(50), nullable=False, default="initiated", index=True)

    # Fulfillment / verification receipt evidence
    ref_id = Column(String(128), unique=True, nullable=True, index=True)
    card_pan_masked = Column(String(30), nullable=True)  # Fictional, e.g. 502229******1234
    card_hash = Column(String(64), nullable=True)
    rrn = Column(String(64), nullable=True)

    # Verification tracking
    verification_count = Column(Integer, nullable=False, default=0)
    verified_at = Column(DateTime(timezone=True), nullable=True)

    # Refund tracking (simulated contract)
    is_refunded = Column(Integer, nullable=False, default=0)  # 0 or 1
    refund_ref = Column(String(128), nullable=True)
    refund_amount = Column(Integer, nullable=True)
    refund_reason = Column(String(255), nullable=True)
    refund_idempotency_key = Column(String(128), nullable=True)
    refunded_at = Column(DateTime(timezone=True), nullable=True)

    # Metadata & injected scenario control per transaction
    scenario_override = Column(String(100), nullable=True)

    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class IPGSScenarioSetting(Base):
    """Global or target-specific scenario configuration for fault injection."""

    __tablename__ = "ipgs_scenario_settings"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    scenario_name = Column(String(100), unique=True, nullable=False)
    is_active = Column(Integer, nullable=False, default=1)  # 1 active, 0 inactive
    target_authority = Column(String(128), nullable=True)  # If restricted to specific authority
    params_json = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class Merchant(Base):
    """Provisioned sandbox merchants. API secrets are never stored in plaintext."""

    __tablename__ = "ipgs_merchants"
    merchant_id = Column(String(128), primary_key=True)
    name = Column(String(128), nullable=False)
    api_key_hash = Column(String(64), unique=True, nullable=False, index=True)
    callback_urls_json = Column(Text, nullable=False)
    is_active = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class PaymentRequestKey(Base):
    """Separate table keeps existing transaction databases compatible."""

    __tablename__ = "ipgs_payment_request_keys"
    __table_args__ = (UniqueConstraint("merchant_id", "key", name="uq_merchant_request_key"),)
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    merchant_id = Column(String(128), nullable=False)
    key = Column(String(128), nullable=False)
    fingerprint = Column(String(64), nullable=False)
    authority = Column(String(128), nullable=False)
