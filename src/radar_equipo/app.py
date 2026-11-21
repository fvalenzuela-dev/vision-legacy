"""FastAPI application factory for Radar Equipo."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session, sessionmaker

from radar_equipo.config import DEFAULT_PORT
from radar_equipo.security import HostOriginMiddleware
from radar_equipo.web import routes_records, routes_settings, routes_stats

HEALTH_OK_STATUS = "ok"
STATIC_DIR = Path(__file__).parent / "web" / "static"
STATIC_URL = "/static"
STATIC_NAME = "static"


def create_app(
    port: int = DEFAULT_PORT, session_factory: sessionmaker[Session] | None = None
) -> FastAPI:
    """Build the FastAPI application.

    Args:
        port: Port the application listens on; the Host and Origin checks use it.
        session_factory: Factory of database sessions for the screens; when ``None`` only
            ``GET /health`` and the static files are served.

    Returns:
        The configured application with ``GET /health``, the static files and, when a
        session factory is given, the settings, record and statistics screens, behind the
        Host/Origin middleware.
    """
    app = FastAPI(title="Radar Equipo")
    app.add_middleware(HostOriginMiddleware, port=port)
    app.mount(STATIC_URL, StaticFiles(directory=STATIC_DIR), name=STATIC_NAME)
    if session_factory is not None:
        app.state.session_factory = session_factory
        app.include_router(routes_settings.router)
        app.include_router(routes_records.router)
        app.include_router(routes_stats.router)

    @app.get("/health")
    def health() -> dict[str, str]:
        """Report that the application is running."""
        return {"status": HEALTH_OK_STATUS}

    return app
