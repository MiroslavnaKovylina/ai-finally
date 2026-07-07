from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Literal, Sequence

from .clock import Clock
from .models import BatchResult, DataRecency, PriceObservation

PriceStatus = Literal["pending", "available", "stale"]


@dataclass(frozen=True, slots=True)
class CachedPrice:
    symbol: str
    price: Decimal
    previous_price: Decimal
    as_of: datetime | None
    received_at: datetime
    source: str
    recency: DataRecency

    @property
    def direction(self) -> Literal["up", "down", "flat"]:
        if self.price > self.previous_price:
            return "up"
        if self.price < self.previous_price:
            return "down"
        return "flat"


class PriceUnavailableError(Exception):
    def __init__(self, symbol: str, status: PriceStatus) -> None:
        super().__init__(f"price for {symbol} is {status}")
        self.symbol = symbol
        self.status = status


class PriceCache:
    def __init__(
        self, symbols: Sequence[str], stale_after_ms: int, clock: Clock
    ) -> None:
        if not symbols or len(set(symbols)) != len(symbols):
            raise ValueError("cache symbols must be non-empty and unique")
        if stale_after_ms <= 0:
            raise ValueError("stale_after_ms must be positive")
        self._symbols = tuple(symbols)
        self._stale_after = timedelta(milliseconds=stale_after_ms)
        self._clock = clock
        self._entries: dict[str, CachedPrice] = {}
        self._listeners: set[asyncio.Queue[list[CachedPrice]]] = set()

    @property
    def subscriber_count(self) -> int:
        return len(self._listeners)

    def apply(self, batch: BatchResult[PriceObservation]) -> list[CachedPrice]:
        changed: list[CachedPrice] = []
        unknown = (set(batch.values) | set(batch.missing)) - set(self._symbols)
        if unknown:
            raise ValueError(f"cache does not support {sorted(unknown)!r}")
        for symbol, observation in batch.values.items():
            if observation.symbol != symbol:
                raise ValueError("batch key does not match observation symbol")
            if observation.received_at > self._clock.now_utc():
                raise ValueError("observation receipt time cannot be in the future")
            existing = self._entries.get(symbol)
            did_change = existing is None or existing.price != observation.price
            entry = CachedPrice(
                symbol=symbol,
                price=observation.price,
                previous_price=(
                    existing.price
                    if existing is not None and did_change
                    else existing.previous_price
                    if existing is not None
                    else observation.price
                ),
                as_of=observation.as_of,
                received_at=observation.received_at,
                source=observation.source,
                recency=observation.recency,
            )
            self._entries[symbol] = entry
            if did_change:
                changed.append(entry)
        if changed:
            for queue in tuple(self._listeners):
                queue.put_nowait(changed)
        return changed

    def get(self, symbol: str) -> CachedPrice | None:
        return self._entries.get(symbol)

    def snapshot(self) -> list[CachedPrice]:
        return [
            self._entries[symbol] for symbol in self._symbols if symbol in self._entries
        ]

    def status(self, symbol: str) -> PriceStatus:
        entry = self._entries.get(symbol)
        if entry is None:
            return "pending"
        age = self._clock.now_utc() - entry.received_at
        return "available" if age <= self._stale_after else "stale"

    def all_fresh(self) -> bool:
        return all(self.status(symbol) == "available" for symbol in self._symbols)

    def fresh_price(self, symbol: str) -> CachedPrice:
        status = self.status(symbol)
        if status != "available":
            raise PriceUnavailableError(symbol, status)
        return self._entries[symbol]

    def subscribe(self) -> asyncio.Queue[list[CachedPrice]]:
        queue: asyncio.Queue[list[CachedPrice]] = asyncio.Queue()
        self._listeners.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[list[CachedPrice]]) -> None:
        self._listeners.discard(queue)
