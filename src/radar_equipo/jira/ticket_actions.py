"""Business rules of the actions that close a ticket: finish it or dismiss it.

Pure functions: they decide which tickets accept an action, which workflow transition to take and
whether the observation is required. They do not call Jira.
"""

from collections.abc import Mapping, Sequence
from enum import StrEnum
from typing import Any

from radar_equipo.jira.client import (
    DONE_CATEGORY_KEY,
    FIELD_KEY_PATTERN,
    JiraRequiredField,
    JiraTransition,
)
from radar_equipo.jira.comment_text import CommentProblem, InvalidCommentError


class TicketAction(StrEnum):
    """Closed set of actions a person can take on a ticket."""

    FINISH = "finish"
    DISMISS = "dismiss"


TARGET_STATUS_NAMES = {
    TicketAction.FINISH: "Finalizado",
    TicketAction.DISMISS: "Desestimado",
}
EN_DEPLOY_STATUS_NAME = "en deploy"
FINISHABLE_STATUS_NAMES = frozenset({EN_DEPLOY_STATUS_NAME})


def _normalized(name: str) -> str:
    """Return a status name ready to be compared with the closed lists."""
    return name.strip().casefold()


def can_finish(status: str) -> bool:
    """Tell whether a ticket in this status can be finished.

    Args:
        status: Name of the status of the ticket.

    Returns:
        True only for "En Deploy", compared after ``strip`` and ``casefold``.
    """
    return _normalized(status) in FINISHABLE_STATUS_NAMES


def can_dismiss(status_category: str) -> bool:
    """Tell whether a ticket in this status category can be dismissed.

    Args:
        status_category: Key of the status category; empty when Jira did not send it.

    Returns:
        True unless the category is ``done``.
    """
    return status_category != DONE_CATEGORY_KEY


def find_transition(
    transitions: Sequence[JiraTransition], action: TicketAction
) -> JiraTransition | None:
    """Pick the transition whose target status is the one of the action.

    The transition name is never used: only the status it leads to.

    Args:
        transitions: Transitions the issue can take now, in Jira's order.
        action: Action to take.

    Returns:
        The first transition to the target status, or None when there is none.
    """
    target = _normalized(TARGET_STATUS_NAMES[action])
    for transition in transitions:
        if _normalized(transition.to_name) == target:
            return transition
    return None


def require_observation(action: TicketAction, cleaned: str) -> str:
    """Check that the observation is present when the action needs it.

    Args:
        action: Action to take.
        cleaned: Observation already cleaned by ``clean_comment_text``.

    Returns:
        The same text.

    Raises:
        InvalidCommentError: If the action is ``dismiss`` and the text is empty or only spaces.
    """
    if action is TicketAction.DISMISS and not cleaned.strip():
        raise InvalidCommentError(CommentProblem.EMPTY)
    return cleaned


def is_empty_field_value(value: Any) -> bool:
    """Tell whether a field value counts as empty for Jira's required-field check.

    Args:
        value: Value of the field as Jira returned it, or ``None`` when it was absent.

    Returns:
        True for ``None``, text that is blank after ``strip``, an empty list and an empty
        object. Anything else is filled, including ``0`` and ``False``.
    """
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, list | dict):
        return not value
    return False


def readable_field_keys(required: Sequence[JiraRequiredField]) -> tuple[str, ...]:
    """Return the keys of the required fields that are safe to ask Jira for.

    Args:
        required: Required fields of a transition, in Jira's order.

    Returns:
        The keys that match ``FIELD_KEY_PATTERN``, in the same order.
    """
    return tuple(item.key for item in required if FIELD_KEY_PATTERN.fullmatch(item.key))


def missing_required_fields(
    required: Sequence[JiraRequiredField], values: Mapping[str, Any]
) -> tuple[str, ...]:
    """Name the required fields the ticket has empty.

    A key that is not readable is never requested, so it is not in ``values`` and counts as
    empty: it cannot be checked, so nothing is written.

    Args:
        required: Required fields of a transition, in Jira's order.
        values: Values of the ticket fields that were read, by field key.

    Returns:
        The display names of the empty required fields, in Jira's order.
    """
    readable = frozenset(readable_field_keys(required))
    return tuple(
        item.name
        for item in required
        if item.key not in readable or is_empty_field_value(values.get(item.key))
    )
