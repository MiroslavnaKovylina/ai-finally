"use client";

import { useEffect, useRef, useState } from "react";
import { fmtPrice } from "@/lib/format";

/**
 * Price value that briefly flashes green on an uptick and red on a downtick.
 * The flash class is re-applied on each change by toggling a keyed nonce so the
 * CSS animation restarts even for consecutive moves in the same direction.
 */
export function PriceCell({
  price,
  testId,
}: {
  price: number | null | undefined;
  testId?: string;
}) {
  const prev = useRef<number | null>(null);
  const [flash, setFlash] = useState<{ cls: string; nonce: number } | null>(null);

  useEffect(() => {
    if (price == null) return;
    const before = prev.current;
    if (before != null && price !== before) {
      setFlash({ cls: price > before ? "flash-up" : "flash-down", nonce: Date.now() });
    }
    prev.current = price;
  }, [price]);

  return (
    <span
      key={flash?.nonce}
      className={`tabnum rounded px-1 ${flash?.cls ?? ""}`}
      data-testid={testId}
    >
      {fmtPrice(price)}
    </span>
  );
}
