"""Spanish texts shown for Jira failures."""

from radar_equipo.jira.incidents import IncidentErrorKind
from radar_equipo.web import ui_messages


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
