"use client";

import type { LivePosition } from "@/lib/derive";
import { fmtPct, fmtPrice, fmtQty, fmtSignedMoney, pnlColor } from "@/lib/format";

interface PositionsTableProps {
  positions: LivePosition[];
  onSelect: (ticker: string) => void;
}

export function PositionsTable({ positions, onSelect }: PositionsTableProps) {
  return (
    <section className="panel flex h-full flex-col" data-testid="positions-table">
      <div className="border-b border-border px-3 py-2">
        <h2 className="panel-header">Positions</h2>
      </div>
      <div className="min-h-0 flex-1 overflow-auto">
        <table className="w-full text-sm">
          <thead className="sticky top-0 bg-panel text-[0.6rem] uppercase tracking-wider text-faint">
            <tr>
              <th className="px-3 py-1.5 text-left font-normal">Symbol</th>
              <th className="px-3 py-1.5 text-right font-normal">Qty</th>
              <th className="px-3 py-1.5 text-right font-normal">Avg Cost</th>
              <th className="px-3 py-1.5 text-right font-normal">Price</th>
              <th className="px-3 py-1.5 text-right font-normal">P&L</th>
              <th className="px-3 py-1.5 text-right font-normal">%</th>
            </tr>
          </thead>
          <tbody>
            {positions.length === 0 && (
              <tr>
                <td colSpan={6} className="px-3 py-4 text-center text-xs text-faint">
                  No open positions
                </td>
              </tr>
            )}
            {positions.map((p) => (
              <tr
                key={p.ticker}
                data-testid="position-row"
                data-ticker={p.ticker}
                onClick={() => onSelect(p.ticker)}
                className="cursor-pointer border-b border-border-soft hover:bg-panel-2"
              >
                <td className="px-3 py-1.5 font-medium">{p.ticker}</td>
                <td className="tabnum px-3 py-1.5 text-right">{fmtQty(p.quantity)}</td>
                <td className="tabnum px-3 py-1.5 text-right text-muted">
                  {fmtPrice(p.avg_cost)}
                </td>
                <td className="tabnum px-3 py-1.5 text-right">{fmtPrice(p.current_price)}</td>
                <td className={`tabnum px-3 py-1.5 text-right ${pnlColor(p.unrealized_pnl)}`}>
                  {fmtSignedMoney(p.unrealized_pnl)}
                </td>
                <td className={`tabnum px-3 py-1.5 text-right ${pnlColor(p.pct_change)}`}>
                  {fmtPct(p.pct_change)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
