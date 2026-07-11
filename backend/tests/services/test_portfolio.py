from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal

from app.market.cache import PriceCache
from app.market.clock import ManualClock
from app.services import AppState, execute_trade, get_history, get_portfolio

CacheBuilder = Callable[..., tuple[PriceCache, ManualClock]]
StateMaker = Callable[[PriceCache], AppState]
SetPrice = Callable[[PriceCache, ManualClock, str, str], None]


async def test_empty_portfolio(
    build_cache: CacheBuilder, make_state: StateMaker
) -> None:
    state = make_state(build_cache()[0])

    portfolio = await get_portfolio(state)

    assert portfolio.cash_balance == 10000.00
    assert portfolio.positions == []
    assert portfolio.total_value == 10000.00


async def test_valuation_and_pnl(
    build_cache: CacheBuilder, make_state: StateMaker, set_price: SetPrice
) -> None:
    cache, clock = build_cache({"AAPL": Decimal("190.00")})
    state = make_state(cache)
    await execute_trade(state, "AAPL", "buy", Decimal("10"))  # cash 10000 -> 8100
    set_price(cache, clock, "AAPL", "200.00")

    portfolio = await get_portfolio(state)

    assert portfolio.cash_balance == 8100.00
    (position,) = portfolio.positions
    assert position.ticker == "AAPL"
    assert position.current_price == 200.00
    assert position.avg_cost == 190.00
    assert position.unrealized_pnl == 100.00  # (200 - 190) * 10
    assert position.pct_change == 5.26  # 10 / 190 * 100, rounded
    assert portfolio.total_value == 10100.00  # 8100 cash + 2000 position


async def test_positions_sorted_by_ticker(
    build_cache: CacheBuilder, make_state: StateMaker
) -> None:
    cache, _ = build_cache()
    state = make_state(cache)
    await execute_trade(state, "TSLA", "buy", Decimal("1"))
    await execute_trade(state, "AAPL", "buy", Decimal("1"))
    await execute_trade(state, "MSFT", "buy", Decimal("1"))

    portfolio = await get_portfolio(state)

    assert [p.ticker for p in portfolio.positions] == ["AAPL", "MSFT", "TSLA"]


async def test_history_grows_after_trade(
    build_cache: CacheBuilder, make_state: StateMaker
) -> None:
    cache, _ = build_cache()
    state = make_state(cache)
    before = await get_history(state)
    assert len(before.snapshots) == 1  # seeded snapshot
    assert before.snapshots[0].total_value == 10000.00

    await execute_trade(state, "AAPL", "buy", Decimal("1"))

    after = await get_history(state)
    assert len(after.snapshots) == 2  # oldest -> newest, post-trade snapshot appended
    recorded = [s.recorded_at for s in after.snapshots]
    assert recorded == sorted(recorded)
