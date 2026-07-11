"use client";

import { useEffect, useState } from "react";
import { ApiRequestError, trade } from "@/lib/api";
import { SUPPORTED_SYMBOLS } from "@/lib/constants";
import { fmtMoney } from "@/lib/format";
import type { Side } from "@/lib/types";

interface TradeBarProps {
  ticker: string | null;
  livePrice: number | undefined;
  onExecuted: () => void;
}

type Feedback = { kind: "ok" | "err"; text: string } | null;

export function TradeBar({ ticker, livePrice, onExecuted }: TradeBarProps) {
  const [symbol, setSymbol] = useState(ticker ?? "AAPL");
  const [qty, setQty] = useState("1");
  const [inFlight, setInFlight] = useState(false);
  const [feedback, setFeedback] = useState<Feedback>(null);

  useEffect(() => {
    if (ticker) setSymbol(ticker);
  }, [ticker]);

  const quantity = Number(qty);
  const valid = SUPPORTED_SYMBOLS.includes(symbol as never) && quantity > 0;
  const estimate = livePrice != null ? livePrice * quantity : null;

  async function submit(side: Side) {
    if (!valid || inFlight) return;
    setInFlight(true);
    setFeedback(null);
    try {
      const res = await trade(symbol, side, quantity);
      setFeedback({
        kind: "ok",
        text: `${side === "buy" ? "Bought" : "Sold"} ${res.quantity} ${res.ticker} @ ${res.price.toFixed(2)}`,
      });
      onExecuted();
    } catch (err) {
      const text =
        err instanceof ApiRequestError ? err.message : "Trade failed. Try again.";
      setFeedback({ kind: "err", text });
    } finally {
      setInFlight(false);
    }
  }

  return (
    <section
      className="flex flex-wrap items-center gap-3 border-t border-border bg-panel-2 px-4 py-2.5"
      data-testid="trade-bar"
    >
      <span className="panel-header">Order</span>

      <select
        value={symbol}
        onChange={(e) => setSymbol(e.target.value)}
        data-testid="trade-ticker"
        className="tabnum rounded border border-border bg-panel px-2 py-1 text-sm text-text outline-none focus:border-blue"
      >
        {SUPPORTED_SYMBOLS.map((s) => (
          <option key={s} value={s}>
            {s}
          </option>
        ))}
      </select>

      <input
        type="number"
        min="0"
        step="any"
        value={qty}
        onChange={(e) => setQty(e.target.value)}
        data-testid="trade-qty"
        aria-label="Quantity"
        className="tabnum w-24 rounded border border-border bg-panel px-2 py-1 text-sm text-text outline-none focus:border-blue"
      />

      <span className="tabnum text-xs text-muted">
        {estimate != null ? `≈ ${fmtMoney(estimate)}` : "price pending"}
      </span>

      <button
        type="button"
        data-testid="buy-btn"
        disabled={!valid || inFlight}
        onClick={() => submit("buy")}
        className="rounded bg-purple px-4 py-1 text-sm font-semibold text-white transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
      >
        Buy
      </button>
      <button
        type="button"
        data-testid="sell-btn"
        disabled={!valid || inFlight}
        onClick={() => submit("sell")}
        className="rounded border border-border bg-panel px-4 py-1 text-sm font-semibold text-text transition-colors hover:border-down hover:text-down disabled:cursor-not-allowed disabled:opacity-40"
      >
        Sell
      </button>

      {feedback && (
        <span
          data-testid="trade-feedback"
          className={`text-xs ${feedback.kind === "ok" ? "text-up" : "text-down"}`}
        >
          {feedback.text}
        </span>
      )}
    </section>
  );
}
