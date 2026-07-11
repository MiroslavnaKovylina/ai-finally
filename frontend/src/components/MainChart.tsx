"use client";

import {
  Area,
  AreaChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { LivePrice, SparkPoint } from "@/hooks/usePriceStream";
import { fmtPrice } from "@/lib/format";

interface MainChartProps {
  ticker: string | null;
  points: SparkPoint[];
  live: LivePrice | undefined;
}

const AXIS = "#5b6673";

export function MainChart({ ticker, points, live }: MainChartProps) {
  const up = live ? live.price >= live.previousPrice : true;
  const stroke = up ? "var(--color-up)" : "var(--color-down)";
  const data = points.map((p) => ({ t: p.t, price: p.price }));

  return (
    <section className="panel flex h-full flex-col" data-testid="main-chart">
      <div className="flex items-baseline justify-between border-b border-border px-3 py-2">
        <div className="flex items-baseline gap-2">
          <h2 className="text-base font-semibold">{ticker ?? "—"}</h2>
          <span className="panel-header">Live · session</span>
        </div>
        {live && (
          <span className="tabnum text-lg" style={{ color: stroke }}>
            {fmtPrice(live.price)}
          </span>
        )}
      </div>
      <div className="min-h-0 flex-1 p-2">
        {data.length < 2 ? (
          <div className="flex h-full items-center justify-center text-xs text-faint">
            {ticker ? "Accumulating live data…" : "Select a ticker"}
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              <defs>
                <linearGradient id="mainFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={stroke} stopOpacity={0.28} />
                  <stop offset="100%" stopColor={stroke} stopOpacity={0} />
                </linearGradient>
              </defs>
              <XAxis dataKey="t" hide />
              <YAxis
                domain={["auto", "auto"]}
                orientation="right"
                width={52}
                tick={{ fill: AXIS, fontSize: 10 }}
                tickFormatter={(v) => fmtPrice(v as number)}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip
                contentStyle={{
                  background: "#131a24",
                  border: "1px solid #263041",
                  borderRadius: 6,
                  fontSize: 12,
                }}
                labelFormatter={(t) => new Date(t as number).toLocaleTimeString()}
                formatter={(v) => [fmtPrice(v as number), "Price"]}
              />
              <Area
                type="monotone"
                dataKey="price"
                stroke={stroke}
                strokeWidth={1.6}
                fill="url(#mainFill)"
                isAnimationActive={false}
                dot={false}
              />
            </AreaChart>
          </ResponsiveContainer>
        )}
      </div>
    </section>
  );
}
