import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { num } from "../lib/format.js";

function SizeTooltip({ active, payload, total }) {
  if (!active || !payload?.length) return null;
  const r = payload[0].payload;
  return (
    <div className="tt">
      <div className="tt-title">Orders worth {r.label}</div>
      <div className="tt-row"><span>Orders</span><b>{num(r.orders)}</b></div>
      <div className="tt-row"><span>Share</span><b>{((r.orders / total) * 100).toFixed(1)}%</b></div>
    </div>
  );
}

export default function OrderSizeChart({ rows }) {
  const total = rows.reduce((s, r) => s + r.orders, 0) || 1;
  return (
    <section className="card" aria-labelledby="size-h">
      <header className="card-head">
        <h2 id="size-h">Order value distribution</h2>
        <span className="muted small">Orders per ₹100 band of order value</span>
      </header>
      {rows.length === 0 ? (
        <div className="empty">No data for these filters</div>
      ) : (
        <div className="chart" style={{ height: 250 }}>
          <ResponsiveContainer>
            <BarChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }} barCategoryGap={2}>
              <CartesianGrid vertical={false} stroke="var(--grid)" />
              <XAxis dataKey="bucket" tickFormatter={(b) => (b >= 1000 ? "1k+" : `${b}`)}
                tick={{ fill: "var(--text-2)", fontSize: 11 }} axisLine={{ stroke: "var(--axis)" }} tickLine={false} />
              <YAxis tickFormatter={num} tick={{ fill: "var(--text-2)", fontSize: 11 }} axisLine={false} tickLine={false} width={52} />
              <Tooltip content={<SizeTooltip total={total} />} cursor={{ fill: "var(--hover)" }} />
              <Bar dataKey="orders" fill="var(--series-1)" radius={[4, 4, 0, 0]} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}
