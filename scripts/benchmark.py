"""
Benchmark the query engines considered for serving the dashboard.

The workload is what one dashboard refresh actually does: a filtered set of
aggregations (KPIs with COUNT DISTINCT bills, daily trend, revenue by outlet,
by category, top items, and an hour x weekday heatmap).

Engines compared:
  * pandas      - DataFrame in memory, groupby per widget
  * sqlite      - file DB with indexes on the filter columns
  * duckdb      - in-memory table from the Parquet file, plain VARCHAR columns
  * duckdb+enum - the exact setup the API uses (backend/app/db.py): ENUM-typed
                  dimensions, time-ordered rows (chosen)

Usage:  python scripts/benchmark.py  [--runs 20] [--scale 10]

--scale N replicates the dataset N times to see how each engine copes with
growth (e.g. 3M rows), which is what actually separates them.
"""
from __future__ import annotations

import argparse
import sqlite3
import statistics
import tempfile
import time
from pathlib import Path

import sys

import duckdb
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.db import create_connection  # noqa: E402

PARQUET = Path(__file__).resolve().parents[1] / "data" / "processed" / "line_items.parquet"
SOURCE = PARQUET  # replaced by a scaled copy when --scale > 1

# A representative filter: 6 months, 3 outlets, 2 order types.
START, END = "2025-10-01", "2026-03-31"
OUTLETS = ("Koramangala", "Indiranagar", "HSR Layout")
TYPES = ("Dine-In", "Delivery")

SQL_WHERE = (
    "order_date BETWEEN ? AND ? AND outlet IN (?,?,?) AND order_type IN (?,?)"
)
PARAMS = [START, END, *OUTLETS, *TYPES]
SQL_QUERIES = [
    f"SELECT COUNT(*), COUNT(DISTINCT bill_no), SUM(line_revenue), SUM(quantity) FROM li WHERE {SQL_WHERE}",
    f"SELECT order_date, SUM(line_revenue), COUNT(DISTINCT bill_no) FROM li WHERE {SQL_WHERE} GROUP BY 1 ORDER BY 1",
    f"SELECT outlet, SUM(line_revenue), COUNT(DISTINCT bill_no) FROM li WHERE {SQL_WHERE} GROUP BY 1",
    f"SELECT category, SUM(line_revenue), SUM(quantity) FROM li WHERE {SQL_WHERE} GROUP BY 1",
    f"SELECT item, SUM(quantity), SUM(line_revenue) FROM li WHERE {SQL_WHERE} GROUP BY 1 ORDER BY 2 DESC LIMIT 10",
    f"SELECT weekday, hour, COUNT(DISTINCT bill_no) FROM li WHERE {SQL_WHERE} GROUP BY 1, 2",
]


def timeit(fn, runs: int) -> tuple[float, float]:
    fn()  # warm-up
    samples = []
    for _ in range(runs):
        t = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - t) * 1000)
    return statistics.median(samples), max(samples)


def bench_pandas(runs: int):
    t = time.perf_counter()
    df = pd.read_parquet(SOURCE)
    df["order_date"] = pd.to_datetime(df["order_date"])
    load = time.perf_counter() - t

    def refresh():
        f = df[
            df.order_date.between(START, END)
            & df.outlet.isin(OUTLETS)
            & df.order_type.isin(TYPES)
        ]
        (len(f), f.bill_no.nunique(), f.line_revenue.sum(), f.quantity.sum())
        f.groupby("order_date").agg(r=("line_revenue", "sum"), b=("bill_no", "nunique"))
        f.groupby("outlet", observed=True).agg(r=("line_revenue", "sum"), b=("bill_no", "nunique"))
        f.groupby("category", observed=True).agg(r=("line_revenue", "sum"), q=("quantity", "sum"))
        f.groupby("item", observed=True).quantity.sum().nlargest(10)
        f.groupby(["weekday", "hour"]).bill_no.nunique()

    return load, *timeit(refresh, runs)


def bench_sqlite(runs: int):
    tmp = Path(tempfile.mkdtemp()) / "bench.sqlite"
    t = time.perf_counter()
    df = pd.read_parquet(SOURCE)
    df["order_date"] = df["order_date"].astype(str)
    df["order_ts"] = df["order_ts"].astype(str)
    con = sqlite3.connect(tmp)
    df.to_sql("li", con, index=False)
    con.execute("CREATE INDEX ix_date ON li(order_date)")
    con.execute("CREATE INDEX ix_outlet_type ON li(outlet, order_type)")
    con.commit()
    load = time.perf_counter() - t

    def refresh():
        for q in SQL_QUERIES:
            con.execute(q, PARAMS).fetchall()

    return load, *timeit(refresh, runs)


def bench_duckdb(runs: int):
    t = time.perf_counter()
    con = duckdb.connect()
    con.execute(f"CREATE TABLE li AS SELECT * FROM read_parquet('{SOURCE.as_posix()}')")
    load = time.perf_counter() - t

    def refresh():
        for q in SQL_QUERIES:
            con.execute(q, PARAMS).fetchall()

    return load, *timeit(refresh, runs)


def bench_duckdb_enum(runs: int):
    t = time.perf_counter()
    con = create_connection(SOURCE)
    con.execute("CREATE VIEW li AS SELECT * FROM line_items")
    load = time.perf_counter() - t

    def refresh():
        for q in SQL_QUERIES:
            con.execute(q, PARAMS).fetchall()

    return load, *timeit(refresh, runs)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=20)
    ap.add_argument("--scale", type=int, default=1)
    args = ap.parse_args()
    runs = args.runs
    global SOURCE
    if args.scale > 1:
        SOURCE = Path(tempfile.mkdtemp()) / f"x{args.scale}.parquet"
        pd.concat([pd.read_parquet(PARQUET)] * args.scale, ignore_index=True).to_parquet(SOURCE)
    rows = pd.read_parquet(SOURCE, columns=["price"]).shape[0]
    print(f"Rows: {rows:,}")
    print(f"Workload: 6 aggregations, filter = {START}..{END}, 3 outlets, 2 order types; {runs} runs\n")
    print(f"{'engine':<12} {'load (s)':>9} {'refresh p50 (ms)':>17} {'refresh max (ms)':>17}")
    engines = [("pandas", bench_pandas), ("sqlite", bench_sqlite) if args.scale <= 2 else None,
               ("duckdb", bench_duckdb), ("duckdb+enum", bench_duckdb_enum)]
    for name, fn in filter(None, engines):
        load, p50, worst = fn(runs)
        print(f"{name:<12} {load:>9.2f} {p50:>17.1f} {worst:>17.1f}")


if __name__ == "__main__":
    main()
