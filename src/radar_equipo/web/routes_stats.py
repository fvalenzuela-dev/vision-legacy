"""Statistics screen: team, member and requester figures, with CSV export."""

import datetime as dt
from collections.abc import Callable
from enum import StrEnum
from functools import partial
from typing import Annotated, NamedTuple
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.orm import Session

from radar_equipo.config import Settings
from radar_equipo.domain import catalog, periods, records, stats, summary
from radar_equipo.jira.connection import error_text
from radar_equipo.jira.incidents import (
    IncidentService,
    IncidentsStatus,
    IncidentsView,
    ticket_total,
)
from radar_equipo.jira.jql import LABELS, JiraFilter
from radar_equipo.jira.team_summary import build_team_summary
from radar_equipo.web import csv_export, stats_jira_view, ui_messages
from radar_equipo.web.deps import get_clock, get_incident_service, get_session, get_settings
from radar_equipo.web.routes_incidents import (
    DEFAULT_FILTER,
    JiraRequestError,
    parse_offered_filter,
)
from radar_equipo.web.routes_records import optional_int
from radar_equipo.web.routes_settings import templates

STATS_PATH = "/stats"
EXPORT_PATH = f"{STATS_PATH}/export.csv"
SUMMARY_PATH = f"{STATS_PATH}/summary.json"
JSON_MEDIA_TYPE = "application/json"
JSON_INDENT = 2
STATS_TEMPLATE = "stats.html"
MINUTES_PER_HOUR = 60
DECIMALS = 1

router = APIRouter()
SessionDep = Annotated[Session, Depends(get_session)]
ClockDep = Annotated[records.Clock, Depends(get_clock)]
RawQuery = Annotated[str, Query()]
STATS_PERIODS = (
    periods.RecordPeriod.CURRENT_WEEK,
    periods.RecordPeriod.CURRENT_MONTH,
    periods.RecordPeriod.CURRENT_YEAR,
)
DEFAULT_PERIOD = periods.RecordPeriod.CURRENT_MONTH
PERIOD_OPTIONS = [
    (chosen.value, ui_messages.RECORD_PERIOD_LABELS[chosen]) for chosen in STATS_PERIODS
]
STATS_FILTERS = (
    JiraFilter.OPEN,
    JiraFilter.WEEK,
    JiraFilter.MONTH,
    JiraFilter.YEAR,
    JiraFilter.RANGE,
)
FILTER_OPTION_LABELS = {
    jira_filter: LABELS.get(jira_filter, ui_messages.FILTER_OPTION_RANGE)
    for jira_filter in STATS_FILTERS
}
JiraFilterQuery = Annotated[str, Query()]
ServiceDep = Annotated[IncidentService, Depends(get_incident_service)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


class StatsSection(StrEnum):
    """Section of the statistics that can be exported to CSV."""

    BY_KIND = "by_kind"
    BY_MEMBER = "by_member"
    REQUESTERS = "requesters"
    WEEKLY = "weekly"


class CsvTable(NamedTuple):
    """Headers and rows of one CSV file."""

    headers: list[str]
    rows: list[list[csv_export.Cell]]


class StatsRequestError(Exception):
    """Raised when the request of the statistics screen is not valid; the text is Spanish."""


def format_decimal(value: float) -> str:
    """Write a number with one decimal and a comma, as in Chile (``85.7`` becomes ``85,7``)."""
    return f"{value:.{DECIMALS}f}".replace(".", ui_messages.DECIMAL_SEPARATOR)


def format_percent(value: float) -> str:
    """Write a percentage such as ``85,7 %``."""
    return ui_messages.PERCENT_FORMAT.format(value=format_decimal(value))


def format_hours(person_minutes: int) -> str:
    """Write minutes as hours with one decimal and a comma."""
    return format_decimal(person_minutes / MINUTES_PER_HOUR)


def format_share(item: stats.KindStats) -> str:
    """Write the minutes of a kind with their share, such as ``30 min (33,3 %)``."""
    return ui_messages.SHARE_FORMAT.format(
        minutes=item.person_minutes, percent=format_decimal(item.percent)
    )


def _kind_label(kind: records.RecordKind) -> str:
    """Return the Spanish label of a record kind."""
    return ui_messages.KIND_LABELS[kind.value]


def _resolve_period(raw_period: str, clock: records.Clock) -> tuple[dt.date, dt.date]:
    """Read the period of the request; blank means the current month (Santiago day).

    Raises:
        ValueError: If the period is not one of ``STATS_PERIODS``.
        OverflowError: If the period reaches beyond the last calendar day.
    """
    chosen = periods.RecordPeriod(raw_period.strip() or DEFAULT_PERIOD)
    bounds = periods.period_bounds(chosen, records.santiago_today(clock))
    if chosen not in STATS_PERIODS or bounds is None:
        raise ValueError(chosen)
    return bounds


def _run_for_period[T](
    raw_period: str, clock: records.Clock, query: Callable[[dt.date, dt.date], T]
) -> T:
    """Run ``query`` over the requested period, translating its errors into Spanish texts.

    Raises:
        StatsRequestError: With a Spanish text if the period is not offered or reaches beyond the
            last calendar day.
    """
    try:
        date_from, date_to = _resolve_period(raw_period, clock)
    except (ValueError, OverflowError) as error:
        raise StatsRequestError(ui_messages.INVALID_STATS_PERIOD_ERROR) from error
    return query(date_from, date_to)


def _load_report(session: Session, clock: records.Clock, raw_period: str) -> stats.StatsReport:
    """Compute the statistics of the requested period.

    Raises:
        StatsRequestError: With a Spanish text if the period is not valid.
    """
    return _run_for_period(raw_period, clock, partial(stats.compute_stats, session))


def _jira_filter(raw_filter: str) -> JiraFilter:
    """Read the Jira filter of a request.

    Raises:
        StatsRequestError: With a Spanish text if it is not one of the closed set.
    """
    try:
        return parse_offered_filter(raw_filter, STATS_FILTERS)
    except JiraRequestError as error:
        raise StatsRequestError(str(error)) from error


class JiraCounts(NamedTuple):
    """Ticket counts per person for the statistics screen, or the reason there are none."""

    rows: list[tuple[str, int]]
    warnings: list[str]
    problem: str | None


def _jira_counts(view: IncidentsView) -> JiraCounts:
    """Count the tickets of every section of a view.

    Every person of the catalog with an account appears, then the unassigned tickets and those of
    people outside the catalog. A view without data gives a Spanish ``problem`` text instead.
    """
    if view.status is IncidentsStatus.NOT_CONFIGURED:
        return JiraCounts([], [], ui_messages.JIRA_NOT_CONFIGURED_TEXT)
    if view.status is IncidentsStatus.ERROR:
        problem = error_text(view.error_kind, view.error_message) if view.error_kind else None
        return JiraCounts([], [], problem or ui_messages.JIRA_UNAVAILABLE_TEXT)
    rows = [(section.name, len(section.tickets)) for section in view.people]
    rows.append((ui_messages.UNASSIGNED_HEADING, len(view.unassigned)))
    outside = sum(len(group.tickets) for group in view.outside)
    rows.append((ui_messages.OUTSIDE_COUNT_LABEL, outside))
    return JiraCounts(rows, view.warnings, None)


def _pick_members(
    report: stats.StatsReport, raw_person_id: str | None
) -> tuple[list[stats.MemberStats], int | None]:
    """Return the members to show and the chosen person id (``None`` means everyone).

    A person who is not in the report (for example an inactive one with no records in the period)
    gives everyone, so changing the period never leaves the screen with an invalid person.

    Args:
        report: Statistics of the period.
        raw_person_id: Value of the ``person_id`` parameter; blank or missing means everyone.

    Raises:
        StatsRequestError: If the id is not a whole number.
    """
    try:
        person_id = optional_int(raw_person_id or "")
    except ValueError as error:
        raise StatsRequestError(ui_messages.INVALID_STATS_PERSON_ERROR) from error
    if person_id is None:
        return report.members, None
    chosen = [member for member in report.members if member.person_id == person_id]
    if not chosen:
        return report.members, None
    return chosen, person_id


def _export_urls(period: str) -> dict[str, str]:
    """Return the CSV export link of every section for the period on screen."""
    return {
        section.value: f"{EXPORT_PATH}?" + urlencode({"section": section.value, "period": period})
        for section in StatsSection
    }


def _summary_url(period: str, jira_filter: str) -> str:
    """Return the link that downloads the JSON summary of the period and filter on screen."""
    return f"{SUMMARY_PATH}?{urlencode({'period': period, 'jira_filter': jira_filter})}"


def _by_kind_table(report: stats.StatsReport) -> CsvTable:
    """Build the CSV of the team breakdown by kind."""
    return CsvTable(
        [
            ui_messages.KIND_LEGEND,
            ui_messages.RECORDS_HEADING,
            ui_messages.PERSON_MINUTES_HEADING,
            ui_messages.PERCENT_HEADING,
        ],
        [
            [_kind_label(item.kind), item.count, item.person_minutes, format_decimal(item.percent)]
            for item in report.team.by_kind
        ],
    )


def _by_member_table(report: stats.StatsReport) -> CsvTable:
    """Build the CSV with one row per member and their minutes by kind."""
    headers = [
        ui_messages.PERSON_FILTER_LABEL,
        ui_messages.STATE_HEADING,
        ui_messages.RECORDS_HEADING,
        ui_messages.MINUTES_HEADING,
        *[
            ui_messages.KIND_MINUTES_HEADING.format(label=_kind_label(kind))
            for kind in records.RecordKind
        ],
    ]
    rows: list[list[csv_export.Cell]] = [
        [
            member.name,
            ui_messages.ACTIVE_STATUS if member.active else ui_messages.INACTIVE_STATUS,
            member.record_count,
            member.minutes,
            *[item.person_minutes for item in member.by_kind],
        ]
        for member in report.members
    ]
    return CsvTable(headers, rows)


def _requesters_table(report: stats.StatsReport) -> CsvTable:
    """Build the CSV of the top requesters."""
    return CsvTable(
        [
            ui_messages.REQUESTER_LABEL,
            ui_messages.RECORDS_HEADING,
            ui_messages.PERSON_MINUTES_HEADING,
        ],
        [[item.requester, item.record_count, item.person_minutes] for item in report.requesters],
    )


def _weekly_table(report: stats.StatsReport) -> CsvTable:
    """Build the CSV of the weekly series, with a total column."""
    headers = [
        ui_messages.WEEK_HEADING,
        *[_kind_label(kind) for kind in records.RecordKind],
        ui_messages.TOTAL_HEADING,
    ]
    rows: list[list[csv_export.Cell]] = [
        [
            week.week_start.isoformat(),
            *[week.by_kind[kind] for kind in records.RecordKind],
            sum(week.by_kind.values()),
        ]
        for week in report.weekly
    ]
    return CsvTable(headers, rows)


SECTION_BUILDERS: dict[StatsSection, Callable[[stats.StatsReport], CsvTable]] = {
    StatsSection.BY_KIND: _by_kind_table,
    StatsSection.BY_MEMBER: _by_member_table,
    StatsSection.REQUESTERS: _requesters_table,
    StatsSection.WEEKLY: _weekly_table,
}


def _context(
    report: stats.StatsReport | None,
    members: list[stats.MemberStats],
    *,
    period: str,
    selected_person_id: int | None = None,
    error: str | None = None,
    jira_filter: str = DEFAULT_FILTER,
    jira_counts: JiraCounts | None = None,
    jira_view: IncidentsView | None = None,
    jira_summary: stats_jira_view.JiraSummaryView | None = None,
    warroom: stats_jira_view.Warroom | None = None,
) -> dict[str, object]:
    """Build the template context of the stats page."""
    return {
        "jira_filter": jira_filter,
        "jira_filters": STATS_FILTERS,
        "filter_labels": FILTER_OPTION_LABELS,
        "jira_counts": jira_counts,
        "totals": stats.period_totals(report) if report else None,
        "ticket_total": ticket_total(jira_view) if jira_view else None,
        "ticket_truncated": jira_view.truncated if jira_view else False,
        "ticket_label": jira_view.label if jira_view else "",
        "jira_summary": jira_summary,
        "warroom": warroom,
        "summary_url": _summary_url(period, jira_filter) if report else "",
        "report": report,
        "members": members,
        "period": period,
        "period_options": PERIOD_OPTIONS,
        "selected_person_id": selected_person_id,
        "error": error,
        "stats_path": STATS_PATH,
        "export_urls": _export_urls(period) if report else {},
        "kinds": list(records.RecordKind),
        "format_decimal": format_decimal,
        "format_percent": format_percent,
        "format_hours": format_hours,
        "format_share": format_share,
        "kind_label": _kind_label,
        "ui": ui_messages,
    }


@router.get(STATS_PATH, response_class=HTMLResponse)
def show_stats(
    request: Request,
    session: SessionDep,
    clock: ClockDep,
    service: ServiceDep,
    settings: SettingsDep,
    period: RawQuery = "",
    person_id: str | None = None,
    jira_filter: JiraFilterQuery = "",
) -> HTMLResponse:
    """Show the statistics of a period; HTMX requests get the full page too.

    The page also shows the Jira summary of the period (resolved, finished, dismissed and pending
    figures, resolved by day and person, and the source), the Warroom (emergency records) and
    counts the tickets of the Jira snapshot per person for ``jira_filter`` (default
    ``open``, with the period dates for ``range``). The period is one of ``STATS_PERIODS`` (blank
    means the current month); ``from`` and ``to`` are ignored. A person who is not in the period
    shows everyone. Invalid periods, filters or person ids that are not whole numbers give status
    400 with a Spanish message in the page.
    """
    try:
        report = _load_report(session, clock, period)
        members, selected = _pick_members(report, person_id)
        chosen_filter = _jira_filter(jira_filter)
    except StatsRequestError as error:
        context = _context(None, [], period=period, error=str(error))
        return templates.TemplateResponse(
            request, STATS_TEMPLATE, context, status_code=status.HTTP_400_BAD_REQUEST
        )
    view = service.get_incidents(chosen_filter, report.date_from, report.date_to)
    issues = service.get_summary_issues(report.date_from, report.date_to)
    chosen_period = periods.RecordPeriod(period.strip() or DEFAULT_PERIOD)
    team = build_team_summary(
        issues,
        report.date_from,
        report.date_to,
        records.santiago_today(clock),
        {
            person.jira_account_id: person.name
            for person in catalog.list_people(session)
            if person.jira_account_id
        },
    )
    context = _context(
        report,
        members,
        period=chosen_period.value,
        selected_person_id=selected,
        jira_filter=chosen_filter.value,
        jira_counts=_jira_counts(view),
        jira_view=view,
        jira_summary=stats_jira_view.build_jira_summary(
            issues,
            team,
            chosen_period,
            report.date_from,
            report.date_to,
            settings.jira_base_url or "",
        ),
        warroom=stats_jira_view.build_warroom(session, report),
    )
    return templates.TemplateResponse(request, STATS_TEMPLATE, context)


@router.get(EXPORT_PATH)
def export_stats(
    session: SessionDep,
    clock: ClockDep,
    section: RawQuery = "",
    period: RawQuery = "",
) -> Response:
    """Download one section of the statistics as a CSV file."""
    try:
        chosen = StatsSection(section)
    except ValueError as error:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail=ui_messages.INVALID_SECTION_ERROR
        ) from error
    try:
        report = _load_report(session, clock, period)
    except StatsRequestError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    table = SECTION_BUILDERS[chosen](report)
    filename = ui_messages.STATS_CSV_FILENAME.format(
        section=chosen.value, date_from=report.date_from, date_to=report.date_to
    )
    return csv_export.csv_download(csv_export.to_csv(table.headers, table.rows), filename)


@router.get(SUMMARY_PATH)
def export_summary(
    session: SessionDep,
    clock: ClockDep,
    service: ServiceDep,
    period: RawQuery = "",
    jira_filter: JiraFilterQuery = "",
) -> Response:
    """Download the JSON summary of a period: statistics, records and the Jira snapshot."""
    try:
        chosen_filter = _jira_filter(jira_filter)
        result = _run_for_period(
            period,
            clock,
            lambda date_from, date_to: summary.build_period_summary(
                session, date_from, date_to, chosen_filter, service, clock
            ),
        )
    except StatsRequestError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    filename = ui_messages.SUMMARY_FILENAME.format(
        date_from=result.meta.date_from, date_to=result.meta.date_to
    )
    return Response(
        result.model_dump_json(indent=JSON_INDENT),
        media_type=JSON_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
