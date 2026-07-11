from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from app.db import Database, init_db


@pytest.fixture
def db_path(tmp_path: Path) -> str:
    return str(tmp_path / "finally.db")


@pytest.fixture
async def db(db_path: str) -> AsyncIterator[Database]:
    handle = await init_db(db_path)
    try:
        yield handle
    finally:
        await handle.close()
