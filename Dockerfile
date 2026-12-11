# syntax=docker/dockerfile:1

# ---- Stage 1: dependencies --------------------------------------------------
FROM python:3.13-slim-trixie AS builder

COPY --from=ghcr.io/astral-sh/uv:0.11.2 /uv /uvx /bin/

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

COPY pyproject.toml uv.lock ./

# Production image: no dev dependencies. CI passes "--no-dev --group test".
ARG UV_SYNC_ARGS="--no-dev"
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project ${UV_SYNC_ARGS}

# ---- Stage 2: runtime ---------------------------------------------------------
FROM python:3.13-slim-trixie

ARG VERSION=0.3.0
LABEL org.opencontainers.image.title="fastapi-backend-template" \
      org.opencontainers.image.description="Enterprise FastAPI backend template" \
      org.opencontainers.image.source="https://github.com/mobitrendz/fastapi-backend-template" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.version="${VERSION}"

# Upgrade base packages so Debian security fixes land without waiting for a
# new python:3.12-slim tag (the Trivy job fails on fixable HIGH/CRITICAL CVEs).
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends curl libpq5 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --home-dir /app --shell /usr/sbin/nologin app

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    # Uvicorn reads these. Only trust X-Forwarded-* from the reverse proxy.
    FORWARDED_ALLOW_IPS="127.0.0.1" \
    WEB_CONCURRENCY=2

COPY --from=builder --chown=app:app /app/.venv /app/.venv
COPY --chown=app:app app/ ./app/
COPY --chown=app:app alembic/ ./alembic/
COPY --chown=app:app scripts/ ./scripts/
COPY --chown=app:app alembic.ini ./
RUN chmod +x /app/scripts/*.sh

USER app
EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=15s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/health/live || exit 1

# Migrations are NOT run here: they run once per deploy in the `prestart` job
# (scripts/prestart.sh), so scaling to N replicas never races on schema changes.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--no-server-header"]
