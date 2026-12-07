"""IPGS test configuration and test isolation environment."""

from __future__ import annotations

import os
import secrets

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

# Ensure independent, valid, non-placeholder test secrets are present for isolated IPGS test runs
_dyn_merch = os.environ.get("MERCHANT_API_KEY") or f"ipgs_dyn_merch_{secrets.token_hex(16)}"
_dyn_admin = os.environ.get("ADMIN_API_KEY") or f"ipgs_dyn_admin_{secrets.token_hex(16)}"
os.environ.setdefault("MERCHANT_API_KEY", _dyn_merch)
os.environ.setdefault("ADMIN_API_KEY", _dyn_admin)
# Never connect health checks to a developer's database or inherit safety mode.
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ["APP_ENV"] = "test"
os.environ["MODE"] = "test"
os.environ["BASE_URL"] = "http://localhost:8200"
os.environ["MERCHANT_ID"] = "ipgs_merchant_test_01"
os.environ["ALLOWED_CALLBACK_PREFIXES"] = '["http://localhost:8100/api/v1/payments/callback/ipgs"]'
os.environ["PAYMENT_TTL_SECONDS"] = "900"

from ipgs.db import get_ipgs_db  # noqa: E402
from ipgs.main import app  # noqa: E402
from ipgs.models import Base  # noqa: E402

# In-memory SQLite for isolated tests using StaticPool so all sessions share the in-memory database
TEST_DB_URL = "sqlite+aiosqlite:///:memory:"

ipgs_test_engine = create_async_engine(
    TEST_DB_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
    echo=False,
)
ipgs_test_session_factory = async_sessionmaker(
    bind=ipgs_test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


@pytest_asyncio.fixture(autouse=True)
async def setup_test_db():
    async with ipgs_test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with ipgs_test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


async def override_get_ipgs_db():
    async with ipgs_test_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


app.dependency_overrides[get_ipgs_db] = override_get_ipgs_db


@pytest_asyncio.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
