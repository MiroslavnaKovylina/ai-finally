"use client";

import { useEffect, useRef, useState } from "react";
import type { Direction, PriceEntry } from "@/lib/types";

export type ConnectionStatus = "connected" | "reconnecting" | "disconnected";

export interface LivePrice {
  ticker: string;
  price: number;
  previousPrice: number;
  direction: Direction;
  timestamp: string;
}

export interface SparkPoint {
  t: number;
  price: number;
}

export interface PriceState {
  /** Latest price per ticker. */
  prices: Record<string, LivePrice>;
  /** Progressive per-ticker price history, accumulated from the stream since load. */
  history: Record<string, SparkPoint[]>;
  /** First price seen this session per ticker — the % change reference. */
  sessionRef: Record<string, number>;
  status: ConnectionStatus;
}

/** How many points to retain per ticker for sparklines / the main chart. */
const MAX_POINTS = 240;

/**
 * Subscribes to `/api/stream/prices` via native EventSource. Handles the initial
 * `snapshot`, incremental `price_update` batches, and browser auto-reconnect
 * (every reconnect replays a fresh snapshot). Accumulates per-ticker history and
 * captures each ticker's first-seen price as the session reference.
 */
export function usePriceStream(): PriceState {
  const [prices, setPrices] = useState<Record<string, LivePrice>>({});
  const [history, setHistory] = useState<Record<string, SparkPoint[]>>({});
  const [status, setStatus] = useState<ConnectionStatus>("reconnecting");
  const sessionRef = useRef<Record<string, number>>({});

  useEffect(() => {
    const source = new EventSource("/api/stream/prices");

    const apply = (entries: PriceEntry[]) => {
      const now = Date.now();
      setPrices((prev) => {
        const next = { ...prev };
        for (const e of entries) {
          next[e.ticker] = {
            ticker: e.ticker,
            price: e.price,
            previousPrice: e.previous_price,
            direction: e.direction,
            timestamp: e.timestamp,
          };
          if (sessionRef.current[e.ticker] === undefined) {
            sessionRef.current[e.ticker] = e.price;
          }
        }
        return next;
      });
      setHistory((prev) => {
        const next = { ...prev };
        for (const e of entries) {
          const series = next[e.ticker] ? [...next[e.ticker]] : [];
          series.push({ t: now, price: e.price });
          if (series.length > MAX_POINTS) series.shift();
          next[e.ticker] = series;
        }
        return next;
      });
    };

    const onSnapshot = (ev: MessageEvent) => {
      setStatus("connected");
      const data = JSON.parse(ev.data);
      apply(data.prices ?? []);
    };
    const onUpdate = (ev: MessageEvent) => {
      setStatus("connected");
      const data = JSON.parse(ev.data);
      apply(data.prices ?? []);
    };

    source.addEventListener("snapshot", onSnapshot as EventListener);
    source.addEventListener("price_update", onUpdate as EventListener);
    source.onopen = () => setStatus("connected");
    source.onerror = () => {
      // EventSource retries automatically; CLOSED means it gave up.
      setStatus(source.readyState === EventSource.CLOSED ? "disconnected" : "reconnecting");
    };

    return () => source.close();
  }, []);

  return { prices, history, sessionRef: sessionRef.current, status };
}
