# ---- 1. build the React app ------------------------------------------------
FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- 2. runtime: FastAPI + DuckDB serving API and static files -------------
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

# Only runtime deps: the ETL's pandas/openpyxl stay out of the image.
COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt

COPY backend/app backend/app
COPY data/processed data/processed
COPY --from=web /web/dist frontend/dist

RUN useradd --create-home appuser
USER appuser

WORKDIR /app/backend
EXPOSE 8000
# Render/Railway/Fly inject $PORT. One worker: the dataset lives in process
# memory (~16 MB in DuckDB) and DuckDB already parallelises each query internally.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
