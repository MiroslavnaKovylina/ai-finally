"use client";

import { useCallback, useEffect, useState } from "react";
import { getHistory } from "@/lib/api";
import type { Snapshot } from "@/lib/types";

/** Portfolio value snapshots for the P&L chart; refetch after a trade. */
export function useHistory() {
  const [snapshots, setSnapshots] = useState<Snapshot[]>([]);

  const refetch = useCallback(async () => {
    try {
      const { snapshots: s } = await getHistory();
      setSnapshots(s);
    } catch {
      // Backend not ready.
    }
  }, []);

  useEffect(() => {
    void refetch();
  }, [refetch]);

  return { snapshots, refetch };
}
