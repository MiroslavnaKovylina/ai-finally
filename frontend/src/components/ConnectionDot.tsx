"use client";

import type { ConnectionStatus } from "@/hooks/usePriceStream";

const CONFIG: Record<ConnectionStatus, { color: string; label: string }> = {
  connected: { color: "var(--color-up)", label: "Live" },
  reconnecting: { color: "var(--color-accent)", label: "Reconnecting" },
  disconnected: { color: "var(--color-down)", label: "Offline" },
};

export function ConnectionDot({ status }: { status: ConnectionStatus }) {
  const { color, label } = CONFIG[status];
  return (
    <div
      className="flex items-center gap-2"
      data-testid="connection-status"
      data-status={status}
      title={`Market data: ${label}`}
    >
      <span
        className="inline-block h-2.5 w-2.5 rounded-full"
        style={{
          backgroundColor: color,
          boxShadow: `0 0 8px ${color}`,
          animation: status === "connected" ? undefined : "pulse 1.2s infinite",
        }}
      />
      <span className="text-xs text-muted">{label}</span>
    </div>
  );
}
