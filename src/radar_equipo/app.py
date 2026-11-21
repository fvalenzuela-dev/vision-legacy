"""FastAPI application factory for Radar Equipo."""

from fastapi import FastAPI

from radar_equipo.config import DEFAULT_PORT
from radar_equipo.security import HostOriginMiddleware

HEALTH_OK_STATUS = "ok"


def create_app(port: int = DEFAULT_PORT) -> FastAPI:
    """Build the FastAPI application.

    Args:
        port: Port the application listens on; the Host and Origin checks use it.

    Returns:
        The configured application with the ``GET /health`` route, behind the
        Host/Origin middleware.
    """
    app = FastAPI(title="Radar Equipo")
    app.add_middleware(HostOriginMiddleware, port=port)

    @app.get("/health")
    def health() -> dict[str, str]:
        """Report that the application is running."""
        return {"status": HEALTH_OK_STATUS}

    return app
