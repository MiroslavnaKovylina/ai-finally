from __future__ import annotations

import asyncio
import logging
import random
from collections.abc import Sequence
from typing import Callable

from .cache import PriceCache
from .provider import (
    MarketDataError,
    MarketDataProvider,
    MarketDataRateLimitError,
)

logger = logging.getLogger("finally.market")
BACKOFF_FACTOR = 2
BACKOFF_MAX_SECONDS = 60
JITTER_FRACTION = 0.2


class MarketDataService:
    def __init__(
        self,
        provider: MarketDataProvider,
        cache: PriceCache,
        symbols: Sequence[str],
        poll_interval_ms: int,
        *,
        jitter: Callable[[float, float], float] = random.uniform,
    ) -> None:
        if poll_interval_ms <= 0:
            raise ValueError("poll_interval_ms must be positive")
        self._provider = provider
        self._cache = cache
        self._symbols = tuple(symbols)
        self._interval = poll_interval_ms / 1000
        self._jitter = jitter
        self._task: asyncio.Task[None] | None = None
        self._lifecycle_lock = asyncio.Lock()
        self._consecutive_failures = 0
        self._retry_after_hint: float | None = None
        self._last_error: str | None = None
        self._closed = False

    @property
    def last_error(self) -> str | None:
        return self._last_error

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def start(self) -> None:
        async with self._lifecycle_lock:
            if self.running:
                return
            if self._closed:
                raise RuntimeError("service cannot be restarted after stop")
            await self._poll_once()
            self._task = asyncio.create_task(self._run(), name="market-data-poll")

    async def stop(self) -> None:
        async with self._lifecycle_lock:
            if self._task is not None:
                self._task.cancel()
                try:
                    await self._task
                except asyncio.CancelledError:
                    pass
                self._task = None
            if not self._closed:
                await self._provider.aclose()
                self._closed = True

    async def _run(self) -> None:
        while True:
            await asyncio.sleep(self._next_delay())
            await self._poll_once()

    def _next_delay(self) -> float:
        if self._consecutive_failures == 0:
            return self._interval
        backoff = min(
            self._interval * BACKOFF_FACTOR**self._consecutive_failures,
            BACKOFF_MAX_SECONDS,
        )
        spread = backoff * JITTER_FRACTION
        jittered = float(backoff + self._jitter(-spread, spread))
        if self._retry_after_hint is not None:
            return max(jittered, self._retry_after_hint)
        return jittered

    async def _poll_once(self) -> None:
        try:
            batch = await self._provider.get_latest(self._symbols)
        except MarketDataRateLimitError as exc:
            self._note_failure(str(exc), exc.retry_after)
        except MarketDataError as exc:
            self._note_failure(str(exc))
        except Exception:
            logger.exception("unexpected market data failure")
            self._note_failure("unexpected provider failure")
        else:
            self._cache.apply(batch)
            self._consecutive_failures = 0
            self._retry_after_hint = None
            self._last_error = None
            if batch.missing:
                logger.warning(
                    "poll missing symbols: %s", ",".join(sorted(batch.missing))
                )

    def _note_failure(self, message: str, retry_after: float | None = None) -> None:
        self._consecutive_failures += 1
        self._retry_after_hint = retry_after
        self._last_error = message
        logger.warning(
            "market data poll failed (attempt %d): %s",
            self._consecutive_failures,
            message,
        )
