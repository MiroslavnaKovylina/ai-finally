from __future__ import annotations

from decimal import Decimal

from ..db import get_positions, get_profile, get_snapshots
from ..models import HistoryResponse, PortfolioResponse, PositionOut, SnapshotOut
from .context import AppState, current_price, money


async def get_portfolio(state: AppState) -> PortfolioResponse:
    """Cash, positions with live P&L, and total value in one coherent snapshot."""
    profile = await get_profile(state.db)
    positions = await get_positions(state.db)
    total = profile.cash_balance
    out: list[PositionOut] = []
    for position in positions:
        price = current_price(state.price_cache, position)
        total += price * position.quantity
        pnl = (price - position.avg_cost) * position.quantity
        pct = (
            (price - position.avg_cost) / position.avg_cost * Decimal(100)
            if position.avg_cost
            else Decimal(0)
        )
        out.append(
            PositionOut(
                ticker=position.ticker,
                quantity=float(position.quantity),
                avg_cost=float(position.avg_cost),
                current_price=float(money(price)),
                unrealized_pnl=float(money(pnl)),
                pct_change=float(money(pct)),
            )
        )
    return PortfolioResponse(
        cash_balance=float(profile.cash_balance),
        positions=out,
        total_value=float(money(total)),
    )


async def get_history(state: AppState) -> HistoryResponse:
    """The full portfolio value history, oldest to newest, no pagination."""
    snapshots = await get_snapshots(state.db)
    return HistoryResponse(
        snapshots=[
            SnapshotOut(total_value=float(s.total_value), recorded_at=s.recorded_at)
            for s in snapshots
        ]
    )
