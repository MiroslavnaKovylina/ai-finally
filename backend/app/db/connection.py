from __future__ import annotations

import asyncio
import sqlite3
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import aiosqlite

from .common import now_iso
from .schema import (
    DEFAULT_USER_ID,
    INITIAL_CASH,
    SCHEMA_SQL,
    SCHEMA_VERSION,
    SEED_TICKERS,
    TABLE_NAMES,
)

BUSY_TIMEOUT_MS = 5000


class DatabaseError(RuntimeError):
    """Raised when the database is incompatible, partial, or corrupt."""


class Database:
    """Handle around a single aiosqlite connection.

    Runs in SQLite autocommit mode (``isolation_level=None``): standalone
    statements persist immediately, while ``transaction()`` wraps a set of
    writes in an explicit BEGIN/COMMIT guarded by a shared write lock so
    concurrent writers serialize instead of failing with SQLITE_BUSY. Every
    write must go through ``transaction()``; repositories only execute
    statements and never commit or lock themselves.
    """

    def __init__(self, conn: aiosqlite.Connection, *, just_seeded: bool) -> None:
        self._conn = conn
        self.write_lock = asyncio.Lock()
        self.just_seeded = just_seeded

    @property
    def conn(self) -> aiosqlite.Connection:
        return self._conn

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[aiosqlite.Connection]:
        """Serialize and wrap a set of writes in one atomic transaction."""
        async with self.write_lock:
            await self._conn.execute("BEGIN")
            try:
                yield self._conn
            except BaseException:
                await self._conn.rollback()
                raise
            await self._conn.commit()

    async def close(self) -> None:
        await self._conn.close()


async def _user_version(conn: aiosqlite.Connection) -> int:
    async with conn.execute("PRAGMA user_version") as cursor:
        row = await cursor.fetchone()
    return int(row[0]) if row else 0


async def _existing_tables(conn: aiosqlite.Connection) -> set[str]:
    async with conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'"
    ) as cursor:
        rows = await cursor.fetchall()
    return {str(row[0]) for row in rows}


async def _create_and_seed(conn: aiosqlite.Connection) -> None:
    await conn.executescript(SCHEMA_SQL)
    now = now_iso()
    await conn.execute(
        "INSERT INTO users_profile (id, cash_balance, created_at) VALUES (?, ?, ?)",
        (DEFAULT_USER_ID, INITIAL_CASH, now),
    )
    await conn.executemany(
        "INSERT INTO watchlist (id, user_id, ticker, added_at) VALUES (?, ?, ?, ?)",
        [
            (str(uuid.uuid4()), DEFAULT_USER_ID, ticker, now)
            for ticker in SEED_TICKERS
        ],
    )
    await conn.execute(
        "INSERT INTO portfolio_snapshots (id, user_id, total_value, recorded_at) "
        "VALUES (?, ?, ?, ?)",
        (str(uuid.uuid4()), DEFAULT_USER_ID, INITIAL_CASH, now),
    )
    await conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


async def init_db(db_path: str) -> Database:
    """Open the database, apply PRAGMAs, and idempotently create+seed schema.

    Returns a ``Database`` handle. ``handle.just_seeded`` is True only when this
    call created a fresh database, letting the app skip the redundant startup
    snapshot. Raises ``DatabaseError`` for an incompatible, partial, or corrupt
    database.
    """
    conn = await aiosqlite.connect(db_path, isolation_level=None)
    try:
        await conn.execute("PRAGMA journal_mode = WAL")
        await conn.execute("PRAGMA foreign_keys = ON")
        await conn.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
        version = await _user_version(conn)
        tables = await _existing_tables(conn)
        if version == SCHEMA_VERSION:
            just_seeded = False
        elif version == 0 and not (tables & TABLE_NAMES):
            await _create_and_seed(conn)
            just_seeded = True
        else:
            raise DatabaseError(
                f"incompatible database at {db_path!r} (user_version={version})"
            )
    except sqlite3.DatabaseError as exc:
        await conn.close()
        raise DatabaseError(f"cannot open database at {db_path!r}: {exc}") from exc
    except BaseException:
        await conn.close()
        raise
    return Database(conn, just_seeded=just_seeded)
