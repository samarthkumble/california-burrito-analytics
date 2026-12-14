"""
Analytical queries. One dashboard refresh = one call to `dashboard()`, which
runs a handful of GROUP BYs on the filtered rows and returns one JSON payload.
Results are memoised per (data version, filters, granularity).
"""
from __future__ import annotations

import calendar
from datetime import date, timedelta
from functools import lru_cache

from .cache import LRUCache
from .db import Database
from .filters import Filters
from .insights import generate as generate_insights

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
GRANULARITIES = ("auto", "day", "week", "month")


# ---------------------------------------------------------------------------
# metadata
# ---------------------------------------------------------------------------
def meta(db: Database) -> dict:
    cur = db.cursor()

    def distinct(col: str) -> list[str]:
        return [r[0] for r in cur.execute(f"SELECT DISTINCT {col}::VARCHAR FROM line_items ORDER BY 1").fetchall()]

    lo, hi, rows, bills = cur.execute(
        "SELECT MIN(order_date), MAX(order_date), COUNT(*), COUNT(DISTINCT bill_no) FROM line_items"
    ).fetchone()
    items_by_category: dict[str, list[dict]] = {}
    for cat, item, price in cur.execute(
        "SELECT category::VARCHAR, item::VARCHAR, MAX(price) FROM line_items GROUP BY 1, 2 ORDER BY 1, 2"
    ).fetchall():
        items_by_category.setdefault(cat, []).append({"item": item, "price": price})
    return {
        "date_min": lo.isoformat(),
        "date_max": hi.isoformat(),
        "total_rows": rows,
        "total_orders": bills,
        "brands": distinct("brand"),
        "options": {
            "outlet": distinct("outlet"),
            "category": distinct("category"),
            "item": distinct("item"),
            "order_type": distinct("order_type"),
            "settlement": distinct("settlement"),
        },
        "items_by_category": items_by_category,
        "data_version": db.version,
    }


@lru_cache(maxsize=4)
def cached_meta(version: str) -> dict:  # keyed by version so a reload invalidates
    return meta(Database.get())


def bounds(db: Database) -> tuple[date, date]:
    m = cached_meta(db.version)
    return date.fromisoformat(m["date_min"]), date.fromisoformat(m["date_max"])


# ---------------------------------------------------------------------------
# dashboard
# ---------------------------------------------------------------------------
def _kpis(cur, f: Filters) -> dict:
    where, params = f.where()
    rows, orders, revenue, units, comp, active_days = cur.execute(
        f"""
        SELECT COUNT(*), COUNT(DISTINCT bill_no), COALESCE(SUM(line_revenue), 0),
               COALESCE(SUM(quantity), 0), COUNT(*) FILTER (WHERE is_complimentary),
               COUNT(DISTINCT order_date)
        FROM line_items WHERE {where}
        """,
        params,
    ).fetchone()
    return {
        "line_items": rows,
        "orders": orders,
        "revenue": int(revenue),
        "units": int(units),
        "aov": round(revenue / orders, 2) if orders else 0,
        "items_per_order": round(units / orders, 2) if orders else 0,
        "revenue_per_day": round(revenue / f.days, 2),
        "orders_per_day": round(orders / f.days, 1),
        "complimentary_lines": comp,
        "active_days": active_days,
        "days": f.days,
    }


def _pct_change(cur_v: float, prev_v: float) -> float | None:
    if not prev_v:
        return None
    return round((cur_v - prev_v) / prev_v * 100, 1)


def _bucket_end(start: date, granularity: str) -> date:
    if granularity == "day":
        return start
    if granularity == "week":
        return start + timedelta(days=6)
    return start.replace(day=calendar.monthrange(start.year, start.month)[1])


def resolve_granularity(f: Filters, requested: str) -> str:
    if requested != "auto":
        return requested
    if f.days <= 92:
        return "day"
    if f.days <= 400:
        return "week"
    return "month"


def _trend(cur, f: Filters, granularity: str) -> list[dict]:
    where, params = f.where()
    bucket = "order_date" if granularity == "day" else f"date_trunc('{granularity}', order_date)"
    rows = cur.execute(
        f"""
        SELECT {bucket}::DATE AS period, SUM(line_revenue), COUNT(DISTINCT bill_no), SUM(quantity)
        FROM line_items WHERE {where} GROUP BY 1 ORDER BY 1
        """,
        params,
    ).fetchall()
    out = []
    for period, revenue, orders, units in rows:
        end = _bucket_end(period, granularity)
        # A bucket only partly inside the selected window (e.g. the half-month
        # of June 2025 the data starts in) is flagged so the UI can say so
        # rather than show a misleading dip.
        partial = period < f.start or end > f.end
        out.append({
            "period": period.isoformat(),
            "revenue": int(revenue),
            "orders": orders,
            "units": int(units),
            "aov": round(revenue / orders, 2) if orders else 0,
            "partial": partial,
        })
    return out


def _breakdown(cur, f: Filters, col: str, extra_order: str = "revenue DESC") -> list[dict]:
    where, params = f.where()
    rows = cur.execute(
        f"""
        SELECT {col}::VARCHAR AS key, SUM(line_revenue) AS revenue, COUNT(DISTINCT bill_no) AS orders,
               SUM(quantity) AS units
        FROM line_items WHERE {where} GROUP BY 1 ORDER BY {extra_order}
        """,
        params,
    ).fetchall()
    total = sum(r[1] for r in rows) or 1
    return [
        {
            "key": k,
            "revenue": int(rev),
            "orders": orders,
            "units": int(units),
            "aov": round(rev / orders, 2) if orders else 0,
            "share": round(rev / total * 100, 2),
        }
        for k, rev, orders, units in rows
    ]


def _items(cur, f: Filters) -> list[dict]:
    where, params = f.where()
    rows = cur.execute(
        f"""
        SELECT item::VARCHAR, category::VARCHAR, MAX(price), SUM(quantity) AS units,
               SUM(line_revenue) AS revenue, COUNT(DISTINCT bill_no) AS orders
        FROM line_items WHERE {where} GROUP BY 1, 2 ORDER BY revenue DESC, units DESC
        """,
        params,
    ).fetchall()
    return [
        {"item": i, "category": c, "price": p, "units": int(u), "revenue": int(r), "orders": o}
        for i, c, p, u, r, o in rows
    ]


def _channel_matrix(cur, f: Filters) -> list[dict]:
    where, params = f.where()
    rows = cur.execute(
        f"""
        SELECT order_type::VARCHAR, settlement::VARCHAR, COUNT(DISTINCT bill_no), SUM(line_revenue)
        FROM line_items WHERE {where} GROUP BY 1, 2 ORDER BY 1, 2
        """,
        params,
    ).fetchall()
    return [{"order_type": t, "settlement": s, "orders": o, "revenue": int(r)} for t, s, o, r in rows]


def _heatmap(cur, f: Filters) -> list[dict]:
    where, params = f.where()
    rows = cur.execute(
        f"""
        SELECT weekday, hour, COUNT(DISTINCT bill_no), SUM(line_revenue)
        FROM line_items WHERE {where} GROUP BY 1, 2 ORDER BY 1, 2
        """,
        params,
    ).fetchall()
    return [{"weekday": int(w), "day": WEEKDAYS[w], "hour": int(h), "orders": o, "revenue": int(r)} for w, h, o, r in rows]


def _order_size(cur, f: Filters) -> list[dict]:
    """Distribution of order value — bucketed per order, so it needs a subquery."""
    where, params = f.where()
    rows = cur.execute(
        f"""
        WITH o AS (SELECT bill_no, SUM(line_revenue) AS v FROM line_items WHERE {where} GROUP BY 1)
        SELECT LEAST(FLOOR(v / 100) * 100, 1000)::INT AS bucket, COUNT(*) FROM o GROUP BY 1 ORDER BY 1
        """,
        params,
    ).fetchall()
    return [
        {"bucket": b, "label": f"₹{b}+" if b == 1000 else f"₹{b}–{b + 99}", "orders": n}
        for b, n in rows
    ]


_cache = LRUCache(maxsize=512)


def dashboard(db: Database, f: Filters, granularity: str = "auto") -> tuple[dict, bool]:
    """Returns (payload, cache_hit). Payloads are shared between requests and
    must be treated as read-only."""
    return _cache.get_or_compute((db.version, f, granularity), lambda: _compute_dashboard(db, f, granularity))


def _compute_dashboard(db: Database, f: Filters, granularity: str) -> dict:
    cur = db.cursor()
    lo, _ = bounds(db)
    g = resolve_granularity(f, granularity)

    kpis = _kpis(cur, f)
    prev_f = f.previous_period()
    comparison = None
    # Only compare when the whole previous window exists in the data;
    # comparing against a half-empty window would show a fake +100% jump.
    if prev_f.start >= lo:
        prev = _kpis(cur, prev_f)
        comparison = {
            "start": prev_f.start.isoformat(),
            "end": prev_f.end.isoformat(),
            "kpis": prev,
            "change_pct": {k: _pct_change(kpis[k], prev[k]) for k in ("revenue", "orders", "aov", "units", "items_per_order")},
        }

    payload = {
        "filters": f.as_dict(),
        "granularity": g,
        "kpis": kpis,
        "comparison": comparison,
        "trend": _trend(cur, f, g),
        "by_outlet": _breakdown(cur, f, "outlet"),
        "by_category": _breakdown(cur, f, "category"),
        "by_order_type": _breakdown(cur, f, "order_type"),
        "by_settlement": _breakdown(cur, f, "settlement"),
        "channel_matrix": _channel_matrix(cur, f),
        "items": _items(cur, f),
        "heatmap": _heatmap(cur, f),
        "order_size": _order_size(cur, f),
    }
    payload["insights"] = generate_insights(payload)
    return payload


def cache_info() -> dict:
    return _cache.info()


def clear_cache() -> None:
    _cache.clear()
