"""ETL tests on a tiny synthetic workbook covering the edge cases."""
import json

import pandas as pd
import pytest

from build_dataset import build

BASE = {
    "Outlet_Name": "HSR Layout", "Group": "Burgers", "Order_Type": "Dine-In",
    "Item": "Classic Veg Burger", "Price": 129, "Quantity": 1,
    "Settlement": "Cash/Card/Coupon", "Brand": "Burger Town",
}


def _write(tmp_path, rows):
    path = tmp_path / "in.xlsx"
    pd.DataFrame(rows).to_excel(path, index=False)
    return path


def test_text_dates_are_parsed_day_first(tmp_path):
    rows = [{**BASE, "BillNo": 1, "Order_Datetime": "03-04-2026 13:05:00"}]
    out = tmp_path / "out"
    build(_write(tmp_path, rows), out)
    df = pd.read_parquet(out / "line_items.parquet")
    ts = df.order_ts.iloc[0]
    assert (ts.year, ts.month, ts.day, ts.hour) == (2026, 4, 3, 13)  # 3 April, not 4 March
    assert df.weekday.iloc[0] == 4  # Friday


def test_invalid_rows_rejected_and_reported(tmp_path):
    ok = "01-01-2026 12:00:00"
    rows = [
        {**BASE, "BillNo": 1, "Order_Datetime": ok},
        {**BASE, "BillNo": 2, "Order_Datetime": ok, "Quantity": 0},
        {**BASE, "BillNo": 3, "Order_Datetime": ok, "Price": -5},
        {**BASE, "BillNo": 4, "Order_Datetime": "not a date"},
        {**BASE, "BillNo": 1, "Order_Datetime": ok},  # exact duplicate of row 1
    ]
    out = tmp_path / "out"
    report = build(_write(tmp_path, rows), out)
    assert report["rows_in"] == 5
    assert report["reject_reasons"] == {"null_required_field": 1, "non_positive_quantity": 1, "negative_price": 1}
    assert report["exact_duplicates_removed"] == 1
    assert report["rows_out"] == 1
    assert json.loads((out / "quality_report.json").read_text())["rows_out"] == 1


def test_complimentary_and_revenue(tmp_path):
    ok = "01-01-2026 12:00:00"
    rows = [
        {**BASE, "BillNo": 1, "Order_Datetime": ok, "Quantity": 3},
        {**BASE, "BillNo": 1, "Order_Datetime": ok, "Group": "Extras", "Item": "Dip - Mayo", "Price": 0},
    ]
    out = tmp_path / "out"
    report = build(_write(tmp_path, rows), out)
    df = pd.read_parquet(out / "line_items.parquet")
    assert df.line_revenue.sum() == 387
    assert report["complimentary_lines"] == 1


def test_missing_column_fails_fast(tmp_path):
    rows = [{k: v for k, v in BASE.items() if k != "Brand"} | {"BillNo": 1, "Order_Datetime": "01-01-2026 12:00:00"}]
    with pytest.raises(SystemExit, match="Brand"):
        build(_write(tmp_path, rows), tmp_path / "out")
