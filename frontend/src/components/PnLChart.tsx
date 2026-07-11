"use client";

import {
  Area,
  AreaChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { fmtMoney } from "@/lib/format";
import type { Snapshot } from "@/lib/types";

const AXIS = "#5b6673";

export function PnLChart({ snapshots }: { snapshots: Snapshot[] }) {
  const data = snapshots.map((s) => ({
    t: new Date(s.recorded_at).getTime(),
    value: s.total_value,
  }));
  const first = data[0]?.value ?? 0;
  const last = data[data.length - 1]?.value ?? 0;
  const up = last >= first;
  const stroke = up ? "var(--color-up)" : "var(--color-down)";

  return (
    <section className="panel flex h-full flex-col" data-testid="pnl-chart">
      <div className="border-b border-border px-3 py-2">
        <h2 className="panel-header">Portfolio Value</h2>
      </div>
      <div className="min-h-0 flex-1 p-2">
        {data.length < 2 ? (
          <div className="flex h-full items-center justify-center text-xs text-faint">
            Building history…
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              <defs>
                <linearGradient id="pnlFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={stroke} stopOpacity={0.25} />
                  <stop offset="100%" stopColor={stroke} stopOpacity={0} />
                </linearGradient>
              </defs>
              <XAxis dataKey="t" hide />
              <YAxis
                domain={["auto", "auto"]}
                orientation="right"
                width={58}
                tick={{ fill: AXIS, fontSize: 10 }}
                tickFormatter={(v) => `$${Math.round(v as number).toLocaleString()}`}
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
                labelFormatter={(t) => new Date(t as number).toLocaleString()}
                formatter={(v) => [fmtMoney(v as number), "Total"]}
              />
              <Area
                type="monotone"
                dataKey="value"
                stroke={stroke}
                strokeWidth={1.6}
                fill="url(#pnlFill)"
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
