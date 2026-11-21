"""Shared FastAPI dependencies of the web layer."""

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy.orm import Session

from radar_equipo.domain.records import Clock
from radar_equipo.models import utc_now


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
