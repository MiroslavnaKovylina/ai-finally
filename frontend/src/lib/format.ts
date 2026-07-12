/** Formatting helpers for money, quantities, and percentages. */

const money = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

export const fmtMoney = (n: number | null | undefined): string =>
  n == null || Number.isNaN(n) ? "--" : money.format(n);

export const fmtPrice = (n: number | null | undefined): string =>
  n == null || Number.isNaN(n) ? "--" : n.toFixed(2);

export const fmtSignedMoney = (n: number): string =>
  `${n >= 0 ? "+" : "-"}${money.format(Math.abs(n))}`;

export const fmtPct = (n: number | null | undefined): string =>
  n == null || Number.isNaN(n) ? "--" : `${n >= 0 ? "+" : ""}${n.toFixed(2)}%`;

export const fmtQty = (n: number): string =>
  Number.isInteger(n) ? String(n) : n.toFixed(4).replace(/0+$/, "");

/** Tailwind text color for a gain / loss / flat value. */
export const pnlColor = (n: number): string =>
  n > 0 ? "text-up" : n < 0 ? "text-down" : "text-muted";
