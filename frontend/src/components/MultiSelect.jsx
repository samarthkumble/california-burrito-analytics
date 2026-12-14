import { useEffect, useId, useMemo, useRef, useState } from "react";

/**
 * Checkbox dropdown. `options` is a flat list of strings, or `groups`
 * ({label, options}) for grouped lists such as items by category.
 * An empty `value` means "all".
 */
export default function MultiSelect({ label, allLabel, options, groups, value, onChange, searchable }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const root = useRef(null);
  const id = useId();

  useEffect(() => {
    if (!open) return;
    const close = (e) => {
      if (e.type === "keydown" ? e.key === "Escape" : !root.current?.contains(e.target)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);

  const all = useMemo(() => (groups ? groups.flatMap((g) => g.options) : options), [groups, options]);
  const selected = new Set(value);
  const q = query.trim().toLowerCase();
  const visibleGroups = (groups ?? [{ label: null, options }])
    .map((g) => ({ ...g, options: g.options.filter((o) => !q || o.toLowerCase().includes(q)) }))
    .filter((g) => g.options.length);

  // Empty value = everything selected. Selecting all, or unticking the last
  // box (which would match nothing), both fall back to "all".
  const isOn = (o) => value.length === 0 || selected.has(o);
  const commit = (set) => onChange(set.size === all.length || set.size === 0 ? [] : all.filter((o) => set.has(o)));
  const toggle = (o) => {
    const next = new Set(value.length ? value : all);
    next.has(o) ? next.delete(o) : next.add(o);
    commit(next);
  };
  const toggleGroup = (opts) => {
    const allOn = value.length > 0 && opts.every((o) => selected.has(o));
    const next = new Set(allOn ? value : value.length ? value : []);
    opts.forEach((o) => (allOn ? next.delete(o) : next.add(o)));
    commit(next);
  };

  const summary =
    value.length === 0 ? allLabel : value.length === 1 ? value[0] : `${value.length} selected`;

  return (
    <div className="ms" ref={root}>
      <span className="field-label" id={`${id}-l`}>{label}</span>
      <button
        type="button"
        className={`ms-trigger ${value.length ? "is-active" : ""}`}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-labelledby={`${id}-l`}
        onClick={() => setOpen((o) => !o)}
      >
        <span className="ms-summary">{summary}</span>
        <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M3 4.5 6 7.5 9 4.5" fill="none" stroke="currentColor" strokeWidth="1.5" /></svg>
      </button>
      {open && (
        <div className="ms-pop" role="listbox" aria-multiselectable="true">
          {searchable && (
            <input
              className="ms-search"
              autoFocus
              placeholder="Search…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          )}
          <div className="ms-actions">
            <button type="button" onClick={() => onChange([])} disabled={!value.length}>Select all</button>
          </div>
          <div className="ms-list">
            {visibleGroups.map((g) => (
              <div key={g.label ?? "_"}>
                {g.label && (
                  <button type="button" className="ms-group" onClick={() => toggleGroup(g.options)}>
                    {g.label}
                  </button>
                )}
                {g.options.map((o) => (
                  <div key={o} className="ms-row">
                    <label className="ms-option">
                      <input type="checkbox" checked={isOn(o)} onChange={() => toggle(o)} />
                      <span>{o}</span>
                    </label>
                    <button type="button" className="ms-only" onClick={() => commit(new Set([o]))}>only</button>
                  </div>
                ))}
              </div>
            ))}
            {!visibleGroups.length && <div className="ms-empty">No matches</div>}
          </div>
        </div>
      )}
    </div>
  );
}
