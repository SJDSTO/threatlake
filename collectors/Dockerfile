# Bauen aus dem Repo-Wurzelordner:  docker build -f collectors/Dockerfile -t threatlake-collectors .
FROM python:3.13-slim AS build
RUN pip install --no-cache-dir uv==0.11.32
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY collectors/pyproject.toml collectors/uv.lock collectors/README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY collectors/src ./src
RUN uv sync --frozen --no-dev --no-editable

FROM python:3.13-slim
RUN useradd --uid 10001 --create-home app
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
# SQL für Silver/Gold und die OpenSearch-Mappings gehören zum Job
COPY lake/sql /app/lake/sql
COPY search/mappings /app/search/mappings
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
USER 10001
ENTRYPOINT ["threatlake"]
