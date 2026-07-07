from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
import math
from typing import Any

import httpx

from .clock import Clock, SystemClock
from .models import CENT, BatchResult, DailyBar, DataRecency, PriceObservation
from .provider import (
    MarketDataAuthenticationError,
    MarketDataEntitlementError,
    MarketDataProtocolError,
    MarketDataRateLimitError,
    MarketDataTransientError,
)
from .symbols import normalize_symbols

BASE_URL = "https://api.massive.com"
SNAPSHOT_PATH = "/v2/snapshot/locale/us/markets/stocks/tickers"
GROUPED_PATH = "/v2/aggs/grouped/locale/us/market/stocks/{date}"
_KIND_RECENCY_OVERRIDE = {
    "day_close": DataRecency.END_OF_DAY,
    "previous_close": DataRecency.END_OF_DAY,
}


def epoch_utc(value: int | float | None) -> datetime | None:
    if value is None:
        return None
    try:
        numeric = float(value)
        magnitude = abs(numeric)
        divisor = (
            1_000_000_000
            if magnitude >= 10**18
            else 1_000_000
            if magnitude >= 10**15
            else 1_000
            if magnitude >= 10**12
            else 1
        )
        return datetime.fromtimestamp(numeric / divisor, tz=UTC)
    except (OverflowError, OSError, TypeError, ValueError) as exc:
        raise MarketDataProtocolError("invalid Massive timestamp") from exc


def _decimal(
    raw: Any,
    label: str,
    *,
    positive: bool = False,
    nonnegative: bool = False,
) -> Decimal:
    try:
        value = Decimal(str(raw))
    except (InvalidOperation, ValueError) as exc:
        raise MarketDataProtocolError(f"unparseable {label}") from exc
    if (
        not value.is_finite()
        or (positive and value <= 0)
        or (nonnegative and value < 0)
    ):
        raise MarketDataProtocolError(f"invalid {label}")
    return value


def _quantized_decimal(raw: Any, label: str) -> Decimal:
    value = _decimal(raw, label, positive=True)
    try:
        return value.quantize(CENT)
    except InvalidOperation as exc:
        raise MarketDataProtocolError(f"invalid {label}") from exc


def selected_price(
    item: dict[str, Any],
) -> tuple[Decimal, datetime | None, str] | None:
    candidates = (
        (item.get("lastTrade"), "p", "t", "last_trade"),
        (item.get("min"), "c", "t", "minute_close"),
        (item.get("day"), "c", None, "day_close"),
        (item.get("prevDay"), "c", None, "previous_close"),
    )
    for container, price_key, time_key, kind in candidates:
        if isinstance(container, dict) and container.get(price_key) is not None:
            raw_time = container.get(time_key) if time_key else item.get("updated")
            return (
                _decimal(container[price_key], f"{kind} price", positive=True),
                epoch_utc(raw_time),
                kind,
            )
    return None


class MassiveMarketDataProvider:
    source = "massive"

    def __init__(
        self,
        api_key: str,
        timeout_seconds: float = 5,
        recency: DataRecency = DataRecency.UNKNOWN,
        base_url: str = BASE_URL,
        client: httpx.AsyncClient | None = None,
        clock: Clock | None = None,
    ) -> None:
        if not api_key.strip():
            raise ValueError("api_key must be non-empty")
        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be finite and positive")
        if recency not in {
            DataRecency.REAL_TIME,
            DataRecency.DELAYED,
            DataRecency.UNKNOWN,
        }:
            raise ValueError("invalid Massive snapshot recency")
        self._recency = recency
        self._clock = clock or SystemClock()
        self._authorization = f"Bearer {api_key.strip()}"
        self._client = client or httpx.AsyncClient(
            base_url=base_url,
            timeout=httpx.Timeout(timeout_seconds),
            headers={
                "User-Agent": "FinAlly/1.0",
            },
        )

    async def get_latest(self, symbols: Sequence[str]) -> BatchResult[PriceObservation]:
        requested = normalize_symbols(symbols)
        payload = await self._get_json(
            SNAPSHOT_PATH,
            {"tickers": ",".join(requested), "include_otc": "false"},
        )
        received_at = self._clock.now_utc()
        values: dict[str, PriceObservation] = {}
        tickers = payload.get("tickers", [])
        if not isinstance(tickers, list):
            raise MarketDataProtocolError("Massive tickers must be a list")
        for item in tickers:
            if not isinstance(item, dict):
                raise MarketDataProtocolError("invalid Massive ticker entry")
            symbol = item.get("ticker")
            if symbol not in requested:
                continue
            chosen = selected_price(item)
            if chosen is None:
                continue
            price, as_of, kind = chosen
            try:
                values[symbol] = PriceObservation(
                    symbol,
                    _quantized_decimal(price, f"{kind} price"),
                    as_of,
                    received_at,
                    self.source,
                    _KIND_RECENCY_OVERRIDE.get(kind, self._recency),
                    kind,
                )
            except ValueError as exc:
                raise MarketDataProtocolError("invalid Massive price") from exc
        return BatchResult(values, frozenset(requested) - values.keys())

    async def get_daily_bars(
        self, symbols: Sequence[str], trading_date: date
    ) -> BatchResult[DailyBar]:
        requested = normalize_symbols(symbols)
        payload = await self._get_json(
            GROUPED_PATH.format(date=trading_date.isoformat()),
            {"adjusted": "true", "include_otc": "false"},
        )
        rows = payload.get("results", [])
        if not isinstance(rows, list):
            raise MarketDataProtocolError("Massive results must be a list")
        wanted = frozenset(requested)
        values: dict[str, DailyBar] = {}
        for row in rows:
            if not isinstance(row, dict):
                raise MarketDataProtocolError("invalid Massive aggregate entry")
            symbol = row.get("T")
            if symbol not in wanted or row.get("c") is None:
                continue
            close = _quantized_decimal(row["c"], "close")

            def price(key: str) -> Decimal:
                if row.get(key) is None:
                    return close
                return _quantized_decimal(row[key], key)

            try:
                values[symbol] = DailyBar(
                    symbol=symbol,
                    trading_date=trading_date,
                    open=price("o"),
                    high=price("h"),
                    low=price("l"),
                    close=close,
                    volume=(
                        _decimal(row["v"], "volume", nonnegative=True)
                        if row.get("v") is not None
                        else None
                    ),
                    vwap=(
                        _quantized_decimal(row["vw"], "vwap")
                        if row.get("vw") is not None
                        else None
                    ),
                    as_of=epoch_utc(row.get("t")) or self._clock.now_utc(),
                    source=self.source,
                    recency=DataRecency.END_OF_DAY,
                    adjusted=True,
                )
            except ValueError as exc:
                raise MarketDataProtocolError("invalid Massive daily bar") from exc
        return BatchResult(values, wanted - values.keys())

    async def aclose(self) -> None:
        # An injected client is still the provider's lifecycle dependency.
        await self._client.aclose()

    async def _get_json(self, path: str, params: dict[str, str]) -> dict[str, Any]:
        try:
            response = await self._client.get(
                path,
                params=params,
                headers={"Authorization": self._authorization},
            )
        except httpx.TimeoutException as exc:
            raise MarketDataTransientError("Massive request timed out") from exc
        except httpx.HTTPError as exc:
            raise MarketDataTransientError(
                f"Massive transport error: {type(exc).__name__}"
            ) from exc
        self._raise_for_status(response)
        try:
            payload = response.json()
        except ValueError as exc:
            raise MarketDataProtocolError("Massive returned invalid JSON") from exc
        if not isinstance(payload, dict):
            raise MarketDataProtocolError("Massive response must be an object")
        if payload.get("status") not in {"OK", "DELAYED"}:
            raise MarketDataProtocolError("Massive response status was not OK")
        return payload

    @staticmethod
    def _raise_for_status(response: httpx.Response) -> None:
        code = response.status_code
        if code == 401:
            raise MarketDataAuthenticationError("Massive rejected the API key")
        if code == 403:
            raise MarketDataEntitlementError(
                "the configured Massive plan cannot use this endpoint"
            )
        if code == 429:
            raise MarketDataRateLimitError(
                "Massive rate limit exceeded",
                _parse_retry_after(response.headers.get("Retry-After")),
            )
        if code >= 500:
            raise MarketDataTransientError(f"Massive server error {code}")
        if code >= 300:
            raise MarketDataProtocolError(f"unexpected Massive status {code}")


def _parse_retry_after(raw: str | None) -> float | None:
    if raw is None:
        return None
    try:
        return max(0, float(raw))
    except ValueError:
        return None
