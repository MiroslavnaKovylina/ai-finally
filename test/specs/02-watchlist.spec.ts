import { expect, test } from "@playwright/test";
import { waitForConnected } from "../helpers/dom";

/**
 * Scenario 2 — Watchlist add + remove. The default watchlist already holds all
 * ten supported tickers, so the natural flow is: remove one (count drops, the
 * add-select offers it again), then add it back (count restored, row returns).
 */
test.describe("watchlist add and remove", () => {
  const TICKER = "NFLX";

  test("remove then re-add a ticker", async ({ page }) => {
    await page.goto("/");
    await waitForConnected(page);
    await expect(page.getByTestId("watchlist-row")).toHaveCount(10);

    const row = page.getByTestId("watchlist-row").filter({ hasText: TICKER });

    // Remove: hover reveals the ✕ button; click it.
    await row.hover();
    await row.getByTestId("watchlist-remove-btn").click();
    await expect(page.getByTestId("watchlist-row")).toHaveCount(9);
    await expect(row).toHaveCount(0);

    // Add it back via the select + Add button.
    await page.getByTestId("watchlist-add-select").selectOption(TICKER);
    await page.getByTestId("watchlist-add-btn").click();
    await expect(page.getByTestId("watchlist-row")).toHaveCount(10);
    await expect(page.getByTestId("watchlist-row").filter({ hasText: TICKER })).toBeVisible();
  });
});
