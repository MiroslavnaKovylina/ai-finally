import { expect, type Page } from "@playwright/test";

/** Parse a "$1,234.56" / "+$60.30" money string into a number. */
export function parseMoney(text: string | null): number {
  if (!text) return NaN;
  return Number(text.replace(/[^0-9.-]/g, ""));
}

/** Read the header cash balance as a number. */
export async function readCash(page: Page): Promise<number> {
  const text = await page.getByTestId("header-cash").textContent();
  return parseMoney(text);
}

/** Wait until the market-data connection dot reports "connected" (green). */
export async function waitForConnected(page: Page): Promise<void> {
  await expect(page.getByTestId("connection-status")).toHaveAttribute(
    "data-status",
    "connected",
    { timeout: 20_000 },
  );
}

/**
 * Execute a market order through the trade bar and wait for the on-screen
 * confirmation. Selecting the symbol first drives the live-price estimate so
 * the Buy/Sell buttons enable.
 */
export async function placeOrder(
  page: Page,
  ticker: string,
  side: "buy" | "sell",
  qty: number,
): Promise<void> {
  await page.getByTestId("trade-ticker").selectOption(ticker);
  await page.getByTestId("trade-qty").fill(String(qty));
  await page.getByTestId(side === "buy" ? "buy-btn" : "sell-btn").click();
  await expect(page.getByTestId("trade-feedback")).toBeVisible();
}
