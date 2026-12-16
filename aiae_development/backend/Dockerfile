FROM ghcr.io/astral-sh/uv:0.12.9@sha256:8b940d3a9d65bed080436972241af2e21c84b5e8c9193f7014ed71479ee795ff AS uv
FROM docker:29.7.2-cli@sha256:3f4743208d2338c934d7b8bcfbe1bb54c0b2355c510ad5e0f31c0c4a54bd704e AS docker-cli
FROM python:3.14.7-slim-bookworm@sha256:82bc3c539b8813ada9d68c63b40158fa002f7f33de9bf3312a3dfdc0620dff56 AS dependencies
WORKDIR /app
COPY --from=uv /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./
RUN UV_LINK_MODE=copy uv sync --locked --no-dev --no-install-project --python /usr/local/bin/python3

FROM python:3.14.7-slim-bookworm@sha256:82bc3c539b8813ada9d68c63b40158fa002f7f33de9bf3312a3dfdc0620dff56 AS base
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENVIRONMENT=production
WORKDIR /app
COPY --from=dependencies /app/.venv/ ./.venv/
COPY __init__.py fastapi_application.py alembic.ini ./
COPY alembic/ ./alembic/
COPY config/ ./config/
COPY core/ ./core/
COPY model/ ./model/
COPY utils/ ./utils/
RUN mkdir .data && chown 10001:10001 .data
USER 10001:10001

FROM base AS operations
COPY scripts/__init__.py scripts/seed_source_categories.py scripts/set_password.py scripts/setup_checkpointer.py ./scripts/
CMD ["alembic", "upgrade", "head"]

FROM base AS runtime
USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*
COPY --from=docker-cli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker-cli /usr/local/libexec/docker/cli-plugins/docker-buildx /usr/local/libexec/docker/cli-plugins/docker-buildx
COPY dockerfiles/ ./dockerfiles/
USER 10001:10001

FROM runtime AS worker
COPY scripts/__init__.py scripts/run_agent_worker.py ./scripts/
CMD ["python", "-m", "scripts.run_agent_worker"]

FROM runtime AS api
EXPOSE 8000
CMD ["uvicorn", "fastapi_application:application", "--host", "0.0.0.0", "--port", "8000", "--timeout-graceful-shutdown", "5"]
