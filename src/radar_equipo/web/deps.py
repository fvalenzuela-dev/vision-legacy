"""Shared FastAPI dependencies of the web layer."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from radar_equipo.config import Settings
from radar_equipo.domain.records import Clock
from radar_equipo.jira.client import JiraClient
from radar_equipo.jira.incidents import IncidentService
from radar_equipo.models import utc_now

HTMX_REQUEST_HEADER = "HX-Request"


def get_session(request: Request) -> Iterator[Session]:
    """Yield a database session from the factory stored in the application state.

    Args:
        request: Current request; gives access to the application.

    Yields:
        A session that is closed when the request ends.
    """
    with request.app.state.session_factory() as session:
        yield session


def get_clock() -> Clock:
    """Return the clock of the application (naive UTC); tests override it with a fixed one."""
    return utc_now


def get_settings(request: Request) -> Settings:
    """Return the settings stored in the application state."""
    settings: Settings = request.app.state.settings
    return settings


def get_jira_client(request: Request) -> JiraClient | None:
    """Return the Jira client stored in the application state, ``None`` if Jira is not set up."""
    client: JiraClient | None = request.app.state.jira_client
    return client


def get_incident_service(
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    client: Annotated[JiraClient | None, Depends(get_jira_client)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> IncidentService:
    """Build the incident service of the request from the shared settings and client."""
    return IncidentService(session, settings, client, clock)


ClockDep = Annotated[Clock, Depends(get_clock)]
