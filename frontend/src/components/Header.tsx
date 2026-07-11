"use client";

import type { ConnectionStatus } from "@/hooks/usePriceStream";
import { fmtMoney, fmtSignedMoney, pnlColor } from "@/lib/format";
import { ConnectionDot } from "./ConnectionDot";

interface HeaderProps {
  totalValue: number;
  cash: number;
  unrealizedPnl: number;
  status: ConnectionStatus;
  ready: boolean;
}

function Stat({
  label,
  value,
  testId,
  className,
}: {
  label: string;
  value: string;
  testId?: string;
  className?: string;
}) {
  return (
    <div className="flex flex-col items-end">
      <span className="panel-header">{label}</span>
      <span className={`tabnum text-lg leading-tight ${className ?? ""}`} data-testid={testId}>
        {value}
      </span>
    </div>
  );
}

export function Header({ totalValue, cash, unrealizedPnl, status, ready }: HeaderProps) {
  return (
    <header className="flex items-center justify-between border-b border-border bg-panel-2 px-4 py-2.5">
      <div className="flex items-center gap-3">
        <div className="flex items-baseline gap-1.5">
          <span className="text-lg font-bold tracking-tight text-accent">FinAlly</span>
          <span className="hidden text-[0.65rem] uppercase tracking-widest text-faint sm:inline">
            Trading Workstation
          </span>
        </div>
        <ConnectionDot status={status} />
      </div>

      <div className="flex items-center gap-6">
        <Stat
          label="Unrealized P&L"
          value={ready ? fmtSignedMoney(unrealizedPnl) : "--"}
          className={ready ? pnlColor(unrealizedPnl) : "text-muted"}
          testId="header-pnl"
        />
        <Stat label="Cash" value={fmtMoney(cash)} testId="header-cash" className="text-text" />
        <Stat
          label="Total Value"
          value={ready ? fmtMoney(totalValue) : "--"}
          testId="header-total"
          className="text-accent font-semibold"
        />
      </div>
    </header>
  );
}
