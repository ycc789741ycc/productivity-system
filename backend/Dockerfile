# syntax=docker/dockerfile:1.7

# --- Builder: install dependencies into a virtualenv ---------------------
FROM python:3.13-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.5.20 /uv /usr/local/bin/uv

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never

RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc libffi-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project --no-dev

COPY src ./src
COPY alembic ./alembic
COPY alembic.ini ./

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

# --- Runtime: minimal image with the prebuilt venv -----------------------
FROM python:3.13-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/app/.venv/bin:$PATH"

# argon2-cffi runtime needs libffi.so; install only the runtime package.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libffi8 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 1000 app \
    && useradd  --system --uid 1000 --gid app --home /app --shell /sbin/nologin app

WORKDIR /app
COPY --from=builder --chown=app:app /app /app
USER app

EXPOSE 8000

# Migrations are run once by the `migrator` compose service before this
# container starts (see docker-compose.yml), so replicas never race on them.
# Keep the CMD focused on serving.
CMD ["uvicorn", "productivity_system.main:app", "--host", "0.0.0.0", "--port", "8000"]
