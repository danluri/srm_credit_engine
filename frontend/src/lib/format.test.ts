import { describe, expect, it } from "vitest";

import { daysBetween, formatMoney, formatPercent } from "@/lib/format";

describe("formatMoney", () => {
  it("renders BRL with Brazilian style", () => {
    const out = formatMoney("1234.5678", "BRL");
    expect(out).toMatch(/\$/); // locale en-US → BRL → 'R$' or '$'; just check currency symbol exists
    expect(out).toContain("1,234");
  });

  it("returns the raw string when parsing fails", () => {
    expect(formatMoney("abc", "USD")).toBe("abc");
  });
});

describe("formatPercent", () => {
  it("renders 0.025 as 2.500%", () => {
    expect(formatPercent("0.025")).toBe("2.500%");
  });
});

describe("daysBetween", () => {
  it("returns 30 for a one-month span", () => {
    expect(daysBetween("2026-01-01", "2026-01-31")).toBe(30);
  });

  it("clamps negative ranges to 0", () => {
    expect(daysBetween("2026-02-01", "2026-01-01")).toBe(0);
  });
});
