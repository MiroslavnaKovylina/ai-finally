/** Shared API contract types, mirroring PLAN.md section 8. */

export type Direction = "up" | "down" | "flat";
export type PriceStatus = "pending" | "available" | "stale" | "unavailable";

/** One price entry from an SSE snapshot / price_update event. */
export interface PriceEntry {
  ticker: string;
  price: number;
  previous_price: number;
  timestamp: string;
  direction: Direction;
}

export interface WatchlistEntry {
  ticker: string;
  price: number | null;
  price_status: PriceStatus;
  added_at: string;
}

export interface Position {
  ticker: string;
  quantity: number;
  avg_cost: number;
  current_price: number;
  unrealized_pnl: number;
  pct_change: number;
}

export interface Portfolio {
  cash_balance: number;
  positions: Position[];
  total_value: number;
}

export interface Snapshot {
  total_value: number;
  recorded_at: string;
}

export type Side = "buy" | "sell";

export interface TradeResult {
  ticker: string;
  side: Side;
  quantity: number;
  price: number;
  executed_at: string;
  cash_balance: number;
  total_value: number;
}

export interface ChatAction {
  type: "trade" | "watchlist_change";
  status: "success" | "failed";
  ticker: string;
  side?: Side;
  quantity?: number;
  price?: number;
  action?: "add" | "remove";
  code?: string;
  message?: string;
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  actions?: ChatAction[] | null;
  created_at?: string;
}

export interface ChatResponse {
  message: string;
  actions?: ChatAction[];
}

export interface ApiError {
  error: { code: string; message: string };
}
