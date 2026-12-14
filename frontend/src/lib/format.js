const inr = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });
const inr2 = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 });

/** ₹6.95 Cr / ₹12.3 L / ₹4,520 - Indian units, which is how this business reads money. */
export function money(v, { compact = true } = {}) {
  if (v == null) return "–";
  if (compact && Math.abs(v) >= 1e7) return `₹${(v / 1e7).toFixed(2)} Cr`;
  if (compact && Math.abs(v) >= 1e5) return `₹${(v / 1e5).toFixed(1)} L`;
  return `₹${inr.format(v)}`;
}

/** Axis ticks: one unit family per axis so ₹60,000 never sits under ₹1.2 L. */
export function moneyAxis(v) {
  if (v === 0) return "₹0";
  if (Math.abs(v) >= 1e7) return `₹${+(v / 1e7).toFixed(2)} Cr`;
  if (Math.abs(v) >= 1e4) return `₹${+(v / 1e5).toFixed(2)} L`;
  return `₹${inr.format(v)}`;
}

export const num = (v) => (v == null ? "–" : inr.format(v));
export const dec = (v) => (v == null ? "–" : inr2.format(v));
export const pct = (v, digits = 1) => (v == null ? "–" : `${v.toFixed(digits)}%`);

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function fmtDate(iso, { year = true } = {}) {
  const [y, m, d] = iso.split("-").map(Number);
  return `${d} ${MONTHS[m - 1]}${year ? ` ${y}` : ""}`;
}

export function fmtPeriod(iso, granularity) {
  const [y, m] = iso.split("-").map(Number);
  if (granularity === "month") return `${MONTHS[m - 1]} ${String(y).slice(2)}`;
  return fmtDate(iso, { year: false });
}

export function fmtPeriodLong(iso, granularity) {
  const [y, m] = iso.split("-").map(Number);
  if (granularity === "month") return `${MONTHS[m - 1]} ${y}`;
  if (granularity === "week") return `Week of ${fmtDate(iso)}`;
  return fmtDate(iso);
}

export const hourLabel = (h) => `${h % 12 || 12}${h < 12 ? "am" : "pm"}`;
