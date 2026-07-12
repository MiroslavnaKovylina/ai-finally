import type {
  ChatMessage,
  ChatResponse,
  Portfolio,
  Side,
  Snapshot,
  TradeResult,
  WatchlistEntry,
} from "./types";

/**
 * Same-origin REST helpers. Every call throws {@link ApiRequestError} carrying the
 * backend error envelope code/message so callers can surface it verbatim.
 */
export class ApiRequestError extends Error {
  constructor(
    public code: string,
    message: string,
    public status: number,
  ) {
    super(message);
    this.name = "ApiRequestError";
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (res.status === 204) return undefined as T;
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    const err = body?.error;
    throw new ApiRequestError(
      err?.code ?? "REQUEST_FAILED",
      err?.message ?? `Request failed (${res.status})`,
      res.status,
    );
  }
  return body as T;
}

export const getPortfolio = () => request<Portfolio>("/api/portfolio");

export const getHistory = () =>
  request<{ snapshots: Snapshot[] }>("/api/portfolio/history");

export const trade = (ticker: string, side: Side, quantity: number) =>
  request<TradeResult>("/api/portfolio/trade", {
    method: "POST",
    body: JSON.stringify({ ticker, side, quantity }),
  });

export const getWatchlist = () =>
  request<{ tickers: WatchlistEntry[] }>("/api/watchlist");

export const addWatch = (ticker: string) =>
  request<WatchlistEntry>("/api/watchlist", {
    method: "POST",
    body: JSON.stringify({ ticker }),
  });

export const removeWatch = (ticker: string) =>
  request<void>(`/api/watchlist/${encodeURIComponent(ticker)}`, {
    method: "DELETE",
  });

export const getChatHistory = () =>
  request<{ messages: ChatMessage[] }>("/api/chat");

export const sendChat = (message: string) =>
  request<ChatResponse>("/api/chat", {
    method: "POST",
    body: JSON.stringify({ message }),
  });
