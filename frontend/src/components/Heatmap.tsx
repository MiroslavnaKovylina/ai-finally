"use client";

import { ResponsiveContainer, Treemap } from "recharts";
import type { LivePosition } from "@/lib/derive";
import { fmtPct } from "@/lib/format";

/** Blend a P&L percent into a green/red fill, saturating around +/-8%. */
function pnlFill(pct: number): string {
  const mag = Math.min(Math.abs(pct) / 8, 1);
  const alpha = 0.18 + mag * 0.6;
  const base = pct >= 0 ? "46, 189, 133" : "246, 70, 93";
  return `rgba(${base}, ${alpha.toFixed(2)})`;
}

interface CellProps {
  x?: number;
  y?: number;
  width?: number;
  height?: number;
  ticker?: string;
  pct?: number;
}

function Cell({ x = 0, y = 0, width = 0, height = 0, ticker, pct }: CellProps) {
  const show = width > 44 && height > 26;
  return (
    <g>
      <rect
        x={x}
        y={y}
        width={width}
        height={height}
        fill={pct == null ? "#1a1a2e" : pnlFill(pct)}
        stroke="#0d1117"
        strokeWidth={2}
      />
      {show && ticker && (
        <>
          <text x={x + 6} y={y + 16} fill="#e6edf3" fontSize={12} fontWeight={600}>
            {ticker}
          </text>
          <text
            x={x + 6}
            y={y + 30}
            className="tabnum"
            fill="#e6edf3"
            fontSize={10}
            opacity={0.85}
          >
            {fmtPct(pct)}
          </text>
        </>
      )}
    </g>
  );
}

export function Heatmap({ positions }: { positions: LivePosition[] }) {
  const data = positions.map((p) => ({
    name: p.ticker,
    ticker: p.ticker,
    pct: p.pct_change,
    size: Math.max(p.weight, 0.0001),
  }));

  return (
    <section className="panel flex h-full flex-col" data-testid="heatmap">
      <div className="border-b border-border px-3 py-2">
        <h2 className="panel-header">Portfolio Heatmap</h2>
      </div>
      <div className="min-h-0 flex-1 p-1">
        {data.length === 0 ? (
          <div className="flex h-full items-center justify-center text-xs text-faint">
            No positions yet
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <Treemap
              data={data}
              dataKey="size"
              isAnimationActive={false}
              content={<Cell />}
            />
          </ResponsiveContainer>
        )}
      </div>
    </section>
  );
}
