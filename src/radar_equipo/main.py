"""Entry point that serves the application on the loopback interface only."""

import uvicorn

from radar_equipo.app import create_app
from radar_equipo.config import load_settings

LOOPBACK_HOST = "127.0.0.1"


def run() -> None:
    """Load the settings and serve the application on ``127.0.0.1``."""
    settings = load_settings()
    uvicorn.run(create_app(port=settings.port), host=LOOPBACK_HOST, port=settings.port)
