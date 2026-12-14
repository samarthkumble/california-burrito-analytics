"""
ETL: raw Excel export  ->  validated, enriched, columnar Parquet.

Why a separate offline step?
  Parsing the 13 MB xlsx takes ~4 s with calamine (~26 s with openpyxl). That
  cost must never sit on the request path or on server cold start, so it is
  paid once here. The output Parquet is ~3 MB, typed, and dictionary-encoded,
  and DuckDB loads it in well under a second.

Usage:
  python etl/build_dataset.py --input data/raw/data.xlsx --out data/processed
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

REQUIRED_COLUMNS = [
    "BillNo", "Outlet_Name", "Order_Datetime", "Group", "Order_Type",
    "Item", "Price", "Quantity", "Settlement", "Brand",
]

# Source column -> clean snake_case column. "Group" is renamed because it is a
# reserved word in SQL, and "category" reads better in the API anyway.
RENAME = {
    "BillNo": "bill_no",
    "Outlet_Name": "outlet",
    "Brand": "brand",
    "Order_Datetime": "order_ts",
    "Group": "category",
    "Item": "item",
    "Price": "price",
    "Quantity": "quantity",
    "Order_Type": "order_type",
    "Settlement": "settlement",
}

# Attributes that describe the *order*, so every line of one bill must agree.
BILL_LEVEL = ["outlet", "brand", "order_ts", "order_type", "settlement"]
STRING_COLS = ["outlet", "brand", "category", "item", "order_type", "settlement"]
SOURCE_DT_FORMAT = "%d-%m-%Y %H:%M:%S"  # format stated in the brief


def read_excel(path: Path) -> pd.DataFrame:
    """Prefer the Rust-based calamine reader (~6x faster); fall back to openpyxl."""
    try:
        return pd.read_excel(path, engine="calamine")
    except ImportError:
        print("python-calamine not installed; falling back to openpyxl (slower)")
        return pd.read_excel(path, engine="openpyxl")


def parse_datetimes(s: pd.Series) -> pd.Series:
    """The brief says DD-MM-YYYY HH:MM:SS text; the actual file stores native
    Excel datetimes. Handle both, and never guess month/day order for text."""
    if pd.api.types.is_datetime64_any_dtype(s):
        return s.astype("datetime64[us]")
    as_text = s.astype("string").str.strip()
    parsed = pd.to_datetime(as_text, format=SOURCE_DT_FORMAT, errors="coerce")
    # Mixed columns: cells that were real datetimes come through as Timestamps
    native = pd.to_datetime(s.where(s.map(lambda v: isinstance(v, (datetime, pd.Timestamp)))), errors="coerce")
    return parsed.fillna(native).astype("datetime64[us]")


def build(input_path: Path, out_dir: Path) -> dict:
    t0 = time.perf_counter()
    raw = read_excel(input_path)
    t_read = time.perf_counter() - t0

    missing = [c for c in REQUIRED_COLUMNS if c not in raw.columns]
    if missing:
        raise SystemExit(f"Input is missing required columns: {missing}")

    df = raw[REQUIRED_COLUMNS].rename(columns=RENAME)
    rows_in = len(df)

    # ---- normalise types -------------------------------------------------
    for c in STRING_COLS:
        df[c] = df[c].astype("string").str.strip()
    df["order_ts"] = parse_datetimes(df["order_ts"])
    for c in ["bill_no", "price", "quantity"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")

    # ---- row-level validation (hard rules: reject) ------------------------
    checks = {
        "null_required_field": df[list(RENAME.values())].isna().any(axis=1),
        "non_positive_quantity": df["quantity"].le(0),
        "negative_price": df["price"].lt(0),
    }
    reject_mask = pd.Series(False, index=df.index)
    reject_counts = {}
    for name, mask in checks.items():
        mask = mask.fillna(True)
        reject_counts[name] = int(mask.sum())
        reject_mask |= mask
    rejected = df[reject_mask]
    df = df[~reject_mask].copy()

    df["bill_no"] = df["bill_no"].astype("int64")
    df["price"] = df["price"].astype("int32")
    df["quantity"] = df["quantity"].astype("int16")

    exact_duplicates = int(df.duplicated().sum())
    df = df.drop_duplicates()

    # ---- bill-level consistency (soft rule: report) -----------------------
    per_bill = df.groupby("bill_no")[BILL_LEVEL].nunique()
    inconsistent_bills = {c: int((per_bill[c] > 1).sum()) for c in BILL_LEVEL}

    # ---- enrichment --------------------------------------------------------
    df["line_revenue"] = (df["price"].astype("int64") * df["quantity"]).astype("int64")
    df["is_complimentary"] = df["price"].eq(0)
    df["order_date"] = df["order_ts"].dt.normalize().dt.date
    df["hour"] = df["order_ts"].dt.hour.astype("int8")
    df["weekday"] = df["order_ts"].dt.weekday.astype("int8")  # 0 = Monday

    # Sorting by time clusters rows so DuckDB's min/max zone maps can skip
    # whole row groups when a date-range filter is applied.
    df = df.sort_values(["order_ts", "bill_no"]).reset_index(drop=True)
    for c in STRING_COLS:
        df[c] = df[c].astype("category")  # stored dictionary-encoded

    out_dir.mkdir(parents=True, exist_ok=True)
    parquet_path = out_dir / "line_items.parquet"
    df.to_parquet(parquet_path, index=False, compression="zstd", row_group_size=50_000)

    bill_totals = df.groupby("bill_no")["line_revenue"].sum()
    span_start, span_end = df["order_ts"].min(), df["order_ts"].max()
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_file": input_path.name,
        "rows_in": rows_in,
        "rows_out": len(df),
        "rows_rejected": int(len(rejected)),
        "reject_reasons": reject_counts,
        "exact_duplicates_removed": exact_duplicates,
        "inconsistent_bills": inconsistent_bills,
        "bills": int(df["bill_no"].nunique()),
        "complimentary_lines": int(df["is_complimentary"].sum()),
        "complimentary_items": sorted(df.loc[df["is_complimentary"], "item"].unique().tolist()),
        "zero_value_bills": int((bill_totals == 0).sum()),
        "date_min": span_start.isoformat(),
        "date_max": span_end.isoformat(),
        "distinct": {c: int(df[c].nunique()) for c in STRING_COLS},
        "timings_s": {"read_excel": round(t_read, 2), "total": round(time.perf_counter() - t0, 2)},
        "parquet_bytes": parquet_path.stat().st_size,
    }
    (out_dir / "quality_report.json").write_text(json.dumps(report, indent=2))
    return report


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", type=Path, default=Path("data/raw/data.xlsx"))
    ap.add_argument("--out", type=Path, default=Path("data/processed"))
    args = ap.parse_args(argv)
    if not args.input.exists():
        sys.exit(f"Input not found: {args.input}. Place the provided Excel file there (see README).")
    report = build(args.input, args.out)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
