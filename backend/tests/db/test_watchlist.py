from __future__ import annotations

import sqlite3
import uuid

import pytest

from app.db import Database, add_watch, get_watchlist, remove_watch


async def test_add_existing_is_idempotent(db: Database) -> None:
    # AAPL is seeded, so adding it again reports created=False.
    async with db.transaction():
        entry, created = await add_watch(db, "AAPL")
    assert created is False
    assert entry.ticker == "AAPL"
    assert len(await get_watchlist(db)) == 10


async def test_remove_then_add_creates(db: Database) -> None:
    async with db.transaction():
        await remove_watch(db, "AAPL")
    assert len(await get_watchlist(db)) == 9
    async with db.transaction():
        _, created = await add_watch(db, "AAPL")
    assert created is True
    assert len(await get_watchlist(db)) == 10


async def test_remove_missing_is_idempotent(db: Database) -> None:
    async with db.transaction():
        await remove_watch(db, "AAPL")
    async with db.transaction():
        await remove_watch(db, "AAPL")
    assert len(await get_watchlist(db)) == 9


async def test_readded_ticker_orders_last_by_added_at(db: Database) -> None:
    async with db.transaction():
        await remove_watch(db, "AAPL")
    async with db.transaction():
        await add_watch(db, "AAPL")
    # Seeded rows share one timestamp (tie-broken by ticker); the re-added
    # AAPL has a later added_at and therefore sorts last.
    tickers = [item.ticker for item in await get_watchlist(db)]
    assert tickers[-1] == "AAPL"


async def test_unique_constraint_rejects_duplicate(db: Database) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        await db.conn.execute(
            "INSERT INTO watchlist (id, user_id, ticker, added_at) "
            "VALUES (?, 'default', 'AAPL', 'now')",
            (str(uuid.uuid4()),),
        )
