import type { LivePrice } from "@/hooks/usePriceStream";
import type { Portfolio, Position } from "./types";

export interface LivePosition extends Position {
  weight: number;
}

export interface DerivedPortfolio {
  cash: number;
  positions: LivePosition[];
  positionsValue: number;
  totalValue: number;
  unrealizedPnl: number;
}

/**
 * Recompute positions, total value, and unrealized P&L from the portfolio
 * baseline plus the latest streamed prices. Falls back to the baseline's
 * current_price when a live price hasn't streamed for a ticker yet.
 */
export function derivePortfolio(
  portfolio: Portfolio | null,
  prices: Record<string, LivePrice>,
): DerivedPortfolio {
  if (!portfolio) {
    return { cash: 0, positions: [], positionsValue: 0, totalValue: 0, unrealizedPnl: 0 };
  }

  const positions: LivePosition[] = portfolio.positions.map((p) => {
    const price = prices[p.ticker]?.price ?? p.current_price;
    const value = price * p.quantity;
    const cost = p.avg_cost * p.quantity;
    const pnl = value - cost;
    return {
      ...p,
      current_price: price,
      unrealized_pnl: pnl,
      pct_change: cost > 0 ? (pnl / cost) * 100 : 0,
      weight: value,
    };
  });

  const positionsValue = positions.reduce((s, p) => s + p.weight, 0);
  for (const p of positions) {
    p.weight = positionsValue > 0 ? p.weight / positionsValue : 0;
  }
  const unrealizedPnl = positions.reduce((s, p) => s + p.unrealized_pnl, 0);

  return {
    cash: portfolio.cash_balance,
    positions,
    positionsValue,
    totalValue: portfolio.cash_balance + positionsValue,
    unrealizedPnl,
  };
}
