"use client";

import { useState } from "react";
import type { LivePrice, SparkPoint } from "@/hooks/usePriceStream";
import { SUPPORTED_SYMBOLS } from "@/lib/constants";
import { fmtPct, pnlColor } from "@/lib/format";
import type { WatchlistEntry } from "@/lib/types";
import { PriceCell } from "./PriceCell";
import { Sparkline } from "./Sparkline";

interface WatchlistProps {
  entries: WatchlistEntry[];
  prices: Record<string, LivePrice>;
  history: Record<string, SparkPoint[]>;
  sessionRef: Record<string, number>;
  selected: string | null;
  onSelect: (ticker: string) => void;
  onAdd: (ticker: string) => void;
  onRemove: (ticker: string) => void;
}

function sessionChange(price: number | undefined, ref: number | undefined): number | null {
  if (price == null || ref == null || ref === 0) return null;
  return ((price - ref) / ref) * 100;
}

export function Watchlist({
  entries,
  prices,
  history,
  sessionRef,
  selected,
  onSelect,
  onAdd,
  onRemove,
}: WatchlistProps) {
  const [toAdd, setToAdd] = useState("");
  const watched = new Set(entries.map((e) => e.ticker));
  const available = SUPPORTED_SYMBOLS.filter((s) => !watched.has(s));

  return (
    <section className="panel flex h-full flex-col" data-testid="watchlist">
      <div className="flex items-center justify-between border-b border-border px-3 py-2">
        <h2 className="panel-header">Watchlist</h2>
        <div className="flex items-center gap-1">
          <select
            value={toAdd}
            onChange={(e) => setToAdd(e.target.value)}
            data-testid="watchlist-add-select"
            className="tabnum rounded border border-border bg-panel-2 px-1 py-0.5 text-xs text-text outline-none focus:border-blue"
          >
            <option value="">+ Add</option>
            {available.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
          <button
            type="button"
            data-testid="watchlist-add-btn"
            disabled={!toAdd}
            onClick={() => {
              if (toAdd) {
                onAdd(toAdd);
                setToAdd("");
              }
            }}
            className="rounded bg-blue px-2 py-0.5 text-xs font-medium text-bg disabled:opacity-40"
          >
            Add
          </button>
        </div>
      </div>

      <div className="grid grid-cols-[1fr_auto_auto_auto] items-center gap-x-2 border-b border-border-soft px-3 py-1 text-[0.6rem] uppercase tracking-wider text-faint">
        <span>Symbol</span>
        <span className="text-right">Last</span>
        <span className="text-right">Chg%</span>
        <span className="text-right">Trend</span>
      </div>

      <div className="flex-1 overflow-y-auto">
        {entries.length === 0 && (
          <p className="px-3 py-4 text-xs text-faint">Loading watchlist…</p>
        )}
        {entries.map((entry) => {
          const live = prices[entry.ticker];
          const change = sessionChange(live?.price, sessionRef[entry.ticker]);
          const isSel = selected === entry.ticker;
          return (
            <div
              key={entry.ticker}
              data-testid="watchlist-row"
              data-ticker={entry.ticker}
              onClick={() => onSelect(entry.ticker)}
              className={`group grid cursor-pointer grid-cols-[1fr_auto_auto_auto] items-center gap-x-2 border-b border-border-soft px-3 py-1.5 text-sm transition-colors hover:bg-panel-2 ${
                isSel ? "bg-panel-2" : ""
              }`}
            >
              <div className="flex items-center gap-1.5">
                <span
                  className={`h-3.5 w-0.5 rounded ${isSel ? "bg-accent" : "bg-transparent"}`}
                />
                <span className="font-medium">{entry.ticker}</span>
                <button
                  type="button"
                  data-testid="watchlist-remove-btn"
                  title={`Remove ${entry.ticker}`}
                  onClick={(e) => {
                    e.stopPropagation();
                    onRemove(entry.ticker);
                  }}
                  className="hidden text-xs text-faint hover:text-down group-hover:inline"
                >
                  ✕
                </button>
              </div>
              <span className="text-right" data-testid="watchlist-price">
                {live ? (
                  <PriceCell price={live.price} />
                ) : (
                  <span className="tabnum text-faint">
                    {entry.price_status === "pending" ? "…" : "--"}
                  </span>
                )}
              </span>
              <span
                className={`tabnum text-right text-xs ${change == null ? "text-faint" : pnlColor(change)}`}
                data-testid="watchlist-change"
              >
                {fmtPct(change)}
              </span>
              <span className="flex justify-end">
                <Sparkline
                  points={history[entry.ticker] ?? []}
                  color={change != null && change < 0 ? "var(--color-down)" : "var(--color-up)"}
                />
              </span>
            </div>
          );
        })}
      </div>
    </section>
  );
}
