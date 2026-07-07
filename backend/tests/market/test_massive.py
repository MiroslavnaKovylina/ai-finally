from __future__ import annotations

from datetime import UTC, date, datetime

import httpx
import pytest

from app.market.clock import ManualClock
from app.market.massive import MassiveMarketDataProvider, epoch_utc
from app.market.models import DataRecency
from app.market.provider import (
    MarketDataAuthenticationError,
    MarketDataEntitlementError,
    MarketDataProtocolError,
    MarketDataRateLimitError,
    MarketDataTransientError,
)
from app.market.symbols import SUPPORTED_SYMBOLS, UnsupportedSymbolError


def provider(handler, start, *, recency=DataRecency.UNKNOWN):
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler), base_url="https://api.massive.test"
    )
    return MassiveMarketDataProvider(
        "super-secret-key",
        client=client,
        clock=ManualClock(start),
        recency=recency,
    )


@pytest.mark.asyncio
async def test_latest_uses_one_filtered_request_for_all_symbols(start):
    requests = []

    def handler(request):
        requests.append(request)
        assert request.headers["authorization"] == "Bearer super-secret-key"
        return httpx.Response(
            200,
            json={
                "status": "OK",
                "tickers": [
                    {
                        "ticker": symbol,
                        "lastTrade": {"p": index + 1, "t": 1_700_000_000},
                    }
                    for index, symbol in enumerate(SUPPORTED_SYMBOLS)
                ],
            },
        )

    item = provider(handler, start, recency=DataRecency.DELAYED)
    result = await item.get_latest(SUPPORTED_SYMBOLS)
    assert result.complete and len(result.values) == 10
    assert len(requests) == 1
    params = requests[0].url.params
    assert params["tickers"] == ",".join(SUPPORTED_SYMBOLS)
    assert params["include_otc"] == "false"
    assert result.values["AAPL"].recency is DataRecency.DELAYED
    await item.aclose()


@pytest.mark.asyncio
async def test_unsupported_symbol_fails_before_io(start):
    calls = 0

    def handler(request):
        nonlocal calls
        calls += 1
        return httpx.Response(500)

    item = provider(handler, start)
    with pytest.raises(UnsupportedSymbolError):
        await item.get_latest(["IBM"])
    assert calls == 0
    await item.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("payload", "kind", "recency"),
    [
        ({"min": {"c": 10, "t": 1_700_000_000_000}}, "minute_close", "unknown"),
        ({"day": {"c": 11}, "updated": 1_700_000_000}, "day_close", "end_of_day"),
        (
            {"prevDay": {"c": 12}, "updated": 1_700_000_000},
            "previous_close",
            "end_of_day",
        ),
    ],
)
async def test_price_fallback_precedence(start, payload, kind, recency):
    def handler(request):
        return httpx.Response(
            200,
            json={
                "status": "OK",
                "tickers": [{"ticker": "AAPL", **payload}],
            },
        )

    item = provider(handler, start)
    result = await item.get_latest(["AAPL"])
    observation = result.values["AAPL"]
    assert observation.vendor_kind == kind
    assert observation.recency.value == recency
    await item.aclose()


def test_epoch_detection_accepts_four_units():
    expected = datetime.fromtimestamp(1_700_000_000, tz=UTC)
    assert epoch_utc(1_700_000_000) == expected
    assert epoch_utc(1_700_000_000_000) == expected
    assert epoch_utc(1_700_000_000_000_000) == expected
    assert epoch_utc(1_700_000_000_000_000_000) == expected


@pytest.mark.asyncio
async def test_partial_snapshot_reports_missing(start):
    def handler(request):
        return httpx.Response(
            200,
            json={
                "status": "OK",
                "tickers": [
                    {"ticker": symbol, "lastTrade": {"p": 1}}
                    for symbol in SUPPORTED_SYMBOLS[:-1]
                ],
            },
        )

    item = provider(handler, start)
    result = await item.get_latest(SUPPORTED_SYMBOLS)
    assert result.missing == {"NFLX"}
    await item.aclose()


@pytest.mark.asyncio
async def test_daily_bar_is_exact_date_and_full_ohlc(start):
    def handler(request):
        assert request.url.path.endswith("/2026-07-03")
        assert request.url.params["adjusted"] == "true"
        return httpx.Response(
            200,
            json={
                "status": "OK",
                "results": [
                    {
                        "T": "AAPL",
                        "o": 10,
                        "h": 12,
                        "l": 9,
                        "c": 11,
                        "v": 1000,
                        "vw": 10.5,
                        "t": 1_700_000_000_000,
                    }
                ],
            },
        )

    item = provider(handler, start)
    result = await item.get_daily_bars(["AAPL", "MSFT"], date(2026, 7, 3))
    assert result.values["AAPL"].high == 12
    assert result.missing == {"MSFT"}
    await item.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "exception"),
    [
        (401, MarketDataAuthenticationError),
        (403, MarketDataEntitlementError),
        (503, MarketDataTransientError),
        (400, MarketDataProtocolError),
    ],
)
async def test_http_error_mapping_never_leaks_key(start, status, exception):
    item = provider(lambda request: httpx.Response(status), start)
    with pytest.raises(exception) as error:
        await item.get_latest(["AAPL"])
    assert "super-secret-key" not in str(error.value)
    await item.aclose()


@pytest.mark.asyncio
async def test_rate_limit_carries_retry_after(start):
    item = provider(
        lambda request: httpx.Response(429, headers={"Retry-After": "30"}),
        start,
    )
    with pytest.raises(MarketDataRateLimitError) as error:
        await item.get_latest(["AAPL"])
    assert error.value.retry_after == 30
    await item.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, content=b"not-json"),
        httpx.Response(200, json={"status": "ERROR"}),
        httpx.Response(200, json={"status": "OK", "tickers": "bad"}),
    ],
)
async def test_malformed_responses_are_protocol_errors(start, response):
    item = provider(lambda request: response, start)
    with pytest.raises(MarketDataProtocolError):
        await item.get_latest(["AAPL"])
    await item.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize("raw_price", ["0.001", "1e999999"])
async def test_invalid_quantized_prices_are_protocol_errors(start, raw_price):
    item = provider(
        lambda request: httpx.Response(
            200,
            json={
                "status": "OK",
                "tickers": [{"ticker": "AAPL", "lastTrade": {"p": raw_price}}],
            },
        ),
        start,
    )
    with pytest.raises(MarketDataProtocolError):
        await item.get_latest(["AAPL"])
    await item.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "invalid_fields",
    [
        {"v": -1},
        {"vw": 99},
        {"h": 5},
    ],
)
async def test_invalid_daily_bar_fields_are_protocol_errors(start, invalid_fields):
    row = {"T": "AAPL", "o": 10, "h": 12, "l": 9, "c": 11, "v": 1}
    row.update(invalid_fields)
    item = provider(
        lambda request: httpx.Response(200, json={"status": "OK", "results": [row]}),
        start,
    )
    with pytest.raises(MarketDataProtocolError):
        await item.get_daily_bars(["AAPL"], date(2026, 7, 3))
    await item.aclose()


@pytest.mark.asyncio
async def test_redirect_is_rejected_as_protocol_error(start):
    item = provider(
        lambda request: httpx.Response(302, headers={"Location": "/other"}),
        start,
    )
    with pytest.raises(MarketDataProtocolError):
        await item.get_latest(["AAPL"])
    await item.aclose()
