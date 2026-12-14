import { Bar, BarChart, CartesianGrid, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { dec, money, moneyAxis, num } from "../lib/format.js";

function BreakdownTooltip({ active, payload }) {
  if (!active || !payload?.length) return null;
  const r = payload[0].payload;
  return (
    <div className="tt">
      <div className="tt-title">{r.key}</div>
      <div className="tt-row"><span>Revenue</span><b>{money(r.revenue, { compact: false })}</b></div>
      <div className="tt-row"><span>Share</span><b>{r.share.toFixed(1)}%</b></div>
      <div className="tt-row"><span>Orders</span><b>{num(r.orders)}</b></div>
      <div className="tt-row"><span>AOV</span><b>₹{dec(r.aov)}</b></div>
      <div className="tt-row"><span>Units</span><b>{num(r.units)}</b></div>
    </div>
  );
}

/** Ranked horizontal bars, one series -> one colour. Direct share labels at
 *  bar ends; the tooltip carries the rest. */
export default function BreakdownChart({ id, title, subtitle, rows }) {
  const height = Math.max(160, rows.length * 38 + 24);
  return (
    <section className="card" aria-labelledby={id}>
      <header className="card-head">
        <h2 id={id}>{title}</h2>
        {subtitle && <span className="muted small">{subtitle}</span>}
      </header>
      {rows.length === 0 ? (
        <div className="empty">No data for these filters</div>
      ) : (
        <div className="chart" style={{ height }}>
          <ResponsiveContainer>
            <BarChart data={rows} layout="vertical" margin={{ top: 0, right: 56, left: 0, bottom: 0 }} barCategoryGap={8}>
              <CartesianGrid horizontal={false} stroke="var(--grid)" />
              <XAxis type="number" tickFormatter={moneyAxis} tick={{ fill: "var(--text-2)", fontSize: 11 }}
                axisLine={false} tickLine={false} />
              <YAxis type="category" dataKey="key" width={118} tick={{ fill: "var(--text-1)", fontSize: 12 }}
                axisLine={{ stroke: "var(--axis)" }} tickLine={false} />
              <Tooltip content={<BreakdownTooltip />} cursor={{ fill: "var(--hover)" }} />
              <Bar dataKey="revenue" fill="var(--series-1)" radius={[0, 4, 4, 0]} maxBarSize={22} isAnimationActive={false}>
                <LabelList dataKey="share" position="right" formatter={(v) => `${v.toFixed(1)}%`}
                  style={{ fill: "var(--text-2)", fontSize: 12 }} />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}
