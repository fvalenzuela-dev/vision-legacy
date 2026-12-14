"""Dashboard view: the per-person activity table, already formatted for the template.

Everything here is pure. The figures come from ``team_summary.build_person_activity`` and a
section that cannot be used shows the empty-cell text in its column, also in the total row.
The rows are the admitted people (active in the catalog) and "Sin asignar"; the total row sums
those visible rows.
"""

import datetime as dt
from dataclasses import dataclass

from radar_equipo.jira.incidents import SummaryIssues, SummaryReason
from radar_equipo.jira.team_summary import (
    ActivityByPerson,
    PersonActivity,
    ResolutionGroup,
    ResolutionKind,
    ResolutionTimes,
    SectionState,
)
from radar_equipo.web import ui_messages
from radar_equipo.web.stats_jira_view import figure_text, section_alerts, section_error_text

ALERT_INFO = "info"
KIND_LABELS = {
    ResolutionKind.DOCUMENTS: ui_messages.DOCUMENTS_BLOCK_KIND_LABEL,
    ResolutionKind.MAIL: ui_messages.MAIL_BLOCK_KIND_LABEL,
    ResolutionKind.OTHER: ui_messages.OTHER_KIND_LABEL,
}
SINGLE_TICKET = 1
SECONDS_PER_MINUTE = 60
MINUTES_PER_HOUR = 60
MINUTES_PER_DAY = 1440


@dataclass(frozen=True)
class DashboardRow:
    """One row of the table with every cell already written."""

    label: str
    tickets_open: str
    tickets_resolved: str
    stories_open: str
    stories_resolved: str


@dataclass(frozen=True)
class ResolutionRow:
    """One group of the resolution times table with every cell already written."""

    kind: str
    label: str
    tickets: str
    median: str
    mean: str


@dataclass(frozen=True)
class ResolutionTimesView:
    """The resolution times table and its notices.

    ``alert`` is set if the resolved search failed; ``warning`` counts the tickets without a
    deploy date.
    """

    rows: list[ResolutionRow]
    alert: str | None
    warning: str | None = None


@dataclass(frozen=True)
class DashboardView:
    """What the dashboard draws: a problem text, the alerts, the rows and the total row.

    ``resolution_times`` is ``None`` when there is no agent label (or no Jira).
    """

    problem: str | None
    alerts: list[tuple[str, str]]
    rows: list[DashboardRow]
    total: DashboardRow | None
    resolution_times: ResolutionTimesView | None = None


def _row(label: str, counts: tuple[int, int, int, int], states: list[SectionState]) -> DashboardRow:
    """Write a row; the column of a section that is not available shows the empty text."""
    cells = [
        figure_text(count if state.available else None)
        for count, state in zip(counts, states, strict=True)
    ]
    return DashboardRow(label, *cells)


def _counts(row: PersonActivity) -> tuple[int, int, int, int]:
    """Return the four figures of a row in column order."""
    return (row.tickets_open, row.tickets_resolved, row.stories_open, row.stories_resolved)


def _totals(people: list[PersonActivity]) -> tuple[int, int, int, int]:
    """Sum every row by column."""
    return (
        sum(person.tickets_open for person in people),
        sum(person.tickets_resolved for person in people),
        sum(person.stories_open for person in people),
        sum(person.stories_resolved for person in people),
    )


def duration_text(value: dt.timedelta | None) -> str:
    """Write a duration as ``2 d 4 h``, ``5 h 30 min`` or ``45 min`` (``—`` without data).

    The value is rounded to minutes; the zero minor unit is left out.
    """
    if value is None:
        return ui_messages.EMPTY_CELL_TEXT
    minutes = round(value.total_seconds() / SECONDS_PER_MINUTE)
    days, rest = divmod(minutes, MINUTES_PER_DAY)
    hours, mins = divmod(rest, MINUTES_PER_HOUR)
    if days:
        units = [(days, ui_messages.DURATION_DAYS_UNIT), (hours, ui_messages.DURATION_HOURS_UNIT)]
    elif hours:
        units = [
            (hours, ui_messages.DURATION_HOURS_UNIT),
            (mins, ui_messages.DURATION_MINUTES_UNIT),
        ]
    else:
        units = [(mins, ui_messages.DURATION_MINUTES_UNIT)]
    return " ".join(
        f"{amount} {unit}" for index, (amount, unit) in enumerate(units) if not index or amount
    )


def _resolution_row(
    kind: str, label: str, group: ResolutionGroup, available: bool
) -> ResolutionRow:
    """Write a group row; an unavailable section shows the empty text in every cell."""
    if not available:
        empty = ui_messages.EMPTY_CELL_TEXT
        return ResolutionRow(kind, label, empty, empty, empty)
    return ResolutionRow(
        kind, label, str(group.count), duration_text(group.median), duration_text(group.mean)
    )


def _resolution_view(issues: SummaryIssues, times: ResolutionTimes) -> ResolutionTimesView:
    """Format the agents and people rows of every kind and, if the search failed, its error."""
    available = times.tickets_resolved.available
    rows = []
    for item in times.kinds:
        kind = KIND_LABELS[item.kind]
        rows.append(
            _resolution_row(kind, ui_messages.AGENT_RESOLVED_GROUP_LABEL, item.agents, available)
        )
        rows.append(
            _resolution_row(kind, ui_messages.PEOPLE_RESOLVED_GROUP_LABEL, item.people, available)
        )
    warn = available and times.missing_deploy > 0
    return ResolutionTimesView(
        rows=rows,
        alert=None if available else section_error_text(issues.tickets_resolved),
        warning=(_missing_deploy_text(times.missing_deploy) if warn else None),
    )


def _missing_deploy_text(count: int) -> str:
    """Return the warning about tickets without a deploy date, singular for one ticket."""
    template = (
        ui_messages.DASHBOARD_RESOLUTION_MISSING_DEPLOY_SINGULAR_TEXT
        if count == SINGLE_TICKET
        else ui_messages.DASHBOARD_RESOLUTION_MISSING_DEPLOY_TEXT
    )
    return template.format(count=count)


def build_dashboard(
    issues: SummaryIssues,
    activity: ActivityByPerson,
    *,
    resolution_times: ResolutionTimes | None = None,
) -> DashboardView:
    """Format the per-person activity for the dashboard template.

    Args:
        issues: The four summary sections, for their failures, notices and reasons.
        activity: The per-person figures and the state of each section.
        resolution_times: The resolution times of agents and people, or ``None`` to omit them.

    Returns:
        The view: without Jira only ``problem``; otherwise the alerts, the people rows followed by
        the unassigned row, and the total row that sums every row by column.
    """
    if issues.tickets_resolved.reason is SummaryReason.NO_JIRA:
        return DashboardView(ui_messages.JIRA_NOT_CONFIGURED_TEXT, [], [], None)
    states = [
        activity.tickets_open,
        activity.tickets_resolved,
        activity.stories_open,
        activity.stories_resolved,
    ]
    alerts = section_alerts(issues)
    stories_missing = SummaryReason.NO_HISTORY_JQL in (
        issues.stories_open.reason,
        issues.stories_resolved.reason,
    )
    if stories_missing:
        alerts.append((ALERT_INFO, ui_messages.STORIES_NOT_CONFIGURED_TEXT))
    people = [*activity.rows, *([activity.unassigned] if activity.unassigned else [])]
    return DashboardView(
        problem=None,
        alerts=alerts,
        rows=[_row(person.name, _counts(person), states) for person in people],
        total=_row(ui_messages.TOTAL_HEADING, _totals(people), states),
        resolution_times=(
            None if resolution_times is None else _resolution_view(issues, resolution_times)
        ),
    )
