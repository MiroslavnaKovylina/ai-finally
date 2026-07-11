from __future__ import annotations

import sqlite3
import uuid
from decimal import Decimal

import pytest

from app.db import Database, insert_trade


async def _trade_count(db: Database) -> int:
    async with db.conn.execute("SELECT COUNT(*) FROM trades") as cursor:
        row = await cursor.fetchone()
    assert row is not None
    return int(row[0])


async def test_insert_trade_returns_record(db: Database) -> None:
    async with db.transaction():
        trade = await insert_trade(
            db, "AAPL", "buy", Decimal("5"), Decimal("191.234"), "2026-07-05T14:32:10Z"
        )
    assert trade.ticker == "AAPL"
    assert trade.side == "buy"
    assert trade.quantity == Decimal("5")
    assert trade.price == Decimal("191.23")  # rounded to cents
    assert trade.executed_at == "2026-07-05T14:32:10Z"


async def test_trades_are_append_only(db: Database) -> None:
    async with db.transaction():
        await insert_trade(db, "AAPL", "buy", Decimal("1"), Decimal("100"), "t1")
        await insert_trade(db, "AAPL", "sell", Decimal("1"), Decimal("110"), "t2")
        await insert_trade(db, "AAPL", "buy", Decimal("2"), Decimal("105"), "t3")
    assert await _trade_count(db) == 3


async def test_check_constraint_rejects_invalid_side(db: Database) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        await db.conn.execute(
            "INSERT INTO trades "
            "(id, user_id, ticker, side, quantity, price, executed_at) "
            "VALUES (?, 'default', 'AAPL', 'hold', 1, 100, 'now')",
            (str(uuid.uuid4()),),
        )


async def test_check_constraint_rejects_nonpositive_quantity(db: Database) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        await db.conn.execute(
            "INSERT INTO trades "
            "(id, user_id, ticker, side, quantity, price, executed_at) "
            "VALUES (?, 'default', 'AAPL', 'buy', 0, 100, 'now')",
            (str(uuid.uuid4()),),
        )
