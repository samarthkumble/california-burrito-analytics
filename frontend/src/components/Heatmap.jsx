import { useState } from "react";
import { rampColor, rampStops } from "../lib/colors.js";
import { hourLabel, money, num } from "../lib/format.js";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

/** Orders by weekday x hour. Sequential single-hue ramp; exact values on
 *  hover/focus and in the readout line, never colour alone. */
export default function Heatmap({ cells, dark }) {
  const [focus, setFocus] = useState(null);
  if (!cells.length) {
    return (
      <section className="card span-2"><header className="card-head"><h2>When orders happen</h2></header>
        <div className="empty">No data for these filters</div></section>
    );
  }
  const hours = [...new Set(cells.map((c) => c.hour))].sort((a, b) => a - b);
  const lookup = new Map(cells.map((c) => [`${c.weekday}-${c.hour}`, c]));
  const max = Math.max(...cells.map((c) => c.orders));
  const min = Math.min(...cells.map((c) => c.orders));
  const peak = cells.reduce((a, b) => (b.orders > a.orders ? b : a));
  const shown = focus ?? peak;

  return (
    <section className="card span-2" aria-labelledby="heat-h">
      <header className="card-head">
        <h2 id="heat-h">When orders happen</h2>
        <span className="muted small">Orders by weekday and hour</span>
      </header>
      <div className="heat-scroll">
        <div className="heat" style={{ gridTemplateColumns: `40px repeat(${hours.length}, minmax(28px, 1fr))` }}
          role="grid" aria-label="Orders by weekday and hour">
          <div />
          {hours.map((h) => <div key={h} className="heat-hour">{hourLabel(h)}</div>)}
          {DAYS.map((d, w) => (
            <div key={d} style={{ display: "contents" }} role="row">
              <div className="heat-day">{d}</div>
              {hours.map((h) => {
                const c = lookup.get(`${w}-${h}`);
                const t = c ? (c.orders - min) / (max - min || 1) : 0;
                return (
                  <button
                    type="button"
                    key={h}
                    role="gridcell"
                    className={`heat-cell ${shown === c ? "is-focus" : ""}`}
                    style={{ background: c ? rampColor(t, dark) : "transparent" }}
                    aria-label={`${d} ${hourLabel(h)}: ${c ? num(c.orders) : 0} orders`}
                    onMouseEnter={() => setFocus(c ?? null)}
                    onFocus={() => setFocus(c ?? null)}
                    onMouseLeave={() => setFocus(null)}
                  />
                );
              })}
            </div>
          ))}
        </div>
      </div>
      <div className="heat-foot">
        <div className="heat-readout" aria-live="polite">
          {shown && (
            <>
              <b>{shown.day} {hourLabel(shown.hour)}–{hourLabel(shown.hour + 1)}</b>: {num(shown.orders)} orders,{" "}
              {money(shown.revenue)} {shown === peak && !focus && <span className="muted">(busiest slot)</span>}
            </>
          )}
        </div>
        <div className="heat-legend" aria-hidden="true">
          <span>{num(min)}</span>
          <span className="heat-legend-bar" style={{ background: `linear-gradient(90deg, ${rampStops(dark).join(",")})` }} />
          <span>{num(max)}</span>
        </div>
      </div>
    </section>
  );
}
