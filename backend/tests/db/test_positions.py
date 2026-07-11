from __future__ import annotations

import sqlite3
import uuid
from decimal import Decimal

import pytest

from app.db import (
    Database,
    DatabaseError,
    get_position,
    get_positions,
    reduce_position_sell,
    upsert_position_buy,
)


async def test_buy_creates_position(db: Database) -> None:
    async with db.transaction():
        await upsert_position_buy(db, "AAPL", Decimal("10"), Decimal("100"))
    position = await get_position(db, "AAPL")
    assert position is not None
    assert position.quantity == Decimal("10")
    assert position.avg_cost == Decimal("100.00")


async def test_buy_recomputes_weighted_avg_cost(db: Database) -> None:
    async with db.transaction():
        await upsert_position_buy(db, "AAPL", Decimal("10"), Decimal("100"))
        await upsert_position_buy(db, "AAPL", Decimal("30"), Decimal("200"))
    position = await get_position(db, "AAPL")
    assert position is not None
    assert position.quantity == Decimal("40")
    # (10*100 + 30*200) / 40 = 175
    assert position.avg_cost == Decimal("175.00")


async def test_sell_reduces_and_keeps_avg_cost(db: Database) -> None:
    async with db.transaction():
        await upsert_position_buy(db, "AAPL", Decimal("10"), Decimal("100"))
        await reduce_position_sell(db, "AAPL", Decimal("4"))
    position = await get_position(db, "AAPL")
    assert position is not None
    assert position.quantity == Decimal("6")
    assert position.avg_cost == Decimal("100.00")


async def test_sell_to_zero_deletes_row(db: Database) -> None:
    async with db.transaction():
        await upsert_position_buy(db, "AAPL", Decimal("10"), Decimal("100"))
        await reduce_position_sell(db, "AAPL", Decimal("10"))
    assert await get_position(db, "AAPL") is None
    assert await get_positions(db) == []


async def test_sell_missing_position_raises(db: Database) -> None:
    with pytest.raises(DatabaseError):
        async with db.transaction():
            await reduce_position_sell(db, "AAPL", Decimal("1"))


async def test_positions_ordered_by_ticker(db: Database) -> None:
    async with db.transaction():
        await upsert_position_buy(db, "TSLA", Decimal("1"), Decimal("100"))
        await upsert_position_buy(db, "AAPL", Decimal("1"), Decimal("100"))
        await upsert_position_buy(db, "MSFT", Decimal("1"), Decimal("100"))
    tickers = [p.ticker for p in await get_positions(db)]
    assert tickers == ["AAPL", "MSFT", "TSLA"]


async def test_check_constraint_rejects_negative_quantity(db: Database) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        await db.conn.execute(
            "INSERT INTO positions "
            "(id, user_id, ticker, quantity, avg_cost, updated_at) "
            "VALUES (?, 'default', 'AAPL', -1, 100, 'now')",
            (str(uuid.uuid4()),),
        )


async def test_check_constraint_rejects_negative_cash(db: Database) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        await db.conn.execute(
            "UPDATE users_profile SET cash_balance = -1 WHERE id = 'default'"
        )
