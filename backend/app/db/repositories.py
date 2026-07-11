from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Literal

from .common import now_iso, to_money, to_qty
from .connection import Database, DatabaseError
from .models import ChatMessage, Position, Profile, Snapshot, Trade, WatchItem
from .schema import DEFAULT_USER_ID

SNAPSHOT_RETENTION = 1000
Side = Literal["buy", "sell"]


# --- profile ---------------------------------------------------------------


async def get_profile(db: Database) -> Profile:
    async with db.conn.execute(
        "SELECT id, cash_balance, created_at FROM users_profile WHERE id = ?",
        (DEFAULT_USER_ID,),
    ) as cursor:
        row = await cursor.fetchone()
    if row is None:
        raise DatabaseError("default profile is missing")
    return Profile(id=row[0], cash_balance=to_money(row[1]), created_at=row[2])


async def set_cash_balance(db: Database, amount: Decimal) -> None:
    await db.conn.execute(
        "UPDATE users_profile SET cash_balance = ? WHERE id = ?",
        (float(to_money(amount)), DEFAULT_USER_ID),
    )


# --- positions -------------------------------------------------------------


async def get_positions(db: Database) -> list[Position]:
    async with db.conn.execute(
        "SELECT ticker, quantity, avg_cost, updated_at FROM positions "
        "WHERE user_id = ? ORDER BY ticker",
        (DEFAULT_USER_ID,),
    ) as cursor:
        rows = await cursor.fetchall()
    return [Position(r[0], to_qty(r[1]), to_money(r[2]), r[3]) for r in rows]


async def get_position(db: Database, ticker: str) -> Position | None:
    async with db.conn.execute(
        "SELECT ticker, quantity, avg_cost, updated_at FROM positions "
        "WHERE user_id = ? AND ticker = ?",
        (DEFAULT_USER_ID, ticker),
    ) as cursor:
        row = await cursor.fetchone()
    if row is None:
        return None
    return Position(row[0], to_qty(row[1]), to_money(row[2]), row[3])


async def upsert_position_buy(
    db: Database, ticker: str, qty: Decimal, price: Decimal
) -> None:
    """Add shares, recomputing avg_cost as the weighted average of the
    existing position and the new purchase."""
    existing = await get_position(db, ticker)
    now = now_iso()
    if existing is None:
        await db.conn.execute(
            "INSERT INTO positions "
            "(id, user_id, ticker, quantity, avg_cost, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), DEFAULT_USER_ID, ticker, float(qty),
             float(to_money(price)), now),
        )
        return
    new_qty = existing.quantity + qty
    new_avg = (existing.quantity * existing.avg_cost + qty * price) / new_qty
    await db.conn.execute(
        "UPDATE positions SET quantity = ?, avg_cost = ?, updated_at = ? "
        "WHERE user_id = ? AND ticker = ?",
        (float(new_qty), float(to_money(new_avg)), now, DEFAULT_USER_ID, ticker),
    )


async def reduce_position_sell(db: Database, ticker: str, qty: Decimal) -> None:
    """Reduce a position by qty, deleting the row when it reaches zero."""
    existing = await get_position(db, ticker)
    if existing is None:
        raise DatabaseError(f"no position for {ticker}")
    new_qty = existing.quantity - qty
    if new_qty <= 0:
        await db.conn.execute(
            "DELETE FROM positions WHERE user_id = ? AND ticker = ?",
            (DEFAULT_USER_ID, ticker),
        )
        return
    await db.conn.execute(
        "UPDATE positions SET quantity = ?, updated_at = ? "
        "WHERE user_id = ? AND ticker = ?",
        (float(new_qty), now_iso(), DEFAULT_USER_ID, ticker),
    )


# --- trades ----------------------------------------------------------------


async def insert_trade(
    db: Database,
    ticker: str,
    side: Side,
    qty: Decimal,
    price: Decimal,
    executed_at: str,
) -> Trade:
    trade_id = str(uuid.uuid4())
    quantity = to_qty(qty)
    unit_price = to_money(price)
    await db.conn.execute(
        "INSERT INTO trades "
        "(id, user_id, ticker, side, quantity, price, executed_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (trade_id, DEFAULT_USER_ID, ticker, side, float(quantity),
         float(unit_price), executed_at),
    )
    return Trade(
        id=trade_id,
        ticker=ticker,
        side=side,
        quantity=quantity,
        price=unit_price,
        executed_at=executed_at,
    )


# --- watchlist -------------------------------------------------------------


async def get_watchlist(db: Database) -> list[WatchItem]:
    async with db.conn.execute(
        "SELECT ticker, added_at FROM watchlist WHERE user_id = ? "
        "ORDER BY added_at, ticker",
        (DEFAULT_USER_ID,),
    ) as cursor:
        rows = await cursor.fetchall()
    return [WatchItem(r[0], r[1]) for r in rows]


async def add_watch(db: Database, ticker: str) -> tuple[WatchItem, bool]:
    """Idempotently add a ticker. Returns (entry, created)."""
    async with db.conn.execute(
        "SELECT ticker, added_at FROM watchlist WHERE user_id = ? AND ticker = ?",
        (DEFAULT_USER_ID, ticker),
    ) as cursor:
        row = await cursor.fetchone()
    if row is not None:
        return WatchItem(row[0], row[1]), False
    now = now_iso()
    await db.conn.execute(
        "INSERT INTO watchlist (id, user_id, ticker, added_at) VALUES (?, ?, ?, ?)",
        (str(uuid.uuid4()), DEFAULT_USER_ID, ticker, now),
    )
    return WatchItem(ticker, now), True


async def remove_watch(db: Database, ticker: str) -> None:
    """Idempotently remove a ticker from the watchlist."""
    await db.conn.execute(
        "DELETE FROM watchlist WHERE user_id = ? AND ticker = ?",
        (DEFAULT_USER_ID, ticker),
    )


# --- snapshots -------------------------------------------------------------


async def insert_snapshot(db: Database, total_value: Decimal) -> None:
    """Record a portfolio value snapshot, pruning to the most recent rows."""
    await db.conn.execute(
        "INSERT INTO portfolio_snapshots (id, user_id, total_value, recorded_at) "
        "VALUES (?, ?, ?, ?)",
        (str(uuid.uuid4()), DEFAULT_USER_ID, float(to_money(total_value)), now_iso()),
    )
    await db.conn.execute(
        "DELETE FROM portfolio_snapshots WHERE user_id = ? AND rowid NOT IN ("
        "SELECT rowid FROM portfolio_snapshots WHERE user_id = ? "
        "ORDER BY rowid DESC LIMIT ?)",
        (DEFAULT_USER_ID, DEFAULT_USER_ID, SNAPSHOT_RETENTION),
    )


async def get_snapshots(db: Database) -> list[Snapshot]:
    """Return snapshots oldest to newest by insertion order (rowid)."""
    async with db.conn.execute(
        "SELECT total_value, recorded_at FROM portfolio_snapshots "
        "WHERE user_id = ? ORDER BY rowid",
        (DEFAULT_USER_ID,),
    ) as cursor:
        rows = await cursor.fetchall()
    return [Snapshot(to_money(r[0]), r[1]) for r in rows]


# --- chat ------------------------------------------------------------------


async def get_recent_messages(db: Database, limit: int) -> list[ChatMessage]:
    """Return the most recent messages, ordered oldest to newest.

    Orders by insertion order (rowid) so same-timestamp messages stay in the
    order they were written.
    """
    async with db.conn.execute(
        "SELECT id, role, content, actions, created_at FROM chat_messages "
        "WHERE user_id = ? ORDER BY rowid DESC LIMIT ?",
        (DEFAULT_USER_ID, limit),
    ) as cursor:
        rows = list(await cursor.fetchall())
    return [ChatMessage(r[0], r[1], r[2], r[3], r[4]) for r in reversed(rows)]


async def insert_message(
    db: Database, role: str, content: str, actions_json: str | None
) -> None:
    await db.conn.execute(
        "INSERT INTO chat_messages (id, user_id, role, content, actions, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (str(uuid.uuid4()), DEFAULT_USER_ID, role, content, actions_json, now_iso()),
    )
