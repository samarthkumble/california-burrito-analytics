"""API tests. Totals are reconciled against pandas on the same Parquet file."""
import pandas as pd


def test_health(client):
    assert client.get("/api/health").json()["status"] == "ok"


def test_meta_matches_data(client, df):
    m = client.get("/api/meta").json()
    assert m["total_rows"] == len(df) == 300_000
    assert m["total_orders"] == df.bill_no.nunique()
    assert sorted(m["options"]["outlet"]) == sorted(df.outlet.unique())
    assert m["quality"]["rows_rejected"] == 0


def test_unfiltered_kpis_reconcile(client, df):
    k = client.get("/api/dashboard").json()["kpis"]
    assert k["line_items"] == len(df)
    assert k["orders"] == df.bill_no.nunique()
    assert k["revenue"] == int((df.price * df.quantity).sum())
    assert k["units"] == int(df.quantity.sum())


def test_filtered_kpis_and_breakdowns_reconcile(client, df):
    params = {"start": "2025-11-01", "end": "2026-02-28", "outlet": ["Whitefield", "JP Nagar"],
              "order_type": "Delivery", "category": "Burgers,Sides"}
    d = client.get("/api/dashboard", params=params).json()
    dates = pd.to_datetime(df.order_date)
    f = df[dates.between("2025-11-01", "2026-02-28") & df.outlet.isin(["Whitefield", "JP Nagar"])
           & df.order_type.eq("Delivery") & df.category.isin(["Burgers", "Sides"])]
    assert d["kpis"]["revenue"] == int(f.line_revenue.sum())
    assert d["kpis"]["orders"] == f.bill_no.nunique()
    by_outlet = {r["key"]: r["revenue"] for r in d["by_outlet"]}
    assert by_outlet == f.groupby("outlet", observed=True).line_revenue.sum().astype(int).to_dict()
    assert sum(p["revenue"] for p in d["trend"]) == d["kpis"]["revenue"]
    assert sum(c["orders"] for c in d["heatmap"]) == d["kpis"]["orders"]
    assert sum(b["orders"] for b in d["order_size"]) == d["kpis"]["orders"]


def test_comparison_only_when_previous_window_is_complete(client):
    full = client.get("/api/dashboard").json()
    assert full["comparison"] is None  # previous year is not in the data
    q1 = client.get("/api/dashboard", params={"start": "2026-01-01", "end": "2026-03-31"}).json()
    assert q1["comparison"]["start"] == "2025-10-03"
    assert q1["comparison"]["end"] == "2025-12-31"


def test_partial_buckets_flagged(client):
    d = client.get("/api/dashboard", params={"granularity": "month"}).json()
    assert d["trend"][0]["period"] == "2025-06-01" and d["trend"][0]["partial"]
    assert d["trend"][-1]["period"] == "2026-06-01" and d["trend"][-1]["partial"]
    assert not any(p["partial"] for p in d["trend"][1:-1])


def test_equivalent_filters_share_cache_and_etag(client):
    a = client.get("/api/dashboard", params={"outlet": ["MG Road", "Whitefield"], "start": "2026-05-01"})
    b = client.get("/api/dashboard", params={"outlet": "Whitefield,MG Road", "start": "2026-05-01"})
    assert a.headers["etag"] == b.headers["etag"]
    assert b.headers["x-cache"] == "HIT"
    c = client.get("/api/dashboard", params={"outlet": "Whitefield,MG Road", "start": "2026-05-01"},
                   headers={"If-None-Match": a.headers["etag"]})
    assert c.status_code == 304


def test_empty_result_is_handled(client):
    # Dineout settlement never occurs on Delivery orders in this data
    d = client.get("/api/dashboard", params={"order_type": "Delivery", "settlement": "Dineout"}).json()
    assert d["kpis"]["orders"] == 0 and d["kpis"]["aov"] == 0
    assert d["insights"][0]["id"] == "empty"


def test_validation_errors(client):
    assert client.get("/api/dashboard", params={"outlet": "Atlantis"}).status_code == 422
    assert client.get("/api/dashboard", params={"start": "2026-05-01", "end": "2026-04-01"}).status_code == 422
    assert client.get("/api/dashboard", params={"granularity": "hour"}).status_code == 422
    assert client.get("/api/dashboard", params={"start": "not-a-date"}).status_code == 422


def test_sql_injection_is_inert(client):
    r = client.get("/api/dashboard", params={"outlet": "x') OR 1=1 --"})
    assert r.status_code == 422


def test_export_row_counts(client):
    params = {"start": "2026-06-01", "end": "2026-06-16", "outlet": "Koramangala"}
    k = client.get("/api/dashboard", params=params).json()["kpis"]
    lines = client.get("/api/export", params={**params, "level": "lines"}).text.strip().splitlines()
    orders = client.get("/api/export", params={**params, "level": "orders"}).text.strip().splitlines()
    assert len(lines) - 1 == k["line_items"]
    assert len(orders) - 1 == k["orders"]
    assert lines[0].startswith("bill_no,order_datetime")
