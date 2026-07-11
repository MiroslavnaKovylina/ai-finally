from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Protocol

from ..db import Database, Position, get_positions, get_profile
from ..market import PriceCache

CENT = Decimal("0.01")


class AppState(Protocol):
    """Structural view of ``app.state`` the services depend on.

    Routes and the LLM orchestrator pass ``request.app.state`` (cast to this
    Protocol) so every caller shares one authoritative service layer.
    """

    db: Database
    price_cache: PriceCache


def money(value: Decimal) -> Decimal:
    """Round a Decimal to cents, matching the storage-layer convention."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def current_price(cache: PriceCache, position: Position) -> Decimal:
    """Latest known price for a held position, falling back to avg cost.

    Positions only exist after a trade, which requires a fresh price, so a
    cached entry is almost always present; the fallback keeps total value
    coherent if an entry has not been observed yet.
    """
    entry = cache.get(position.ticker)
    return entry.price if entry is not None else position.avg_cost


async def total_portfolio_value(state: AppState) -> Decimal:
    """Cash plus the market value of all positions, rounded to cents."""
    profile = await get_profile(state.db)
    positions = await get_positions(state.db)
    total = profile.cash_balance
    for position in positions:
        total += current_price(state.price_cache, position) * position.quantity
    return money(total)
