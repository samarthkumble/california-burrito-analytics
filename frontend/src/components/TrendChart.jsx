import { useState } from "react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { dec, fmtPeriod, fmtPeriodLong, money, moneyAxis, num } from "../lib/format.js";

const METRICS = {
  revenue: { label: "Revenue", fmt: (v) => money(v, { compact: false }), axis: moneyAxis },
  orders: { label: "Orders", fmt: num, axis: num },
  aov: { label: "Avg order value", fmt: (v) => `₹${dec(v)}`, axis: (v) => `₹${num(v)}` },
};
const GRANS = ["auto", "day", "week", "month"];

function TrendTooltip({ active, payload, metric, granularity }) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  return (
    <div className="tt">
      <div className="tt-title">{fmtPeriodLong(p.period, granularity)}</div>
      <div className="tt-row"><span>Revenue</span><b>{money(p.revenue, { compact: false })}</b></div>
      <div className="tt-row"><span>Orders</span><b>{num(p.orders)}</b></div>
      <div className="tt-row"><span>AOV</span><b>₹{dec(p.aov)}</b></div>
      {p.partial && <div className="tt-note">Partial {granularity}: only some days fall in the selected range</div>}
    </div>
  );
}

// Partial buckets get a hollow marker so a short half-month doesn't read as a real drop.
function PartialDot({ cx, cy, payload }) {
  if (!payload?.partial || cx == null) return null;
  return <circle cx={cx} cy={cy} r={5} fill="var(--surface-1)" stroke="var(--series-1)" strokeWidth={2} />;
}

export default function TrendChart({ data, granularity, onGranularity }) {
  const [metric, setMetric] = useState("revenue");
  const m = METRICS[metric];
  const g = data.granularity;
  const hasPartial = data.trend.some((p) => p.partial);

  return (
    <section className="card span-2" aria-labelledby="trend-h">
      <header className="card-head">
        <h2 id="trend-h">{m.label} over time</h2>
        <div className="card-tools">
          <div className="seg small" role="group" aria-label="Metric">
            {Object.entries(METRICS).map(([k, v]) => (
              <button key={k} type="button" aria-pressed={metric === k} onClick={() => setMetric(k)}>{v.label}</button>
            ))}
          </div>
          <div className="seg small" role="group" aria-label="Granularity">
            {GRANS.map((k) => (
              <button key={k} type="button" aria-pressed={granularity === k} onClick={() => onGranularity(k)}>
                {k === "auto" ? `Auto (${g})` : k[0].toUpperCase() + k.slice(1)}
              </button>
            ))}
          </div>
        </div>
      </header>
      <div className="chart" style={{ height: 300 }}>
        <ResponsiveContainer>
          <AreaChart data={data.trend} margin={{ top: 8, right: 16, left: 4, bottom: 0 }}>
            <defs>
              <linearGradient id="trendFill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="var(--series-1)" stopOpacity={0.22} />
                <stop offset="100%" stopColor="var(--series-1)" stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid vertical={false} stroke="var(--grid)" />
            <XAxis
              dataKey="period"
              tickFormatter={(v) => fmtPeriod(v, g)}
              tick={{ fill: "var(--text-2)", fontSize: 12 }}
              axisLine={{ stroke: "var(--axis)" }}
              tickLine={false}
              minTickGap={28}
            />
            <YAxis
              tickFormatter={m.axis}
              tick={{ fill: "var(--text-2)", fontSize: 12 }}
              axisLine={false}
              tickLine={false}
              width={72}
              domain={metric === "aov" ? ["auto", "auto"] : [0, "auto"]}
            />
            <Tooltip
              content={<TrendTooltip metric={metric} granularity={g} />}
              cursor={{ stroke: "var(--axis)", strokeWidth: 1 }}
            />
            <Area
              type="linear"
              dataKey={metric}
              stroke="var(--series-1)"
              strokeWidth={2}
              fill="url(#trendFill)"
              dot={<PartialDot />}
              activeDot={{ r: 5, stroke: "var(--surface-1)", strokeWidth: 2, fill: "var(--series-1)" }}
              isAnimationActive={false}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
      {hasPartial && (
        <p className="chart-note muted">
          <svg width="12" height="12" aria-hidden="true"><circle cx="6" cy="6" r="4" fill="none" stroke="var(--series-1)" strokeWidth="2" /></svg>{" "}
          Hollow points are partial {g}s: only some of their days fall inside the selected range (or the data, which runs 17 Jun 2025 – 16 Jun 2026), so they are lower by construction, not by demand.
        </p>
      )}
    </section>
  );
}
