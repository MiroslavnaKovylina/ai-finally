from __future__ import annotations

from collections.abc import Sequence

SUPPORTED_SYMBOLS: tuple[str, ...] = (
    "AAPL",
    "GOOGL",
    "MSFT",
    "AMZN",
    "TSLA",
    "NVDA",
    "META",
    "JPM",
    "V",
    "NFLX",
)
_SUPPORTED_SET = frozenset(SUPPORTED_SYMBOLS)


class UnsupportedSymbolError(ValueError):
    def __init__(self, symbol: str) -> None:
        super().__init__(f"unsupported symbol: {symbol!r}")
        self.symbol = symbol


def normalize_symbols(symbols: Sequence[str]) -> tuple[str, ...]:
    normalized: list[str] = []
    seen: set[str] = set()
    for raw in symbols:
        if not isinstance(raw, str):
            raise ValueError("symbols must be strings")
        symbol = raw.strip().upper()
        if not symbol:
            raise ValueError("symbols must be non-empty strings")
        if symbol not in _SUPPORTED_SET:
            raise UnsupportedSymbolError(symbol)
        if symbol not in seen:
            seen.add(symbol)
            normalized.append(symbol)
    if not normalized:
        raise ValueError("at least one symbol is required")
    return tuple(normalized)

