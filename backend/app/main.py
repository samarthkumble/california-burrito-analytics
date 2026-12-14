"""
FastAPI application: JSON API under /api and the built React app at /.

Serving both from one process means one deployable service, one URL, and no
CORS configuration in production.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import time
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Iterator

from fastapi import FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import queries
from .db import REPO_ROOT, Database
from .filters import DIMENSIONS, FilterError, Filters

FRONTEND_DIST = Path(os.environ.get("FRONTEND_DIST", REPO_ROOT / "frontend" / "dist"))
QUALITY_REPORT = REPO_ROOT / "data" / "processed" / "quality_report.json"


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Load data and warm the cache for the default (unfiltered) view at boot,
    # so the first visitor after a deploy or cold start gets a cache hit.
    t = time.perf_counter()
    db = Database.get()
    lo, hi = queries.bounds(db)
    queries.dashboard(db, Filters(start=lo, end=hi))
    print(f"[startup] data loaded and default view warmed in {time.perf_counter() - t:.2f}s")
    yield


app = FastAPI(title="California Burrito Sales Analytics API", version="1.0.0", lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=1024)
if os.environ.get("CORS_ORIGINS"):  # only needed if the frontend is hosted separately
    app.add_middleware(
        CORSMiddleware,
        allow_origins=os.environ["CORS_ORIGINS"].split(","),
        allow_methods=["GET"],
        allow_headers=["*"],
        expose_headers=["X-Cache", "Server-Timing"],
    )


@app.middleware("http")
async def server_timing(request: Request, call_next):
    t = time.perf_counter()
    response = await call_next(request)
    if request.url.path.startswith("/api"):
        response.headers["Server-Timing"] = f"app;dur={(time.perf_counter() - t) * 1000:.1f}"
    return response


@app.exception_handler(FilterError)
async def filter_error(_: Request, exc: FilterError):
    return JSONResponse(status_code=422, content={"detail": str(exc)})


def _parse_filters(start: date | None, end: date | None, dims: dict) -> Filters:
    db = Database.get()
    m = queries.cached_meta(db.version)
    return Filters.parse(start=start, end=end, bounds=queries.bounds(db), options=m["options"], **dims)


# ---------------------------------------------------------------------------
@app.get("/api/health")
def health():
    db = Database.get()
    return {"status": "ok", "data_version": db.version, "cache": queries.cache_info()}


@app.get("/api/meta")
def meta():
    db = Database.get()
    payload = dict(queries.cached_meta(db.version))
    if QUALITY_REPORT.exists():
        payload["quality"] = json.loads(QUALITY_REPORT.read_text())
    return payload


@app.get("/api/dashboard")
def dashboard(
    request: Request,
    start: date | None = None,
    end: date | None = None,
    outlet: list[str] | None = Query(None),
    category: list[str] | None = Query(None),
    item: list[str] | None = Query(None),
    order_type: list[str] | None = Query(None),
    settlement: list[str] | None = Query(None),
    granularity: str = Query("auto", pattern="^(auto|day|week|month)$"),
):
    db = Database.get()
    f = _parse_filters(start, end, dict(outlet=outlet, category=category, item=item,
                                         order_type=order_type, settlement=settlement))

    # The data never changes between deploys, so (data version, normalised
    # filters) fully identifies the response. Browsers revalidate with
    # If-None-Match and get an empty 304 for anything they have seen.
    etag = '"' + hashlib.sha1(f"{db.version}|{f}|{granularity}".encode()).hexdigest()[:20] + '"'
    headers = {"ETag": etag, "Cache-Control": "public, max-age=0, must-revalidate"}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)

    payload, hit = queries.dashboard(db, f, granularity)
    headers["X-Cache"] = "HIT" if hit else "MISS"
    return JSONResponse(payload, headers=headers)


# ---------------------------------------------------------------------------
EXPORTS = {
    # level -> (SQL using {where}, filename stem)
    "lines": (
        """SELECT bill_no, strftime(order_ts, '%d-%m-%Y %H:%M:%S') AS order_datetime, outlet, brand,
                  order_type, settlement, category, item, price, quantity, line_revenue
           FROM line_items WHERE {where} ORDER BY order_ts, bill_no""",
        "line_items",
    ),
    "orders": (
        """SELECT bill_no, strftime(MIN(order_ts), '%d-%m-%Y %H:%M:%S') AS order_datetime,
                  ANY_VALUE(outlet) AS outlet, ANY_VALUE(order_type) AS order_type,
                  ANY_VALUE(settlement) AS settlement, COUNT(*) AS lines, SUM(quantity) AS units,
                  SUM(line_revenue) AS order_value
           FROM line_items WHERE {where} GROUP BY bill_no ORDER BY MIN(order_ts), bill_no""",
        "orders",
    ),
    "items": (
        """SELECT category, item, MAX(price) AS price, SUM(quantity) AS units,
                  SUM(line_revenue) AS revenue, COUNT(DISTINCT bill_no) AS orders
           FROM line_items WHERE {where} GROUP BY 1, 2 ORDER BY revenue DESC""",
        "item_summary",
    ),
}


@app.get("/api/export")
def export(
    level: str = Query("orders", pattern="^(lines|orders|items)$"),
    start: date | None = None,
    end: date | None = None,
    outlet: list[str] | None = Query(None),
    category: list[str] | None = Query(None),
    item: list[str] | None = Query(None),
    order_type: list[str] | None = Query(None),
    settlement: list[str] | None = Query(None),
):
    f = _parse_filters(start, end, dict(outlet=outlet, category=category, item=item,
                                         order_type=order_type, settlement=settlement))
    where, params = f.where()
    sql, stem = EXPORTS[level]
    cur = Database.get().cursor()
    cur.execute(sql.format(where=where), params)
    columns = [d[0] for d in cur.description]

    def rows() -> Iterator[str]:
        # Stream in chunks so a 300K-row export never sits in memory as one string.
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(columns)
        while True:
            chunk = cur.fetchmany(10_000)
            if not chunk:
                break
            writer.writerows(chunk)
            yield buf.getvalue()
            buf.seek(0)
            buf.truncate()
        if buf.tell():
            yield buf.getvalue()

    filename = f"{stem}_{f.start}_{f.end}.csv"
    return StreamingResponse(
        rows(), media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/dimensions")
def dimensions():
    """Lists the filter parameters the API accepts (self-documentation)."""
    return {"filters": ["start", "end", *DIMENSIONS.keys()], "granularity": list(queries.GRANULARITIES)}


# ---------------------------------------------------------------------------
# Frontend (production build). In development Vite serves it and proxies /api.
if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        candidate = (FRONTEND_DIST / path).resolve()
        if path and candidate.is_file() and FRONTEND_DIST.resolve() in candidate.parents:
            return FileResponse(candidate)
        # index.html must not be cached long; hashed /assets/* can be.
        return FileResponse(FRONTEND_DIST / "index.html", headers={"Cache-Control": "no-cache"})
