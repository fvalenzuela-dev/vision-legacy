"""Classification of the Jira failures of a write, shared by every action that writes to Jira.

Pure functions that do not import the incident service, so any module can use them.
"""

from enum import StrEnum

from radar_equipo.jira.client import (
    JiraAuthError,
    JiraError,
    JiraForbiddenError,
    JiraNotFoundError,
    JiraQueryError,
)


class WriteErrorKind(StrEnum):
    """How a Jira write failed, shared by every action that writes to Jira."""

    FORBIDDEN = "forbidden"
    AUTH = "auth"
    NOT_FOUND = "not_found"
    REJECTED = "rejected"
    UNAVAILABLE = "unavailable"


WRITE_ERROR_KINDS: tuple[tuple[type[JiraError], WriteErrorKind], ...] = (
    (JiraForbiddenError, WriteErrorKind.FORBIDDEN),
    (JiraAuthError, WriteErrorKind.AUTH),
    (JiraNotFoundError, WriteErrorKind.NOT_FOUND),
    (JiraQueryError, WriteErrorKind.REJECTED),
)


def jira_write_error_kind(error: JiraError) -> WriteErrorKind:
    """Classify a Jira failure of a write.

    A rejected update (``400``) is its own kind, never the "query" kind of the reads; the order
    of ``WRITE_ERROR_KINDS`` matters because a ``403`` is also an auth error.
    """
    for error_type, kind in WRITE_ERROR_KINDS:
        if isinstance(error, error_type):
            return kind
    return WriteErrorKind.UNAVAILABLE


def jira_write_error_details(error: JiraError) -> str | None:
    """Return Jira's own explanation of a rejected write; ``None`` for any other failure."""
    return error.details if isinstance(error, JiraQueryError) else None
