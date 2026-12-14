"""
DuckDB storage layer.

The processed Parquet file is loaded once at startup into an in-memory DuckDB
table. Low-cardinality text columns are converted to ENUMs: comparisons and
GROUP BYs then work on small integer codes instead of strings, which roughly
halved refresh latency in scripts/benchmark.py.

Data is read-only after load, so a single connection is shared and each
request gets its own cursor (DuckDB cursors are safe to use across threads).
"""
from __future__ import annotations

import hashlib
import os
import threading
from pathlib import Path

import duckdb

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PARQUET = REPO_ROOT / "data" / "processed" / "line_items.parquet"

ENUM_COLUMNS = ["outlet", "brand", "category", "item", "order_type", "settlement"]
NUMERIC_COLUMNS = [
    "bill_no", "order_ts", "order_date", "hour", "weekday",
    "price", "quantity", "line_revenue", "is_complimentary",
]


def create_connection(parquet_path: Path) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(database=":memory:")
    src = parquet_path.as_posix().replace("'", "''")
    con.execute(f"CREATE TEMP TABLE raw AS SELECT * FROM read_parquet('{src}')")
    for col in ENUM_COLUMNS:
        con.execute(
            f"CREATE TYPE {col}_t AS ENUM "
            f"(SELECT DISTINCT {col} FROM raw WHERE {col} IS NOT NULL ORDER BY 1)"
        )
    select = ", ".join(NUMERIC_COLUMNS + [f"{c}::{c}_t AS {c}" for c in ENUM_COLUMNS])
    # ORDER BY keeps rows time-clustered so date filters can skip row groups.
    con.execute(f"CREATE TABLE line_items AS SELECT {select} FROM raw ORDER BY order_ts")
    con.execute("DROP TABLE raw")
    return con


class Database:
    """Process-wide holder for the connection plus a data-version fingerprint
    (used in cache keys and HTTP ETags, so a new dataset invalidates both)."""

    _lock = threading.Lock()
    _instance: "Database | None" = None

    def __init__(self, parquet_path: Path):
        if not parquet_path.exists():
            raise FileNotFoundError(
                f"{parquet_path} not found. Run: python etl/build_dataset.py --input <xlsx>"
            )
        self.path = parquet_path
        self.con = create_connection(parquet_path)
        stat = parquet_path.stat()
        self.version = hashlib.sha1(f"{stat.st_size}-{stat.st_mtime_ns}".encode()).hexdigest()[:12]

    def cursor(self) -> duckdb.DuckDBPyConnection:
        return self.con.cursor()

    @classmethod
    def get(cls) -> "Database":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    path = Path(os.environ.get("DATA_PATH", DEFAULT_PARQUET))
                    cls._instance = Database(path)
        return cls._instance
