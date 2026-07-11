import { expect, test } from "@playwright/test";
import { waitForConnected } from "../helpers/dom";

/**
 * Scenario 7 — SSE resilience: prices update over time while connected, and a
 * page reload (a fresh EventSource) receives a fresh snapshot and resumes
 * streaming live prices.
 */
test.describe("SSE streaming", () => {
  const aaplPrice = (page: import("@playwright/test").Page) =>
    page
      .getByTestId("watchlist-row")
      .filter({ hasText: "AAPL" })
      .getByTestId("watchlist-price");

  test("prices update over time and survive a reconnect", async ({ page }) => {
    await page.goto("/");
    await waitForConnected(page);

    const priceCell = aaplPrice(page);
    await expect(priceCell).toHaveText(/\d+\.\d{2}/);
    const first = await priceCell.textContent();

    // Simulator ticks ~every 500ms; the displayed price should change.
    await expect
      .poll(async () => await priceCell.textContent(), { timeout: 20_000 })
      .not.toBe(first);

    // Reload -> new EventSource -> fresh snapshot -> streaming resumes.
    await page.reload();
    await waitForConnected(page);
    await expect(aaplPrice(page)).toHaveText(/\d+\.\d{2}/);
  });
});
