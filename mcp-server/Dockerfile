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

RUN groupadd --system --gid 1000 app \
    && useradd --system --uid 1000 --gid app --home /app --shell /sbin/nologin app

WORKDIR /app
COPY --from=build --chown=app:app /app /app
USER app

EXPOSE 8000

# Access logs are off: the audit line per tool call is the record, and an
# access line adds nothing but noise.
CMD ["uvicorn", "productivity_system_mcp.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
