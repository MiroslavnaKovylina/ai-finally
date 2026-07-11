"use client";

import { useCallback, useEffect, useState } from "react";
import { addWatch, getWatchlist, removeWatch } from "@/lib/api";
import type { WatchlistEntry } from "@/lib/types";

/**
 * Watchlist membership. Prices for rendering come from the live stream, not from
 * these entries — this hook only owns which tickers are watched.
 */
export function useWatchlist() {
  const [entries, setEntries] = useState<WatchlistEntry[]>([]);

  const refetch = useCallback(async () => {
    try {
      const { tickers } = await getWatchlist();
      setEntries(tickers);
    } catch {
      // Backend not ready; leave existing entries.
    }
  }, []);

  useEffect(() => {
    void refetch();
  }, [refetch]);

  const add = useCallback(
    async (ticker: string) => {
      await addWatch(ticker);
      await refetch();
    },
    [refetch],
  );

  const remove = useCallback(
    async (ticker: string) => {
      await removeWatch(ticker);
      await refetch();
    },
    [refetch],
  );

  return { entries, add, remove, refetch };
}
