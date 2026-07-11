import { expect, test } from "@playwright/test";
import { placeOrder, waitForConnected } from "../helpers/dom";

/**
 * Scenario 5 — Portfolio visualization: the heatmap renders position cells
 * (colored by P&L) and the P&L chart plots portfolio value over time.
 */
test.describe("portfolio visualization", () => {
  test("heatmap renders cells and the P&L chart has data", async ({ page }) => {
    await page.goto("/");
    await waitForConnected(page);

    // Guarantee at least one position so the heatmap has something to draw.
    await placeOrder(page, "MSFT", "buy", 1);
    await expect(
      page.locator('[data-testid="position-row"][data-ticker="MSFT"]'),
    ).toBeVisible();

    // Heatmap: no "No positions yet" placeholder, and an SVG rect is drawn.
    const heatmap = page.getByTestId("heatmap");
    await expect(heatmap).not.toContainText("No positions yet");
    await expect(heatmap.locator("svg rect").first()).toBeVisible();

    // P&L chart: past the "Building history…" placeholder, an area path renders.
    const pnl = page.getByTestId("pnl-chart");
    await expect(pnl).not.toContainText("Building history");
    await expect(pnl.locator("svg path").first()).toBeVisible();
  });
});
