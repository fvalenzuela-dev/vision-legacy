"""Entry point that serves the application on the loopback interface only."""

import uvicorn

from radar_equipo.app import create_app
from radar_equipo.config import load_settings
from radar_equipo.db import create_engine_for, create_session_factory, upgrade_to_head

LOOPBACK_HOST = "127.0.0.1"


def run() -> None:
    """Migrate the database, then serve the application on ``127.0.0.1``."""
    settings = load_settings()
    upgrade_to_head(settings.db_path)
    session_factory = create_session_factory(create_engine_for(settings.db_path))
    app = create_app(port=settings.port, session_factory=session_factory, settings=settings)
    uvicorn.run(app, host=LOOPBACK_HOST, port=settings.port)
