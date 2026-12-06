# syntax=docker/dockerfile:1.7
#
# One Dockerfile, one stage per use (ADR 0001). A machine's compose file picks
# the stage with `build.target`: `local` runs `dev`, every deployed machine
# runs `prod`.
#
#   deps   toolchain and lockfile, shared by both
#   dev    every dependency, dev ones included; the source is bind-mounted at
#          /app/src by deploy/local/ and found through PYTHONPATH, so uvicorn
#          --reload picks up a save without a rebuild
#   test   every dependency with the source and tests baked in, for make's
#          test targets and gates (ADR 0016)
#   build  production dependencies and the project, baked in
#   prod   a slim runtime with build's virtualenv, run as a non-root user

# --- deps --------------------------------------------------------------------
FROM python:3.13-slim AS deps

COPY --from=ghcr.io/astral-sh/uv:0.5.20 /uv /usr/local/bin/uv

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never

RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc libffi-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml uv.lock ./

# --- dev ---------------------------------------------------------------------
FROM deps AS dev

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH="/app/src"

EXPOSE 8000

# Migrations run in the one-off `migrate` service before this container
# starts (deploy/compose.app.base.yaml). Keep the CMD focused on serving.
CMD ["uvicorn", "productivity_system.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload", "--reload-dir", "/app/src"]

# --- test --------------------------------------------------------------------
# Every dependency, dev ones included, with the source, migrations and tests
# baked in: what `make test-*`, `lint` and `typecheck` run, with nothing
# mounted, so they check the code as built rather than the working tree as it
# happens to be (ADR 0016).
FROM deps AS test

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project

COPY src ./src
COPY alembic ./alembic
COPY alembic.ini ./
COPY tests ./tests

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen

ENV PATH="/app/.venv/bin:$PATH"

# --- build -------------------------------------------------------------------
FROM deps AS build

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project --no-dev

COPY src ./src
COPY alembic ./alembic
COPY alembic.ini ./

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

# --- prod --------------------------------------------------------------------
FROM python:3.13-slim AS prod

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/app/.venv/bin:$PATH"

# argon2-cffi runtime needs libffi.so; install only the runtime package.
#
# Packages the base ships carry HIGH CVEs whose fixes Debian has released;
# they are upgraded here until a python:3.13-slim build ships them, then each
# goes, and `make scan` shows it is safe to drop (docs/decisions/0015):
#   openssl, libssl3t64, openssl-provider-legacy 3.5.9   CVE-2026-107494
#   libzstd1 1.5.7+dfsg-1                                CVE-2026-124851
# Named, not pinned: Debian keeps only the newest security build, so a pin
# stops resolving when the next one lands.
#
# pip goes: the app runs from the venv the build stage made, and pip's own
# vendored urllib3 and msgpack carry HIGH CVEs nothing here ever runs.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libffi8 \
    && apt-get install -y --no-install-recommends --only-upgrade \
         openssl libssl3t64 openssl-provider-legacy libzstd1 \
    && rm -rf /var/lib/apt/lists/* \
    && rm -rf /usr/local/bin/pip* /usr/local/lib/python3.13/site-packages/pip \
              /usr/local/lib/python3.13/site-packages/pip-*.dist-info \
    && groupadd --system --gid 1000 app \
    && useradd  --system --uid 1000 --gid app --home /app --shell /sbin/nologin app

WORKDIR /app
COPY --from=build --chown=app:app /app /app
USER app

EXPOSE 8000

# Migrations run in the one-off `migrate` service before this container
# starts (deploy/compose.app.base.yaml), so replicas never race on them.
CMD ["uvicorn", "productivity_system.main:app", "--host", "0.0.0.0", "--port", "8000"]
