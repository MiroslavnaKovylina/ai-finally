from __future__ import annotations

from decimal import Decimal

from app.db import Database, get_snapshots, insert_snapshot
from app.db.repositories import SNAPSHOT_RETENTION


async def test_snapshots_ordered_oldest_to_newest(db: Database) -> None:
    async with db.transaction():
        await insert_snapshot(db, Decimal("10100"))
        await insert_snapshot(db, Decimal("10200"))
    snapshots = await get_snapshots(db)
    # Seed snapshot (10000) first, then the two inserts in order.
    values = [s.total_value for s in snapshots]
    assert values == [Decimal("10000.00"), Decimal("10100.00"), Decimal("10200.00")]
    recorded = [s.recorded_at for s in snapshots]
    assert recorded == sorted(recorded)


async def test_snapshot_value_rounded_to_cents(db: Database) -> None:
    async with db.transaction():
        await insert_snapshot(db, Decimal("12345.678"))
    assert (await get_snapshots(db))[-1].total_value == Decimal("12345.68")


async def test_prune_keeps_most_recent_1000(db: Database) -> None:
    async with db.transaction():
        # Seed snapshot + these inserts exceeds the retention cap.
        for i in range(SNAPSHOT_RETENTION + 5):
            await insert_snapshot(db, Decimal(10000 + i))
    snapshots = await get_snapshots(db)
    assert len(snapshots) == SNAPSHOT_RETENTION
    recorded = [s.recorded_at for s in snapshots]
    assert recorded == sorted(recorded)
