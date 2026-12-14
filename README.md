# California Burrito · Sales Analytics Dashboard

Take-home assessment for **California Burrito**: an analytics dashboard built from the provided dataset of **300,000 restaurant line items** (110,478 orders across 6 Bengaluru outlets, 17 Jun 2025 – 16 Jun 2026).

> The dataset labels every order with the brand **"Burger Town"**, so the dashboard shows that value exactly as it appears in the data.

**Live app:** https://california-burrito-analytics.onrender.com — free tier, so the first visit after about 15 idle minutes can take up to a minute to wake up.

**Stack:** Python ETL → Parquet → **DuckDB** (in-process) → **FastAPI** → **React + Recharts**, shipped as one Docker service on Render.

![Dashboard screenshot](docs/screenshot.jpg)

| | |
|---|---|
| Cold start (load data + warm the default view) | **~0.6 s** |
| Dashboard refresh, uncached (≈10 aggregations incl. previous-period comparison) | **p50 43 ms, p95 53 ms** server time |
| Dashboard refresh, cached | **< 1 ms** server time; repeat views get an empty `304` |
| Payload per refresh | ~20 KB JSON, **~5 KB gzipped** |
| Tests | 15 (API totals reconciled against an independent pandas computation) |

_Measured on a 2-vCPU Linux container. On the live free Render instance, which gets a fraction of one CPU, uncached refreshes take about 260–390 ms server time and cached ones about 2 ms. Details under Performance below._

---

## Contents

1. [Run it locally](#run-it-locally)
2. [Understanding the data](#understanding-the-data)
3. [Architecture](#architecture)
4. [Key decisions and trade-offs](#key-decisions-and-trade-offs)
5. [Metric definitions and assumptions](#metric-definitions-and-assumptions)
6. [Performance](#performance)
7. [Features](#features)
8. [API](#api)
9. [Deployment](#deployment)
10. [Project structure](#project-structure)
11. [What I would do next](#what-i-would-do-next)

---

## Run it locally

**Prerequisites:** Python 3.11+, Node 20+.

```bash
git clone https://github.com/samarthkumble/california-burrito-analytics.git
cd california-burrito-analytics

# 1. Backend
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r backend/requirements.txt
cd backend && uvicorn app.main:app --reload --port 8000
```

```bash
# 2. Frontend (second terminal) - Vite proxies /api to :8000
cd frontend
npm install
npm run dev                          # http://localhost:5173
```

The processed dataset (`data/processed/line_items.parquet`, 3 MB) is committed, so the app runs without the original Excel file.

**Rebuild the dataset from the raw Excel** (optional):

```bash
pip install -r etl/requirements.txt
# put the provided file at data/raw/data.xlsx (gitignored)
python etl/build_dataset.py --input data/raw/data.xlsx --out data/processed
```

**Production-style run** (one process serves the API and the built UI):

```bash
cd frontend && npm run build && cd ../backend
uvicorn app.main:app --port 8000     # http://localhost:8000
# or: docker build -t cb-analytics . && docker run -p 8000:8000 cb-analytics
```

**Tests and benchmark:**

```bash
pip install -r backend/requirements-dev.txt -r etl/requirements.txt
pytest backend/tests -q
python scripts/benchmark.py              # 300K rows
python scripts/benchmark.py --scale 10   # 3M rows
```

---

## Understanding the data

I profiled the file before choosing anything else. What I found shaped several decisions:

| Finding | Consequence |
|---|---|
| 300,000 rows, 10 columns, **no nulls, no duplicate rows** | Validation still runs in the ETL (it guards the next file), but nothing needed repair. |
| 110,478 bills, 1–6 lines each (mean 2.7). Every bill has exactly one outlet, timestamp, order type and settlement | Order-level metrics can be computed safely as `COUNT(DISTINCT bill_no)` over line items. The ETL re-checks this invariant on every run. |
| `Order_Datetime` is stored as **native Excel datetimes**, not the `DD-MM-YYYY` text the brief describes | The ETL handles both. Text is parsed with an explicit day-first format, never guessed, because `03-04-2026` is ambiguous. |
| Exactly **365 days**: 17 Jun 2025 → 16 Jun 2026 | June 2025 and June 2026 are **half months**. A naive monthly chart shows two fake slumps, so partial periods are flagged and drawn hollow. "All time" has no previous period, so no delta is shown rather than a misleading one. |
| **One brand** ("Burger Town") | The brand filter would do nothing. The outlet acts as the "region" dimension. |
| **Dip – BBQ** and **Dip – Mayo** are priced **₹0** (8,611 lines). **591 bills** contain only free dips | Treated as complimentary items: they count as units and orders but add no revenue. They are flagged (`is_complimentary`) and surfaced in the UI rather than silently dropped. |
| Every item has exactly one price all year | No price changes to model; `price × quantity` is line revenue. |
| Settlement depends on channel: Swiggy/Zomato appear **only on Delivery**, Dineout **only on Dine-In/Takeaway**, cash/card everywhere | The "orders by type and settlement" chart shows this structure, and impossible combinations simply return an empty, explained state. |
| Two daily peaks: lunch (12–3pm) and dinner (7–10pm, 36% of orders). Weekday volume is nearly flat | Shown as an hour × weekday heatmap and called out in the insights. |

The ETL writes these checks to [`data/processed/quality_report.json`](data/processed/quality_report.json), and the dashboard footer shows them.

---

## Architecture

```mermaid
flowchart LR
    X[data.xlsx<br/>13 MB, 300K rows] -->|etl/build_dataset.py<br/>validate · type · enrich| P[(line_items.parquet<br/>3 MB, zstd, time-sorted)]
    P -->|loaded once at startup| D[(DuckDB in-memory<br/>ENUM dimensions)]
    D --> Q[queries.py<br/>parameterised SQL]
    Q --> C[LRU cache<br/>key = data version + filters]
    C --> A[FastAPI<br/>/api/dashboard · /api/export · /api/meta]
    A -->|gzip · ETag/304 · Server-Timing| UI[React + Recharts<br/>served by the same process]
```

**Request flow for one filter change:** the UI debounces (120 ms) and aborts any in-flight request. It then sends one `GET /api/dashboard?…`. FastAPI validates the filters against the known dimension values and returns a cached payload, or runs about 10 aggregations on DuckDB. The response is gzipped with an ETag, and the UI swaps it in, holding the previous render at reduced opacity meanwhile.

---

## Key decisions and trade-offs

### 1. Offline ETL to Parquet, not reading the Excel file at runtime

Parsing the xlsx costs **~26 s with openpyxl** (pandas' default) and **~4 s with calamine** (a Rust reader). Even 4 s does not belong on the request path or in a server cold start. The ETL runs once and writes a typed, validated, **3 MB Parquet file** (4× smaller than the xlsx, columnar, dictionary-encoded). Rows are sorted by time so DuckDB's min/max zone maps can skip row groups on date filters.

*Trade-off:* the dataset is a build artifact that must be regenerated when the source changes. For a static assessment dataset that is the right call. With a live source, the ETL would become a scheduled job or an incremental loader into a database (see [next steps](#what-i-would-do-next)).

### 2. DuckDB as the query engine, not PostgreSQL / SQLite / pandas

The workload is **read-only analytics**: every request is filter → group-by → aggregate over most columns. That is the access pattern columnar engines are built for. I benchmarked the real dashboard workload (`scripts/benchmark.py`: 6 filtered aggregations, including `COUNT(DISTINCT bill_no)`):

| Engine | 300K rows: refresh p50 | 3M rows (`--scale 10`): refresh p50 |
|---|---|---|
| SQLite (file, indexed on filter columns) | 516 ms | – (too slow to matter) |
| pandas (in-memory DataFrame) | 36 ms | 190 ms |
| DuckDB, plain VARCHAR columns | 66 ms | 334 ms |
| **DuckDB, ENUM dimensions (what the API uses)** | **33 ms** | **99 ms** |

What I took from it:

- **SQLite is the wrong tool here.** It is a row store, so every aggregation reads every column of every matching row. It was 15× slower even with indexes.
- **At 300K rows, pandas and DuckDB are equally fast.** The size of this dataset does not settle the choice by itself.
- **DuckDB pulls ahead as data grows** (2× faster than pandas at 3M rows). It does that with plain parameterised SQL, which is safer to expose behind an API than DataFrame code built from user input. The same queries would port almost unchanged to Postgres or a warehouse.
- **Converting the six text dimensions to `ENUM`** halved query time: filters and GROUP BYs then compare small integers, not strings. That was the single most effective optimisation.

**Why not PostgreSQL?** It would work, and it is the right choice if the data were written to continuously or shared by several services. For an immutable 3 MB dataset it adds a network hop per query, a second service to provision and pay for, a migration/seed step, and a row-store engine that is slower at this access pattern. With DuckDB embedded, the deployment is **one container with zero external dependencies** that cold-starts in under a second.

*Trade-offs accepted:* each app instance holds its own copy of the data in memory (~16 MB inside DuckDB; ~120 MB process RSS in total, well within a 512 MB free instance), and the data cannot be updated without a redeploy. Both are fine for this scope. With several instances or live data, I would put the same SQL in front of Postgres or MotherDuck.

### 3. One aggregate endpoint per refresh, not one endpoint per chart

`/api/dashboard` returns every widget's data in one ~5 KB gzipped response. One round trip means one loading state and no partial "half the charts updated" renders. It also gives one cache entry per filter combination. The cost is computing widgets the user may have scrolled past, which is a few milliseconds.

### 4. Three layers of caching

1. **Server LRU cache** (512 entries) keyed by `(data version, normalised filters, granularity)`. Filters are normalised first (sorted, de-duplicated; "every outlet selected" becomes "no outlet filter"), so `?outlet=A,B` and `?outlet=B&outlet=A` share an entry. Hits return in under 1 ms, and the `X-Cache: HIT/MISS` header plus a status line in the UI make that visible.
2. **HTTP ETag / 304**: the response depends only on data version + filters, so the browser revalidates and gets an empty 304 for any view it has already seen.
3. **Startup warm-up**: the default (unfiltered) view is computed during boot, so the first visitor after a deploy or a free-tier cold start gets a cached response.

*Why not Redis:* one instance and immutable data make an in-process cache correct and simpler. The data version in the key means a new dataset can never serve stale results.

### 5. One service, one URL

FastAPI serves the built React app as static files, so there is no CORS, a single deploy, and the frontend and API are always on matching versions. `CORS_ORIGINS` is supported if the frontend is ever split out (e.g. UI on Vercel, API on Render).

### 6. Commit the processed Parquet, not the raw Excel

The 3 MB Parquet file is committed so the app builds and deploys reproducibly with no extra download step. The 13 MB xlsx is gitignored, and the ETL rebuilds the Parquet from it in ~4 s.

### 7. Rule-based insights, not an LLM

The "Automated insights" panel is generated by rules over the aggregates already computed for the current filters. Each rule fires only when its signal is meaningful. For example, a period-over-period change under 2% is reported as flat, and an AOV gap is mentioned only above 5%. Every number is computed, so nothing can be hallucinated. It costs nothing per request and needs no API key in a public demo. An LLM could later turn these verified facts into prose without being trusted to produce numbers.

### 8. No authentication

The brief requires a public URL that reviewers can open, and the data is non-personal sales data, so I left auth out rather than add a login reviewers would have to get past. To add it, I would put the service behind an identity-aware proxy or add OAuth middleware to FastAPI. The API is read-only and every input is validated and parameter-bound (tests cover rejection of unknown values and SQL-injection strings).

---

## Metric definitions and assumptions

| Metric | Definition |
|---|---|
| **Revenue** | `Σ price × quantity`. Gross menu value: the data has no tax, discount or refund columns, so none are applied. |
| **Orders** | `COUNT(DISTINCT BillNo)` |
| **AOV** | Revenue ÷ orders |
| **Units per order** | `Σ quantity` ÷ orders |
| **Revenue per day** | Revenue ÷ calendar days in the selected range (not only days with orders) |
| **Line items** | Rows matching the filters (the "total records" KPI) |
| **Previous period** | The same number of days immediately before the selected range, with the same filters. Shown **only if that whole window exists in the data** |

Assumptions:

- **Category and item filters work at line level.** Revenue is the revenue *from the matching items*, and orders are orders *containing at least one* matching item. "Burgers revenue" is therefore burger revenue, not the full value of orders that included a burger.
- **Timestamps are local (IST) wall-clock time** with no timezone conversion. Days, hours and weekdays use the recorded time.
- **₹0 dips are complimentary items**, not data errors. Bills consisting only of free dips are kept as real orders (₹0 value), and the footer says so.
- Date presets ("Last 30 days", …) are relative to the **last day in the data** (16 Jun 2026), not today. Otherwise they would be empty.

---

## Performance

Measured with the production build on a 2-vCPU container (`Server-Timing` header values):

- **Startup:** 0.5–0.9 s to load Parquet into DuckDB, build ENUMs and warm the default view.
- **Uncached refresh** (40 random filter combinations): p50 **43 ms**, p95 **53 ms**. That covers KPIs, a second KPI query for the previous period, the trend, 4 breakdowns, the item table, heatmap, channel matrix and order-size histogram.
- **Cached refresh:** p50 **0.8 ms**.
- **Payload:** ~20 KB JSON, **~4–5 KB gzipped**.
- **Frontend:** ~205 KB gzipped JS. React + Recharts sit in a separate `vendor` chunk so app changes don't invalidate it.
- **Exports stream** in 10K-row chunks. A full 300K-row line-item CSV (32 MB) never sits in memory as one string, and gzip shrinks it on the wire.
- **UI:** 120 ms debounce plus `AbortController`, so rapid clicks produce one request and a slow stale response never overwrites a newer one. The previous render stays visible while loading (no skeleton flash).

---

## Features

- **Filters:** date presets plus a custom range; multi-selects for outlet, category, item (grouped by category, searchable, with an "only" shortcut), order type and settlement; a reset button.
- **Shareable state:** every filter (and the chart granularity) lives in the URL.
- **KPIs:** six tiles with previous-period deltas (arrow + sign + colour, never colour alone).
- **Six charts, five chart types:** revenue/orders/AOV trend (area; day/week/month or auto granularity; partial periods flagged), revenue by outlet and by category (ranked bars with share labels), orders by type × settlement (stacked bars plus a table view), hour × weekday heatmap, and an order-value histogram.
- **Menu table:** sortable, searchable, top 10 / all 45.
- **Export:** CSV of orders, line items or the item summary, using the current filters.
- **Automated insights**, recomputed for every filter change.
- **Responsive** down to 360 px; **dark mode** (follows the OS, toggle persists); keyboard-reachable controls and heatmap cells; a colour-blind-checked categorical palette.

---

## API

| Endpoint | Purpose |
|---|---|
| `GET /api/health` | Status, data version, cache statistics |
| `GET /api/meta` | Filter options, date bounds, totals, data-quality report |
| `GET /api/dashboard` | All dashboard data for a filter set |
| `GET /api/export?level=lines\|orders\|items` | Streaming CSV for a filter set |
| `GET /docs` | Interactive OpenAPI docs (FastAPI) |

Filter parameters (all optional): `start`, `end` (`YYYY-MM-DD`), and `outlet`, `category`, `item`, `order_type`, `settlement`. Each is repeatable or comma-separated. `granularity=auto|day|week|month`. Unknown values return **422** with a message instead of silently matching nothing.

```bash
curl "localhost:8000/api/dashboard?start=2026-01-01&end=2026-03-31&outlet=Koramangala,MG%20Road&order_type=Delivery"
```

---

## Deployment

The app deploys as a single Docker image (multi-stage: Node builds the UI, then a slim Python image runs FastAPI with only `fastapi`, `uvicorn` and `duckdb`; the ETL's pandas stays out).

**Render (used for the live URL):**

1. Push this repo to GitHub.
2. In Render: **New → Blueprint** → select the repo. `render.yaml` defines a free Docker web service with `/api/health` as the health check and auto-deploy on push.
3. Wait for the build (~3–4 min), then open the `onrender.com` URL.

The free plan sleeps after 15 minutes idle. The first request after that takes ~30–60 s while the container starts; after that, the in-app startup is under a second.

The same image runs unchanged on Railway, Fly.io or Azure Container Apps, which all honour `$PORT`.

**CI** (`.github/workflows/ci.yml`): on every push it runs the test suite, builds the frontend, builds the Docker image and smoke-tests the running container.

---

## Project structure

```
├── etl/
│   └── build_dataset.py      # xlsx -> validated, enriched Parquet + quality report
├── data/
│   ├── raw/                  # source Excel goes here (gitignored)
│   └── processed/            # line_items.parquet, quality_report.json (committed)
├── backend/
│   ├── app/
│   │   ├── main.py           # FastAPI app: routes, ETag, gzip, static UI
│   │   ├── db.py             # DuckDB load (ENUM dimensions), data version
│   │   ├── filters.py        # filter parsing, validation, parameterised WHERE
│   │   ├── queries.py        # dashboard aggregations
│   │   ├── cache.py          # hit-aware thread-safe LRU
│   │   └── insights.py       # rule-based insights
│   └── tests/                # API reconciliation + ETL edge cases
├── frontend/
│   └── src/                  # React app (components/, lib/)
├── scripts/benchmark.py      # pandas vs SQLite vs DuckDB on the real workload
├── docs/                     # benchmark output, screenshot
├── Dockerfile · render.yaml · .github/workflows/ci.yml
```

---

## What I would do next

- **Live data:** turn the ETL into an incremental loader (append new bills by `BillNo` watermark) into Postgres or MotherDuck, and keep the same SQL.
- **Pre-aggregated rollups** (daily × outlet × category × type × settlement) if data reached tens of millions of rows. The current queries would read the rollup instead of raw lines.
- **Basket analysis:** item affinity ("orders with X also contain Y") for combo design. Line-level data with `BillNo` supports it directly.
- **LLM narrative** over the verified insight facts, with the numbers checked against the computed aggregates before display.
- **Auth** via an identity-aware proxy if the dashboard holds anything non-public.

---

_Built with AI coding assistance, which the brief allowed. The decisions, benchmarks and data checks above were made and verified while building it._
