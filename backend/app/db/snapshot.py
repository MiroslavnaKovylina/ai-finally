from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from decimal import Decimal

from .connection import Database
from .repositories import insert_snapshot

logger = logging.getLogger("finally.db")

ValueProvider = Callable[[], Awaitable[Decimal]]
SNAPSHOT_INTERVAL_SECONDS = 60.0


class SnapshotTask:
    """Records a portfolio snapshot once per minute.

    ``value_provider`` is an async callable supplied by the app that returns the
    current total portfolio value as a Decimal. Start/stop are managed by the
    app lifespan, mirroring the market-data service.
    """

    def __init__(
        self,
        db: Database,
        value_provider: ValueProvider,
        *,
        interval_seconds: float = SNAPSHOT_INTERVAL_SECONDS,
    ) -> None:
        self._db = db
        self._value_provider = value_provider
        self._interval = interval_seconds
        self._task: asyncio.Task[None] | None = None

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def record_once(self) -> None:
        """Compute total value and write one snapshot in a serialized write."""
        total_value = await self._value_provider()
        async with self._db.transaction():
            await insert_snapshot(self._db, total_value)

    async def start(self) -> None:
        if self.running:
            return
        self._task = asyncio.create_task(self._run(), name="portfolio-snapshot")

    async def stop(self) -> None:
        if self._task is None:
            return
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
        self._task = None

    async def _run(self) -> None:
        while True:
            await asyncio.sleep(self._interval)
            try:
                await self.record_once()
            except Exception:
                logger.exception("failed to record portfolio snapshot")
