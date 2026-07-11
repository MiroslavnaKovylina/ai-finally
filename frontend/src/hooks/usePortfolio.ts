"use client";

import { useCallback, useEffect, useState } from "react";
import { getPortfolio } from "@/lib/api";
import type { Portfolio } from "@/lib/types";

/**
 * The authoritative portfolio baseline (cash + positions with avg_cost). Live
 * total value and P&L are derived elsewhere from this baseline plus streamed
 * prices; call `refetch` after a completed trade to get a new baseline.
 */
export function usePortfolio() {
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  const [loading, setLoading] = useState(true);

  const refetch = useCallback(async () => {
    try {
      setPortfolio(await getPortfolio());
    } catch {
      // Backend may not be ready yet; keep the last known baseline.
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refetch();
  }, [refetch]);

  return { portfolio, loading, refetch };
}
