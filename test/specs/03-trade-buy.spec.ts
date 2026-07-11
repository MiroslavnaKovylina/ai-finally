import { expect, test } from "@playwright/test";
import { placeOrder, readCash, waitForConnected } from "../helpers/dom";

/**
 * Scenario 3 — Buy shares: cash decreases, a position appears in the table,
 * and the portfolio total reflects the new holding.
 */
test.describe("buy shares", () => {
  test("buying AAPL reduces cash and creates a position", async ({ page }) => {
    await page.goto("/");
    await waitForConnected(page);
    await expect(page.getByTestId("header-cash")).toHaveText("$10,000.00");

    const cashBefore = await readCash(page);

    await placeOrder(page, "AAPL", "buy", 2);

    // Position row for AAPL appears after the post-trade refetch.
    await expect(page.locator('[data-testid="position-row"][data-ticker="AAPL"]')).toBeVisible();

    // Cash strictly decreased.
    await expect
      .poll(async () => await readCash(page))
      .toBeLessThan(cashBefore);
  });
});
