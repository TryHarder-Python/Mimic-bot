FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.1 /uv /uvx /bin/
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Dependencies first, so code changes don't reinstall them
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY README.md ./
COPY src ./src
COPY data_templates ./data_templates
RUN uv sync --frozen --no-dev

# data/ (SQLite DB, profile, facts, model cache) is mounted as a volume, see docker-compose.yml
CMD ["uv", "run", "--no-sync", "mimicbot"]
