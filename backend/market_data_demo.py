"""FinAlly Market Data Simulator terminal demo.

Run from backend/ with:

    uv run python market_data_demo.py

It uses the same simulator provider and cache as the FastAPI backend, then renders a
live terminal dashboard with prices, per-tick change, percentage change, and
sparklines.
"""

from __future__ import annotations

import argparse
import asyncio
import time
from collections import deque
from collections.abc import Sequence
from decimal import Decimal

from rich.console import Console
from rich.layout import Layout
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from app.market.cache import CachedPrice, PriceCache
from app.market.clock import SystemClock
from app.market.simulation import DEFAULT_SYMBOL_CONFIGS, EventConfig, SimulationConfig
from app.market.simulator import SimulatedMarketDataProvider
from app.market.symbols import SUPPORTED_SYMBOLS, normalize_symbols

SPARK_CHARS = "▁▂▃▄▅▆▇█"
DEFAULT_DURATION_SECONDS = 60.0
DEFAULT_INTERVAL_SECONDS = 0.5
DEFAULT_SEED = 123


def sparkline(values: Sequence[float]) -> str:
    if len(values) < 2:
        return ""
    lo = min(values)
    hi = max(values)
    spread = hi - lo
    if spread == 0:
        return SPARK_CHARS[3] * len(values)
    scale = len(SPARK_CHARS) - 1
    return "".join(SPARK_CHARS[int((value - lo) / spread * scale)] for value in values)


def format_price(price: Decimal) -> str:
    value = float(price)
    if value >= 1000:
        return f"{value:,.2f}"
    return f"{value:.2f}"


def price_change(entry: CachedPrice) -> Decimal:
    return entry.price - entry.previous_price


def price_change_percent(entry: CachedPrice) -> Decimal:
    if entry.previous_price == 0:
        return Decimal("0")
    return (price_change(entry) / entry.previous_price) * Decimal("100")


def seed_price(symbol: str) -> Decimal:
    return Decimal(str(DEFAULT_SYMBOL_CONFIGS[symbol].seed_price))


def build_table(
    symbols: Sequence[str], cache: PriceCache, history: dict[str, deque[float]]
) -> Table:
    table = Table(
        title=None,
        expand=True,
        border_style="bright_black",
        header_style="bold bright_white",
        pad_edge=True,
        padding=(0, 1),
    )
    table.add_column("Ticker", style="bold bright_white", width=8)
    table.add_column("Price", justify="right", width=10)
    table.add_column("Change", justify="right", width=9)
    table.add_column("Chg %", justify="right", width=8)
    table.add_column("", width=3)
    table.add_column("Sparkline", width=42, no_wrap=True)

    for symbol in symbols:
        entry = cache.get(symbol)
        if entry is None:
            table.add_row(symbol, "---", "---", "---", "", "")
            continue

        change = price_change(entry)
        change_percent = price_change_percent(entry)
        if entry.direction == "up":
            color = "green"
            arrow = "[bold green]▲[/]"
        elif entry.direction == "down":
            color = "red"
            arrow = "[bold red]▼[/]"
        else:
            color = "bright_black"
            arrow = "[bright_black]─[/]"

        values = list(history.get(symbol, ()))
        spark = f"[bright_cyan]{sparkline(values)}[/]" if len(values) > 1 else ""
        table.add_row(
            symbol,
            f"[{color}]${format_price(entry.price)}[/]",
            f"[{color}]{float(change):+.2f}[/]",
            f"[{color}]{float(change_percent):+.2f}%[/]",
            arrow,
            spark,
        )

    return table


def build_event_log(events: deque[str]) -> Panel:
    text = Text()
    if not events:
        text.append(
            "Watching for notable tick moves (>1% from previous tick)...",
            style="bright_black italic",
        )
    for event in events:
        text.append(event)
        text.append("\n")
    return Panel(
        text,
        title="[bold bright_yellow]Recent Events[/]",
        border_style="bright_black",
        height=8,
    )


def build_dashboard(
    symbols: Sequence[str],
    cache: PriceCache,
    history: dict[str, deque[float]],
    events: deque[str],
    start_time: float,
    duration_seconds: float,
) -> Layout:
    elapsed = time.time() - start_time
    remaining = max(0, duration_seconds - elapsed)

    layout = Layout()
    layout.split_column(
        Layout(name="header", size=3),
        Layout(name="body"),
        Layout(name="footer", size=10),
    )
    header_text = Text.assemble(
        ("  FinAlly ", "bold bright_yellow"),
        ("Market Data Simulator", "bold bright_white"),
        ("  |  ", "bright_black"),
        (f"{elapsed:5.1f}s elapsed", "bright_cyan"),
        ("  |  ", "bright_black"),
        (f"{remaining:4.1f}s remaining", "bright_cyan"),
        ("  |  ", "bright_black"),
        (f"{len(symbols)} tickers", "bright_white"),
        ("  |  ", "bright_black"),
        ("Ctrl+C to exit", "bright_black italic"),
    )
    layout["header"].update(Panel(header_text, border_style="bright_yellow"))
    layout["body"].update(
        Panel(
            build_table(symbols, cache, history),
            title="[bold bright_white]Live Simulated Prices[/]",
            border_style="bright_black",
        )
    )
    layout["footer"].update(build_event_log(events))
    return layout


def print_summary(symbols: Sequence[str], cache: PriceCache) -> None:
    console = Console()
    console.print()
    console.print("[bold bright_yellow]  FinAlly[/] [bold]Session Summary[/]")
    console.print()

    table = Table(border_style="bright_black", header_style="bold bright_white")
    table.add_column("Ticker", style="bold bright_white", width=8)
    table.add_column("Seed Price", justify="right", width=12)
    table.add_column("Final Price", justify="right", width=12)
    table.add_column("Session Change", justify="right", width=14)

    for symbol in symbols:
        entry = cache.get(symbol)
        if entry is None:
            continue
        seed = seed_price(symbol)
        session_change = ((entry.price - seed) / seed) * Decimal("100")
        color = (
            "green"
            if session_change > 0
            else "red"
            if session_change < 0
            else "bright_black"
        )
        table.add_row(
            symbol,
            f"${format_price(seed)}",
            f"[{color}]${format_price(entry.price)}[/]",
            f"[{color}]{float(session_change):+.2f}%[/]",
        )
    console.print(table)
    console.print()


async def run_demo(
    symbols: Sequence[str], duration_seconds: float, interval_seconds: float, seed: int
) -> None:
    normalized_symbols = normalize_symbols(symbols)
    clock = SystemClock()
    cache = PriceCache(normalized_symbols, stale_after_ms=5_000, clock=clock)
    provider = SimulatedMarketDataProvider(
        SimulationConfig(
            symbols={
                symbol: DEFAULT_SYMBOL_CONFIGS[symbol] for symbol in normalized_symbols
            },
            events=EventConfig(),
            seed=seed,
            history_days=30,
        ),
        clock=clock,
    )
    history: dict[str, deque[float]] = {
        symbol: deque(maxlen=40) for symbol in normalized_symbols
    }
    events: deque[str] = deque(maxlen=12)

    first_batch = await provider.get_latest(normalized_symbols)
    cache.apply(first_batch)
    for symbol in normalized_symbols:
        entry = cache.get(symbol)
        if entry is not None:
            history[symbol].append(float(entry.price))

    start_time = time.time()
    try:
        with Live(
            build_dashboard(
                normalized_symbols,
                cache,
                history,
                events,
                start_time,
                duration_seconds,
            ),
            refresh_per_second=4,
            screen=True,
        ) as live:
            while time.time() - start_time < duration_seconds:
                await asyncio.sleep(interval_seconds)
                changed = cache.apply(await provider.get_latest(normalized_symbols))
                for entry in changed:
                    history[entry.symbol].append(float(entry.price))
                    pct = price_change_percent(entry)
                    if abs(pct) > Decimal("1"):
                        direction = "▲" if entry.direction == "up" else "▼"
                        color = "green" if entry.direction == "up" else "red"
                        events.appendleft(
                            f"[bright_black]{time.strftime('%H:%M:%S')}[/]  "
                            f"[bold {color}]{direction} {entry.symbol}[/]  "
                            f"[{color}]{float(pct):+.2f}%[/]  "
                            f"${format_price(entry.price)}"
                        )
                live.update(
                    build_dashboard(
                        normalized_symbols,
                        cache,
                        history,
                        events,
                        start_time,
                        duration_seconds,
                    )
                )
    except KeyboardInterrupt:
        pass
    finally:
        await provider.aclose()
    print_summary(normalized_symbols, cache)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the FinAlly market data simulator demo."
    )
    parser.add_argument("--duration", type=float, default=DEFAULT_DURATION_SECONDS)
    parser.add_argument("--interval", type=float, default=DEFAULT_INTERVAL_SECONDS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--symbols", nargs="+", default=list(SUPPORTED_SYMBOLS))
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.duration <= 0:
        raise SystemExit("--duration must be positive")
    if args.interval <= 0:
        raise SystemExit("--interval must be positive")
    asyncio.run(run_demo(args.symbols, args.duration, args.interval, args.seed))


if __name__ == "__main__":
    main()
