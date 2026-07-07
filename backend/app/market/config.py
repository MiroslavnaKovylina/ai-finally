from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping

from .models import DataRecency


def _positive_int(env: Mapping[str, str], name: str, default: int) -> int:
    raw = env.get(name)
    try:
        value = default if raw is None or not raw.strip() else int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be a positive integer") from exc
    if value <= 0:
        raise ValueError(f"{name} must be a positive integer")
    return value


def _nonnegative_int(env: Mapping[str, str], name: str, default: int) -> int:
    raw = env.get(name)
    try:
        value = default if raw is None or not raw.strip() else int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be a non-negative integer") from exc
    if value < 0:
        raise ValueError(f"{name} must be a non-negative integer")
    return value


@dataclass(frozen=True, slots=True)
class MarketDataSettings:
    massive_api_key: str | None = None
    massive_poll_interval_ms: int = 15_000
    market_data_interval_ms: int = 500
    market_data_timeout_ms: int = 5_000
    price_stale_after_ms: int | None = None
    massive_data_recency: DataRecency = DataRecency.UNKNOWN
    simulator_seed: int | None = None
    simulator_history_days: int = 30

    def __post_init__(self) -> None:
        for name in (
            "massive_poll_interval_ms",
            "market_data_interval_ms",
            "market_data_timeout_ms",
        ):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")
        if self.simulator_history_days < 0:
            raise ValueError("simulator_history_days must be non-negative")
        if self.massive_data_recency not in {
            DataRecency.REAL_TIME,
            DataRecency.DELAYED,
            DataRecency.UNKNOWN,
        }:
            raise ValueError("Massive recency must be real_time, delayed, or unknown")
        if (
            self.price_stale_after_ms is not None
            and self.price_stale_after_ms <= self.active_poll_interval_ms
        ):
            raise ValueError("PRICE_STALE_AFTER_MS must exceed the poll interval")

    @property
    def uses_massive(self) -> bool:
        return bool((self.massive_api_key or "").strip())

    @property
    def active_poll_interval_ms(self) -> int:
        return (
            self.massive_poll_interval_ms
            if self.uses_massive
            else self.market_data_interval_ms
        )

    @property
    def stale_after_ms(self) -> int:
        return self.price_stale_after_ms or 2 * self.active_poll_interval_ms

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "MarketDataSettings":
        source = os.environ if env is None else env
        interval = _positive_int(source, "MASSIVE_POLL_INTERVAL_MS", 15_000)
        simulator_interval = _positive_int(source, "MARKET_DATA_INTERVAL_MS", 500)
        timeout = _positive_int(source, "MARKET_DATA_TIMEOUT_MS", 5_000)
        history_days = _nonnegative_int(source, "SIMULATOR_HISTORY_DAYS", 30)
        stale_raw = source.get("PRICE_STALE_AFTER_MS", "").strip()
        seed_raw = source.get("SIMULATOR_SEED", "").strip()
        recency_raw = source.get("MASSIVE_DATA_RECENCY", "unknown").strip().lower()
        try:
            recency = DataRecency(recency_raw)
        except ValueError as exc:
            raise ValueError(
                "MASSIVE_DATA_RECENCY must be real_time, delayed, or unknown"
            ) from exc
        try:
            stale = int(stale_raw) if stale_raw else None
            seed = int(seed_raw) if seed_raw else None
        except ValueError as exc:
            raise ValueError(
                "PRICE_STALE_AFTER_MS and SIMULATOR_SEED must be integers"
            ) from exc
        return cls(
            massive_api_key=source.get("MASSIVE_API_KEY"),
            massive_poll_interval_ms=interval,
            market_data_interval_ms=simulator_interval,
            market_data_timeout_ms=timeout,
            price_stale_after_ms=stale,
            massive_data_recency=recency,
            simulator_seed=seed,
            simulator_history_days=history_days,
        )
