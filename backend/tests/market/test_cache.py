from decimal import Decimal
from datetime import timedelta

import pytest

from app.market.cache import PriceCache, PriceUnavailableError
from app.market.models import BatchResult
from app.market.symbols import SUPPORTED_SYMBOLS

from conftest import batch, observation


def test_cache_transitions_pending_available_stale(clock):
    cache = PriceCache(["AAPL"], 1000, clock)
    assert cache.status("AAPL") == "pending"
    with pytest.raises(PriceUnavailableError):
        cache.fresh_price("AAPL")
    cache.apply(batch(observation("AAPL", "10.00", clock.now_utc())))
    assert cache.status("AAPL") == "available"
    assert cache.fresh_price("AAPL").price == Decimal("10.00")
    clock.advance(1.001)
    assert cache.status("AAPL") == "stale"
    with pytest.raises(PriceUnavailableError) as error:
        cache.fresh_price("AAPL")
    assert error.value.status == "stale"


def test_initial_and_changed_prices_notify_and_advance_previous(clock):
    cache = PriceCache(["AAPL"], 1000, clock)
    queue = cache.subscribe()
    cache.apply(batch(observation("AAPL", "10.00", clock.now_utc())))
    first = queue.get_nowait()[0]
    assert first.direction == "flat"
    clock.advance(0.1)
    cache.apply(batch(observation("AAPL", "11.00", clock.now_utc())))
    changed = queue.get_nowait()[0]
    assert changed.previous_price == Decimal("10.00")
    assert changed.direction == "up"
    clock.advance(0.1)
    cache.apply(batch(observation("AAPL", "9.00", clock.now_utc())))
    assert queue.get_nowait()[0].direction == "down"


def test_unchanged_price_refreshes_age_without_notification(clock):
    cache = PriceCache(["AAPL"], 1000, clock)
    cache.apply(batch(observation("AAPL", "10.00", clock.now_utc())))
    queue = cache.subscribe()
    previous = cache.get("AAPL").previous_price
    clock.advance(0.8)
    cache.apply(batch(observation("AAPL", "10.00", clock.now_utc())))
    assert queue.empty()
    assert cache.get("AAPL").received_at == clock.now_utc()
    assert cache.get("AAPL").previous_price == previous


def test_partial_batch_does_not_refresh_missing_entry(clock):
    cache = PriceCache(["AAPL", "MSFT"], 1000, clock)
    cache.apply(
        batch(
            observation("AAPL", "10.00", clock.now_utc()),
            observation("MSFT", "20.00", clock.now_utc()),
        )
    )
    original = cache.get("MSFT")
    clock.advance(0.8)
    cache.apply(
        BatchResult(
            {"AAPL": observation("AAPL", "10.00", clock.now_utc())},
            frozenset({"MSFT"}),
        )
    )
    assert cache.get("MSFT") is original


def test_all_fresh_requires_every_supported_symbol(clock):
    cache = PriceCache(SUPPORTED_SYMBOLS, 1000, clock)
    for index, symbol in enumerate(SUPPORTED_SYMBOLS):
        cache.apply(batch(observation(symbol, f"{index + 1}.00", clock.now_utc())))
    assert cache.all_fresh()
    clock.advance(1.1)
    assert not cache.all_fresh()


def test_subscribe_and_unsubscribe(clock):
    cache = PriceCache(["AAPL"], 1000, clock)
    queue = cache.subscribe()
    assert cache.subscriber_count == 1
    cache.unsubscribe(queue)
    assert cache.subscriber_count == 0


def test_cache_rejects_mismatched_observation_key(clock):
    cache = PriceCache(["AAPL"], 1000, clock)
    invalid = BatchResult(
        {"AAPL": observation("MSFT", "10.00", clock.now_utc())},
        frozenset(),
    )
    with pytest.raises(ValueError, match="does not match"):
        cache.apply(invalid)


def test_cache_rejects_future_receipt_time(clock):
    cache = PriceCache(["AAPL"], 1000, clock)
    future = clock.now_utc() + timedelta(seconds=1)
    with pytest.raises(ValueError, match="future"):
        cache.apply(batch(observation("AAPL", "10.00", future)))


@pytest.mark.parametrize("symbols", [[], ["AAPL", "AAPL"]])
def test_cache_requires_non_empty_unique_symbols(clock, symbols):
    with pytest.raises(ValueError):
        PriceCache(symbols, 1000, clock)
