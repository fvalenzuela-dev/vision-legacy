"""Entry point that serves the application on the configured address (loopback by default)."""

import uvicorn

from radar_equipo.app import create_app
from radar_equipo.config import load_settings
from radar_equipo.db import create_engine_for, create_session_factory, upgrade_to_head


def run() -> None:
    """Migrate the database, then serve the application on ``RADAR_HOST`` (``127.0.0.1``)."""
    settings = load_settings()
    upgrade_to_head(settings.db_path)
    session_factory = create_session_factory(create_engine_for(settings.db_path))
    app = create_app(port=settings.port, session_factory=session_factory, settings=settings)
    uvicorn.run(app, host=settings.host, port=settings.port)
