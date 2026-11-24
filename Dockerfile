# Radar Equipo in a container, reachable from the local network through the published port.
FROM python:3.15-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PATH="/app/.venv/bin:$PATH" \
    RADAR_HOST=0.0.0.0 \
    RADAR_DB_PATH=/data/radar.db

WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

# The app finds its migrations through pyproject.toml at the project root (db.ALEMBIC_TOML_FILE),
# so the project is installed in place, with migrations/ next to it.
COPY src ./src
COPY migrations ./migrations
RUN uv sync --frozen --no-dev

RUN useradd --create-home --uid 1000 radar && mkdir -p /data && chown radar:radar /data
USER radar

VOLUME ["/data"]

CMD ["radar-equipo"]
