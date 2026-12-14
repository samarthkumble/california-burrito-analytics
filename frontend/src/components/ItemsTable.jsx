import { useMemo, useState } from "react";
import { money, num } from "../lib/format.js";

const COLS = [
  { key: "item", label: "Item", numeric: false },
  { key: "category", label: "Category", numeric: false },
  { key: "price", label: "Price", numeric: true },
  { key: "units", label: "Units", numeric: true },
  { key: "orders", label: "Orders", numeric: true },
  { key: "revenue", label: "Revenue", numeric: true },
];

export default function ItemsTable({ items, exportHref }) {
  const [sort, setSort] = useState({ key: "revenue", dir: -1 });
  const [showAll, setShowAll] = useState(false);
  const [q, setQ] = useState("");
  const totalRevenue = items.reduce((s, r) => s + r.revenue, 0) || 1;
  const maxRevenue = Math.max(1, ...items.map((r) => r.revenue));

  const rows = useMemo(() => {
    const needle = q.trim().toLowerCase();
    const filtered = needle
      ? items.filter((r) => r.item.toLowerCase().includes(needle) || r.category.toLowerCase().includes(needle))
      : items;
    return [...filtered].sort((a, b) => {
      const x = a[sort.key], y = b[sort.key];
      return (typeof x === "string" ? x.localeCompare(y) : x - y) * sort.dir;
    });
  }, [items, sort, q]);
  const visible = showAll || q ? rows : rows.slice(0, 10);

  const head = (c) => {
    const active = sort.key === c.key;
    return (
      <th key={c.key} className={c.numeric ? "num" : ""} aria-sort={active ? (sort.dir > 0 ? "ascending" : "descending") : "none"}>
        <button type="button" onClick={() => setSort({ key: c.key, dir: active ? -sort.dir : c.numeric ? -1 : 1 })}>
          {c.label} {active && <span aria-hidden="true">{sort.dir > 0 ? "↑" : "↓"}</span>}
        </button>
      </th>
    );
  };

  return (
    <section className="card span-3" aria-labelledby="items-h">
      <header className="card-head">
        <h2 id="items-h">Menu performance</h2>
        <div className="card-tools">
          <input className="search" placeholder="Filter items…" value={q} onChange={(e) => setQ(e.target.value)}
            aria-label="Filter items table" />
          <a className="btn-link" href={exportHref} download>Download CSV</a>
        </div>
      </header>
      <div className="table-wrap">
        <table className="data-table">
          <thead>
            <tr>
              <th className="rank">#</th>
              {COLS.map(head)}
              <th className="share-col">Share of revenue</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((r, i) => {
              const share = (r.revenue / totalRevenue) * 100;
              return (
                <tr key={r.item}>
                  <td className="rank">{i + 1}</td>
                  <td>{r.item}</td>
                  <td className="muted">{r.category}</td>
                  <td className="num">{r.price === 0 ? "Free" : `₹${r.price}`}</td>
                  <td className="num">{num(r.units)}</td>
                  <td className="num">{num(r.orders)}</td>
                  <td className="num">{money(r.revenue)}</td>
                  <td className="share-col">
                    <div className="share">
                      <span className="share-bar"><span style={{ width: `${(r.revenue / maxRevenue) * 100}%` }} /></span>
                      <span className="num">{share.toFixed(1)}%</span>
                    </div>
                  </td>
                </tr>
              );
            })}
            {!visible.length && (
              <tr><td colSpan={8} className="empty">No items match</td></tr>
            )}
          </tbody>
        </table>
      </div>
      {!q && rows.length > 10 && (
        <button type="button" className="link-btn" onClick={() => setShowAll((s) => !s)}>
          {showAll ? "Show top 10" : `Show all ${rows.length} items`}
        </button>
      )}
    </section>
  );
}
