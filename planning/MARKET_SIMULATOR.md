# Market simulator

## Goals

The simulator is the default market-data provider. It must:

- run in-process with no network or credentials;
- update all supported symbols roughly every 500 ms;
- produce positive, plausible, correlated prices;
- remain visually active when real markets are closed;
- be exactly reproducible in tests;
- implement the contract in [MARKET_INTERFACE.md](MARKET_INTERFACE.md).

It is a demo price source, not a forecasting or market-replay model. Every
observation must be labeled `source="simulator"` and `recency="simulated"`.

## Structure

Keep stochastic math separate from async orchestration:

```text
simulation.py
├── SimulationConfig       # immutable global and per-symbol parameters
├── SymbolConfig           # seed price, drift, volatility, factor loadings
├── SimulationState        # unrounded prices, current bars, RNG, event state
├── PriceEngine.step()     # pure synchronous state transition
├── PriceEngine.snapshot() # immutable coherent copy
└── SyntheticHistory       # deterministic completed daily bars

simulator.py
└── SimulatedMarketDataProvider  # async protocol adapter and lock

service.py
└── MarketDataService      # clock, 500 ms cadence, cache, cancellation
```

Inject both the random-number generator and clock. Never call module-level
`random`, `datetime.now()`, or `asyncio.sleep()` inside `PriceEngine`.

## Price process

Use correlated geometric Brownian motion (GBM). For symbol `i` over elapsed
time `dt` measured in trading years:

```text
Z_i = market_loading_i × Z_market
    + sector_loading_i × Z_sector(i)
    + sqrt(1 - market_loading_i² - sector_loading_i²) × Z_idiosyncratic_i

S_i(t + dt) = S_i(t) × exp(
    (drift_i - 0.5 × volatility_i²) × dt
    + volatility_i × sqrt(dt) × Z_i
    + event_jump_i
)
```

Draw one market factor per step, one factor per represented sector, and one
idiosyncratic factor per symbol. Require:

```text
market_loading² + sector_loading² <= 1
```

Convert wall-clock seconds to trading years with:

```text
dt = elapsed_seconds / (252 × 6.5 × 60 × 60)
```

Clamp elapsed seconds to a safe range such as `[0, 5]`. A suspended laptop must
not create a several-hour GBM jump when it wakes. Non-positive or non-finite
prices are invariant violations.

The engine stores full-precision `float` prices. Provider output converts with
`Decimal(str(price)).quantize(Decimal("0.01"))`. Rounding is presentation and
portfolio policy, not part of the stochastic state.

## Configuration

Place symbol parameters in one immutable mapping rather than scattering
constants through the engine. These are stable demo anchors, not claims about
current market prices:

| Symbol | Seed | Annual drift | Annual volatility | Sector |
| --- | ---: | ---: | ---: | --- |
| AAPL | 190 | 0.08 | 0.28 | technology |
| GOOGL | 175 | 0.08 | 0.30 | technology |
| MSFT | 420 | 0.08 | 0.25 | technology |
| AMZN | 185 | 0.09 | 0.32 | consumer-tech |
| TSLA | 250 | 0.10 | 0.55 | automotive |
| NVDA | 135 | 0.10 | 0.50 | semiconductors |
| META | 500 | 0.09 | 0.35 | technology |
| JPM | 200 | 0.06 | 0.22 | financials |
| V | 275 | 0.07 | 0.20 | financials |
| NFLX | 650 | 0.09 | 0.40 | media |

Suggested initial loadings are `0.45` market and `0.45` sector. They give
positive broad and sector correlation while leaving idiosyncratic movement.
Tune configuration, not formulas, when the UI needs more or less motion.

## Events

GBM alone can look uneventful in a short demo. Add rare jump events with a
time-based Poisson hazard so behavior does not depend on polling frequency:

```text
probability_of_event = 1 - exp(-events_per_second × elapsed_seconds)
event_jump = sign × uniform(0.02, 0.05)
```

Use a default global rate near one event every three minutes, choose one symbol
uniformly, and choose the sign with equal probability. Add a per-symbol
cooldown so a ticker cannot repeatedly jump. `event_jump` is a log return, so
it belongs inside the exponent in the GBM equation.

Events must use the same seeded RNG as ordinary movement and update daily
OHLC. Tests can set the rate to zero or inject a scripted RNG. Do not introduce
unseeded entropy.

## Determinism

Determinism requires more than passing `seed=42`:

1. Keep a dedicated `random.Random(seed)` instance in engine state.
2. Iterate symbols and sector names in sorted order.
3. Inject exact timestamps; calculate `dt` from them.
4. Keep stepping separate from reads. A snapshot must consume no random draws.
5. Use stable cryptographic derivation for per-symbol history seeds, for
   example SHA-256 of `"{seed}:history:{symbol}"`. Never use Python's randomized
   `hash()`.
6. In tests, call `step()` with a fixed sequence such as 500 ms increments and
   compare exact output or a checked-in golden sequence.

Production scheduling can drift without changing numerical correctness because
the actual bounded elapsed time is passed to `step`.

## Latest-price lifecycle

The simulator provider owns one engine and an async lock:

```python
class SimulatedMarketDataProvider:
    source = "simulator"

    async def get_latest(self, symbols: Sequence[str]) -> BatchResult[PriceObservation]:
        received_at = self._clock.now_utc()
        async with self._lock:
            self._engine.step(received_at)
            snapshot = self._engine.snapshot(symbols)
        return observations_from(snapshot, received_at)
```

`MarketDataService` calls `get_latest(all_symbols)` once per cycle. Reads by
routes or SSE clients come from `PriceCache`, never directly from the engine.
Therefore adding clients cannot advance or otherwise alter the simulated path.

The first cache population should happen immediately at startup, before the
first 500 ms sleep. The initial `previous_price` equals the initial price, so
direction is `flat`.

## Simulated daily/EOD bars

Daily-bar support has two parts:

1. At startup, `SyntheticHistory` creates a configurable number of completed
   daily bars ending immediately before the current simulation date. It uses a
   separate, deterministically derived RNG stream so requesting history cannot
   change the live path. Generate a chain of daily GBM closes and plausible
   intraday high/low ranges; ensure `low <= min(open, close)` and
   `high >= max(open, close)`.
2. The live engine accumulates open, high, low, close, and synthetic volume for
   the current simulation date. On date rollover it archives that completed
   bar and starts the next bar at the previous close.

The simulator intentionally runs 24/7. Its "trading date" is therefore a
simulation date in `America/New_York`, not an exchange-calendar guarantee.
Weekend and holiday bars may exist and remain labeled simulated.
`get_daily_bars(symbols, date)` returns only archived or generated completed
bars. It reports the current incomplete date as missing rather than presenting
a partial bar as EOD.

Generate positive integer-like volume from a configured per-symbol baseline
and bounded log-normal noise. Calculate VWAP as an approximation inside the
day's `[low, high]` range. Neither field is used to fill trades.

## Numerical and concurrency invariants

Validate after every step:

- every price is finite and strictly positive;
- all configured symbols exist exactly once;
- timestamps are aware UTC and never move backward;
- event cooldowns are non-negative;
- daily `low <= open, close <= high`;
- a coherent snapshot contains values from one engine step.

Only the provider adapter needs an async lock. The pure engine is synchronous
and must never await while state is partially updated. Build a new state or
complete mutation while holding the lock, then publish an immutable snapshot.

## Pseudocode

```python
def step(now: datetime) -> None:
    elapsed = clamp((now - state.last_step).total_seconds(), 0.0, 5.0)
    if elapsed == 0:
        return

    dt = elapsed / TRADING_SECONDS_PER_YEAR
    market_z = rng.gauss(0.0, 1.0)
    sector_z = {name: rng.gauss(0.0, 1.0) for name in sorted(sectors)}
    event = maybe_choose_event(rng, elapsed, state.cooldowns)

    next_prices = {}
    for symbol in sorted(config.symbols):
        cfg = config.symbols[symbol]
        idio_z = rng.gauss(0.0, 1.0)
        residual = sqrt(1.0 - cfg.market_loading**2 - cfg.sector_loading**2)
        correlated_z = (
            cfg.market_loading * market_z
            + cfg.sector_loading * sector_z[cfg.sector]
            + residual * idio_z
        )
        jump = event.log_jump if event.symbol == symbol else 0.0
        log_return = (
            (cfg.drift - 0.5 * cfg.volatility**2) * dt
            + cfg.volatility * sqrt(dt) * correlated_z
            + jump
        )
        next_prices[symbol] = state.prices[symbol] * exp(log_return)

    validate(next_prices)
    state.commit(next_prices, now, event)
```

Do not use clipping to hide invalid math. A small positive emergency floor can
protect against floating-point underflow, but validation should still expose
configuration or implementation defects.

## Tests

- Same seed, config, timestamps, and calls produce the same sequence.
- Different seeds produce a different sequence.
- Reads do not consume RNG state or alter later prices.
- Prices stay positive and finite over a long accelerated run.
- Empirical return correlations are positive market-wide and stronger within
  the same sector over a sufficiently large deterministic sample.
- Event rate zero produces no jumps; scripted events have the configured
  magnitude and cooldown.
- A five-second elapsed-time clamp prevents wake-from-sleep jumps.
- Rounding never feeds back into the next step.
- Daily OHLC invariants hold, history generation does not alter the live path,
  and the current incomplete date is reported missing.
- Concurrent snapshots are coherent and shutdown leaves no task running.

