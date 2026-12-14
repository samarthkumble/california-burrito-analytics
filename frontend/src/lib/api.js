export const DIMENSIONS = ["outlet", "category", "item", "order_type", "settlement"];

/** Filters -> query string. Empty arrays mean "all" and are omitted. */
export function toQuery(filters, extra = {}) {
  const q = new URLSearchParams();
  if (filters.start) q.set("start", filters.start);
  if (filters.end) q.set("end", filters.end);
  for (const d of DIMENSIONS) {
    const v = filters[d];
    if (v && v.length) q.set(d, [...v].sort().join(","));
  }
  for (const [k, v] of Object.entries(extra)) if (v != null && v !== "") q.set(k, v);
  return q;
}

/** Query string -> filters (used to restore state from a shared URL). */
export function fromQuery(search) {
  const q = new URLSearchParams(search);
  const f = { start: q.get("start") || null, end: q.get("end") || null };
  for (const d of DIMENSIONS) f[d] = q.get(d) ? q.get(d).split(",").filter(Boolean) : [];
  return f;
}

async function getJson(url, signal) {
  const t0 = performance.now();
  const res = await fetch(url, { signal });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* not JSON */
    }
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  const data = await res.json();
  const serverMs = Number((res.headers.get("server-timing") || "").match(/dur=([\d.]+)/)?.[1]);
  return {
    data,
    timing: {
      clientMs: Math.round(performance.now() - t0),
      serverMs: Number.isFinite(serverMs) ? serverMs : null,
      cache: res.headers.get("x-cache"),
    },
  };
}

export const fetchMeta = (signal) => getJson("/api/meta", signal);

export const fetchDashboard = (filters, granularity, signal) =>
  getJson(`/api/dashboard?${toQuery(filters, { granularity })}`, signal);

export const exportUrl = (filters, level) => `/api/export?${toQuery(filters, { level })}`;
