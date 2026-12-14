"""Team summary of Jira: resolved and pending tickets, finished and in-progress stories.

Everything here is pure: it reads the four ``SummaryIssues`` sections, the period, the current day
and the catalog people, and returns a ``TeamSummary``. Whether an issue is a ticket or a story is
decided by the section it comes from (the JQL), never by its type. Status names are compared after
``strip`` and ``casefold`` against closed lists that are meant to be adjusted when the real names
are known.
"""

import datetime as dt
import re
import statistics
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel

from radar_equipo.domain.periods import DAYS_PER_WEEK, week_start
from radar_equipo.domain.records import LOCAL_TIME_ZONE
from radar_equipo.jira.client import EN_DEPLOY_STATUS_NAME, JiraIssue
from radar_equipo.jira.incidents import (
    IncidentsStatus,
    SummaryIssues,
    SummaryReason,
    SummarySection,
    has_label,
    is_dismissed_status,
)
from radar_equipo.web import ui_messages

DEPLOY_STATUS_NAMES = frozenset({EN_DEPLOY_STATUS_NAME, "deploy"})
BLOCKED_STATUS_NAMES = frozenset({"bloqueado", "bloqueada"})
DEV_STATUS_NAMES = frozenset({"en desarrollo", "en curso"})
QA_STATUS_NAMES = frozenset({"en qa", "qa"})
IN_PROGRESS_CATEGORY = "indeterminate"
TO_DO_CATEGORY = "new"
MONTH_MAX_DAYS = 31
ISSUE_KEY_ORDER_PATTERN = re.compile(r"^(?P<prefix>.*?)-(?P<number>\d+)$")
FIRST_WEEKEND_WEEKDAY = 5
DEVELOPMENT_BUCKET = "development"
QA_BUCKET = "qa"
BLOCKED_BUCKET = "blocked"


class SectionState(BaseModel):
    """Whether the data of one section is usable, why not, and whether it is incomplete."""

    available: bool
    reason: SummaryReason | None = None
    error_message: str | None = None
    incomplete: bool = False


class DayCount(BaseModel):
    """Tickets resolved on a day, or in the ISO week starting on that Monday."""

    day: dt.date
    count: int


class PersonCount(BaseModel):
    """Tickets resolved by one assignee."""

    name: str
    count: int
    agent_count: int | None = None


class PendingCounts(BaseModel):
    """Open tickets grouped by what they are waiting on; ``other`` is what no rule recognizes."""

    deploy: int = 0
    blocked: int = 0
    in_progress: int = 0
    todo: int = 0
    other: int = 0

    @property
    def total(self) -> int:
        """Return the sum of every group."""
        return self.deploy + self.blocked + self.in_progress + self.todo + self.other


class StoryRow(BaseModel):
    """A story finished in the period."""

    issue_key: str
    summary: str
    epic: str | None
    assignee: str
    finished: dt.date


class StoryProgressRow(BaseModel):
    """In-progress stories of one assignee (or the total) and the ones finished in the period."""

    name: str
    development: int
    qa: int
    blocked: int
    total: int
    finished: int | None


class InProgressSummary(BaseModel):
    """Open stories in an active status, split by status, with a breakdown by assignee."""

    development: int
    qa: int
    blocked: int
    total: int
    rows: list[StoryProgressRow]
    total_row: StoryProgressRow


class TeamSummary(BaseModel):
    """Figures of the Jira summary; a part whose section is unusable is ``None`` or empty."""

    tickets_resolved_state: SectionState
    tickets_open_state: SectionState
    stories_resolved_state: SectionState
    stories_open_state: SectionState
    resolved_count: int | None
    resolved_by_day: list[DayCount]
    resolved_by_person: list[PersonCount]
    dismissed: list[JiraIssue]
    pending: PendingCounts | None
    finished_count: int | None
    finished_stories: list[StoryRow]
    in_progress: InProgressSummary | None
    unassigned_todo_stories: int | None
    blocked_stories: int | None
    prioritized_enabled: bool = False
    prioritized_count: int | None = None
    agent_resolved_enabled: bool = False
    agent_resolved_count: int | None = None
    agent_resolved_keys: tuple[str, ...] | None = None


@dataclass(frozen=True)
class _Resolved:
    """An issue with the Santiago day it was resolved on."""

    issue: JiraIssue
    day: dt.date


def _normalized(status: str) -> str:
    """Return a status name ready to be compared with the closed lists."""
    return status.strip().casefold()


def _state(section: SummarySection) -> SectionState:
    """Summarize a section: usable or not, with its reason or error, and truncation."""
    return SectionState(
        available=section.status is IncidentsStatus.OK,
        reason=section.reason,
        error_message=section.error_message,
        incomplete=section.truncated,
    )


def _aware_moment(text: str | None) -> dt.datetime | None:
    """Parse an ISO moment with a time zone; ``None`` if it is missing or unusable."""
    if not text:
        return None
    try:
        moment = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    if moment.tzinfo is None:
        return None
    return moment


def _resolution_day(issue: JiraIssue) -> dt.date | None:
    """Return the Santiago day of ``resolutiondate``, or ``None`` if it is missing or unusable."""
    moment = _aware_moment(issue.resolved)
    if moment is None:
        return None
    return moment.astimezone(LOCAL_TIME_ZONE).date()


def _resolved_in_period(
    section: SummarySection, date_from: dt.date, date_to: dt.date
) -> list[_Resolved]:
    """Return the issues of a section resolved in the period, in Jira's order."""
    resolved = []
    for issue in section.issues:
        day = _resolution_day(issue)
        if day is not None and date_from <= day <= date_to:
            resolved.append(_Resolved(issue, day))
    return resolved


def _is_dismissed(issue: JiraIssue) -> bool:
    """Tell whether the status of an issue is dismissed (``is_dismissed_status``)."""
    return is_dismissed_status(issue.status)


def _has_label(issue: JiraIssue, label: str) -> bool:
    """Tell whether one of the labels of an issue equals ``label`` once both are normalized."""
    return has_label(issue.labels, label)


def _labeled_keys(issues: Iterable[JiraIssue], label: str) -> set[str]:
    """Return the distinct keys of the issues that are not dismissed and carry the label.

    Args:
        issues: The issues to look at.
        label: The configured Jira label.

    Returns:
        The set of matching issue keys.
    """
    return {
        issue.issue_key for issue in issues if not _is_dismissed(issue) and _has_label(issue, label)
    }


def _issue_key_order(issue_key: str) -> tuple[str, int, str]:
    """Return a sort key that orders issue keys naturally (``LLT-9`` before ``LLT-10``).

    The key is the project prefix, then the length and the text of the number, so no integer
    conversion is needed; a key that does not look like ``PREFIX-123`` sorts by its whole text.

    Args:
        issue_key: The Jira issue key.

    Returns:
        A tuple that compares in natural order.
    """
    match = ISSUE_KEY_ORDER_PATTERN.match(issue_key)
    if match is None:
        return (issue_key, 0, "")
    number = match.group("number")
    return (match.group("prefix"), len(number), number)


def _labeled_keys_in_order(resolved: Iterable[_Resolved], label: str) -> tuple[str, ...]:
    """Return the distinct labeled keys by resolution day and then by natural key order.

    Args:
        resolved: The counted issues with their resolution day.
        label: The configured Jira label.

    Returns:
        The keys picked by ``_labeled_keys``, ordered and without repeats.
    """
    items = list(resolved)
    keys = _labeled_keys((item.issue for item in items), label)
    ordered = sorted(
        (item for item in items if item.issue.issue_key in keys),
        key=lambda item: (item.day, _issue_key_order(item.issue.issue_key)),
    )
    return tuple(dict.fromkeys(item.issue.issue_key for item in ordered))


def _prioritized_count(
    open_section: SummarySection, resolved: Iterable[_Resolved], label: str
) -> int:
    """Count the distinct tickets with the label that are pending or resolved in the period.

    Dismissed tickets are skipped on both sides, like in the pending and resolved figures, and a
    key present in both sections counts once.

    Args:
        open_section: The pending tickets section.
        resolved: The tickets resolved in the period, already classified.
        label: The configured priority label.

    Returns:
        The number of distinct prioritized ticket keys.
    """
    candidates = (*open_section.issues, *(item.issue for item in resolved))
    return len(_labeled_keys(candidates, label))


def _person_name(issue: JiraIssue, people: Mapping[str, str]) -> str:
    """Return the catalog name of the assignee, else the Jira name, else "Sin asignar"."""
    account_id = issue.assignee_account_id
    catalog_name = people.get(account_id) if account_id else None
    return catalog_name or issue.assignee_name or ui_messages.UNASSIGNED_HEADING


def _is_unassigned(issue: JiraIssue) -> bool:
    """Tell whether an issue has neither an assignee account id nor an assignee name."""
    return not issue.assignee_account_id and not issue.assignee_name


def _is_listed(issue: JiraIssue, people: Mapping[str, str]) -> bool:
    """Tell whether an issue is unassigned or assigned to an account present in ``people``."""
    return _is_unassigned(issue) or issue.assignee_account_id in people


def _unassigned_todo_count(open_stories: SummarySection) -> int:
    """Count the open stories in the to-do category that nobody has taken."""
    return sum(
        1
        for issue in open_stories.issues
        if issue.status_category == TO_DO_CATEGORY and _is_unassigned(issue)
    )


def _is_blocked_story(issue: JiraIssue) -> bool:
    """Return whether a story has a blocked status, whatever its status category."""
    return _normalized(issue.status) in BLOCKED_STATUS_NAMES


def _blocked_stories_count(open_stories: SummarySection) -> int:
    """Count the open stories whose status is blocked, whatever their status category."""
    return sum(1 for issue in open_stories.issues if _is_blocked_story(issue))


def person_order_key(name: str, count: int) -> tuple[int, str]:
    """Return the sort key of a per-person row: most tickets first, then name ignoring case.

    Args:
        name: Row label (a person or the agent row).
        count: Tickets of the row.

    Returns:
        A key for ``sorted`` that orders by count descending and then by name.
    """
    return (-count, name.casefold())


def _by_person(
    resolved: Iterable[_Resolved],
    people: Mapping[str, str],
    *,
    agent_label: str | None = None,
) -> list[PersonCount]:
    """Count resolved issues per person, most first and then by name.

    Args:
        resolved: The resolved issues that count (dismissed ones already left out).
        people: Catalog names by Jira account id.
        agent_label: Jira label that marks a ticket resolved by agents; ``None`` leaves
            ``agent_count`` as ``None`` in every row.

    Returns:
        One row per person, ordered by count (never by ``agent_count``).
    """
    items = list(resolved)
    counts = Counter(_person_name(item.issue, people) for item in items)
    ordered = sorted(counts.items(), key=lambda entry: person_order_key(*entry))
    return [
        PersonCount(
            name=name,
            count=count,
            agent_count=_agent_count_of(items, people, name, agent_label),
        )
        for name, count in ordered
    ]


def _agent_count_of(
    items: Iterable[_Resolved], people: Mapping[str, str], name: str, label: str | None
) -> int | None:
    """Count the distinct labeled tickets of one person, or ``None`` without a label."""
    if label is None:
        return None
    mine = (item.issue for item in items if _person_name(item.issue, people) == name)
    return len(_labeled_keys(mine, label))


def _daily_rows(
    counts: Counter[dt.date], date_from: dt.date, date_to: dt.date, today: dt.date
) -> list[DayCount]:
    """List working days (the whole week, or up to today in a month) plus days with resolved."""
    last_working_day = (
        date_to if (date_to - date_from).days < DAYS_PER_WEEK else min(date_to, today)
    )
    rows = []
    for offset in range((date_to - date_from).days + 1):
        day = date_from + dt.timedelta(days=offset)
        is_working_day = day.weekday() < FIRST_WEEKEND_WEEKDAY and day <= last_working_day
        if is_working_day or counts[day]:
            rows.append(DayCount(day=day, count=counts[day]))
    return rows


def _weekly_rows(
    counts: Counter[dt.date], date_from: dt.date, date_to: dt.date, today: dt.date
) -> list[DayCount]:
    """List one row per ISO week up to the current one, plus later weeks with resolved."""
    last_week = week_start(min(date_to, today))
    weeks = Counter[dt.date]()
    for day, count in counts.items():
        weeks[week_start(day)] += count
    rows = []
    week = week_start(date_from)
    while week <= week_start(date_to):
        if week <= last_week or weeks[week]:
            rows.append(DayCount(day=week, count=weeks[week]))
        week += dt.timedelta(days=DAYS_PER_WEEK)
    return rows


def is_weekly_range(date_from: dt.date, date_to: dt.date) -> bool:
    """Whether a period is longer than ``MONTH_MAX_DAYS`` days and is counted by week."""
    return (date_to - date_from).days + 1 > MONTH_MAX_DAYS


def _resolved_by_day(
    resolved: Iterable[_Resolved], date_from: dt.date, date_to: dt.date, today: dt.date
) -> list[DayCount]:
    """Count resolved issues per day, or per week when the period is longer than a month."""
    counts = Counter(item.day for item in resolved)
    if is_weekly_range(date_from, date_to):
        return _weekly_rows(counts, date_from, date_to, today)
    return _daily_rows(counts, date_from, date_to, today)


def _pending(section: SummarySection) -> PendingCounts:
    """Group open tickets: by name (deploy, blocked) first, then by status category.

    Dismissed tickets (``_is_dismissed``) are not pending and are skipped.
    """
    deploy = blocked = in_progress = todo = other = 0
    for issue in section.issues:
        if _is_dismissed(issue):
            continue
        status = _normalized(issue.status)
        if status in DEPLOY_STATUS_NAMES:
            deploy += 1
        elif status in BLOCKED_STATUS_NAMES:
            blocked += 1
        elif issue.status_category == IN_PROGRESS_CATEGORY:
            in_progress += 1
        elif issue.status_category == TO_DO_CATEGORY:
            todo += 1
        else:
            other += 1
    return PendingCounts(
        deploy=deploy, blocked=blocked, in_progress=in_progress, todo=todo, other=other
    )


def _story_bucket(issue: JiraIssue) -> str | None:
    """Return the bucket of an open story: blocked, development or QA, or ``None``.

    Blocked wins in any status category; development and QA only count for stories in the
    ``indeterminate`` category. Any other story belongs to no bucket and is not counted.
    """
    if _is_blocked_story(issue):
        return BLOCKED_BUCKET
    if issue.status_category != IN_PROGRESS_CATEGORY:
        return None
    status = _normalized(issue.status)
    if status in DEV_STATUS_NAMES:
        return DEVELOPMENT_BUCKET
    if status in QA_STATUS_NAMES:
        return QA_BUCKET
    return None


def _worked_total(buckets: Counter[str]) -> int:
    """Return development plus QA plus blocked stories."""
    return buckets[DEVELOPMENT_BUCKET] + buckets[QA_BUCKET] + buckets[BLOCKED_BUCKET]


def _progress_row(name: str, buckets: Counter[str], finished: int | None) -> StoryProgressRow:
    """Build a progress row, computing its total as development, QA and blocked."""
    return StoryProgressRow(
        name=name,
        development=buckets[DEVELOPMENT_BUCKET],
        qa=buckets[QA_BUCKET],
        blocked=buckets[BLOCKED_BUCKET],
        total=_worked_total(buckets),
        finished=finished,
    )


def _in_progress(
    open_stories: SummarySection,
    finished: Counter[str] | None,
    people: Mapping[str, str],
) -> InProgressSummary:
    """Split the open stories into blocked, development and QA, by assignee.

    The overall figures count every story, but the rows and the total row leave out the stories
    nobody is assigned to, so the total row is the sum of the rows. ``finished`` holds the stories
    finished in the period per assignee (without the unassigned ones), or ``None`` when that
    section is unusable (the rows then have no finished figure).
    """
    by_person: dict[str, Counter[str]] = defaultdict(Counter)
    overall: Counter[str] = Counter()
    assigned: Counter[str] = Counter()
    for issue in open_stories.issues:
        bucket = _story_bucket(issue)
        if bucket is None:
            continue
        overall[bucket] += 1
        if _is_unassigned(issue):
            continue
        by_person[_person_name(issue, people)][bucket] += 1
        assigned[bucket] += 1
    names = set(by_person) | set(finished or ())
    rows = [
        _progress_row(name, by_person[name], None if finished is None else finished[name])
        for name in names
    ]
    rows.sort(key=lambda row: (-row.total, row.name.casefold()))
    total_finished = None if finished is None else finished.total()
    return InProgressSummary(
        development=overall[DEVELOPMENT_BUCKET],
        qa=overall[QA_BUCKET],
        blocked=overall[BLOCKED_BUCKET],
        total=_worked_total(overall),
        rows=rows,
        total_row=_progress_row(ui_messages.TOTAL_HEADING, assigned, total_finished),
    )


def _story_row(item: _Resolved, people: Mapping[str, str]) -> StoryRow:
    """Build the row of a finished story; an epic without a summary counts as no epic."""
    return StoryRow(
        issue_key=item.issue.issue_key,
        summary=item.issue.summary,
        epic=item.issue.epic_summary or None,
        assignee=_person_name(item.issue, people),
        finished=item.day,
    )


@dataclass(frozen=True)
class PersonActivity:
    """Open and resolved tickets and stories of one person (or of the unassigned row)."""

    name: str
    tickets_open: int
    tickets_resolved: int
    stories_open: int
    stories_resolved: int


@dataclass(frozen=True)
class ActivityByPerson:
    """Per-person activity of the four sections, with the state of each section.

    Attributes:
        rows: People with data, most activity first and then by name (unassigned excluded).
        unassigned: The row of the issues nobody has taken, or ``None`` if it has no data.
        tickets_resolved: State of the resolved tickets section.
        tickets_open: State of the open tickets section.
        stories_resolved: State of the resolved stories section.
        stories_open: State of the open stories section.
    """

    rows: list[PersonActivity]
    unassigned: PersonActivity | None
    tickets_resolved: SectionState
    tickets_open: SectionState
    stories_resolved: SectionState
    stories_open: SectionState


def _activity_issues(
    section: SummarySection, date_from: dt.date, date_to: dt.date, *, resolved: bool
) -> list[JiraIssue]:
    """Return the issues of a section that count in the activity table.

    Args:
        section: One of the four summary sections; an unusable one adds nothing.
        date_from: First day of the period.
        date_to: Last day of the period.
        resolved: Whether to keep only the issues resolved in the period, or take them all.

    Returns:
        The issues that are not dismissed (and, if ``resolved``, resolved in the period).
    """
    if section.status is not IncidentsStatus.OK:
        return []
    candidates = (
        [item.issue for item in _resolved_in_period(section, date_from, date_to)]
        if resolved
        else section.issues
    )
    return [issue for issue in candidates if not _is_dismissed(issue)]


@dataclass(frozen=True)
class ResolutionGroup:
    """Resolution times of one group of tickets.

    Attributes:
        count: Tickets of the group, whether or not they have a usable duration.
        median: Median of ``deployed - created`` over the usable durations, or ``None`` if none.
        mean: Average of ``deployed - created`` over the usable durations, or ``None`` if none.
    """

    count: int
    median: dt.timedelta | None
    mean: dt.timedelta | None


class ResolutionKind(StrEnum):
    """Kind of a resolved ticket, decided by its labels."""

    DOCUMENTS = "documents"
    MAIL = "mail"
    OTHER = "other"


DOCUMENTS_BLOCK_LABEL = "LLT_Bloqueo_Documentos"
MAIL_BLOCK_LABEL = "LLT_Bloqueo_Mail"
RESOLUTION_KIND_LABELS = (
    (ResolutionKind.DOCUMENTS, DOCUMENTS_BLOCK_LABEL),
    (ResolutionKind.MAIL, MAIL_BLOCK_LABEL),
)


def resolution_kind(issue: JiraIssue) -> ResolutionKind:
    """Return the kind of a ticket: the first of ``RESOLUTION_KIND_LABELS`` it carries, else other.

    The order of ``RESOLUTION_KIND_LABELS`` is the priority, so a ticket with both block labels
    counts as documents.
    """
    for kind, label in RESOLUTION_KIND_LABELS:
        if _has_label(issue, label):
            return kind
    return ResolutionKind.OTHER


@dataclass(frozen=True)
class ResolutionKindTimes:
    """Resolution times of one kind of ticket, split between agents and people.

    Attributes:
        kind: The kind of the tickets.
        agents: Tickets of the kind that carry the agent label.
        people: The rest of the tickets of the kind.
    """

    kind: ResolutionKind
    agents: ResolutionGroup
    people: ResolutionGroup


@dataclass(frozen=True)
class ResolutionTimes:
    """Resolution times of the resolved tickets by kind, then by agents and people.

    Attributes:
        kinds: One entry per ``ResolutionKind``, always all of them, in the order of the enum.
        tickets_resolved: State of the resolved tickets section.
        missing_deploy: Tickets of the base with no usable deploy date (0 if the section is
            unavailable).
    """

    kinds: tuple[ResolutionKindTimes, ...]
    tickets_resolved: SectionState
    missing_deploy: int


def _resolution_duration(issue: JiraIssue) -> dt.timedelta | None:
    """Return ``deployed - created``, or ``None`` if a date is unusable or goes backwards."""
    created = _aware_moment(issue.created)
    deployed = _aware_moment(issue.deployed)
    if created is None or deployed is None or deployed < created:
        return None
    return deployed - created


def _resolution_group(count: int, durations: list[dt.timedelta]) -> ResolutionGroup:
    """Summarize a group as its ticket count and the median and mean of its durations."""
    if not durations:
        return ResolutionGroup(count, None, None)
    seconds = [duration.total_seconds() for duration in durations]
    return ResolutionGroup(
        count,
        dt.timedelta(seconds=statistics.median(seconds)),
        dt.timedelta(seconds=statistics.mean(seconds)),
    )


def build_resolution_times(
    issues: SummaryIssues, date_from: dt.date, date_to: dt.date, agent_label: str
) -> ResolutionTimes:
    """Compare how long agents and people took to take each kind of ticket to «En Deploy».

    Uses the base of "Tickets resueltos": resolved in the period in Santiago time, dismissed
    ones left out, each key once. Each ticket goes to its ``resolution_kind`` and, inside it, is the
    agents' if it carries ``agent_label``. Every ticket counts in its group; the duration is
    ``deployed - created`` (the first move to «En Deploy») and a ticket whose duration is not
    usable stays out of the median and the mean. Tickets with no usable deploy date are counted in
    ``missing_deploy``, unlike those whose deploy goes before their creation. An unusable section
    adds nothing.

    Args:
        issues: The four summary sections; only the resolved tickets are read.
        date_from: First day of the period.
        date_to: Last day of the period.
        agent_label: The configured Jira label of the agent.

    Returns:
        The count, median and mean of each group of each kind, the tickets without a deploy date
        and the state of the section.
    """
    candidates = _activity_issues(issues.tickets_resolved, date_from, date_to, resolved=True)
    unique = {issue.issue_key: issue for issue in candidates}
    groups: dict[ResolutionKind, tuple[list[JiraIssue], list[JiraIssue]]] = {
        kind: ([], []) for kind in ResolutionKind
    }
    missing_deploy = 0
    for issue in unique.values():
        agents, people = groups[resolution_kind(issue)]
        (agents if _has_label(issue, agent_label) else people).append(issue)
        if _aware_moment(issue.deployed) is None:
            missing_deploy += 1

    def group(tickets: list[JiraIssue]) -> ResolutionGroup:
        durations = [d for d in map(_resolution_duration, tickets) if d is not None]
        return _resolution_group(len(tickets), durations)

    return ResolutionTimes(
        tuple(
            ResolutionKindTimes(kind, group(agents), group(people))
            for kind, (agents, people) in groups.items()
        ),
        _state(issues.tickets_resolved),
        missing_deploy,
    )


def build_person_activity(
    issues: SummaryIssues,
    date_from: dt.date,
    date_to: dt.date,
    people: Mapping[str, str],
) -> ActivityByPerson:
    """Split the open and resolved tickets and stories by person.

    Uses the same rules as ``build_team_summary``: resolved means resolved in the period in
    Santiago time, dismissed issues never count, and the person is the catalog name. Issues
    assigned to an account that is not in ``people`` (outside the catalog, inactive or with no
    account) get no row and do not fall into "Sin asignar", which holds only the issues with
    neither assignee account nor name. A section that is not usable adds nothing.

    Args:
        issues: The four summary sections.
        date_from: First day of the period.
        date_to: Last day of the period.
        people: Names of the admitted people by Jira account id.

    Returns:
        The rows of the people ordered by ``person_order_key`` over the sum of their figures, the
        unassigned row apart, and the state of each section.
    """
    columns = (
        _activity_issues(issues.tickets_open, date_from, date_to, resolved=False),
        _activity_issues(issues.tickets_resolved, date_from, date_to, resolved=True),
        _activity_issues(issues.stories_open, date_from, date_to, resolved=False),
        _activity_issues(issues.stories_resolved, date_from, date_to, resolved=True),
    )
    figures: dict[str, list[int]] = defaultdict(lambda: [0] * len(columns))
    for index, column in enumerate(columns):
        for issue in column:
            if _is_listed(issue, people):
                figures[_person_name(issue, people)][index] += 1
    rows = [PersonActivity(name, *counts) for name, counts in figures.items()]
    unassigned = next((row for row in rows if row.name == ui_messages.UNASSIGNED_HEADING), None)
    named = sorted(
        (row for row in rows if row is not unassigned),
        key=lambda row: person_order_key(
            row.name,
            row.tickets_open + row.tickets_resolved + row.stories_open + row.stories_resolved,
        ),
    )
    return ActivityByPerson(
        rows=named,
        unassigned=unassigned,
        tickets_resolved=_state(issues.tickets_resolved),
        tickets_open=_state(issues.tickets_open),
        stories_resolved=_state(issues.stories_resolved),
        stories_open=_state(issues.stories_open),
    )


def build_team_summary(
    issues: SummaryIssues,
    date_from: dt.date,
    date_to: dt.date,
    today: dt.date,
    people: Mapping[str, str],
    *,
    priority_label: str | None = None,
    agent_label: str | None = None,
) -> TeamSummary:
    """Classify the issues of the four sections and compute the summary figures.

    A ticket resolved in the period with a status in ``DISMISSED_STATUS_NAMES`` is listed as
    dismissed and does not count; a story with such a status is not a finished story. The daily
    breakdown is by working day (the whole week, or up to ``today`` in a month, plus any day with
    resolved issues) for periods of up to a month, and by ISO week for longer ones, so the total is
    always the sum of the rows. A section that is not usable leaves its figures as ``None`` and its
    lists empty, without affecting the others. With ``priority_label``,
    ``prioritized_count`` is the number of distinct tickets with that label that are pending or
    resolved in the period (``None`` if either ticket section is unusable). With ``agent_label``,
    ``agent_resolved_keys`` lists the distinct tickets of the resolved count that carry that label
    (by resolution day, then by natural key order) and ``agent_resolved_count`` is its length;
    both are ``None`` if the resolved section is unusable.

    Args:
        issues: The four sections read from Jira.
        date_from: First day of the period, included.
        date_to: Last day of the period, included.
        today: Current day in Santiago.
        people: Names of the catalog people by Jira account id.
        priority_label: Jira label that marks a prioritized ticket; ``None`` disables the count.
        agent_label: Jira label that marks a ticket resolved by agents; ``None`` disables the count.

    Returns:
        The classified summary.
    """
    tickets_state = _state(issues.tickets_resolved)
    stories_state = _state(issues.stories_resolved)
    tickets = _resolved_in_period(issues.tickets_resolved, date_from, date_to)
    stories = _resolved_in_period(issues.stories_resolved, date_from, date_to)
    counted_tickets = [item for item in tickets if not _is_dismissed(item.issue)]
    counted_stories = [item for item in stories if not _is_dismissed(item.issue)]
    agent_keys = (
        _labeled_keys_in_order(counted_tickets, agent_label)
        if agent_label is not None and tickets_state.available
        else None
    )
    finished_by_person: Counter[str] = Counter(
        _person_name(item.issue, people)
        for item in counted_stories
        if not _is_unassigned(item.issue)
    )
    open_tickets_state = _state(issues.tickets_open)
    open_stories_state = _state(issues.stories_open)
    prioritized_usable = tickets_state.available and open_tickets_state.available
    return TeamSummary(
        tickets_resolved_state=tickets_state,
        tickets_open_state=open_tickets_state,
        stories_resolved_state=stories_state,
        stories_open_state=open_stories_state,
        resolved_count=len(counted_tickets) if tickets_state.available else None,
        resolved_by_day=(
            _resolved_by_day(counted_tickets, date_from, date_to, today)
            if tickets_state.available
            else []
        ),
        resolved_by_person=(
            _by_person(counted_tickets, people, agent_label=agent_label)
            if tickets_state.available
            else []
        ),
        dismissed=[item.issue for item in tickets if _is_dismissed(item.issue)]
        if tickets_state.available
        else [],
        pending=_pending(issues.tickets_open) if open_tickets_state.available else None,
        finished_count=len(counted_stories) if stories_state.available else None,
        finished_stories=(
            [_story_row(item, people) for item in counted_stories]
            if stories_state.available
            else []
        ),
        in_progress=(
            _in_progress(
                issues.stories_open, finished_by_person if stories_state.available else None, people
            )
            if open_stories_state.available
            else None
        ),
        unassigned_todo_stories=(
            _unassigned_todo_count(issues.stories_open) if open_stories_state.available else None
        ),
        blocked_stories=(
            _blocked_stories_count(issues.stories_open) if open_stories_state.available else None
        ),
        prioritized_enabled=priority_label is not None,
        prioritized_count=(
            _prioritized_count(issues.tickets_open, tickets, priority_label)
            if priority_label is not None and prioritized_usable
            else None
        ),
        agent_resolved_enabled=agent_label is not None,
        agent_resolved_count=len(agent_keys) if agent_keys is not None else None,
        agent_resolved_keys=agent_keys,
    )
