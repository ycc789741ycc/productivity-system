# syntax=docker/dockerfile:1.7
#
# The MCP server ChatGPT reaches through OpenAI's Secure MCP Tunnel (ADR 0004).
# Same stage layout as backend/Dockerfile (ADR 0001): a machine's compose file
# picks the stage, `local` runs `dev`, every deployed machine `prod`.
#
#   deps   toolchain and lockfile
#   dev    every dependency; the source is bind-mounted at /app/src by
#          deploy/local/ and uvicorn --reload picks up a save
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

CMD ["uvicorn", "productivity_system_mcp.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--reload", "--reload-dir", "/app/src"]

# --- test --------------------------------------------------------------------
# Every dependency with the source and tests baked in: what `make test-*`,
# `lint` and `typecheck` run, with nothing mounted (ADR 0016).
FROM deps AS test

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project

COPY src ./src
COPY tests ./tests

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen

ENV PATH="/app/.venv/bin:$PATH"

# --- build -------------------------------------------------------------------
FROM deps AS build

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project --no-dev

COPY src ./src

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

# --- prod --------------------------------------------------------------------
FROM python:3.13-slim AS prod

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/app/.venv/bin:$PATH"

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
    && apt-get install -y --no-install-recommends --only-upgrade \
         openssl libssl3t64 openssl-provider-legacy libzstd1 \
    && rm -rf /var/lib/apt/lists/* \
    && rm -rf /usr/local/bin/pip* /usr/local/lib/python3.13/site-packages/pip \
              /usr/local/lib/python3.13/site-packages/pip-*.dist-info \
    && groupadd --system --gid 1000 app \
    && useradd --system --uid 1000 --gid app --home /app --shell /sbin/nologin app

WORKDIR /app
COPY --from=build --chown=app:app /app /app
USER app

EXPOSE 8000

# Access logs are off: the audit line per tool call is the record, and an
# access line adds nothing but noise.
CMD ["uvicorn", "productivity_system_mcp.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
