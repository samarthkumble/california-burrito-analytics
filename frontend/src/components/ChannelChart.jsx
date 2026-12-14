import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { colorFor } from "../lib/colors.js";
import { num } from "../lib/format.js";

function ChannelTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  const total = payload.reduce((s, p) => s + (p.value || 0), 0);
  return (
    <div className="tt">
      <div className="tt-title">{label} · {num(total)} orders</div>
      {payload.filter((p) => p.value).map((p) => (
        <div className="tt-row" key={p.dataKey}>
          <span><i className="swatch" style={{ background: p.color }} />{p.dataKey}</span>
          <b>{num(p.value)} ({((p.value / total) * 100).toFixed(0)}%)</b>
        </div>
      ))}
    </div>
  );
}

/** Orders by order type, stacked by settlement channel. Colours are bound
 *  to the settlement name (from the full option list), not to its rank. */
export default function ChannelChart({ data, allSettlements }) {
  const types = [...new Set(data.channel_matrix.map((r) => r.order_type))];
  const rows = types.map((t) => {
    const row = { order_type: t };
    data.channel_matrix.filter((r) => r.order_type === t).forEach((r) => (row[r.settlement] = r.orders));
    return row;
  });
  const present = allSettlements.filter((s) => data.channel_matrix.some((r) => r.settlement === s));
  const byType = Object.fromEntries(data.by_order_type.map((r) => [r.key, r]));

  return (
    <section className="card" aria-labelledby="channel-h">
      <header className="card-head">
        <h2 id="channel-h">Orders by type and settlement</h2>
        <span className="muted small">Aggregators only appear on delivery</span>
      </header>
      {rows.length === 0 ? (
        <div className="empty">No data for these filters</div>
      ) : (
        <>
          <div className="chart" style={{ height: 210 }}>
            <ResponsiveContainer>
              <BarChart data={rows} layout="vertical" margin={{ top: 0, right: 12, left: 0, bottom: 0 }} barCategoryGap={10}>
                <CartesianGrid horizontal={false} stroke="var(--grid)" />
                <XAxis type="number" tickFormatter={num} tick={{ fill: "var(--text-2)", fontSize: 11 }} axisLine={false} tickLine={false} />
                <YAxis type="category" dataKey="order_type" width={78} tick={{ fill: "var(--text-1)", fontSize: 12 }}
                  axisLine={{ stroke: "var(--axis)" }} tickLine={false} />
                <Tooltip content={<ChannelTooltip />} cursor={{ fill: "var(--hover)" }} />
                <Legend iconType="square" iconSize={10} wrapperStyle={{ fontSize: 12 }}
                  formatter={(v) => <span style={{ color: "var(--text-2)" }}>{v}</span>} />
                {present.map((s, i) => (
                  <Bar key={s} dataKey={s} stackId="a" fill={colorFor(s, allSettlements)} stroke="var(--surface-1)"
                    strokeWidth={2} maxBarSize={30} isAnimationActive={false}
                    radius={i === present.length - 1 ? [0, 4, 4, 0] : 0} />
                ))}
              </BarChart>
            </ResponsiveContainer>
          </div>
          {/* Table view: every value in the chart, so identity never rests on colour alone. */}
          <div className="table-wrap">
          <table className="mini-table">
            <thead>
              <tr>
                <th>Type</th>
                {present.map((s) => (
                  <th key={s}><i className="swatch" style={{ background: colorFor(s, allSettlements) }} /> {s.replace("Cash/Card/Coupon", "Cash/Card")}</th>
                ))}
                <th>AOV</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.order_type}>
                  <td>{r.order_type}</td>
                  {present.map((s) => <td key={s}>{r[s] ? num(r[s]) : "–"}</td>)}
                  <td>₹{num(byType[r.order_type]?.aov)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
        </>
      )}
    </section>
  );
}
