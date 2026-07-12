/** The ten supported equities (PLAN.md section 8). */
export const SUPPORTED_SYMBOLS = [
  "AAPL",
  "GOOGL",
  "MSFT",
  "AMZN",
  "TSLA",
  "NVDA",
  "META",
  "JPM",
  "V",
  "NFLX",
] as const;

export type Symbol = (typeof SUPPORTED_SYMBOLS)[number];
