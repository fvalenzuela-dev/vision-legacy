"""Entry point that serves the application on the loopback interface only."""

import uvicorn

from radar_equipo.app import create_app
from radar_equipo.config import load_settings
from radar_equipo.db import upgrade_to_head

LOOPBACK_HOST = "127.0.0.1"


def run() -> None:
    """Migrate the database, then serve the application on ``127.0.0.1``."""
    settings = load_settings()
    upgrade_to_head(settings.db_path)
    uvicorn.run(create_app(port=settings.port), host=LOOPBACK_HOST, port=settings.port)
