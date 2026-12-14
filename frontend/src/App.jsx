import { useCallback, useEffect, useRef, useState } from "react";
import BreakdownChart from "./components/BreakdownChart.jsx";
import ChannelChart from "./components/ChannelChart.jsx";
import FilterBar from "./components/FilterBar.jsx";
import Heatmap from "./components/Heatmap.jsx";
import Insights from "./components/Insights.jsx";
import ItemsTable from "./components/ItemsTable.jsx";
import Kpis from "./components/Kpis.jsx";
import OrderSizeChart from "./components/OrderSizeChart.jsx";
import TrendChart from "./components/TrendChart.jsx";
import { exportUrl, fetchDashboard, fetchMeta, fromQuery, toQuery } from "./lib/api.js";
import { fmtDate, num } from "./lib/format.js";

const EMPTY = { start: null, end: null, outlet: [], category: [], item: [], order_type: [], settlement: [] };

function initialTheme() {
  try {
    const saved = localStorage.getItem("theme");
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    /* storage unavailable */
  }
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export default function App() {
  const [meta, setMeta] = useState(null);
  const [filters, setFilters] = useState(() => fromQuery(window.location.search));
  const [granularity, setGranularity] = useState(() => new URLSearchParams(window.location.search).get("g") || "auto");
  const [data, setData] = useState(null);
  const [timing, setTiming] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [theme, setTheme] = useState(initialTheme);
  const inflight = useRef(null);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem("theme", theme);
    } catch {
      /* ignore */
    }
  }, [theme]);

  useEffect(() => {
    const ac = new AbortController();
    fetchMeta(ac.signal)
      .then(({ data }) => setMeta(data))
      .catch((e) => e.name !== "AbortError" && setError(`Could not load metadata: ${e.message}`));
    return () => ac.abort();
  }, []);

  // Fetch on every filter change: short debounce so a burst of clicks makes
  // one request, and abort any in-flight request so a slow stale response
  // can never overwrite a newer one.
  useEffect(() => {
    const q = toQuery(filters, { g: granularity === "auto" ? null : granularity });
    window.history.replaceState(null, "", q.toString() ? `?${q}` : window.location.pathname);

    setLoading(true);
    const timer = setTimeout(() => {
      inflight.current?.abort();
      const ac = new AbortController();
      inflight.current = ac;
      fetchDashboard(filters, granularity, ac.signal)
        .then(({ data, timing }) => {
          setData(data);
          setTiming(timing);
          setError(null);
          setLoading(false);
        })
        .catch((e) => {
          if (e.name === "AbortError") return;
          setError(e.message);
          setLoading(false);
        });
    }, 120);
    return () => clearTimeout(timer);
  }, [filters, granularity]);

  const reset = useCallback(() => setFilters(EMPTY), []);

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <div className="logo" aria-hidden="true">
            <svg viewBox="0 0 32 32" width="28" height="28"><rect width="32" height="32" rx="8" fill="var(--series-1)" /><rect x="7" y="18" width="4" height="7" rx="1" fill="#fff" /><rect x="14" y="12" width="4" height="13" rx="1" fill="#fff" /><rect x="21" y="7" width="4" height="18" rx="1" fill="#fff" /></svg>
          </div>
          <div>
            <h1>California Burrito · Sales Analytics</h1>
            {meta && (
              <p className="muted small">
                {num(meta.total_rows)} line items · {num(meta.total_orders)} orders · {meta.options.outlet.length} outlets ·
                brand in data: {meta.brands.join(", ")} ·{" "}
                {fmtDate(meta.date_min)} – {fmtDate(meta.date_max)}
              </p>
            )}
          </div>
        </div>
        <div className="topbar-tools">
          <span className={`status ${loading ? "is-loading" : ""}`} aria-live="polite">
            {loading ? "Updating…" : timing ? (
              <>
                {timing.serverMs != null ? `${Math.round(timing.serverMs)} ms server` : ""}
                {timing.cache ? ` · cache ${timing.cache.toLowerCase()}` : ""}
                {` · ${timing.clientMs} ms total`}
              </>
            ) : null}
          </span>
          <details className="menu">
            <summary>Export</summary>
            <div className="menu-pop">
              <a href={exportUrl(filters, "orders")} download>Orders (CSV)</a>
              <a href={exportUrl(filters, "lines")} download>Line items (CSV)</a>
              <a href={exportUrl(filters, "items")} download>Item summary (CSV)</a>
              <p className="muted small">Exports use the current filters.</p>
            </div>
          </details>
          <button type="button" className="icon-btn" onClick={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
            aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}>
            {theme === "dark" ? "☀" : "☾"}
          </button>
        </div>
      </header>

      {meta && <FilterBar meta={meta} filters={filters} onChange={setFilters} onReset={reset} />}

      {error && (
        <div className="error" role="alert">
          <b>Something went wrong.</b> {error}
          <button type="button" onClick={reset}>Reset filters</button>
        </div>
      )}

      {!data ? (
        <main className="skeleton-grid" aria-busy="true">
          {Array.from({ length: 6 }, (_, i) => <div className="card skeleton" key={i} />)}
        </main>
      ) : (
        <main className={`content ${loading ? "is-stale" : ""}`} aria-busy={loading}>
          <Kpis data={data} />
          <div className="grid">
            <TrendChart data={data} granularity={granularity} onGranularity={setGranularity} />
            <Insights items={data.insights} />
            <BreakdownChart id="outlet-h" title="Revenue by outlet" subtitle="Share of filtered revenue" rows={data.by_outlet} />
            <BreakdownChart id="cat-h" title="Revenue by category" subtitle="Share of filtered revenue" rows={data.by_category} />
            {meta && <ChannelChart data={data} allSettlements={meta.options.settlement} />}
            <Heatmap cells={data.heatmap} dark={theme === "dark"} />
            <OrderSizeChart rows={data.order_size} />
            <ItemsTable items={data.items} exportHref={exportUrl(filters, "items")} />
          </div>
        </main>
      )}

      {meta?.quality && (
        <footer className="notes">
          <h2>About this data</h2>
          <ul>
            <li>
              {num(meta.quality.rows_in)} rows ingested; {num(meta.quality.rows_rejected)} rejected,{" "}
              {num(meta.quality.exact_duplicates_removed)} duplicates. Every bill has one outlet, time, type and settlement.
            </li>
            <li>
              {meta.quality.complimentary_items.join(" and ")} are priced ₹0 ({num(meta.quality.complimentary_lines)} lines):
              they count as units but add no revenue. {num(meta.quality.zero_value_bills)} bills contain only free items.
            </li>
            <li>The data covers exactly one year, so June 2025 and June 2026 are half months. There is one brand ({meta.brands.join(", ")}), so outlet is the location dimension.</li>
            <li>Category and item filters restrict line items: revenue is from matching items; orders are orders containing one.</li>
          </ul>
        </footer>
      )}
    </div>
  );
}
