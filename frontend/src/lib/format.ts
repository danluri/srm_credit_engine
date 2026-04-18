/**
 * Number/currency formatting helpers.
 *
 * Backend ships Decimal amounts as strings to preserve precision. We only
 * format for display here; no arithmetic on floats ever leaves the input
 * boundary.
 */

export function formatMoney(amountStr: string, currency: string): string {
  const amount = Number.parseFloat(amountStr);
  if (Number.isNaN(amount)) return amountStr;
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency,
    maximumFractionDigits: 4,
  }).format(amount);
}

export function formatPercent(rateStr: string): string {
  const rate = Number.parseFloat(rateStr);
  if (Number.isNaN(rate)) return rateStr;
  return `${(rate * 100).toFixed(3)}%`;
}

export function daysBetween(isoStart: string, isoEnd: string): number {
  const start = new Date(isoStart).getTime();
  const end = new Date(isoEnd).getTime();
  return Math.max(0, Math.round((end - start) / (1000 * 60 * 60 * 24)));
}
