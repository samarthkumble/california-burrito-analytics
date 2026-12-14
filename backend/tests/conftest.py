import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "etl"))


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def df():
    """Independent reference: the processed data read with pandas, so API
    numbers are checked against a second implementation, not against itself."""
    import pandas as pd

    return pd.read_parquet(ROOT / "data" / "processed" / "line_items.parquet")
