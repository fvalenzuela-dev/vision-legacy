"""Dashboard view: the per-person activity table, already formatted for the template.

Everything here is pure. The figures come from ``team_summary.build_person_activity`` and a
section that cannot be used shows the empty-cell text in its column, also in the total row.
The rows are the admitted people (active in the catalog) and "Sin asignar"; the total row sums
those visible rows.
"""

from dataclasses import dataclass

from radar_equipo.jira.incidents import SummaryIssues, SummaryReason
from radar_equipo.jira.team_summary import ActivityByPerson, PersonActivity, SectionState
from radar_equipo.web import ui_messages
from radar_equipo.web.stats_jira_view import figure_text, section_alerts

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
class DashboardView:
    """What the dashboard draws: a problem text, the alerts, the rows and the total row."""

    problem: str | None
    alerts: list[tuple[str, str]]
    rows: list[DashboardRow]
    total: DashboardRow | None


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


def build_dashboard(issues: SummaryIssues, activity: ActivityByPerson) -> DashboardView:
    """Format the per-person activity for the dashboard template.

    Args:
        issues: The four summary sections, for their failures, notices and reasons.
        activity: The per-person figures and the state of each section.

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
    )
