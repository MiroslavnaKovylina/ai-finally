from __future__ import annotations

import logging
import random

from .config import MarketDataSettings
from .massive import MassiveMarketDataProvider
from .provider import MarketDataProvider
from .simulation import DEFAULT_SYMBOL_CONFIGS, EventConfig, SimulationConfig
from .simulator import SimulatedMarketDataProvider

logger = logging.getLogger("finally.market")


def build_market_provider(settings: MarketDataSettings) -> MarketDataProvider:
    key = (settings.massive_api_key or "").strip()
    if key:
        return MassiveMarketDataProvider(
            api_key=key,
            timeout_seconds=settings.market_data_timeout_ms / 1000,
            recency=settings.massive_data_recency,
        )
    seed = (
        settings.simulator_seed
        if settings.simulator_seed is not None
        else random.SystemRandom().randrange(2**63)
    )
    logger.info("using market simulator seed %d", seed)
    return SimulatedMarketDataProvider(
        SimulationConfig(
            symbols=DEFAULT_SYMBOL_CONFIGS,
            events=EventConfig(),
            seed=seed,
            history_days=settings.simulator_history_days,
        )
    )

