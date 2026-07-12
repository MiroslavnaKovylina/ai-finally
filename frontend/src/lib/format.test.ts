import { fmtMoney, fmtPct, fmtPrice, fmtQty, fmtSignedMoney, pnlColor } from "./format";

describe("format helpers", () => {
  test("fmtMoney formats USD and guards null/NaN", () => {
    expect(fmtMoney(1234.5)).toBe("$1,234.50");
    expect(fmtMoney(null)).toBe("--");
    expect(fmtMoney(undefined)).toBe("--");
    expect(fmtMoney(NaN)).toBe("--");
  });

  test("fmtPrice keeps two decimals", () => {
    expect(fmtPrice(191.2)).toBe("191.20");
    expect(fmtPrice(undefined)).toBe("--");
  });

  test("fmtSignedMoney prefixes sign", () => {
    expect(fmtSignedMoney(60.3)).toBe("+$60.30");
    expect(fmtSignedMoney(-60.3)).toBe("-$60.30");
    expect(fmtSignedMoney(0)).toBe("+$0.00");
  });

  test("fmtPct signs gains and suffixes percent", () => {
    expect(fmtPct(3.26)).toBe("+3.26%");
    expect(fmtPct(-1)).toBe("-1.00%");
    expect(fmtPct(null)).toBe("--");
  });

  test("fmtQty shows integers plainly and trims fractional zeros", () => {
    expect(fmtQty(10)).toBe("10");
    expect(fmtQty(1.5)).toBe("1.5");
    expect(fmtQty(1.25)).toBe("1.25");
  });

  test("pnlColor maps sign to a tailwind class", () => {
    expect(pnlColor(1)).toBe("text-up");
    expect(pnlColor(-1)).toBe("text-down");
    expect(pnlColor(0)).toBe("text-muted");
  });
});
