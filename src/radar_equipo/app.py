"""FastAPI application factory for Radar Equipo."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session, sessionmaker

from radar_equipo.config import DEFAULT_PORT, Settings
from radar_equipo.jira.client import JiraClient
from radar_equipo.jira.connection import check_connection, initial_connection
from radar_equipo.security import HostOriginMiddleware
from radar_equipo.web import (
    navigation,
    routes_incidents,
    routes_records,
    routes_settings,
    routes_stats,
)

HEALTH_OK_STATUS = "ok"
STATIC_DIR = Path(__file__).parent / "web" / "static"
STATIC_URL = "/static"
STATIC_NAME = "static"


def create_app(
    port: int = DEFAULT_PORT,
    session_factory: sessionmaker[Session] | None = None,
    settings: Settings | None = None,
    jira_client: JiraClient | None = None,
) -> FastAPI:
    """Build the FastAPI application.

    Args:
        port: Port the application listens on; the Host and Origin checks use it.
        session_factory: Factory of database sessions for the screens; when ``None`` only
            ``GET /health`` and the static files are served.
        settings: Application settings; without them Jira counts as not configured.
        jira_client: Jira client; tests inject one over ``httpx.MockTransport``. When omitted and
            Jira is configured, a real client is built from ``settings``.

    Returns:
        The configured application with ``GET /health``, the static files and, when a
        session factory is given, the settings, record, incidents and statistics screens,
        behind the Host/Origin middleware. On startup, if Jira is configured, the base JQL is
        validated; a failure is shown in Settings and never stops the application.
    """
    active_settings = settings or Settings(_env_file=None)  # type: ignore[call-arg]
    if jira_client is None and active_settings.jira_configured:
        jira_client = JiraClient(active_settings)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        """Validate the base JQL once at startup when Jira is configured."""
        if jira_client is not None:
            application.state.jira_connection = await run_in_threadpool(
                check_connection, active_settings, jira_client
            )
        yield

    app = FastAPI(title="Radar Equipo", lifespan=lifespan)
    app.state.settings = active_settings
    app.state.jira_client = jira_client
    app.state.jira_connection = initial_connection(active_settings)
    app.add_middleware(HostOriginMiddleware, port=port)
    for templates in (routes_settings.templates, routes_records.templates):
        navigation.install(templates.env)
    app.mount(STATIC_URL, StaticFiles(directory=STATIC_DIR), name=STATIC_NAME)
    if session_factory is not None:
        app.state.session_factory = session_factory
        app.include_router(routes_settings.router)
        app.include_router(routes_records.router)
        app.include_router(routes_stats.router)
        app.include_router(routes_incidents.router)

    @app.get("/health")
    def health() -> dict[str, str]:
        """Report that the application is running."""
        return {"status": HEALTH_OK_STATUS}

    return app
