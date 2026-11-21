"""State of the Jira connection: whether it is configured and whether the base JQL is valid."""

from enum import StrEnum

from pydantic import BaseModel

from radar_equipo.config import Settings
from radar_equipo.jira.client import JiraClient, JiraError, JiraQueryError
from radar_equipo.jira.incidents import IncidentErrorKind, classify_error, failure_message
from radar_equipo.web import ui_messages

ERROR_SEPARATOR = "; "


class ConnectionState(StrEnum):
    """Outcome of checking the Jira connection."""

    NOT_CONFIGURED = "not_configured"
    UNCHECKED = "unchecked"
    VALID = "valid"
    INVALID_JQL = "invalid_jql"
    ERROR = "error"


class JiraConnection(BaseModel):
    """Connection state with the Spanish text of the problem, if any."""

    state: ConnectionState
    detail: str | None = None


def initial_connection(settings: Settings) -> JiraConnection:
    """Return the state before any check: not configured, or configured but unchecked."""
    state = (
        ConnectionState.UNCHECKED if settings.jira_configured else ConnectionState.NOT_CONFIGURED
    )
    return JiraConnection(state=state)


def error_text(kind: IncidentErrorKind, message: str | None) -> str:
    """Return the Spanish text shown for a Jira failure.

    Args:
        kind: Kind of failure.
        message: Message of the failure; for query errors it holds only Jira's explanations.

    Returns:
        A text safe to show: it never includes credentials.
    """
    if kind is IncidentErrorKind.AUTH:
        return ui_messages.JIRA_AUTH_TEXT
    if kind is IncidentErrorKind.QUERY:
        details = message or ui_messages.JIRA_QUERY_UNKNOWN_TEXT
        return ui_messages.JIRA_STATE_INVALID_JQL.format(details=details)
    return ui_messages.JIRA_UNAVAILABLE_TEXT


def check_connection(settings: Settings, client: JiraClient | None) -> JiraConnection:
    """Validate the base JQL with Jira; never raises on Jira failures.

    Args:
        settings: Application settings.
        client: Jira client; ``None`` when Jira is not configured.

    Returns:
        The state of the connection.
    """
    base_jql = settings.jira_jql
    if client is None or base_jql is None:
        return JiraConnection(state=ConnectionState.NOT_CONFIGURED)
    try:
        validation = client.validate_jql(base_jql)
    except JiraQueryError as error:
        details = error.details or ui_messages.JIRA_QUERY_UNKNOWN_TEXT
        return JiraConnection(state=ConnectionState.INVALID_JQL, detail=details)
    except JiraError as error:
        detail = error_text(classify_error(error), failure_message(error))
        return JiraConnection(state=ConnectionState.ERROR, detail=detail)
    if validation.valid:
        return JiraConnection(state=ConnectionState.VALID)
    details = ERROR_SEPARATOR.join(validation.errors)
    return JiraConnection(state=ConnectionState.INVALID_JQL, detail=details)
