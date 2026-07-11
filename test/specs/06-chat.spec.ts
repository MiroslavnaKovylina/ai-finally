import { expect, test } from "@playwright/test";
import { readCash, waitForConnected } from "../helpers/dom";

/**
 * Scenario 6 — AI chat (mocked). Sending "buy 2 AAPL" yields an assistant reply
 * plus a separate, inline trade-execution confirmation, and the portfolio
 * (cash) updates from the auto-executed trade.
 */
test.describe("AI chat with mock trade", () => {
  test("chat buy executes a trade shown inline", async ({ page }) => {
    await page.goto("/");
    await waitForConnected(page);
    await expect(page.getByTestId("header-cash")).not.toHaveText("$0.00");

    const cashBefore = await readCash(page);

    await page.getByTestId("chat-input").fill("buy 2 AAPL");
    await page.getByTestId("chat-send").click();

    // Deterministic mock prose for a message that carries actions.
    await expect(
      page.getByTestId("chat-message").filter({ hasText: "applying the requested changes" }),
    ).toBeVisible();

    // The trade execution renders as its own success chip (prose never claims it).
    const chip = page.getByTestId("chat-action");
    await expect(chip).toBeVisible();
    await expect(chip).toContainText("AAPL");
    await expect(chip).toContainText("BUY");

    // Portfolio updated from the auto-executed trade: cash decreased.
    await expect
      .poll(async () => await readCash(page))
      .toBeLessThan(cashBefore);
  });
});
