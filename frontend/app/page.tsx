"use client";

import { useCallback, useMemo, useState } from "react";
import { ChatPanel } from "@/components/ChatPanel";
import { Header } from "@/components/Header";
import { Heatmap } from "@/components/Heatmap";
import { MainChart } from "@/components/MainChart";
import { PnLChart } from "@/components/PnLChart";
import { PositionsTable } from "@/components/PositionsTable";
import { TradeBar } from "@/components/TradeBar";
import { Watchlist } from "@/components/Watchlist";
import { useHistory } from "@/hooks/useHistory";
import { usePortfolio } from "@/hooks/usePortfolio";
import { usePriceStream } from "@/hooks/usePriceStream";
import { useWatchlist } from "@/hooks/useWatchlist";
import { derivePortfolio } from "@/lib/derive";

export default function Page() {
  const { prices, history, sessionRef, status } = usePriceStream();
  const { portfolio, refetch: refetchPortfolio } = usePortfolio();
  const { snapshots, refetch: refetchHistory } = useHistory();
  const watchlist = useWatchlist();
  const [selected, setSelected] = useState<string>("AAPL");

  const derived = useMemo(
    () => derivePortfolio(portfolio, prices),
    [portfolio, prices],
  );

  const onTradeExecuted = useCallback(() => {
    void refetchPortfolio();
    void refetchHistory();
  }, [refetchPortfolio, refetchHistory]);

  const onChatActions = useCallback(() => {
    void refetchPortfolio();
    void refetchHistory();
    void watchlist.refetch();
  }, [refetchPortfolio, refetchHistory, watchlist]);

  const ready = portfolio != null;

  return (
    <div className="flex h-screen flex-col bg-bg text-text">
      <Header
        totalValue={derived.totalValue}
        cash={derived.cash}
        unrealizedPnl={derived.unrealizedPnl}
        status={status}
        ready={ready}
      />

      <main className="grid min-h-0 flex-1 grid-cols-[320px_1fr_360px] gap-2 p-2">
        {/* Left: watchlist */}
        <div className="min-h-0">
          <Watchlist
            entries={watchlist.entries}
            prices={prices}
            history={history}
            sessionRef={sessionRef}
            selected={selected}
            onSelect={setSelected}
            onAdd={(t) => void watchlist.add(t)}
            onRemove={(t) => void watchlist.remove(t)}
          />
        </div>

        {/* Center: chart + heatmap/pnl + positions */}
        <div className="grid min-h-0 grid-rows-[minmax(0,1.4fr)_minmax(0,1fr)_minmax(0,1fr)] gap-2">
          <MainChart
            ticker={selected}
            points={history[selected] ?? []}
            live={prices[selected]}
          />
          <div className="grid min-h-0 grid-cols-2 gap-2">
            <Heatmap positions={derived.positions} />
            <PnLChart snapshots={snapshots} />
          </div>
          <PositionsTable positions={derived.positions} onSelect={setSelected} />
        </div>

        {/* Right: chat */}
        <div className="min-h-0">
          <ChatPanel onActions={onChatActions} />
        </div>
      </main>

      <TradeBar
        ticker={selected}
        livePrice={prices[selected]?.price}
        onExecuted={onTradeExecuted}
      />
    </div>
  );
}
