"""Business rules of the comments of a ticket: who can be mentioned and how a write ends.

Pure functions and closed result types, without Jira calls. This module does not import
``incidents.py`` (the service imports it); the types of the incident view are only used in
annotations.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

from radar_equipo.jira.client import (
    ACCOUNT_ID_PATTERN,
    ATLASSIAN_ACCOUNT_TYPE,
    JiraComment,
    JiraError,
    JiraIssue,
    LastComment,
)
from radar_equipo.jira.comment_text import CommentMention
from radar_equipo.jira.write_errors import jira_write_error_details, jira_write_error_kind
from radar_equipo.messages import INVALID_MENTION_PERSON_MESSAGE, INVALID_REPORTER_MENTION_MESSAGE
from radar_equipo.models import Person

if TYPE_CHECKING:
    from radar_equipo.jira.incidents import IncidentErrorKind, IncidentTicket


MAX_PERSON_ID_DIGITS = 18
REPORTER_MENTION_VALUE = "reporter"


class InvalidMentionError(ValueError):
    """Raised when a mention is not an active person of the catalog with a Jira account."""


@dataclass(frozen=True)
class MentionOption:
    """A person the comment form offers to mention.

    Attributes:
        person_id: Id of the person in the catalog (the only value the browser sends).
        name: Name of the person in the catalog.
    """

    person_id: int
    name: str


def _mentionable(people: Iterable[Person]) -> dict[int, CommentMention]:
    """Return the mention of every active person with a Jira account, by person id."""
    return {
        item.id: CommentMention(account_id=item.jira_account_id, name=item.name)
        for item in people
        if item.active and item.jira_account_id
    }


def mention_options(people: Iterable[Person]) -> tuple[MentionOption, ...]:
    """Return the people that can be mentioned: active ones with a Jira account.

    Args:
        people: People of the catalog, already in the order to show.

    Returns:
        One option per mentionable person, in the same order.
    """
    return tuple(
        MentionOption(person_id, mention.name)
        for person_id, mention in _mentionable(people).items()
    )


def resolve_mentions(
    people: Iterable[Person], raw_ids: Iterable[str]
) -> tuple[CommentMention, ...]:
    """Translate the person ids of the form into mentions with their Jira account.

    Args:
        people: People of the catalog.
        raw_ids: Person ids as the browser sent them (text).

    Returns:
        One mention per distinct person, in the order sent, with the name of the catalog.

    Raises:
        InvalidMentionError: If an id is not a whole number or is not a mentionable person.
    """
    candidates = _mentionable(people)
    chosen: dict[int, CommentMention] = {}
    for raw_id in raw_ids:
        is_id = raw_id.isascii() and raw_id.isdecimal() and len(raw_id) <= MAX_PERSON_ID_DIGITS
        person_id = int(raw_id) if is_id else None
        if person_id not in candidates:
            raise InvalidMentionError(INVALID_MENTION_PERSON_MESSAGE)
        chosen.setdefault(person_id, candidates[person_id])
    return tuple(chosen.values())


def reporter_mention(issue: JiraIssue) -> CommentMention | None:
    """Return the mention of the reporter of ``issue``, or ``None`` if it cannot be mentioned.

    Only a person account (``atlassian``) with a valid account id and a non-blank name can be
    mentioned; the Jira display name is used as is.
    """
    account_id = issue.reporter_account_id
    name = issue.reporter_name
    if (
        issue.reporter_account_type != ATLASSIAN_ACCOUNT_TYPE
        or not account_id
        or not ACCOUNT_ID_PATTERN.fullmatch(account_id)
        or not name
        or not name.strip()
    ):
        return None
    return CommentMention(account_id=account_id, name=name)


def offered_reporter(people: Iterable[Person], issue: JiraIssue) -> CommentMention | None:
    """Return the reporter to offer as an extra choice, or ``None`` if there is none.

    A reporter that is already an active person with a Jira account has a choice of its own.
    """
    reporter = reporter_mention(issue)
    if reporter is None:
        return None
    catalog_accounts = {mention.account_id for mention in _mentionable(people).values()}
    return None if reporter.account_id in catalog_accounts else reporter


@dataclass(frozen=True)
class MentionChoices:
    """What the comment form offers to mention.

    Attributes:
        people: Mentionable people of the catalog, in catalog order.
        reporter: The reporter of the ticket when it is offered, else ``None``.
    """

    people: tuple[MentionOption, ...]
    reporter: CommentMention | None


def mention_choices(people: Iterable[Person], issue: JiraIssue | None) -> MentionChoices:
    """Return the people and the reporter that the form offers (no reporter without a ticket)."""
    catalog = tuple(people)
    reporter = None if issue is None else offered_reporter(catalog, issue)
    return MentionChoices(people=mention_options(catalog), reporter=reporter)


@dataclass(frozen=True)
class MentionRequest:
    """The mentions the browser asked for, before the reporter is known.

    Attributes:
        people: Mentions of the catalog people asked for, once each, in the order sent.
        reporter: Whether the closed ``reporter`` marker was sent.
    """

    people: tuple[CommentMention, ...]
    reporter: bool


def parse_mention_values(people: Iterable[Person], raw_values: Iterable[str]) -> MentionRequest:
    """Split the exact reporter marker from the person ids and validate the ids.

    Args:
        people: People of the catalog.
        raw_values: Values of the form as the browser sent them.

    Returns:
        The catalog mentions and whether the reporter was asked for.

    Raises:
        InvalidMentionError: If a value other than the exact marker is not a mentionable person.
    """
    values = list(raw_values)
    others = [value for value in values if value != REPORTER_MENTION_VALUE]
    return MentionRequest(
        people=resolve_mentions(people, others),
        reporter=len(others) < len(values),
    )


def final_mentions(
    request: MentionRequest, reporter: CommentMention | None
) -> tuple[CommentMention, ...]:
    """Return the mentions to write: the people first and the reporter last if asked for.

    Args:
        request: What the browser asked for.
        reporter: The mentionable reporter of the ticket, if any.

    Returns:
        The mentions, with no account repeated.

    Raises:
        InvalidMentionError: If the reporter was asked for and the ticket has none.
    """
    if not request.reporter:
        return request.people
    if reporter is None:
        raise InvalidMentionError(INVALID_REPORTER_MENTION_MESSAGE)
    if any(mention.account_id == reporter.account_id for mention in request.people):
        return request.people
    return (*request.people, reporter)


class CommentsErrorKind(StrEnum):
    """Why ``IncidentService.get_ticket_comments`` did not return the comments."""

    NOT_CONFIGURED = "not_configured"
    NOT_IN_VIEW = "not_in_view"
    VIEW_ERROR = "view_error"
    READ_ERROR = "read_error"


@dataclass(frozen=True)
class TicketComments:
    """Closed result of reading the comments of a ticket; ``error_kind`` is ``None`` on success.

    ``total`` is how many comments the ticket has, ``comments`` the newest ones. For
    ``VIEW_ERROR``, ``view_error_kind`` and ``view_error_message`` describe why the incidents view
    could not be built. For ``READ_ERROR`` the ticket is kept and ``read_error_kind`` and
    ``error_message`` describe the failed read.
    """

    ticket: IncidentTicket | None = None
    comments: tuple[JiraComment, ...] = ()
    total: int = 0
    error_kind: CommentsErrorKind | None = None
    error_message: str | None = None
    view_error_kind: IncidentErrorKind | None = None
    view_error_message: str | None = None
    read_error_kind: IncidentErrorKind | None = None

    @property
    def has_more(self) -> bool:
        """Whether the ticket has more comments than the ones received."""
        return self.total > len(self.comments)

    @property
    def ok(self) -> bool:
        """Whether the comments were read."""
        return self.error_kind is None


class CommentErrorKind(StrEnum):
    """Why ``IncidentService.add_ticket_comment`` did not save the comment."""

    NOT_CONFIGURED = "not_configured"
    NOT_IN_VIEW = "not_in_view"
    VIEW_ERROR = "view_error"
    FORBIDDEN = "forbidden"
    AUTH = "auth"
    NOT_FOUND = "not_found"
    REJECTED = "rejected"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class CommentOutcome:
    """Closed result of commenting a ticket; ``error_kind`` is ``None`` on success.

    ``error_message`` holds only Jira's own explanations, and only for ``REJECTED``. For
    ``VIEW_ERROR``, ``view_error_kind`` and ``view_error_message`` describe why the incidents
    view could not be built. ``cache_updated`` is ``False`` when Jira accepted the comment but the
    local snapshots could not be patched.
    """

    error_kind: CommentErrorKind | None = None
    error_message: str | None = None
    view_error_kind: IncidentErrorKind | None = None
    view_error_message: str | None = None
    cache_updated: bool = True

    @property
    def ok(self) -> bool:
        """Whether Jira saved the comment."""
        return self.error_kind is None


def classify_comment_error(error: JiraError) -> CommentOutcome:
    """Turn a Jira failure of the comment write into its closed outcome."""
    return CommentOutcome(
        error_kind=CommentErrorKind(jira_write_error_kind(error).value),
        error_message=jira_write_error_details(error),
    )


def with_new_comment(issue: JiraIssue, comment: JiraComment) -> JiraIssue:
    """Return ``issue`` with the new comment as its last one and a complete comment list."""
    last_comment = LastComment(
        author_account_id=comment.author_account_id,
        author_name=comment.author_name,
        created=comment.created,
    )
    return issue.model_copy(update={"last_comment": last_comment, "comments_incomplete": False})
