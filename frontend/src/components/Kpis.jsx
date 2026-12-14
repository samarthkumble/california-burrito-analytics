import { dec, fmtDate, money, num } from "../lib/format.js";

function Delta({ value, label }) {
  if (value == null) return <span className="delta muted">{label}</span>;
  const dir = value > 0.05 ? "up" : value < -0.05 ? "down" : "flat";
  const arrow = dir === "up" ? "▲" : dir === "down" ? "▼" : "■";
  return (
    <span className={`delta ${dir}`}>
      <span aria-hidden="true">{arrow}</span> {value > 0 ? "+" : ""}
      {value.toFixed(1)}% <span className="muted">{label}</span>
    </span>
  );
}

export default function Kpis({ data }) {
  const { kpis: k, comparison: c } = data;
  const vs = c ? `vs prev ${k.days}d` : "";
  const ch = c?.change_pct ?? {};
  const noPrev = "no earlier period in data";
  const tiles = [
    { label: "Revenue", value: money(k.revenue), full: money(k.revenue, { compact: false }), delta: ch.revenue },
    { label: "Orders", value: num(k.orders), delta: ch.orders, sub: `${num(k.orders_per_day)} per day` },
    { label: "Avg order value", value: `₹${dec(k.aov)}`, delta: ch.aov },
    { label: "Units per order", value: dec(k.items_per_order), delta: ch.items_per_order, sub: `${num(k.units)} units` },
    { label: "Revenue per day", value: money(k.revenue_per_day), sub: `over ${k.days} days` },
    { label: "Line items", value: num(k.line_items), sub: `${num(k.complimentary_lines)} complimentary` },
  ];
  return (
    <section className="kpis" aria-label="Key metrics">
      {tiles.map((t) => (
        <div className="card kpi" key={t.label}>
          <div className="kpi-label">{t.label}</div>
          <div className="kpi-value" title={t.full}>{t.value}</div>
          <div className="kpi-foot">
            {"delta" in t ? <Delta value={t.delta} label={c ? vs : noPrev} /> : <span className="muted">{t.sub}</span>}
            {"delta" in t && t.sub && <span className="muted kpi-sub">{t.sub}</span>}
          </div>
        </div>
      ))}
      {c && (
        <p className="kpi-note muted">
          Changes compare {fmtDate(data.filters.start)} – {fmtDate(data.filters.end)} with the {k.days} days before
          ({fmtDate(c.start)} – {fmtDate(c.end)}), same filters.
        </p>
      )}
    </section>
  );
}
