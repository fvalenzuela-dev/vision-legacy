"""FastAPI application factory for Radar Equipo."""

from fastapi import FastAPI

HEALTH_OK_STATUS = "ok"


def create_app() -> FastAPI:
    """Build the FastAPI application.

    Returns:
        The configured application with the ``GET /health`` route.
    """
    app = FastAPI(title="Radar Equipo")

    @app.get("/health")
    def health() -> dict[str, str]:
        """Report that the application is running."""
        return {"status": HEALTH_OK_STATUS}

    return app
