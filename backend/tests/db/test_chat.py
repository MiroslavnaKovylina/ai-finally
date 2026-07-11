from __future__ import annotations

import sqlite3
import uuid

import pytest

from app.db import Database, get_recent_messages, insert_message


async def test_insert_and_read_oldest_first(db: Database) -> None:
    async with db.transaction():
        await insert_message(db, "user", "buy 5 AAPL", None)
        await insert_message(db, "assistant", "Bought 5 AAPL.", '{"trades": []}')
    messages = await get_recent_messages(db, 100)
    assert [(m.role, m.content) for m in messages] == [
        ("user", "buy 5 AAPL"),
        ("assistant", "Bought 5 AAPL."),
    ]
    assert messages[0].actions is None
    assert messages[1].actions == '{"trades": []}'


async def test_limit_returns_most_recent_in_order(db: Database) -> None:
    async with db.transaction():
        for i in range(5):
            await insert_message(db, "user", f"m{i}", None)
    messages = await get_recent_messages(db, 2)
    assert [m.content for m in messages] == ["m3", "m4"]


async def test_check_constraint_rejects_invalid_role(db: Database) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        await db.conn.execute(
            "INSERT INTO chat_messages "
            "(id, user_id, role, content, actions, created_at) "
            "VALUES (?, 'default', 'system', 'x', NULL, 'now')",
            (str(uuid.uuid4()),),
        )
