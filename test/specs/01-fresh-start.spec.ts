import { expect, test } from "@playwright/test";
import { waitForConnected } from "../helpers/dom";

/**
 * Scenario 1 — Fresh start: default watchlist appears, $10k balance shown,
 * prices are streaming and the connection dot is green.
 */
test.describe("fresh start", () => {
  test("default watchlist, $10k cash, live prices", async ({ page }) => {
    await page.goto("/");

    // Connection dot turns green once the SSE stream is live.
    await waitForConnected(page);

    // Ten default tickers in the watchlist.
    await expect(page.getByTestId("watchlist-row")).toHaveCount(10);
    await expect(page.getByTestId("watchlist-row").filter({ hasText: "AAPL" })).toBeVisible();

    // Seeded cash balance (portfolio baseline loads asynchronously).
    await expect(page.getByTestId("header-cash")).toHaveText("$10,000.00");
    await expect(page.getByTestId("header-total")).toHaveText("$10,000.00");

    // Prices are streaming: the AAPL row shows a real number, not a placeholder.
    const aaplPrice = page
      .getByTestId("watchlist-row")
      .filter({ hasText: "AAPL" })
      .getByTestId("watchlist-price");
    await expect(aaplPrice).toHaveText(/\d+\.\d{2}/);
  });
});
