# syntax=docker/dockerfile:1

FROM python:3.12-slim-trixie AS builder

COPY --from=ghcr.io/astral-sh/uv:0.7 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY alembic.ini ./
COPY alembic/ ./alembic/
COPY setrem_estagio_canis/ ./setrem_estagio_canis/
RUN uv sync --frozen --no-dev --no-editable


FROM python:3.12-slim-trixie AS runtime

RUN apt-get update && apt-get install --no-install-recommends -y \
        ca-certificates \
        curl \
        postgresql-client \
        rclone && \
    apt-get clean && rm -rf /var/lib/apt/lists/* && \
    groupadd --gid 1000 laika && \
    useradd --uid 1000 --gid 1000 --create-home --shell /bin/bash laika

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

COPY --from=builder --chown=laika:laika /app/.venv /app/.venv
COPY --from=builder --chown=laika:laika /app/alembic.ini /app/alembic.ini
COPY --from=builder --chown=laika:laika /app/alembic /app/alembic
COPY --from=builder --chown=laika:laika /app/setrem_estagio_canis /app/setrem_estagio_canis

RUN mkdir -p /tmp/uploads/laika /backups && \
    chown -R laika:laika /tmp/uploads/laika /backups

USER laika

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/health || exit 1

CMD ["uvicorn", "setrem_estagio_canis.main:app", "--host", "0.0.0.0", "--port", "8000"]
