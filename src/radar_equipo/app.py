"""FastAPI application factory for Radar Equipo."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session, sessionmaker

from radar_equipo.config import DEFAULT_PORT, Settings
from radar_equipo.jira.client import JiraClient
from radar_equipo.security import HostOriginMiddleware
from radar_equipo.web import (
    navigation,
    routes_dashboard,
    routes_history,
    routes_incidents,
    routes_records,
    routes_settings,
    routes_stats,
    routes_theme,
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
        port: Port the application listens on; the Host and Origin checks use it, together
            with ``settings.allowed_hosts``.
        session_factory: Factory of database sessions for the screens; when ``None`` only
            ``GET /health`` and the static files are served.
        settings: Application settings; without them Jira counts as not configured.
        jira_client: Jira client; tests inject one over ``httpx.MockTransport``. When omitted and
            Jira is configured, a real client is built from ``settings``.

    Returns:
        The configured application with ``GET /health``, the static files and, when a
        session factory is given, the settings, record, incidents and statistics screens,
        behind the Host/Origin middleware. Startup makes no request to Jira.
    """
    active_settings = settings or Settings(_env_file=None)  # type: ignore[call-arg]
    if jira_client is None and active_settings.jira_configured:
        jira_client = JiraClient(active_settings)

    app = FastAPI(title="Radar Equipo")
    app.state.settings = active_settings
    app.state.jira_client = jira_client
    app.add_middleware(HostOriginMiddleware, port=port, allowed_hosts=active_settings.allowed_hosts)
    for templates in (routes_settings.templates, routes_records.templates):
        navigation.install(templates.env)
        routes_theme.install(templates.env)
    app.mount(STATIC_URL, StaticFiles(directory=STATIC_DIR), name=STATIC_NAME)
    app.include_router(routes_theme.router)
    if session_factory is not None:
        app.state.session_factory = session_factory
        app.include_router(routes_settings.router)
        app.include_router(routes_records.router)
        app.include_router(routes_stats.router)
        app.include_router(routes_dashboard.router)
        app.include_router(routes_incidents.router)
        app.include_router(routes_history.router)

    @app.get("/health")
    def health() -> dict[str, str]:
        """Report that the application is running."""
        return {"status": HEALTH_OK_STATUS}

    return app
