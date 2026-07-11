import { request } from "@playwright/test";

/**
 * Block the whole suite until the backend reports market data "ready".
 *
 * Cold start warms all ten tickers (plus a litellm import) and can take
 * ~10-40s: /api/health returns 200 quickly but `market_data` flips
 * "starting" -> "ready" only once every ticker has a fresh price. We poll with
 * a generous timeout instead of a fixed sleep so specs never assert on prices
 * before the stream is live.
 */
const READY_TIMEOUT_MS = 120_000;
const POLL_INTERVAL_MS = 2_000;

export default async function globalSetup(): Promise<void> {
  const baseURL = process.env.BASE_URL ?? "http://localhost:8000";
  const ctx = await request.newContext({ baseURL });
  const deadline = Date.now() + READY_TIMEOUT_MS;
  let last = "unknown";

  while (Date.now() < deadline) {
    try {
      const res = await ctx.get("/api/health");
      if (res.ok()) {
        const body = await res.json();
        last = body.market_data;
        if (body.market_data === "ready") {
          await ctx.dispose();
          return;
        }
      }
    } catch {
      // App may not be accepting connections yet; keep polling.
    }
    await new Promise((r) => setTimeout(r, POLL_INTERVAL_MS));
  }

  await ctx.dispose();
  throw new Error(
    `Market data not ready within ${READY_TIMEOUT_MS}ms (last status: ${last}) at ${baseURL}`,
  );
}
