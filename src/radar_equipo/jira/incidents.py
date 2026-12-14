"""Jira incidents: cached search per filter, graceful degradation and distribution by person."""

import datetime as dt
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from radar_equipo.config import LABEL_PATTERN, Settings
from radar_equipo.domain import catalog
from radar_equipo.domain.records import LOCAL_TIME_ZONE, Clock
from radar_equipo.jira.client import (
    ASSIGNEE_FIELDS,
    BLOCKS_LINK_TYPE,
    DONE_CATEGORY_KEY,
    MAX_PAGES,
    OUTWARD_SIDE,
    PAGE_SIZE,
    JiraAuthError,
    JiraClient,
    JiraError,
    JiraIssue,
    JiraQueryError,
    JiraTransition,
    LinkedIssue,
)
from radar_equipo.jira.comment_text import clean_comment_text
from radar_equipo.jira.jql import (
    IssueFilters,
    JiraFilter,
    build_filter_clause,
    build_final_jql,
    build_open_jql,
    build_resolved_jql,
    cache_key,
    filter_label,
    is_open_only_jql,
)
from radar_equipo.jira.ticket_actions import (
    TARGET_STATUS_NAMES,
    TicketAction,
    can_dismiss,
    can_finish,
    find_transition,
    is_empty_field_value,
    missing_required_fields,
    readable_field_keys,
    require_observation,
)
from radar_equipo.jira.ticket_comments import (
    CommentErrorKind,
    CommentOutcome,
    CommentsErrorKind,
    MentionChoices,
    TicketComments,
    classify_comment_error,
    final_mentions,
    mention_choices,
    parse_mention_values,
    reporter_mention,
    with_new_comment,
)
from radar_equipo.jira.write_errors import (
    jira_write_error_details,
    jira_write_error_kind,
)
from radar_equipo.messages import JIRA_NOT_CONFIGURED_MESSAGE
from radar_equipo.models import JiraSnapshot, utc_now
from radar_equipo.web import ui_messages

MAX_CACHED_KEYS = 20
PAYLOAD_VERSION = 9
ASSIGNEE_FIELD = ASSIGNEE_FIELDS[0]
BROWSE_URL = "{base_url}/browse/{issue_key}"
WARNING_TIME_FORMAT = "%d-%m-%Y %H:%M"
MAX_TICKETS = MAX_PAGES * PAGE_SIZE
PERSON_TAB_KEY = "person-{person_id}"
UNASSIGNED_TAB_KEY = "unassigned"
OUTSIDE_TAB_KEY = "outside"
SUMMARY_RESOLVED_LABEL = "Summary: resolved {date_from} to {date_to}"
SUMMARY_OPEN_LABEL = "Summary: open"


class IncidentsStatus(StrEnum):
    """Overall state of an incidents view."""

    OK = "ok"
    NOT_CONFIGURED = "not_configured"
    ERROR = "error"


class IncidentErrorKind(StrEnum):
    """Kind of Jira failure behind an error or a stale view."""

    AUTH = "auth"
    QUERY = "query"
    UNAVAILABLE = "unavailable"


def browse_url(base_url: str, issue_key: str) -> str:
    """Return the link to an issue on the Jira site, ignoring a trailing slash of the base URL."""
    return BROWSE_URL.format(base_url=base_url.rstrip("/"), issue_key=issue_key)


def is_origin(link: LinkedIssue) -> bool:
    """Tell whether a link is the original request: type ``Blocks`` with the other issue outward.

    It uses the link type name and the side, never the displayed text, which an administrator
    can translate.
    """
    return link.link_type == BLOCKS_LINK_TYPE and link.side == OUTWARD_SIDE


class LinkState(StrEnum):
    """State of a linked issue as the screen shows it."""

    DONE = "done"
    REJECTED = "rejected"
    OTHER = "other"


REJECTED_STATUS_NAMES = frozenset({"rechazado"})
DISMISSED_STATUS_NAMES = frozenset({"desestimado", "rechazado"})


def is_dismissed_status(status: str) -> bool:
    """Tell whether a status name is one of ``DISMISSED_STATUS_NAMES``.

    The name is compared after ``strip`` and ``casefold``.

    Args:
        status: Name of the status of a Jira issue.

    Returns:
        ``True`` when the issue counts as dismissed.
    """
    return status.strip().casefold() in DISMISSED_STATUS_NAMES


def link_state(link: LinkedIssue) -> LinkState:
    """Return the state of a linked issue.

    A status named in ``REJECTED_STATUS_NAMES`` (compared after ``strip`` and ``casefold``) is
    ``REJECTED`` even when its category is Done, which is where Jira usually puts it. Otherwise
    the status category decides between ``DONE`` and ``OTHER``.

    Args:
        link: Linked issue read from Jira.

    Returns:
        The state of the link.
    """
    if link.status.strip().casefold() in REJECTED_STATUS_NAMES:
        return LinkState.REJECTED
    if link.done:
        return LinkState.DONE
    return LinkState.OTHER


def has_label(labels: Iterable[str], label: str) -> bool:
    """Tell whether one of ``labels`` equals ``label`` once both are normalized.

    Both sides are compared after ``strip`` and ``casefold``, by exact equality (never as a
    substring).

    Args:
        labels: Labels of a Jira issue.
        label: Label to look for.

    Returns:
        ``True`` when one of the labels matches.
    """
    wanted = label.strip().casefold()
    return any(candidate.strip().casefold() == wanted for candidate in labels)


class IncidentLink(LinkedIssue):
    """Linked issue with its link to the Jira site and its state."""

    url: str
    state: LinkState


class IncidentTicket(JiraIssue):
    """Issue with its link to the Jira site, its origins and its linked issues.

    ``origins`` are the issues this one blocks (the original requests), in Jira's order. ``links``
    lists the other linked issues, the open ones first.
    ``comment_unseen`` is true when the last comment is from an account other than the viewer's.
    ``prioritized`` is true when the issue has the configured priority label; it is computed, never
    stored. ``can_finish`` and ``can_dismiss`` say which actions the ticket accepts; they are
    computed from the status, never stored.
    """

    url: str
    origins: tuple[IncidentLink, ...] = ()
    links: tuple[IncidentLink, ...] = ()
    comment_unseen: bool = False
    prioritized: bool = False
    can_finish: bool = False
    can_dismiss: bool = False


class PersonIncidents(BaseModel):
    """Tickets assigned to a person of the catalog."""

    person_id: int
    name: str
    active: bool
    tickets: list[IncidentTicket]


class OutsideAssignee(BaseModel):
    """Tickets of one assignee that is not in the catalog, grouped by Jira display name."""

    name: str
    tickets: list[IncidentTicket]


class SummaryReason(StrEnum):
    """Why a summary section was not queried."""

    NO_JIRA = "no_jira"
    NO_HISTORY_JQL = "no_history_jql"


class IncidentsView(BaseModel):
    """Result of an incidents query, ready for the screen."""

    status: IncidentsStatus
    label: str = ""
    fetched_at: dt.datetime | None = None
    stale: bool = False
    truncated: bool = False
    error_kind: IncidentErrorKind | None = None
    error_message: str | None = None
    warnings: list[str] = []
    unassigned: list[IncidentTicket] = []
    people: list[PersonIncidents] = []
    outside: list[OutsideAssignee] = []
    reason: SummaryReason | None = None


class SummarySection(BaseModel):
    """Issues of one section of the period summary, with their own state and notices."""

    status: IncidentsStatus
    reason: SummaryReason | None = None
    issues: list[JiraIssue] = []
    fetched_at: dt.datetime | None = None
    stale: bool = False
    truncated: bool = False
    error_kind: IncidentErrorKind | None = None
    error_message: str | None = None
    warnings: list[str] = []


class SummaryIssues(BaseModel):
    """The four sections of the period summary: resolved and open tickets and stories."""

    tickets_resolved: SummarySection
    tickets_open: SummarySection
    stories_resolved: SummarySection
    stories_open: SummarySection


class IncidentTabKind(StrEnum):
    """Kind of tab shown on the incidents screen."""

    PERSON = "person"
    UNASSIGNED = "unassigned"
    OUTSIDE = "outside"


class IncidentTab(BaseModel):
    """One tab of the incidents screen: its safe key, kind, ticket count and content."""

    key: str
    kind: IncidentTabKind
    name: str
    count: int
    tickets: list[IncidentTicket]
    groups: list[OutsideAssignee]


def incident_tabs(view: IncidentsView) -> list[IncidentTab]:
    """Build the tabs of a view: one per active person, then unassigned, then outside.

    Inactive people never get a tab: their tickets join the outside groups (one group named after
    the person), sorted by name ignoring case with the assignees outside the catalog. The outside
    tab only exists when there is at least one such group. Keys are made of constants and integer
    person ids only, so they are safe to use as HTML ids. A view that is not ``OK`` has no tabs.
    """
    if view.status is not IncidentsStatus.OK:
        return []
    tabs = [
        IncidentTab(
            key=PERSON_TAB_KEY.format(person_id=person.person_id),
            kind=IncidentTabKind.PERSON,
            name=person.name,
            count=len(person.tickets),
            tickets=person.tickets,
            groups=[],
        )
        for person in view.people
        if person.active
    ]
    tabs.append(
        IncidentTab(
            key=UNASSIGNED_TAB_KEY,
            kind=IncidentTabKind.UNASSIGNED,
            name="",
            count=len(view.unassigned),
            tickets=view.unassigned,
            groups=[],
        )
    )
    groups = sorted(
        [
            *view.outside,
            *(
                OutsideAssignee(name=person.name, tickets=person.tickets)
                for person in view.people
                if not person.active and person.tickets
            ),
        ],
        key=lambda group: group.name.casefold(),
    )
    if groups:
        tabs.append(
            IncidentTab(
                key=OUTSIDE_TAB_KEY,
                kind=IncidentTabKind.OUTSIDE,
                name="",
                count=sum(len(group.tickets) for group in groups),
                tickets=[],
                groups=groups,
            )
        )
    return tabs


def all_tickets(view: IncidentsView) -> list[IncidentTicket]:
    """Flatten the tickets of every section of a view: unassigned, people and outside."""
    return [
        *view.unassigned,
        *(ticket for section in view.people for ticket in section.tickets),
        *(ticket for group in view.outside for ticket in group.tickets),
    ]


def ticket_total(view: IncidentsView) -> int | None:
    """Return the number of tickets of a view, or ``None`` if it has no usable snapshot."""
    if view.status is not IncidentsStatus.OK:
        return None
    return len(all_tickets(view))


class PriorityErrorKind(StrEnum):
    """Why ``IncidentService.set_priority`` did not change the label."""

    NOT_CONFIGURED = "not_configured"
    NOT_IN_VIEW = "not_in_view"
    VIEW_ERROR = "view_error"
    AUTH = "auth"
    FORBIDDEN = "forbidden"
    NOT_FOUND = "not_found"
    REJECTED = "rejected"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class PriorityOutcome:
    """Closed result of marking or unmarking a ticket; ``error_kind`` is ``None`` on success.

    ``error_message`` holds only Jira's own explanations, and only for ``REJECTED``. For
    ``VIEW_ERROR``, ``view_error_kind`` and ``view_error_message`` describe why the incidents
    view could not be built. ``cache_updated`` is ``False`` when Jira accepted the change but the
    local snapshots could not be patched, so the screen shows the old label until the cache expires.
    """

    error_kind: PriorityErrorKind | None = None
    error_message: str | None = None
    view_error_kind: IncidentErrorKind | None = None
    view_error_message: str | None = None
    cache_updated: bool = True

    @property
    def ok(self) -> bool:
        """Whether Jira accepted the change."""
        return self.error_kind is None


def classify_priority_error(error: JiraError) -> PriorityOutcome:
    """Turn a Jira failure of the label write into its closed outcome."""
    kind = PriorityErrorKind(jira_write_error_kind(error).value)
    return PriorityOutcome(error_kind=kind, error_message=jira_write_error_details(error))


class TicketActionErrorKind(StrEnum):
    """Why ``IncidentService.close_ticket`` did not finish or dismiss the ticket."""

    NOT_CONFIGURED = "not_configured"
    NOT_IN_VIEW = "not_in_view"
    VIEW_ERROR = "view_error"
    NOT_ALLOWED = "not_allowed"
    TRANSITION_UNAVAILABLE = "transition_unavailable"
    NEEDS_FIELDS = "needs_fields"
    AUTH = "auth"
    FORBIDDEN = "forbidden"
    NOT_FOUND = "not_found"
    REJECTED = "rejected"
    UNAVAILABLE = "unavailable"


class ActionStep(StrEnum):
    """Jira call of ``close_ticket`` that failed."""

    TRANSITIONS = "transitions"
    ASSIGN = "assign"
    TRANSITION = "transition"


@dataclass(frozen=True)
class TicketActionOutcome:
    """Closed result of finishing or dismissing a ticket; ``error_kind`` is ``None`` on success.

    ``error_message`` holds only Jira's own explanations, and only for ``REJECTED``.
    ``failed_step`` names the Jira call that failed (the observation travels inside the
    transition, so a failed transition leaves no comment behind). ``target_status`` is the
    status the ticket moves to (known once the transitions were read or searched), and
    ``required_fields`` the names of the fields the transition screen requires that the ticket
    has empty (``NEEDS_FIELDS``). For ``VIEW_ERROR``, ``view_error_kind`` and
    ``view_error_message`` describe why the incidents view could not be built. ``cache_updated``
    is ``False`` when Jira accepted the change but the local snapshots could not be patched.
    ``assigned`` is ``True`` when this call assigned the ticket to the token account (only when
    dismissing a ticket that had no assignee), also if the transition failed afterwards.
    """

    error_kind: TicketActionErrorKind | None = None
    error_message: str | None = None
    view_error_kind: IncidentErrorKind | None = None
    view_error_message: str | None = None
    failed_step: ActionStep | None = None
    target_status: str | None = None
    required_fields: tuple[str, ...] = ()
    cache_updated: bool = True
    assigned: bool = False

    @property
    def ok(self) -> bool:
        """Whether Jira moved the ticket."""
        return self.error_kind is None


def classify_action_error(
    error: JiraError, step: ActionStep, *, assigned: bool = False
) -> TicketActionOutcome:
    """Turn a Jira failure of one step of ``close_ticket`` into its closed outcome."""
    kind = TicketActionErrorKind(jira_write_error_kind(error).value)
    return TicketActionOutcome(
        error_kind=kind,
        error_message=jira_write_error_details(error),
        failed_step=step,
        assigned=assigned,
    )


def _fields_to_read(transition: JiraTransition, dismissing: bool) -> list[str]:
    """Return the field keys ``close_ticket`` reads in a single request, or ``[]`` for none.

    They are the readable keys of the fields the transition requires and, when dismissing, the
    assignee (once, even if the transition requires it too).
    """
    keys = list(readable_field_keys(transition.required_fields))
    if dismissing and ASSIGNEE_FIELD not in keys:
        keys.append(ASSIGNEE_FIELD)
    return keys


def find_in_view(view: IncidentsView, issue_key: str) -> IncidentTicket | None:
    """Return the ticket of ``issue_key`` shown in the view, or ``None``."""
    return next((item for item in all_tickets(view) if item.issue_key == issue_key), None)


def ticket_accepts(ticket: IncidentTicket, action: TicketAction) -> bool:
    """Whether the ticket, as the view shows it, accepts finishing or dismissing it."""
    return ticket.can_finish if action is TicketAction.FINISH else ticket.can_dismiss


def _move_issue(
    issues: list[JiraIssue], issue_key: str, target: JiraTransition, remove: bool
) -> list[JiraIssue]:
    """Return ``issues`` with ``issue_key`` removed or moved to the status of ``target``."""
    patched: list[JiraIssue] = []
    for issue in issues:
        if issue.issue_key != issue_key:
            patched.append(issue)
        elif not remove:
            patched.append(
                issue.model_copy(
                    update={"status": target.to_name, "status_category": target.to_category}
                )
            )
    return patched


def _relabel(issue: JiraIssue, label: str, present: bool) -> JiraIssue:
    """Return ``issue`` with ``label`` added (once) or with every variant of it removed."""
    if present:
        if has_label(issue.labels, label):
            return issue
        return issue.model_copy(update={"labels": (*issue.labels, label)})
    kept = tuple(item for item in issue.labels if not has_label((item,), label))
    return issue.model_copy(update={"labels": kept})


def _label_variants(labels: Iterable[str], label: str) -> list[str]:
    """Return the labels of an issue that count as ``label``, as Jira stores them.

    Jira labels are case-sensitive, so removing the configured text would miss a variant such as
    ``llt_priorizado``. Each variant appears once, in the order of the issue; one that Jira could
    not hold (blank around or inside) is skipped. Without any, the configured label itself.
    """
    variants = dict.fromkeys(
        item for item in labels if has_label((item,), label) and LABEL_PATTERN.fullmatch(item)
    )
    return list(variants) or [label]


class _Payload(BaseModel):
    """Content stored in ``JiraSnapshot.issues_json``."""

    version: int = 1
    viewer_account_id: str | None = None
    truncated: bool
    issues: list[JiraIssue]


@dataclass(frozen=True)
class _ViewLookup:
    """Result of looking a ticket up in a view: the ticket, or the view that failed to build."""

    ticket: IncidentTicket | None = None
    failed_view: IncidentsView | None = None


@dataclass(frozen=True)
class _CachedPayload:
    """Outcome of a cached Jira query: the payload (fresh, cached or stale) or its error."""

    payload: _Payload | None
    fetched_at: dt.datetime | None
    stale: bool = False
    error_kind: IncidentErrorKind | None = None
    error_message: str | None = None


def classify_error(error: JiraError) -> IncidentErrorKind:
    """Classify a Jira error."""
    if isinstance(error, JiraAuthError):
        return IncidentErrorKind.AUTH
    if isinstance(error, JiraQueryError):
        return IncidentErrorKind.QUERY
    return IncidentErrorKind.UNAVAILABLE


def failure_message(error: JiraError) -> str:
    """Return the message to keep and show for a Jira failure.

    For a rejected query it is only Jira's explanation, so the screen can wrap it in Spanish; for
    other failures it is the backend message.
    """
    return error.details if isinstance(error, JiraQueryError) else str(error)


def _stale_text(fetched_at: dt.datetime) -> str:
    """Return the notice shown when data comes from a snapshot because Jira failed."""
    return ui_messages.STALE_WARNING.format(fetched_at=local_time_text(fetched_at))


def _truncated_text() -> str:
    """Return the notice shown when a search reached the page cap."""
    return ui_messages.TRUNCATED_WARNING.format(max_tickets=MAX_TICKETS)


def _load_payload(snapshot: JiraSnapshot | None) -> _Payload | None:
    """Return the issues of a successful snapshot, or ``None`` if there is no usable one."""
    if snapshot is None or not snapshot.success or snapshot.issues_json is None:
        return None
    try:
        return _Payload.model_validate_json(snapshot.issues_json)
    except ValidationError:
        return None


def local_time_text(moment: dt.datetime, time_format: str = WARNING_TIME_FORMAT) -> str:
    """Format a naive UTC datetime in Santiago time.

    Args:
        moment: Naive datetime in UTC.
        time_format: ``strftime`` format of the result.

    Returns:
        The text of the moment in ``America/Santiago``.
    """
    local = moment.replace(tzinfo=dt.UTC).astimezone(LOCAL_TIME_ZONE)
    return local.strftime(time_format)


class IncidentService:
    """Serves Jira incidents from a per-filter cache stored in ``jira_snapshot``."""

    def __init__(
        self,
        session: Session,
        settings: Settings,
        client: JiraClient | None,
        clock: Clock = utc_now,
    ) -> None:
        """Create the service.

        Args:
            session: Database session holding the snapshots and the catalog.
            settings: Application settings.
            client: Jira client; may be ``None`` only when Jira is not configured.
            clock: Naive UTC clock; tests inject a fixed one.

        Raises:
            ValueError: If Jira is configured but there is no client.
        """
        if settings.jira_configured and client is None:
            raise ValueError(JIRA_NOT_CONFIGURED_MESSAGE)
        self._session = session
        self._settings = settings
        self._client = client
        self._clock = clock

    def get_incidents(
        self,
        jira_filter: JiraFilter,
        date_from: dt.date | None,
        date_to: dt.date | None,
        *,
        hide_dismissed: bool = False,
    ) -> IncidentsView:
        """Return the incidents of a filter, from the cache or from Jira.

        A successful snapshot younger than ``JIRA_CACHE_TTL_MIN`` minutes is reused. If Jira
        fails, the last successful snapshot is served as stale; a success is never overwritten by
        an error.

        Args:
            jira_filter: Selected filter.
            date_from: First day of the range (only for the range filters).
            date_to: Last day of the range (only for the range filters).
            hide_dismissed: Leave the dismissed issues out of the view (screens only).

        Returns:
            The view; ``status`` tells whether Jira is configured and whether it answered.

        Raises:
            InvalidDateFieldError: If the configured date field is not allowed.
            InvalidPeriodError: If a range is missing a date, is reversed or too long.
        """
        return self._get_view(
            self._settings.jira_jql, jira_filter, date_from, date_to, hide_dismissed=hide_dismissed
        )

    def get_stories(
        self,
        jira_filter: JiraFilter,
        date_from: dt.date | None,
        date_to: dt.date | None,
        *,
        hide_dismissed: bool = False,
    ) -> IncidentsView:
        """Return the stories of a filter, from the cache or from Jira.

        Works like ``get_incidents`` but on ``JIRA_JQL_HISTORY``: same filters, cache and TTL. With
        ``open`` it shares its snapshot with the open stories of the period summary. Without
        ``JIRA_JQL_HISTORY`` Jira is not called at all.

        Args:
            jira_filter: Selected filter.
            date_from: First day of the range (only for the range filters).
            date_to: Last day of the range (only for the range filters).
            hide_dismissed: Leave the dismissed issues out of the view (screens only).

        Returns:
            The view; ``status`` and ``reason`` tell why nothing was queried, if so.

        Raises:
            InvalidDateFieldError: If the configured date field is not allowed.
            InvalidPeriodError: If a range is missing a date, is reversed or too long.
        """
        return self._get_view(
            self._settings.jira_jql_history,
            jira_filter,
            date_from,
            date_to,
            hide_dismissed=hide_dismissed,
        )

    def _get_view(
        self,
        base_jql: str | None,
        jira_filter: JiraFilter,
        date_from: dt.date | None,
        date_to: dt.date | None,
        *,
        hide_dismissed: bool = False,
    ) -> IncidentsView:
        """Build the view of one base JQL through the cache, serving stale data if Jira fails."""
        if self._client is None or self._settings.jira_jql is None:
            return IncidentsView(
                status=IncidentsStatus.NOT_CONFIGURED, reason=SummaryReason.NO_JIRA
            )
        if base_jql is None:
            return IncidentsView(
                status=IncidentsStatus.NOT_CONFIGURED, reason=SummaryReason.NO_HISTORY_JQL
            )
        date_field = self._settings.jira_date_field
        clause = build_filter_clause(jira_filter, date_field, date_from, date_to)
        final_jql = build_final_jql(base_jql, clause, date_field)
        label = filter_label(jira_filter, date_from, date_to)
        cached = self._cached_payload(final_jql, label)
        if cached.payload is None or cached.fetched_at is None:
            return IncidentsView(
                status=IncidentsStatus.ERROR,
                label=label,
                error_kind=cached.error_kind,
                error_message=cached.error_message,
            )
        view = self._build_view(label, cached.fetched_at, cached.payload, hide_dismissed)
        if cached.stale:
            view.stale = True
            view.error_kind = cached.error_kind
            view.warnings.insert(0, _stale_text(cached.fetched_at))
        return view

    def _ticket_in_view(self, issue_key: str, filters: IssueFilters) -> _ViewLookup:
        """Look the ticket up in the incidents view of ``filters`` (dismissed ones hidden).

        The view normally comes from the cache. The result holds the view when it could not be
        built, or the ticket, or neither when the key is not shown.
        """
        view = self.get_incidents(
            filters.jira_filter, filters.date_from, filters.date_to, hide_dismissed=True
        )
        if view.status is IncidentsStatus.ERROR:
            return _ViewLookup(failed_view=view)
        return _ViewLookup(ticket=find_in_view(view, issue_key))

    def set_priority(
        self, issue_key: str, prioritized: bool, filters: IssueFilters
    ) -> PriorityOutcome:
        """Mark or unmark a ticket as prioritized in Jira and patch the cached snapshots.

        Jira is written only when Jira and ``JIRA_PRIORITY_LABEL`` are configured and the key is
        a ticket of the incidents view of ``filters`` (dismissed ones are not shown).
        Removing sends one ``remove`` per variant of the label the ticket has (see
        ``_label_variants``). After Jira accepts, every successful snapshot of the current
        payload version that holds the key gets the label added or removed, without touching
        ``fetched_at`` and without new searches: Jira's search is eventually consistent, so
        searching again right away could bring the old label back. A failure never changes the
        cache. If the database fails after Jira accepted, the outcome is still ``ok`` but
        ``cache_updated`` is ``False``.

        Args:
            issue_key: Key of the ticket.
            prioritized: ``True`` to add the label, ``False`` to remove it.
            filters: Filters of the incidents view the ticket was chosen from.

        Returns:
            The outcome; ``error_kind`` is ``None`` when Jira accepted the change.
        """
        label = self._settings.jira_priority_label
        if self._client is None or label is None or self._settings.jira_jql is None:
            return PriorityOutcome(error_kind=PriorityErrorKind.NOT_CONFIGURED)
        lookup = self._ticket_in_view(issue_key, filters)
        if lookup.failed_view is not None:
            return PriorityOutcome(
                error_kind=PriorityErrorKind.VIEW_ERROR,
                view_error_kind=lookup.failed_view.error_kind,
                view_error_message=lookup.failed_view.error_message,
            )
        ticket = lookup.ticket
        if ticket is None:
            return PriorityOutcome(error_kind=PriorityErrorKind.NOT_IN_VIEW)
        to_write = [label] if prioritized else _label_variants(ticket.labels, label)
        try:
            for text in to_write:
                self._client.set_label(issue_key, text, present=prioritized)
        except JiraError as error:
            return classify_priority_error(error)
        try:
            self._patch_snapshots(issue_key, label, prioritized)
        except SQLAlchemyError:
            self._session.rollback()
            return PriorityOutcome(cache_updated=False)
        return PriorityOutcome()

    def close_ticket(
        self, issue_key: str, action: TicketAction, observation: str, filters: IssueFilters
    ) -> TicketActionOutcome:
        """Finish or dismiss a ticket in Jira: read transitions, assign, transition, patch cache.

        The observation is validated first (``InvalidCommentError``, no request at all). Nothing
        is written unless Jira and the base JQL are configured, the key is a ticket of the
        incidents view of ``filters`` (dismissed ones are not shown) and the ticket accepts the
        action (``can_finish`` / ``can_dismiss``). The transitions are read before any write: if
        none leads to the target status of the action, or the one that does asks for fields the
        ticket has empty, the outcome says so and Jira is not written. Those values are read once
        with ``get_issue_fields``: when finishing, only if the transition asks for fields; when
        dismissing, always, together with the current ``assignee`` (fresh from Jira, never from
        the cache, which may be minutes old). A failure reading them, or the account of the
        token, is reported as a failed ``transitions`` step, also without writing.
        When dismissing a ticket whose fresh assignee is empty it is assigned to the account of
        the token (``assign_issue``, before the transition so a retry finds it assigned); a
        failure is a failed ``assign`` step and the ticket is not transitioned. The assignee is
        not patched in the cache: dismissed tickets are not shown in any table.
        Then the transition is taken in a single request that carries the observation (if any) as
        its comment, without retries: either both the comment and the new status are saved or
        neither is.
        After Jira accepts, the snapshots are patched without new searches (see
        ``_patch_closed_ticket``). A failure never changes the cache. If the database fails after
        Jira accepted, the outcome is still ``ok`` but ``cache_updated`` is ``False``.

        Args:
            issue_key: Key of the ticket.
            action: ``finish`` or ``dismiss``.
            observation: Text as typed; optional for ``finish``, required for ``dismiss``.
            filters: Filters of the incidents view the ticket was chosen from.

        Returns:
            The outcome; ``error_kind`` is ``None`` when Jira moved the ticket.

        Raises:
            InvalidCommentError: If the observation is invalid or missing for ``dismiss``.
        """
        text = require_observation(action, clean_comment_text(observation))
        client = self._client
        if client is None or self._settings.jira_jql is None:
            return TicketActionOutcome(error_kind=TicketActionErrorKind.NOT_CONFIGURED)
        lookup = self._ticket_in_view(issue_key, filters)
        if lookup.failed_view is not None:
            return TicketActionOutcome(
                error_kind=TicketActionErrorKind.VIEW_ERROR,
                view_error_kind=lookup.failed_view.error_kind,
                view_error_message=lookup.failed_view.error_message,
            )
        ticket = lookup.ticket
        if ticket is None:
            return TicketActionOutcome(error_kind=TicketActionErrorKind.NOT_IN_VIEW)
        if not ticket_accepts(ticket, action):
            return TicketActionOutcome(error_kind=TicketActionErrorKind.NOT_ALLOWED)
        target_status = TARGET_STATUS_NAMES[action]
        try:
            transitions = client.get_transitions(issue_key)
        except JiraError as error:
            return classify_action_error(error, ActionStep.TRANSITIONS)
        transition = find_transition(transitions, action)
        if transition is None:
            return TicketActionOutcome(
                error_kind=TicketActionErrorKind.TRANSITION_UNAVAILABLE,
                target_status=target_status,
            )
        dismissing = action is TicketAction.DISMISS
        field_keys = _fields_to_read(transition, dismissing)
        values: dict[str, Any] = {}
        if field_keys:
            try:
                values = client.get_issue_fields(issue_key, field_keys)
            except JiraError as error:
                return classify_action_error(error, ActionStep.TRANSITIONS)
        missing = missing_required_fields(transition.required_fields, values)
        if missing:
            return TicketActionOutcome(
                error_kind=TicketActionErrorKind.NEEDS_FIELDS,
                target_status=target_status,
                required_fields=missing,
            )
        assigned = False
        if dismissing and is_empty_field_value(values.get(ASSIGNEE_FIELD)):
            try:
                account_id = client.current_account_id()
            except JiraError as error:
                return classify_action_error(error, ActionStep.TRANSITIONS)
            try:
                client.assign_issue(issue_key, account_id)
            except JiraError as error:
                return classify_action_error(error, ActionStep.ASSIGN)
            assigned = True
        try:
            client.transition_issue(issue_key, transition.transition_id, comment=text or None)
        except JiraError as error:
            return classify_action_error(error, ActionStep.TRANSITION, assigned=assigned)
        try:
            self._patch_closed_ticket(issue_key, transition)
        except SQLAlchemyError:
            self._session.rollback()
            return TicketActionOutcome(
                target_status=transition.to_name, cache_updated=False, assigned=assigned
            )
        return TicketActionOutcome(target_status=transition.to_name, assigned=assigned)

    def comment_mention_options(self, ticket: JiraIssue | None = None) -> MentionChoices:
        """Return what the comment form offers to mention.

        Args:
            ticket: Ticket of the incidents view the form is for; without it no reporter is offered.

        Returns:
            The active people with a Jira account and, when ``ticket`` has a mentionable reporter
            that is not one of them, that reporter.
        """
        return mention_choices(catalog.list_people(self._session, active_only=True), ticket)

    def get_ticket_comments(self, issue_key: str, filters: IssueFilters) -> TicketComments:
        """Read the newest comments of a ticket of the incidents view, straight from Jira.

        Nothing is read unless Jira and the base JQL are configured and the key is a ticket of
        the incidents view of ``filters`` (dismissed ones are not shown; the view normally
        comes from the cache). Then exactly one comments request is made; its result is never
        cached.

        Args:
            issue_key: Key of the ticket.
            filters: Filters of the incidents view the ticket was chosen from.

        Returns:
            The ticket and its comments, newest first, or the reason they could not be read.
        """
        client = self._client
        if client is None or self._settings.jira_jql is None:
            return TicketComments(error_kind=CommentsErrorKind.NOT_CONFIGURED)
        lookup = self._ticket_in_view(issue_key, filters)
        if lookup.failed_view is not None:
            return TicketComments(
                error_kind=CommentsErrorKind.VIEW_ERROR,
                view_error_kind=lookup.failed_view.error_kind,
                view_error_message=lookup.failed_view.error_message,
            )
        ticket = lookup.ticket
        if ticket is None:
            return TicketComments(error_kind=CommentsErrorKind.NOT_IN_VIEW)
        try:
            page = client.get_comments(issue_key)
        except JiraError as error:
            return TicketComments(
                ticket=ticket,
                error_kind=CommentsErrorKind.READ_ERROR,
                error_message=failure_message(error),
                read_error_kind=classify_error(error),
            )
        return TicketComments(ticket=ticket, comments=page.comments, total=page.total)

    def add_ticket_comment(
        self, issue_key: str, text: str, raw_mention_ids: Iterable[str], filters: IssueFilters
    ) -> CommentOutcome:
        """Add a comment, with mentions, to a ticket of the incidents view and patch the cache.

        The mentions are checked first against the active people of the catalog that have a Jira
        account (``InvalidMentionError``, no request at all): the browser only sends person ids and
        the closed ``reporter`` marker, and the account ids come from the catalog. Nothing is
        written unless Jira and the base JQL are configured and the key is a ticket of the
        incidents view of ``filters`` (dismissed ones are not shown). Once the ticket is
        found, the marker is resolved to the reporter the view holds (``InvalidMentionError`` if
        it has no mentionable one). The comment is sent in a single request, without
        retries. If Jira returns the created comment, every successful snapshot of the current
        payload version that holds the ticket gets it as ``last_comment`` (without touching
        ``fetched_at`` and without new searches). A failure never changes the cache; if the
        database fails after Jira accepted, or Jira's answer cannot be read, the outcome is still
        ``ok`` but ``cache_updated`` is ``False``.

        Args:
            issue_key: Key of the ticket.
            text: Comment text already cleaned and not empty (the client checks it again).
            raw_mention_ids: Person ids and the ``reporter`` marker, as the browser sent them.
            filters: Filters of the incidents view the ticket was chosen from.

        Returns:
            The outcome; ``error_kind`` is ``None`` when Jira saved the comment.

        Raises:
            InvalidMentionError: If a mention is not an offered person or reporter.
            ValueError: If the key or the text is invalid (no request is made).
        """
        request = parse_mention_values(
            catalog.list_people(self._session, active_only=True), raw_mention_ids
        )
        client = self._client
        if client is None or self._settings.jira_jql is None:
            return CommentOutcome(error_kind=CommentErrorKind.NOT_CONFIGURED)
        lookup = self._ticket_in_view(issue_key, filters)
        if lookup.failed_view is not None:
            return CommentOutcome(
                error_kind=CommentErrorKind.VIEW_ERROR,
                view_error_kind=lookup.failed_view.error_kind,
                view_error_message=lookup.failed_view.error_message,
            )
        if lookup.ticket is None:
            return CommentOutcome(error_kind=CommentErrorKind.NOT_IN_VIEW)
        mentions = final_mentions(request, reporter_mention(lookup.ticket))
        try:
            comment = client.add_comment(issue_key, text, mentions)
        except JiraError as error:
            return classify_comment_error(error)
        if comment is None:
            return CommentOutcome(cache_updated=False)
        try:
            self._rewrite_snapshots(
                lambda _snapshot, issues: [
                    with_new_comment(issue, comment) if issue.issue_key == issue_key else issue
                    for issue in issues
                ]
            )
        except SQLAlchemyError:
            self._session.rollback()
            return CommentOutcome(cache_updated=False)
        return CommentOutcome()

    def _patch_snapshots(self, issue_key: str, label: str, present: bool) -> None:
        """Add or remove ``label`` on ``issue_key`` in every successful current snapshot."""
        self._rewrite_snapshots(
            lambda snapshot, issues: [
                _relabel(issue, label, present) if issue.issue_key == issue_key else issue
                for issue in issues
            ]
        )

    def _patch_closed_ticket(self, issue_key: str, target: JiraTransition) -> None:
        """Reflect a ticket that moved to ``target`` in every successful current snapshot.

        A ticket that reached a ``done`` status leaves the snapshots of the open filter (their
        JQL is the open-only one, see ``is_open_only_jql``); in any other snapshot, including the
        open-or-resolved one, it keeps its place with the new status and status category.
        """
        leaves_open = target.to_category == DONE_CATEGORY_KEY
        self._rewrite_snapshots(
            lambda snapshot, issues: _move_issue(
                issues, issue_key, target, leaves_open and is_open_only_jql(snapshot.final_jql)
            )
        )

    def _rewrite_snapshots(
        self, rewrite: Callable[[JiraSnapshot, list[JiraIssue]], list[JiraIssue]]
    ) -> None:
        """Rewrite the issues of every successful current-version snapshot and commit.

        A snapshot whose issues do not change is not written, and ``fetched_at`` is never touched.
        """
        snapshots = self._session.scalars(
            select(JiraSnapshot).where(JiraSnapshot.success.is_(True))
        ).all()
        for snapshot in snapshots:
            payload = _load_payload(snapshot)
            if payload is None or payload.version != PAYLOAD_VERSION:
                continue
            patched = rewrite(snapshot, payload.issues)
            if patched != payload.issues:
                payload.issues = patched
                snapshot.issues_json = payload.model_dump_json()
        self._session.commit()

    def get_summary_issues(self, date_from: dt.date, date_to: dt.date) -> SummaryIssues:
        """Return the issues of the period summary: resolved and open tickets and stories.

        Tickets come from ``JIRA_JQL`` and stories from ``JIRA_JQL_HISTORY``. Each section goes
        through the same cache, TTL and ``/myself`` read as the incidents, so the open tickets
        share their snapshot with the ``open`` incidents filter. Every section reports its own
        state: one that fails does not hide the others.

        Args:
            date_from: First day of the period.
            date_to: Last day of the period (inclusive).

        Returns:
            The four sections; without Jira all are ``NOT_CONFIGURED``, and without
            ``JIRA_JQL_HISTORY`` only the stories are.

        Raises:
            InvalidPeriodError: If the period is reversed, too long or out of the calendar.
        """
        base_jql = self._settings.jira_jql
        if self._client is None or base_jql is None:
            unavailable = SummarySection(
                status=IncidentsStatus.NOT_CONFIGURED, reason=SummaryReason.NO_JIRA
            )
            return SummaryIssues(
                tickets_resolved=unavailable,
                tickets_open=unavailable,
                stories_resolved=unavailable,
                stories_open=unavailable,
            )
        tickets_resolved, tickets_open = self._summary_pair(
            base_jql, date_from, date_to, with_changelog=True
        )
        history_jql = self._settings.jira_jql_history
        if history_jql is None:
            no_history = SummarySection(
                status=IncidentsStatus.NOT_CONFIGURED, reason=SummaryReason.NO_HISTORY_JQL
            )
            stories_resolved, stories_open = no_history, no_history
        else:
            stories_resolved, stories_open = self._summary_pair(history_jql, date_from, date_to)
        return SummaryIssues(
            tickets_resolved=tickets_resolved,
            tickets_open=tickets_open,
            stories_resolved=stories_resolved,
            stories_open=stories_open,
        )

    def _summary_pair(
        self, base_jql: str, date_from: dt.date, date_to: dt.date, *, with_changelog: bool = False
    ) -> tuple[SummarySection, SummarySection]:
        """Query the resolved and the open sections of one base JQL.

        ``with_changelog`` expands the changelog only in the resolved search.
        """
        resolved_label = SUMMARY_RESOLVED_LABEL.format(date_from=date_from, date_to=date_to)
        resolved = self._summary_section(
            build_resolved_jql(base_jql, date_from, date_to),
            resolved_label,
            with_changelog=with_changelog,
        )
        open_jql = build_open_jql(base_jql, self._settings.jira_date_field)
        return resolved, self._summary_section(open_jql, SUMMARY_OPEN_LABEL)

    def _summary_section(
        self, final_jql: str, label: str, *, with_changelog: bool = False
    ) -> SummarySection:
        """Query one summary section through the cache and describe its outcome."""
        cached = self._cached_payload(final_jql, label, with_changelog=with_changelog)
        if cached.payload is None or cached.fetched_at is None:
            return SummarySection(
                status=IncidentsStatus.ERROR,
                error_kind=cached.error_kind,
                error_message=cached.error_message,
            )
        warnings = [_stale_text(cached.fetched_at)] if cached.stale else []
        if cached.payload.truncated:
            warnings.append(_truncated_text())
        return SummarySection(
            status=IncidentsStatus.OK,
            issues=cached.payload.issues,
            fetched_at=cached.fetched_at,
            stale=cached.stale,
            truncated=cached.payload.truncated,
            error_kind=cached.error_kind,
            warnings=warnings,
        )

    def _cached_payload(
        self, final_jql: str, label: str, *, with_changelog: bool = False
    ) -> _CachedPayload:
        """Return the payload of a final JQL from the cache or from Jira.

        A successful snapshot of the current payload version younger than ``JIRA_CACHE_TTL_MIN``
        minutes is reused. Otherwise Jira is asked (``/myself`` first, then the search) and the
        result is stored. If Jira fails, the last successful snapshot is served as stale; without
        one, the error is stored and reported. A success is never overwritten by an error.

        Args:
            final_jql: Complete JQL, with its ``ORDER BY``.
            label: Human label stored with the snapshot.
            with_changelog: Expand the changelog in the search to read the deploy date.

        Returns:
            The payload with its fetch time, or ``None`` payload with the error of the failure.
        """
        client = self._client
        assert client is not None
        key = cache_key(final_jql)
        now = self._clock()
        snapshot = self._session.get(JiraSnapshot, key)
        payload = _load_payload(snapshot)
        if snapshot is not None and payload is not None:
            age = now - snapshot.fetched_at
            fresh = age < dt.timedelta(minutes=self._settings.jira_cache_ttl_min)
            if fresh and payload.version == PAYLOAD_VERSION:
                snapshot.used_at = now
                self._session.commit()
                return _CachedPayload(payload=payload, fetched_at=snapshot.fetched_at)
        try:
            viewer_account_id = client.current_account_id()
            result = client.search_issues(final_jql, with_changelog=with_changelog)
        except JiraError as error:
            return self._handle_failure(error, key, label, final_jql, now, snapshot, payload)
        stored = _Payload(
            version=PAYLOAD_VERSION,
            viewer_account_id=viewer_account_id,
            truncated=result.truncated,
            issues=result.issues,
        )
        self._save(key, label, final_jql, now, stored.model_dump_json(), None)
        return _CachedPayload(payload=stored, fetched_at=now)

    def _handle_failure(
        self,
        error: JiraError,
        key: str,
        label: str,
        final_jql: str,
        now: dt.datetime,
        snapshot: JiraSnapshot | None,
        payload: _Payload | None,
    ) -> _CachedPayload:
        """Serve the last good snapshot as stale, or store and report the error."""
        kind = classify_error(error)
        if snapshot is not None and payload is not None:
            snapshot.used_at = now
            self._session.commit()
            return _CachedPayload(
                payload=payload, fetched_at=snapshot.fetched_at, stale=True, error_kind=kind
            )
        message = failure_message(error)
        self._save(key, label, final_jql, now, None, message)
        return _CachedPayload(payload=None, fetched_at=None, error_kind=kind, error_message=message)

    def _save(
        self,
        key: str,
        label: str,
        final_jql: str,
        now: dt.datetime,
        issues_json: str | None,
        error: str | None,
    ) -> None:
        """Insert or update the snapshot of ``key`` and apply the retention limit."""
        snapshot = self._session.get(JiraSnapshot, key) or JiraSnapshot(cache_key=key)
        snapshot.filter_label = label
        snapshot.final_jql = final_jql
        snapshot.fetched_at = now
        snapshot.used_at = now
        snapshot.success = error is None
        snapshot.error = error
        snapshot.issues_json = issues_json
        self._session.add(snapshot)
        self._session.flush()
        self._prune(key)
        self._session.commit()

    def _prune(self, keep_key: str) -> None:
        """Delete the least recently used snapshots beyond ``MAX_CACHED_KEYS``.

        The snapshot of ``keep_key`` (the one just written) is never deleted.
        """
        others = self._session.scalars(
            select(JiraSnapshot.cache_key)
            .where(JiraSnapshot.cache_key != keep_key)
            .order_by(JiraSnapshot.used_at.desc(), JiraSnapshot.cache_key)
        ).all()
        stale_keys = others[MAX_CACHED_KEYS - 1 :]
        if stale_keys:
            self._session.execute(
                delete(JiraSnapshot).where(JiraSnapshot.cache_key.in_(stale_keys))
            )

    def _build_view(
        self,
        label: str,
        fetched_at: dt.datetime,
        payload: _Payload,
        hide_dismissed: bool,
    ) -> IncidentsView:
        """Build the view of a payload, leaving out the dismissed tickets if asked."""
        tickets = [
            self._ticket(issue, payload.viewer_account_id)
            for issue in payload.issues
            if not (hide_dismissed and is_dismissed_status(issue.status))
        ]
        unassigned, people, outside = self._distribute(tickets)
        warnings = [_truncated_text()]
        return IncidentsView(
            status=IncidentsStatus.OK,
            label=label,
            fetched_at=fetched_at,
            truncated=payload.truncated,
            warnings=warnings if payload.truncated else [],
            unassigned=unassigned,
            people=people,
            outside=outside,
        )

    def _ticket(self, issue: JiraIssue, viewer_account_id: str | None) -> IncidentTicket:
        """Attach the browse links, the linked-issue counts and the unseen-comment flag."""
        last_comment = issue.last_comment
        comment_unseen = (
            last_comment is not None
            and viewer_account_id is not None
            and last_comment.author_account_id != viewer_account_id
        )
        base_url = self._settings.jira_base_url or ""
        priority_label = self._settings.jira_priority_label
        prioritized = priority_label is not None and has_label(issue.labels, priority_label)
        with_urls = [
            IncidentLink(
                **link.model_dump(),
                url=browse_url(base_url, link.issue_key),
                state=link_state(link),
            )
            for link in issue.links
        ]
        origins = tuple(link for link in with_urls if is_origin(link))
        links = tuple(
            sorted((link for link in with_urls if not is_origin(link)), key=lambda link: link.done)
        )
        return IncidentTicket(
            **issue.model_dump(exclude={"links"}),
            url=browse_url(base_url, issue.issue_key),
            origins=origins,
            links=links,
            comment_unseen=comment_unseen,
            prioritized=prioritized,
            can_finish=can_finish(issue.status),
            can_dismiss=can_dismiss(issue.status_category),
        )

    def _distribute(
        self, tickets: list[IncidentTicket]
    ) -> tuple[list[IncidentTicket], list[PersonIncidents], list[OutsideAssignee]]:
        """Split tickets into unassigned, catalog people and assignees outside the catalog."""
        people = {
            person.jira_account_id: PersonIncidents(
                person_id=person.id, name=person.name, active=person.active, tickets=[]
            )
            for person in catalog.list_people(self._session)
            if person.jira_account_id is not None
        }
        unassigned: list[IncidentTicket] = []
        outside: dict[str, list[IncidentTicket]] = defaultdict(list)
        for ticket in tickets:
            account_id = ticket.assignee_account_id
            if account_id is None:
                unassigned.append(ticket)
            elif account_id in people:
                people[account_id].tickets.append(ticket)
            else:
                outside[ticket.assignee_name or account_id].append(ticket)
        sections = sorted(
            (section for section in people.values() if section.active or section.tickets),
            key=lambda section: section.name.casefold(),
        )
        groups = [OutsideAssignee(name=name, tickets=outside[name]) for name in sorted(outside)]
        return unassigned, sections, groups
