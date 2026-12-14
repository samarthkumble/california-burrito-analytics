import MultiSelect from "./MultiSelect.jsx";

function shift(iso, days) {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

/** Presets are relative to the last day in the data, not to today:
 *  the dataset ends in June 2026, so "last 30 days" of wall-clock time would be empty. */
function presets(min, max) {
  return [
    { id: "all", label: "All time", start: min, end: max },
    { id: "30", label: "Last 30 days", start: shift(max, -29), end: max },
    { id: "90", label: "Last 90 days", start: shift(max, -89), end: max },
    { id: "180", label: "Last 6 months", start: shift(max, -181), end: max },
  ];
}

export default function FilterBar({ meta, filters, onChange, onReset }) {
  const { date_min: min, date_max: max, options, items_by_category } = meta;
  const start = filters.start || min;
  const end = filters.end || max;
  const active = presets(min, max).find((p) => p.start === start && p.end === end)?.id ?? "custom";
  const set = (patch) => onChange({ ...filters, ...patch });
  const itemGroups = Object.entries(items_by_category).map(([label, items]) => ({
    label,
    options: items.map((i) => i.item),
  }));
  const anyActive =
    active !== "all" || ["outlet", "category", "item", "order_type", "settlement"].some((d) => filters[d].length);

  return (
    <section className="filters" aria-label="Filters">
      <div className="filter-group date-group">
        <span className="field-label">Date range</span>
        <div className="seg" role="group" aria-label="Date presets">
          {presets(min, max).map((p) => (
            <button
              key={p.id}
              type="button"
              aria-pressed={active === p.id}
              onClick={() => set({ start: p.id === "all" ? null : p.start, end: p.id === "all" ? null : p.end })}
            >
              {p.label}
            </button>
          ))}
        </div>
        <div className="date-inputs">
          <input
            type="date"
            aria-label="Start date"
            min={min}
            max={end}
            value={start}
            onChange={(e) => e.target.value && set({ start: e.target.value })}
          />
          <span aria-hidden="true">–</span>
          <input
            type="date"
            aria-label="End date"
            min={start}
            max={max}
            value={end}
            onChange={(e) => e.target.value && set({ end: e.target.value })}
          />
        </div>
      </div>

      <MultiSelect label="Outlet" allLabel="All outlets" options={options.outlet}
        value={filters.outlet} onChange={(v) => set({ outlet: v })} />
      <MultiSelect label="Category" allLabel="All categories" options={options.category}
        value={filters.category} onChange={(v) => set({ category: v })} />
      <MultiSelect label="Item" allLabel="All items" groups={itemGroups} searchable
        value={filters.item} onChange={(v) => set({ item: v })} />
      <MultiSelect label="Order type" allLabel="All types" options={options.order_type}
        value={filters.order_type} onChange={(v) => set({ order_type: v })} />
      <MultiSelect label="Settlement" allLabel="All settlements" options={options.settlement}
        value={filters.settlement} onChange={(v) => set({ settlement: v })} />

      <button type="button" className="reset" onClick={onReset} disabled={!anyActive}>
        Reset
      </button>
    </section>
  );
}
