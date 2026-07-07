from datetime import datetime
from decimal import Decimal

import pytest

from app.market.config import MarketDataSettings
from app.market.models import BatchResult, DataRecency, PriceObservation
from app.market.symbols import UnsupportedSymbolError, normalize_symbols


def test_symbol_normalization_is_stable_and_deduplicated():
    assert normalize_symbols([" aapl ", "MSFT", "AAPL"]) == ("AAPL", "MSFT")


@pytest.mark.parametrize("symbols", [[], [""], ["   "]])
def test_blank_symbol_requests_are_rejected(symbols):
    with pytest.raises(ValueError):
        normalize_symbols(symbols)


def test_unsupported_symbol_is_a_domain_error():
    with pytest.raises(UnsupportedSymbolError) as error:
        normalize_symbols(["IBM"])
    assert error.value.symbol == "IBM"


def test_batch_cannot_mark_symbol_present_and_missing():
    with pytest.raises(ValueError):
        BatchResult({"AAPL": object()}, frozenset({"AAPL"}))


def test_batch_result_defensively_freezes_input_mapping():
    source = {"AAPL": object()}
    result = BatchResult(source, frozenset())
    source["MSFT"] = object()
    assert tuple(result.values) == ("AAPL",)
    with pytest.raises(TypeError):
        result.values["MSFT"] = object()


def test_price_observation_requires_positive_price_and_utc(start):
    with pytest.raises(ValueError):
        PriceObservation(
            "AAPL",
            Decimal("0"),
            start,
            start,
            "test",
            DataRecency.UNKNOWN,
            "test",
        )
    with pytest.raises(ValueError):
        PriceObservation(
            "AAPL",
            Decimal("1"),
            datetime(2026, 1, 1),
            start,
            "test",
            DataRecency.UNKNOWN,
            "test",
        )


def test_settings_select_source_and_derive_staleness():
    simulator = MarketDataSettings(massive_api_key=" ")
    massive = MarketDataSettings(massive_api_key=" key ")
    assert not simulator.uses_massive
    assert simulator.active_poll_interval_ms == 500
    assert simulator.stale_after_ms == 1000
    assert massive.uses_massive
    assert massive.active_poll_interval_ms == 15_000
    assert massive.stale_after_ms == 30_000


def test_settings_parse_environment():
    settings = MarketDataSettings.from_env(
        {
            "MASSIVE_API_KEY": "key",
            "MASSIVE_POLL_INTERVAL_MS": "20000",
            "MARKET_DATA_TIMEOUT_MS": "3000",
            "PRICE_STALE_AFTER_MS": "25000",
            "MASSIVE_DATA_RECENCY": "delayed",
            "SIMULATOR_SEED": "42",
            "SIMULATOR_HISTORY_DAYS": "10",
        }
    )
    assert settings.massive_data_recency is DataRecency.DELAYED
    assert settings.simulator_seed == 42
    assert settings.stale_after_ms == 25_000


def test_zero_history_days_is_valid():
    settings = MarketDataSettings.from_env({"SIMULATOR_HISTORY_DAYS": "0"})
    assert settings.simulator_history_days == 0


@pytest.mark.parametrize(
    "env",
    [
        {"MARKET_DATA_INTERVAL_MS": "0"},
        {"MASSIVE_DATA_RECENCY": "simulated"},
        {"PRICE_STALE_AFTER_MS": "500"},
    ],
)
def test_invalid_settings_fail_fast(env):
    with pytest.raises(ValueError):
        MarketDataSettings.from_env(env)


def test_default_massive_budget_is_four_requests_per_minute():
    settings = MarketDataSettings(massive_api_key="key")
    assert 60_000 / settings.active_poll_interval_ms == 4
