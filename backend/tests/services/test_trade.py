from __future__ import annotations

from collections.abc import Awaitable, Callable
from decimal import Decimal

import pytest

from app.db import Database, get_position, get_positions, get_profile
from app.errors import (
    InsufficientCash,
    InsufficientShares,
    PriceUnavailable,
    UnsupportedSymbol,
    ValidationError,
)
from app.market.cache import PriceCache
from app.market.clock import ManualClock
from app.services import AppState, execute_trade

CacheBuilder = Callable[..., tuple[PriceCache, ManualClock]]
StateMaker = Callable[[PriceCache], AppState]


async def test_buy_debits_cash_and_creates_position(
    db: Database, build_cache: CacheBuilder, make_state: StateMaker
) -> None:
    cache, _ = build_cache()
    state = make_state(cache)

    result = await execute_trade(state, "aapl", "buy", Decimal("5"))

    assert result.ticker == "AAPL"
    assert result.price == 190.00
    assert result.cash_balance == 9050.00  # 10000 - 5 * 190.00
    position = await get_position(db, "AAPL")
    assert position is not None
    assert position.quantity == Decimal("5")
    assert position.avg_cost == Decimal("190.00")
    profile = await get_profile(db)
    assert profile.cash_balance == Decimal("9050.00")


async def test_sell_credits_cash(
    db: Database, build_cache: CacheBuilder, make_state: StateMaker
) -> None:
    cache, _ = build_cache()
    state = make_state(cache)
    await execute_trade(state, "AAPL", "buy", Decimal("5"))

    result = await execute_trade(state, "AAPL", "sell", Decimal("2"))

    assert result.cash_balance == 9430.00  # 9050 + 2 * 190.00
    position = await get_position(db, "AAPL")
    assert position is not None
    assert position.quantity == Decimal("3")


async def test_buy_weighted_avg_cost(
    db: Database,
    build_cache: CacheBuilder,
    make_state: StateMaker,
    set_price: Callable[[PriceCache, ManualClock, str, str], None],
) -> None:
    cache, clock = build_cache({"AAPL": Decimal("100.00")})
    state = make_state(cache)
    await execute_trade(state, "AAPL", "buy", Decimal("10"))
    set_price(cache, clock, "AAPL", "200.00")

    await execute_trade(state, "AAPL", "buy", Decimal("10"))

    position = await get_position(db, "AAPL")
    assert position is not None
    assert position.quantity == Decimal("20")
    assert position.avg_cost == Decimal("150.00")  # (10*100 + 10*200) / 20


async def test_sell_to_zero_deletes_position(
    db: Database, build_cache: CacheBuilder, make_state: StateMaker
) -> None:
    cache, _ = build_cache()
    state = make_state(cache)
    await execute_trade(state, "AAPL", "buy", Decimal("4"))

    await execute_trade(state, "AAPL", "sell", Decimal("4"))

    assert await get_position(db, "AAPL") is None
    assert await get_positions(db) == []


async def test_insufficient_cash(
    build_cache: CacheBuilder, make_state: StateMaker
) -> None:
    cache, _ = build_cache()
    state = make_state(cache)
    with pytest.raises(InsufficientCash):
        await execute_trade(state, "NFLX", "buy", Decimal("1000"))


async def test_insufficient_shares(
    build_cache: CacheBuilder, make_state: StateMaker
) -> None:
    cache, _ = build_cache()
    state = make_state(cache)
    with pytest.raises(InsufficientShares):
        await execute_trade(state, "MSFT", "sell", Decimal("1"))


async def test_unsupported_symbol(
    build_cache: CacheBuilder, make_state: StateMaker
) -> None:
    cache, _ = build_cache()
    state = make_state(cache)
    with pytest.raises(UnsupportedSymbol):
        await execute_trade(state, "FAKE", "buy", Decimal("1"))


async def test_non_positive_quantity(
    build_cache: CacheBuilder, make_state: StateMaker
) -> None:
    cache, _ = build_cache()
    state = make_state(cache)
    with pytest.raises(ValidationError):
        await execute_trade(state, "AAPL", "buy", Decimal("0"))


async def test_price_unavailable_when_pending(
    build_cache: CacheBuilder, make_state: StateMaker
) -> None:
    """A symbol never observed has no fresh price, so trading is refused."""
    prices = {"AAPL": Decimal("190.00")}  # TSLA omitted -> pending
    cache, _ = build_cache(prices)
    state = make_state(cache)
    with pytest.raises(PriceUnavailable):
        await execute_trade(state, "TSLA", "buy", Decimal("1"))


async def test_price_unavailable_when_stale(
    build_cache: CacheBuilder, make_state: StateMaker
) -> None:
    cache, clock = build_cache()
    clock.advance(3600)  # push every entry well past staleness
    state = make_state(cache)
    with pytest.raises(PriceUnavailable):
        await execute_trade(state, "AAPL", "buy", Decimal("1"))


async def test_cent_rounding(
    db: Database, build_cache: CacheBuilder, make_state: StateMaker
) -> None:
    """Gross cost rounds to cents: 3 * 33.333 -> 99.999 -> 100.00."""
    cache, _ = build_cache({"AAPL": Decimal("33.333")})
    state = make_state(cache)

    result = await execute_trade(state, "AAPL", "buy", Decimal("3"))

    assert result.cash_balance == 9900.00  # 10000 - 100.00
    profile = await get_profile(db)
    assert profile.cash_balance == Decimal("9900.00")


async def test_rollback_leaves_no_partial_writes(
    db: Database,
    build_cache: CacheBuilder,
    make_state: StateMaker,
    count_rows: Callable[[str], Awaitable[int]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failure inside the transaction must roll back every write."""
    cache, _ = build_cache()
    state = make_state(cache)

    def _boom(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("snapshot failure")

    monkeypatch.setattr("app.services.trade.insert_snapshot", _boom)

    trades_before = await count_rows("trades")
    snapshots_before = await count_rows("portfolio_snapshots")
    with pytest.raises(RuntimeError):
        await execute_trade(state, "AAPL", "buy", Decimal("5"))

    profile = await get_profile(db)
    assert profile.cash_balance == Decimal("10000.00")
    assert await get_position(db, "AAPL") is None
    assert await count_rows("trades") == trades_before
    assert await count_rows("portfolio_snapshots") == snapshots_before
