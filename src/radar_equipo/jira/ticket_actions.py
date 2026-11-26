"""Business rules of the actions that close a ticket: finish it or dismiss it.

Pure functions: they decide which tickets accept an action, which workflow transition to take and
whether the observation is required. They do not call Jira.
"""

from collections.abc import Sequence
from enum import StrEnum

from radar_equipo.jira.client import DONE_CATEGORY_KEY, JiraTransition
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
