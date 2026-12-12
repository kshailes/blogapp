# ---------- stage 1: builder (has uv + the corporate CA, installs deps) ----------
FROM python:3.12-slim AS builder

# Optional extra CA certs (e.g. a corporate proxy). certs/ may contain only .gitkeep.
COPY certs/ /usr/local/share/ca-certificates/
RUN update-ca-certificates

COPY --from=ghcr.io/astral-sh/uv:0.13.14 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --system-certs

# ---------- stage 2: runtime (only Python + the venv + our code) ----------
FROM python:3.12-slim AS runtime

RUN useradd --system --uid 10001 --no-create-home app

WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

USER app

EXPOSE 8000
CMD ["fastapi", "run", "app/main.py", "--host", "0.0.0.0", "--port", "8000"]