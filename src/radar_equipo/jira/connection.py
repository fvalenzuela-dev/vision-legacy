"""Spanish texts shown for Jira failures."""

from radar_equipo.jira.incidents import (
    ActionStep,
    IncidentErrorKind,
    PriorityErrorKind,
    PriorityOutcome,
    TicketActionErrorKind,
    TicketActionOutcome,
)
from radar_equipo.jira.ticket_actions import TARGET_STATUS_NAMES, TicketAction
from radar_equipo.jira.ticket_comments import CommentErrorKind, CommentOutcome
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


PRIORITY_ERROR_TEXTS = {
    PriorityErrorKind.NOT_CONFIGURED: ui_messages.PRIORITY_NOT_AVAILABLE_TEXT,
    PriorityErrorKind.NOT_IN_VIEW: ui_messages.PRIORITY_TICKET_NOT_IN_VIEW_TEXT,
    PriorityErrorKind.AUTH: ui_messages.JIRA_AUTH_TEXT,
    PriorityErrorKind.FORBIDDEN: ui_messages.PRIORITY_FORBIDDEN_TEXT,
    PriorityErrorKind.NOT_FOUND: ui_messages.PRIORITY_NOT_FOUND_TEXT,
    PriorityErrorKind.UNAVAILABLE: ui_messages.PRIORITY_UNAVAILABLE_TEXT,
}


def priority_error_text(outcome: PriorityOutcome) -> str:
    """Return the Spanish text shown for a priority change that did not happen.

    Args:
        outcome: Outcome of ``IncidentService.set_priority``; it must hold an error.

    Returns:
        A text safe to show: it never includes the token or the raw body of Jira.
    """
    kind = outcome.error_kind
    if kind is PriorityErrorKind.VIEW_ERROR and outcome.view_error_kind is not None:
        return error_text(outcome.view_error_kind, outcome.view_error_message)
    if kind is PriorityErrorKind.REJECTED:
        if outcome.error_message:
            return ui_messages.PRIORITY_REJECTED_TEXT.format(details=outcome.error_message)
        return ui_messages.PRIORITY_REJECTED_UNKNOWN_TEXT
    if kind is None:
        return ui_messages.PRIORITY_UNAVAILABLE_TEXT
    return PRIORITY_ERROR_TEXTS.get(kind, ui_messages.PRIORITY_UNAVAILABLE_TEXT)


NOT_ALLOWED_TEXTS = {
    TicketAction.FINISH: ui_messages.ACTION_FINISH_NOT_ALLOWED_TEXT,
    TicketAction.DISMISS: ui_messages.ACTION_DISMISS_NOT_ALLOWED_TEXT,
}
STATIC_ACTION_TEXTS = {
    TicketActionErrorKind.NOT_CONFIGURED: ui_messages.ACTION_NOT_AVAILABLE_TEXT,
    TicketActionErrorKind.NOT_IN_VIEW: ui_messages.ACTION_TICKET_NOT_IN_VIEW_TEXT,
    TicketActionErrorKind.AUTH: ui_messages.JIRA_AUTH_TEXT,
    TicketActionErrorKind.NOT_FOUND: ui_messages.ACTION_NOT_FOUND_TEXT,
}
UNKNOWN_WRITE_STEPS = (ActionStep.ASSIGN, ActionStep.TRANSITION)
NOTHING_WRITTEN_KINDS = (
    TicketActionErrorKind.TRANSITION_UNAVAILABLE,
    TicketActionErrorKind.NEEDS_FIELDS,
)


def _action_body_text(outcome: TicketActionOutcome, action: TicketAction) -> str:
    """Return the text of the failure itself, without the note about what was written."""
    kind = outcome.error_kind
    step = outcome.failed_step
    target = TARGET_STATUS_NAMES[action]
    if kind is TicketActionErrorKind.NOT_ALLOWED:
        return NOT_ALLOWED_TEXTS[action]
    if kind is TicketActionErrorKind.TRANSITION_UNAVAILABLE:
        return ui_messages.ACTION_TRANSITION_UNAVAILABLE_TEXT.format(status=target)
    if kind is TicketActionErrorKind.NEEDS_FIELDS:
        fields = ui_messages.ACTION_FIELDS_SEPARATOR.join(outcome.required_fields)
        return ui_messages.ACTION_NEEDS_FIELDS_TEXT.format(status=target, fields=fields)
    if kind is TicketActionErrorKind.FORBIDDEN:
        if step is ActionStep.ASSIGN:
            return ui_messages.ACTION_ASSIGN_FORBIDDEN_TEXT
        return ui_messages.ACTION_TRANSITION_FORBIDDEN_TEXT
    if kind is TicketActionErrorKind.REJECTED:
        if outcome.error_message:
            return ui_messages.ACTION_REJECTED_TEXT.format(details=outcome.error_message)
        return ui_messages.ACTION_REJECTED_UNKNOWN_TEXT
    if kind is TicketActionErrorKind.UNAVAILABLE:
        if step is ActionStep.ASSIGN:
            return ui_messages.ACTION_ASSIGN_UNKNOWN_TEXT
        if step is ActionStep.TRANSITION:
            return ui_messages.ACTION_TRANSITION_UNKNOWN_TEXT
        return ui_messages.ACTION_UNAVAILABLE_TEXT
    if kind is None:
        return ui_messages.ACTION_UNAVAILABLE_TEXT
    return STATIC_ACTION_TEXTS.get(kind, ui_messages.ACTION_UNAVAILABLE_TEXT)


def action_error_text(outcome: TicketActionOutcome, action: TicketAction) -> str:
    """Return the Spanish text shown for a finish or dismiss that did not complete.

    The text says which step failed and whether Jira was written: nothing at all, that the
    ticket was assigned to the token account before the transition failed, or, when the
    assignment or the transition got no answer, that the ticket must be checked before retrying.

    Args:
        outcome: Outcome of ``IncidentService.close_ticket``; it must hold an error.
        action: The action that was attempted.

    Returns:
        A text safe to show: it never includes the token, the observation or the raw body of Jira.
    """
    if (
        outcome.error_kind is TicketActionErrorKind.VIEW_ERROR
        and outcome.view_error_kind is not None
    ):
        return error_text(outcome.view_error_kind, outcome.view_error_message)
    body = _action_body_text(outcome, action)
    unknown_write = (
        outcome.error_kind is TicketActionErrorKind.UNAVAILABLE
        and outcome.failed_step in UNKNOWN_WRITE_STEPS
    )
    if outcome.assigned:
        return body + ui_messages.ACTION_ASSIGNED_SUFFIX
    if outcome.failed_step is not None and not unknown_write:
        return body + ui_messages.ACTION_NOTHING_WRITTEN_SUFFIX
    if outcome.error_kind in NOTHING_WRITTEN_KINDS:
        return body + ui_messages.ACTION_NOTHING_WRITTEN_SUFFIX
    return body


COMMENT_STATIC_TEXTS = {
    CommentErrorKind.NOT_CONFIGURED: ui_messages.COMMENTS_NOT_AVAILABLE_TEXT,
    CommentErrorKind.NOT_IN_VIEW: ui_messages.ACTION_TICKET_NOT_IN_VIEW_TEXT,
}
COMMENT_NOTHING_SAVED_TEXTS = {
    CommentErrorKind.FORBIDDEN: ui_messages.COMMENT_FORBIDDEN_TEXT,
    CommentErrorKind.AUTH: ui_messages.JIRA_AUTH_TEXT,
    CommentErrorKind.NOT_FOUND: ui_messages.ACTION_NOT_FOUND_TEXT,
}


def comment_error_text(outcome: CommentOutcome) -> str:
    """Return the Spanish text shown for a comment that was not saved.

    A write that Jira refused says that nothing was saved; a write that got no answer says the
    comment may have been saved and must be checked before retrying.

    Args:
        outcome: Outcome of ``IncidentService.add_ticket_comment``; it must hold an error.

    Returns:
        A text safe to show: it never includes the token, the comment or the raw body of Jira.
    """
    kind = outcome.error_kind
    if kind is CommentErrorKind.VIEW_ERROR:
        view_kind = outcome.view_error_kind or IncidentErrorKind.UNAVAILABLE
        return error_text(view_kind, outcome.view_error_message)
    if kind in COMMENT_STATIC_TEXTS:
        return COMMENT_STATIC_TEXTS[kind]
    if kind in COMMENT_NOTHING_SAVED_TEXTS:
        return COMMENT_NOTHING_SAVED_TEXTS[kind] + ui_messages.COMMENT_NOT_SAVED_SUFFIX
    if kind is CommentErrorKind.REJECTED:
        if outcome.error_message:
            body = ui_messages.ACTION_REJECTED_TEXT.format(details=outcome.error_message)
        else:
            body = ui_messages.ACTION_REJECTED_UNKNOWN_TEXT
        return body + ui_messages.COMMENT_NOT_SAVED_SUFFIX
    return ui_messages.COMMENT_SAVE_UNKNOWN_TEXT
