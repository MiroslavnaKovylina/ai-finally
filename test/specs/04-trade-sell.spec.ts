import { expect, test } from "@playwright/test";
import { placeOrder, readCash, waitForConnected } from "../helpers/dom";

/**
 * Scenario 4 — Sell shares: cash increases and the position disappears when the
 * quantity reaches zero. Uses GOOGL (bought fresh in this test) so it is
 * isolated from AAPL churn in other specs.
 */
test.describe("sell shares", () => {
  const TICKER = "GOOGL";
  const row = `[data-testid="position-row"][data-ticker="${TICKER}"]`;

  test("selling the full position increases cash and removes the row", async ({ page }) => {
    await page.goto("/");
    await waitForConnected(page);

    // Establish a known position to sell.
    await placeOrder(page, TICKER, "buy", 3);
    await expect(page.locator(row)).toBeVisible();

    const cashAfterBuy = await readCash(page);

    // Sell the entire position.
    await placeOrder(page, TICKER, "sell", 3);

    // Row disappears once quantity hits zero.
    await expect(page.locator(row)).toHaveCount(0);

    // Cash increased relative to the post-buy balance.
    await expect
      .poll(async () => await readCash(page))
      .toBeGreaterThan(cashAfterBuy);
  });
});
