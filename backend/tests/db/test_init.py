from __future__ import annotations

from decimal import Decimal

import aiosqlite
import pytest

from app.db import (
    Database,
    DatabaseError,
    get_profile,
    get_snapshots,
    get_watchlist,
    init_db,
    set_cash_balance,
)
from app.db.schema import SCHEMA_VERSION, SEED_TICKERS


async def _user_version(db_path: str) -> int:
    conn = await aiosqlite.connect(db_path, isolation_level=None)
    async with conn.execute("PRAGMA user_version") as cursor:
        row = await cursor.fetchone()
    await conn.close()
    return int(row[0]) if row else 0


async def test_seed_correctness(db: Database, db_path: str) -> None:
    assert db.just_seeded is True
    profile = await get_profile(db)
    assert profile.id == "default"
    assert profile.cash_balance == Decimal("10000.00")

    watch = await get_watchlist(db)
    assert {item.ticker for item in watch} == set(SEED_TICKERS)
    assert len(watch) == len(SEED_TICKERS)

    snapshots = await get_snapshots(db)
    assert len(snapshots) == 1
    assert snapshots[0].total_value == Decimal("10000.00")

    assert await _user_version(db_path) == SCHEMA_VERSION


async def test_init_is_idempotent(db_path: str) -> None:
    first = await init_db(db_path)
    assert first.just_seeded is True
    # Mutate state so a re-seed would be detectable.
    async with first.transaction():
        await set_cash_balance(first, Decimal("4200.00"))
    await first.close()

    second = await init_db(db_path)
    assert second.just_seeded is False
    assert (await get_profile(second)).cash_balance == Decimal("4200.00")
    assert len(await get_watchlist(second)) == len(SEED_TICKERS)
    assert len(await get_snapshots(second)) == 1
    await second.close()


async def test_incompatible_version_fails_clearly(db_path: str) -> None:
    conn = await aiosqlite.connect(db_path, isolation_level=None)
    await conn.execute("PRAGMA user_version = 99")
    await conn.close()
    with pytest.raises(DatabaseError):
        await init_db(db_path)


async def test_partial_database_fails_clearly(db_path: str) -> None:
    conn = await aiosqlite.connect(db_path, isolation_level=None)
    await conn.execute("CREATE TABLE positions (id TEXT)")
    await conn.close()
    with pytest.raises(DatabaseError):
        await init_db(db_path)


async def test_corrupt_database_fails_clearly(db_path: str) -> None:
    with open(db_path, "wb") as handle:
        handle.write(b"this is definitely not a sqlite database")
    with pytest.raises(DatabaseError):
        await init_db(db_path)
