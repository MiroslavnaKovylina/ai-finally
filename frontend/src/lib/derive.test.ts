import type { LivePrice } from "@/hooks/usePriceStream";
import { derivePortfolio } from "./derive";
import type { Portfolio } from "./types";

function live(ticker: string, price: number): LivePrice {
  return { ticker, price, previousPrice: price, direction: "flat", timestamp: "t" };
}

const portfolio: Portfolio = {
  cash_balance: 8000,
  total_value: 0,
  positions: [
    {
      ticker: "AAPL",
      quantity: 10,
      avg_cost: 100,
      current_price: 100,
      unrealized_pnl: 0,
      pct_change: 0,
    },
    {
      ticker: "TSLA",
      quantity: 5,
      avg_cost: 200,
      current_price: 200,
      unrealized_pnl: 0,
      pct_change: 0,
    },
  ],
};

describe("derivePortfolio", () => {
  test("returns zeros for a null baseline", () => {
    expect(derivePortfolio(null, {})).toEqual({
      cash: 0,
      positions: [],
      positionsValue: 0,
      totalValue: 0,
      unrealizedPnl: 0,
    });
  });

  test("recomputes value, P&L, and normalized weights from live prices", () => {
    const prices = { AAPL: live("AAPL", 110), TSLA: live("TSLA", 190) };
    const d = derivePortfolio(portfolio, prices);

    // AAPL: 110*10=1100 (cost 1000, +100); TSLA: 190*5=950 (cost 1000, -50)
    expect(d.positionsValue).toBe(2050);
    expect(d.totalValue).toBe(10050);
    expect(d.unrealizedPnl).toBe(50);
    expect(d.cash).toBe(8000);

    const aapl = d.positions.find((p) => p.ticker === "AAPL")!;
    expect(aapl.current_price).toBe(110);
    expect(aapl.unrealized_pnl).toBe(100);
    expect(aapl.pct_change).toBeCloseTo(10);
    expect(aapl.weight).toBeCloseTo(1100 / 2050);
  });

  test("falls back to baseline current_price when a ticker has no live price", () => {
    const d = derivePortfolio(portfolio, {});
    expect(d.positionsValue).toBe(2000);
    const aapl = d.positions.find((p) => p.ticker === "AAPL")!;
    expect(aapl.unrealized_pnl).toBe(0);
  });

  test("a zero-cost position yields 0 percent change", () => {
    const p: Portfolio = {
      cash_balance: 0,
      total_value: 0,
      positions: [
        {
          ticker: "AAPL",
          quantity: 1,
          avg_cost: 0,
          current_price: 0,
          unrealized_pnl: 0,
          pct_change: 0,
        },
      ],
    };
    const d = derivePortfolio(p, { AAPL: live("AAPL", 5) });
    expect(d.positions[0].pct_change).toBe(0);
    expect(d.positions[0].weight).toBe(1);
  });
});
