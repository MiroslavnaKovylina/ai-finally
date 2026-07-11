"use client";

import { useMemo } from "react";
import type { SparkPoint } from "@/hooks/usePriceStream";

interface SparklineProps {
  points: SparkPoint[];
  width?: number;
  height?: number;
  color: string;
}

/**
 * Minimal inline-SVG sparkline. Kept dependency-free since it renders in every
 * watchlist row and updates on every tick.
 */
export function Sparkline({ points, width = 72, height = 24, color }: SparklineProps) {
  const path = useMemo(() => {
    if (points.length < 2) return "";
    const values = points.map((p) => p.price);
    const min = Math.min(...values);
    const max = Math.max(...values);
    const range = max - min || 1;
    const step = width / (points.length - 1);
    return values
      .map((v, i) => {
        const x = i * step;
        const y = height - ((v - min) / range) * (height - 2) - 1;
        return `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(" ");
  }, [points, width, height]);

  if (!path) {
    return <div style={{ width, height }} className="text-[0.6rem] text-faint" />;
  }

  return (
    <svg width={width} height={height} className="overflow-visible" aria-hidden>
      <path d={path} fill="none" stroke={color} strokeWidth={1.25} strokeLinejoin="round" />
    </svg>
  );
}
