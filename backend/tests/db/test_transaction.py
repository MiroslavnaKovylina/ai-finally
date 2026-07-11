from __future__ import annotations

import asyncio
from decimal import Decimal

import pytest

from app.db import Database, get_profile, set_cash_balance


async def test_transaction_serializes_concurrent_writers(db: Database) -> None:
    """Concurrent read-modify-write must not lose updates or raise SQLITE_BUSY.

    Without the shared write lock, interleaved BEGINs on the single connection
    would either lose updates or fail; serialization yields an exact sum.
    """

    async def bump() -> None:
        async with db.transaction():
            profile = await get_profile(db)
            await set_cash_balance(db, profile.cash_balance + Decimal("1"))

    await asyncio.gather(*(bump() for _ in range(25)))
    assert (await get_profile(db)).cash_balance == Decimal("10025.00")


async def test_transaction_rolls_back_on_error(db: Database) -> None:
    before = (await get_profile(db)).cash_balance
    with pytest.raises(RuntimeError):
        async with db.transaction():
            await set_cash_balance(db, Decimal("1.00"))
            raise RuntimeError("boom")
    assert (await get_profile(db)).cash_balance == before


async def test_transaction_commits_on_success(db: Database) -> None:
    async with db.transaction():
        await set_cash_balance(db, Decimal("777.00"))
    assert (await get_profile(db)).cash_balance == Decimal("777.00")
