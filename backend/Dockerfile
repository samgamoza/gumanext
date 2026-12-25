# GumaNext API image. Build from the repository root (the image bundles /templates):
#   docker build -f backend/Dockerfile -t gumanext/api:dev .
# Worker image with headless Chromium for draft preview images (PREVIEW_CAPTURE_BACKEND=playwright):
#   docker build -f backend/Dockerfile --build-arg WITH_PREVIEWS=true -t gumanext/worker:dev .
ARG WITH_PREVIEWS=false

FROM python:3.12-slim AS builder
ARG WITH_PREVIEWS
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
COPY backend/requirements/ requirements/
RUN python -m venv /opt/venv && /opt/venv/bin/pip install -r requirements/prod.txt \
    && if [ "$WITH_PREVIEWS" = "true" ]; then /opt/venv/bin/pip install -r requirements/preview.txt; fi

FROM python:3.12-slim AS runtime
ARG WITH_PREVIEWS
ENV PYTHONDONTWRITEBYTECODE=1 \
    PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    TEMPLATES_DIR=/srv/templates \
    GENERATED_SITES_DIR=/srv/generated-sites \
    LOG_JSON=true \
    WEB_CONCURRENCY=4
RUN groupadd --system --gid 10001 gumanext && useradd --system --uid 10001 --gid gumanext --home /app gumanext \
    && mkdir -p /srv/generated-sites && chown gumanext:gumanext /srv/generated-sites
COPY --from=builder /opt/venv /opt/venv
RUN if [ "$WITH_PREVIEWS" = "true" ]; then apt-get update && apt-get install -y --no-install-recommends libatomic1 \
    && /opt/venv/bin/playwright install --with-deps chromium-headless-shell \
    && rm -rf /var/lib/apt/lists/*; fi
# DuckDB's httpfs extension (Overture Maps discovery), installed now so the running container needs no write access.
ENV DUCKDB_EXTENSION_DIR=/srv/duckdb-extensions
RUN python -c "import duckdb; duckdb.connect(config={'extension_directory': '/srv/duckdb-extensions'}).execute('INSTALL httpfs')"
WORKDIR /app
COPY --chown=gumanext:gumanext backend/ /app/
COPY --chown=gumanext:gumanext templates/ /srv/templates/
USER gumanext
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz').status == 200 else 1)"
CMD ["gunicorn", "app.main:app", "-k", "uvicorn.workers.UvicornWorker", "-b", "0.0.0.0:8000", "--access-logfile", "-", "--graceful-timeout", "30"]
