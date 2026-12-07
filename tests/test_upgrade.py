"""Startup adds new tables while preserving records in a v1-shaped database."""

from sqlalchemy import inspect, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from ipgs import db as database_module
from ipgs.models import Base, IPGSScenarioSetting, IPGSTransaction


async def test_existing_database_is_preserved(tmp_path, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'legacy.db').as_posix()}")
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(lambda sync: IPGSTransaction.__table__.create(sync))
            await conn.run_sync(lambda sync: IPGSScenarioSetting.__table__.create(sync))
        async with factory() as db:
            db.add(
                IPGSTransaction(
                    authority="IPGS-AUTH-LEGACY",
                    merchant_id="legacy",
                    merchant_order_id="order-1",
                    merchant_order_code="ORDER-1",
                    amount=100000,
                    currency="toman",
                    callback_url="http://localhost:3000/callback",
                )
            )
            await db.commit()
        monkeypatch.setattr(database_module, "engine", engine)
        await database_module.init_db()
        await database_module.init_db()
        async with engine.connect() as conn:
            tables = await conn.run_sync(lambda sync: inspect(sync).get_table_names())
        assert set(Base.metadata.tables).issubset(tables)
        async with factory() as db:
            record = await db.scalar(
                select(IPGSTransaction).where(IPGSTransaction.authority == "IPGS-AUTH-LEGACY")
            )
            assert record.amount == 100000 and record.merchant_id == "legacy"
    finally:
        await engine.dispose()
