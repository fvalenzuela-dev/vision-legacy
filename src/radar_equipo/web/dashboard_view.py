"""Dashboard view: the per-person activity table, already formatted for the template.

Everything here is pure. The figures come from ``team_summary.build_person_activity`` and a
section that cannot be used shows the empty-cell text in its column, also in the total row.
The rows are the admitted people (active in the catalog) and "Sin asignar"; the total row sums
those visible rows.
"""

from dataclasses import dataclass, field

from radar_equipo.jira.incidents import SummaryIssues, SummaryReason, browse_url
from radar_equipo.jira.team_summary import (
    ActivityByPerson,
    PersonActivity,
    SectionState,
    UnassignedIssue,
    unassigned_open_issues,
)
from radar_equipo.web import ui_messages
from radar_equipo.web.stats_jira_view import figure_text, section_alerts
from radar_equipo.web.ticket_dates import format_ticket_date

ALERT_INFO = "info"


@dataclass(frozen=True)
class DashboardRow:
    """One row of the table with every cell already written."""

    label: str
    tickets_open: str
    tickets_resolved: str
    stories_open: str
    stories_resolved: str


@dataclass(frozen=True)
class UnassignedRow:
    """One open ticket or story nobody has taken, with every cell already written."""

    issue_key: str
    url: str
    summary: str
    kind: str
    status: str
    created: str


@dataclass(frozen=True)
class DashboardView:
    """What the dashboard draws: a problem text, the alerts, the rows, the total and unassigned."""

    problem: str | None
    alerts: list[tuple[str, str]]
    rows: list[DashboardRow]
    total: DashboardRow | None
    unassigned_rows: list[UnassignedRow] = field(default_factory=list)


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


def _unassigned_row(item: UnassignedIssue, base_url: str) -> UnassignedRow:
    """Write the row of an unassigned issue; the kind comes from its section, not its type."""
    kind = ui_messages.UNASSIGNED_KIND_STORY if item.story else ui_messages.UNASSIGNED_KIND_TICKET
    issue = item.issue
    return UnassignedRow(
        issue_key=issue.issue_key,
        url=browse_url(base_url, issue.issue_key),
        summary=issue.summary,
        kind=kind,
        status=issue.status,
        created=format_ticket_date(issue.created),
    )


def build_dashboard(
    issues: SummaryIssues, activity: ActivityByPerson, *, base_url: str = ""
) -> DashboardView:
    """Format the per-person activity for the dashboard template.

    Args:
        issues: The four summary sections, for their failures, notices and reasons.
        activity: The per-person figures and the state of each section.
        base_url: The Jira site URL, for the links of the unassigned issues.

    Returns:
        The view: without Jira only ``problem``; otherwise the alerts, the people rows followed by
        the unassigned row, the total row that sums every row by column and the open issues
        without assignee, oldest first.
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
        unassigned_rows=[
            _unassigned_row(item, base_url) for item in unassigned_open_issues(issues)
        ],
    )
