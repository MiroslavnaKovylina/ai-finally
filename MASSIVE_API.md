# Massive stock-price API

Research last verified: 2026-07-05. Massive was formerly named Polygon.io. This
document uses the current `api.massive.com` host and current product names.
Plan features and limits can change, so verify them before deployment.

## Decision

Use REST polling for this project:

- Latest prices for all ten supported symbols: one filtered **Full Market
  Snapshot** request per polling cycle.
- End-of-day prices for multiple symbols: one **Daily Market Summary** request
  for the required date, filtered locally.
- Do not make one request per symbol.

REST polling fits the application's batched SSE updates and lifecycle better
than maintaining a vendor WebSocket. A WebSocket remains an upgrade path when
tick-level latency is required.

## Relevant endpoints

| Purpose | Request | Multi-symbol behavior |
| --- | --- | --- |
| Latest snapshot | `GET /v2/snapshot/locale/us/markets/stocks/tickers` | Pass `tickers=AAPL,GOOGL,...`; one response contains all requested symbols |
| Daily OHLC/EOD | `GET /v2/aggs/grouped/locale/us/market/stocks/{date}` | Returns all U.S. stocks for one date; filter `results[].T` locally |
| Live trades (not used) | WebSocket topic `T.{ticker}` | One subscription can contain a comma-separated list |

The [Full Market Snapshot documentation](https://massive.com/docs/rest/stocks/snapshots/full-market-snapshot)
defines the comma-separated `tickers` filter and returns `lastTrade`, `min`,
`day`, and `prevDay` objects. The
[Daily Market Summary documentation](https://massive.com/docs/rest/stocks/aggregates/daily-market-summary)
returns split-adjusted OHLC, volume, VWAP, and timestamps for all U.S. stocks
on an exact date. The [stock-trades WebSocket documentation](https://massive.com/docs/websocket/stocks/trades)
describes the unused streaming alternative.

### Data entitlement matters

An API key identifies an account; it does not guarantee snapshot or real-time
entitlement.

At the verification date:

- Stocks Basic: five REST requests per minute and end-of-day data; the stock
  snapshot endpoint is not included.
- Stocks Starter and Developer: snapshot access with 15-minute-delayed data.
- Stocks Advanced: snapshot access with real-time data.
- Paid plans have unlimited REST requests, but Massive recommends staying
  below 100 requests per second.

These facts come from the endpoint plan tables above and Massive's
[REST request-limit guidance](https://massive.com/knowledge-base/article/what-is-the-request-limit-for-massives-restful-apis).
The application must not label data as real-time merely because
`MASSIVE_API_KEY` is present.

The configured 15-second polling interval produces four snapshot calls per
minute because each cycle is one request:

```text
requests_per_minute = 60_000 / MASSIVE_POLL_INTERVAL_MS
                    = 60_000 / 15_000
                    = 4
```

This leaves one request per minute of headroom against a five-call budget, but
the Basic plan still cannot call the snapshot endpoint. Do not retry within a
polling cycle; retries would invalidate this calculation.

## Authentication and transport

Massive supports `apiKey` in the query string and a Bearer authorization
header. Use the header so credentials do not appear in URLs, access logs, or
exception messages:

```http
Authorization: Bearer ${MASSIVE_API_KEY}
```

See the [REST quickstart](https://massive.com/docs/rest/quickstart). Use HTTPS,
a shared async HTTP client, a five-second timeout, and a descriptive
`User-Agent`. Never log request headers or the key.

## Latest prices for multiple tickers

Example request:

```bash
curl --fail --get \
  --header "Authorization: Bearer ${MASSIVE_API_KEY}" \
  --data-urlencode "tickers=AAPL,GOOGL,MSFT,AMZN,TSLA,NVDA,META,JPM,V,NFLX" \
  --data-urlencode "include_otc=false" \
  "https://api.massive.com/v2/snapshot/locale/us/markets/stocks/tickers"
```

For this simulated-trading application, the last eligible trade is the best
definition of "latest price." Parse a snapshot in this order:

1. `lastTrade.p`, timestamp `lastTrade.t`
2. `min.c`, timestamp `min.t`
3. `day.c`, timestamp `updated`
4. `prevDay.c`, timestamp `updated`

The fallbacks make startup outside market hours more useful. Record which field
was selected; a previous-day close is not a real-time trade. Fields are
optional and plan-dependent, and the snapshot is cleared daily before
pre-market data begins to repopulate. A missing requested ticker is a partial
batch result, not a zero price.

```python
from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Iterable

import httpx

BASE_URL = "https://api.massive.com"


def epoch_utc(value: int | None) -> datetime | None:
    """Handle seconds, milliseconds, microseconds, or nanoseconds."""
    if value is None:
        return None
    magnitude = abs(value)
    divisor = (
        1_000_000_000
        if magnitude >= 10**18
        else 1_000_000
        if magnitude >= 10**15
        else 1_000
        if magnitude >= 10**12
        else 1
    )
    return datetime.fromtimestamp(value / divisor, tz=UTC)


def selected_price(item: dict[str, Any]) -> tuple[Decimal, datetime | None, str] | None:
    candidates = (
        (item.get("lastTrade"), "p", "t", "last_trade"),
        (item.get("min"), "c", "t", "minute_close"),
        (item.get("day"), "c", None, "day_close"),
        (item.get("prevDay"), "c", None, "previous_close"),
    )
    for container, price_key, time_key, kind in candidates:
        if isinstance(container, dict) and container.get(price_key) is not None:
            raw_time = container.get(time_key) if time_key else item.get("updated")
            return Decimal(str(container[price_key])), epoch_utc(raw_time), kind
    return None


async def latest_prices(
    client: httpx.AsyncClient,
    api_key: str,
    symbols: Iterable[str],
) -> dict[str, tuple[Decimal, datetime | None, str]]:
    requested = tuple(dict.fromkeys(symbol.strip().upper() for symbol in symbols))
    if not requested or any(not symbol for symbol in requested):
        raise ValueError("at least one non-empty symbol is required")

    response = await client.get(
        f"{BASE_URL}/v2/snapshot/locale/us/markets/stocks/tickers",
        headers={"Authorization": f"Bearer {api_key}"},
        params={"tickers": ",".join(requested), "include_otc": "false"},
    )
    response.raise_for_status()
    payload = response.json()
    if payload.get("status") != "OK":
        raise RuntimeError(f"Massive response status: {payload.get('status')!r}")

    output: dict[str, tuple[Decimal, datetime | None, str]] = {}
    for item in payload.get("tickers", []):
        symbol = item.get("ticker")
        chosen = selected_price(item)
        if symbol in requested and chosen is not None:
            output[symbol] = chosen
    return output


async def example(api_key: str) -> None:
    timeout = httpx.Timeout(5.0)
    headers = {"User-Agent": "FinAlly/1.0"}
    async with httpx.AsyncClient(timeout=timeout, headers=headers) as client:
        prices = await latest_prices(client, api_key, ["AAPL", "MSFT", "NVDA"])
        print(prices)


# asyncio.run(example(os.environ["MASSIVE_API_KEY"]))
```

`lastTrade.t` can have nanosecond precision while aggregate timestamps are
commonly milliseconds. Do not assume one unit for every field.

## End-of-day prices for multiple tickers

The grouped endpoint takes an exact `YYYY-MM-DD` U.S. market date. It does not
accept a ticker filter, so filter the response locally. By default its results
are adjusted for splits. Keep `adjusted=true` explicit because portfolio charts
normally need comparable historical prices.

Only treat a daily close as final after the applicable feed has finalized that
session. A request for a weekend, holiday, halted ticker, or symbol without an
eligible trade can omit the symbol. The caller, not the provider, decides
whether to walk backward to a previous trading date.

```python
from datetime import date
from decimal import Decimal
from typing import Iterable

import httpx


async def end_of_day_closes(
    client: httpx.AsyncClient,
    api_key: str,
    trading_date: date,
    symbols: Iterable[str],
) -> dict[str, Decimal]:
    requested = frozenset(symbol.strip().upper() for symbol in symbols)
    if not requested or "" in requested:
        raise ValueError("at least one non-empty symbol is required")

    response = await client.get(
        (
            "https://api.massive.com/v2/aggs/grouped/locale/us/"
            f"market/stocks/{trading_date.isoformat()}"
        ),
        headers={"Authorization": f"Bearer {api_key}"},
        params={"adjusted": "true", "include_otc": "false"},
    )
    response.raise_for_status()
    payload = response.json()
    if payload.get("status") != "OK":
        raise RuntimeError(f"Massive response status: {payload.get('status')!r}")

    return {
        row["T"]: Decimal(str(row["c"]))
        for row in payload.get("results", [])
        if row.get("T") in requested and row.get("c") is not None
    }
```

The production adapter should preserve the full bar (`o`, `h`, `l`, `c`, `v`,
`vw`, `t`), not just the close shown in this small example.

## Failure handling

Map vendor failures into project exceptions:

| Condition | Project behavior |
| --- | --- |
| `401` | Authentication error; log without credentials and mark provider unhealthy |
| `403` | Entitlement error; explain that the configured plan cannot use snapshots |
| `429` | Rate limited; honor `Retry-After` when present and back off future cycles |
| `5xx`, timeout, network error | Transient error; retain the last good cache entry until it becomes stale |
| Malformed JSON or invalid field | Protocol error; reject that response |
| Some requested symbols absent | Accept present values; report missing symbols and do not refresh their cache age |

Never silently switch to the simulator when a configured Massive key fails.
That would hide credential, entitlement, and production outages. The health
endpoint should report market data as starting or unavailable until every
supported symbol has a fresh value.

