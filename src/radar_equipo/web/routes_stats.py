"""Statistics screen: team, member, area, requester and issue figures, with CSV export."""

import datetime as dt
from collections.abc import Callable
from enum import StrEnum
from typing import Annotated, NamedTuple
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.orm import Session

from radar_equipo.domain import periods, records, stats
from radar_equipo.messages import INVALID_PERIOD_ORDER_MESSAGE, PERIOD_TOO_LONG_MESSAGE
from radar_equipo.web import csv_export, ui_messages
from radar_equipo.web.deps import get_clock, get_session
from radar_equipo.web.routes_records import HTMX_REQUEST_HEADER, optional_date, optional_int
from radar_equipo.web.routes_settings import templates

STATS_PATH = "/stats"
EXPORT_PATH = f"{STATS_PATH}/export.csv"
STATS_TEMPLATE = "stats.html"
MEMBER_TEMPLATE = "stats_member.html"
DEFAULT_RANGE_DAYS = 30
MINUTES_PER_HOUR = 60
DECIMALS = 1

router = APIRouter()
SessionDep = Annotated[Session, Depends(get_session)]
ClockDep = Annotated[records.Clock, Depends(get_clock)]
RawQuery = Annotated[str, Query()]
RawFrom = Annotated[str, Query(alias="from")]

PERIOD_ERRORS = {
    INVALID_PERIOD_ORDER_MESSAGE: ui_messages.PERIOD_ORDER_ERROR,
    PERIOD_TOO_LONG_MESSAGE: ui_messages.PERIOD_TOO_LONG_ERROR,
}


class StatsSection(StrEnum):
    """Section of the statistics that can be exported to CSV."""

    BY_KIND = "by_kind"
    BY_MEMBER = "by_member"
    AREAS = "areas"
    REQUESTERS = "requesters"
    ISSUES = "issues"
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


def _resolve_period(raw_from: str, raw_to: str, clock: records.Clock) -> tuple[dt.date, dt.date]:
    """Read the period of the request; the default is the last 30 days up to today (Santiago).

    Raises:
        ValueError: If a date is not a valid ISO date.
    """
    date_to = optional_date(raw_to) or records.santiago_today(clock)
    date_from = optional_date(raw_from) or date_to - dt.timedelta(days=DEFAULT_RANGE_DAYS - 1)
    return date_from, date_to


def _load_report(
    session: Session, clock: records.Clock, raw_from: str, raw_to: str
) -> stats.StatsReport:
    """Compute the statistics of the requested period.

    Raises:
        StatsRequestError: With a Spanish text if a date or the period is not valid.
    """
    try:
        date_from, date_to = _resolve_period(raw_from, raw_to, clock)
        return stats.compute_stats(session, date_from, date_to)
    except periods.InvalidPeriodError as error:
        raise StatsRequestError(PERIOD_ERRORS[str(error)]) from error
    except ValueError as error:
        raise StatsRequestError(ui_messages.INVALID_STATS_DATE_ERROR) from error


def _pick_members(
    report: stats.StatsReport, raw_person_id: str | None
) -> tuple[list[stats.MemberStats], int | None]:
    """Return the members to show and the chosen person id (``None`` means everyone).

    Args:
        report: Statistics of the period.
        raw_person_id: Value of the ``person_id`` parameter; blank or missing means everyone.

    Raises:
        StatsRequestError: If the id is not a number or the person is not in the report.
    """
    try:
        person_id = optional_int(raw_person_id or "")
    except ValueError as error:
        raise StatsRequestError(ui_messages.INVALID_STATS_PERSON_ERROR) from error
    if person_id is None:
        return report.members, None
    chosen = [member for member in report.members if member.person_id == person_id]
    if not chosen:
        raise StatsRequestError(ui_messages.INVALID_STATS_PERSON_ERROR)
    return chosen, person_id


def _export_urls(report: stats.StatsReport) -> dict[str, str]:
    """Return the CSV export link of every section for the period of the report."""
    return {
        section.value: f"{EXPORT_PATH}?"
        + urlencode({"section": section.value, "from": report.date_from, "to": report.date_to})
        for section in StatsSection
    }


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


def _areas_table(report: stats.StatsReport) -> CsvTable:
    """Build the CSV of the top areas."""
    return CsvTable(
        [
            ui_messages.AREA_LABEL,
            ui_messages.RECORDS_HEADING,
            ui_messages.PERSON_MINUTES_HEADING,
        ],
        [
            [item.name or ui_messages.NO_AREA_LABEL, item.record_count, item.person_minutes]
            for item in report.areas
        ],
    )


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


def _issues_table(report: stats.StatsReport) -> CsvTable:
    """Build the CSV of the top issues."""
    return CsvTable(
        [
            ui_messages.ISSUE_HEADING,
            ui_messages.RECORDS_HEADING,
            ui_messages.PERSON_MINUTES_HEADING,
            ui_messages.BLOCKED_HEADING,
        ],
        [
            [item.issue_key, item.record_count, item.person_minutes, item.blocked_count]
            for item in report.issues
        ],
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
    StatsSection.AREAS: _areas_table,
    StatsSection.REQUESTERS: _requesters_table,
    StatsSection.ISSUES: _issues_table,
    StatsSection.WEEKLY: _weekly_table,
}


def _context(
    report: stats.StatsReport | None,
    members: list[stats.MemberStats],
    *,
    from_value: str,
    to_value: str,
    selected_person_id: int | None = None,
    error: str | None = None,
) -> dict[str, object]:
    """Build the template context shared by the full page and the member partial."""
    return {
        "report": report,
        "members": members,
        "from_value": from_value,
        "to_value": to_value,
        "selected_person_id": selected_person_id,
        "error": error,
        "stats_path": STATS_PATH,
        "export_urls": _export_urls(report) if report else {},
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
    from_: RawFrom = "",
    to: RawQuery = "",
    person_id: str | None = None,
) -> HTMLResponse:
    """Show the statistics of a period; HTMX requests that pick a person get only that partial.

    Invalid dates, periods or people give status 400 with a Spanish message in the page.
    """
    try:
        report = _load_report(session, clock, from_, to)
        members, selected = _pick_members(report, person_id)
    except StatsRequestError as error:
        context = _context(None, [], from_value=from_, to_value=to, error=str(error))
        return templates.TemplateResponse(
            request, STATS_TEMPLATE, context, status_code=status.HTTP_400_BAD_REQUEST
        )
    context = _context(
        report,
        members,
        from_value=report.date_from.isoformat(),
        to_value=report.date_to.isoformat(),
        selected_person_id=selected,
    )
    is_partial = HTMX_REQUEST_HEADER in request.headers and person_id is not None
    return templates.TemplateResponse(
        request, MEMBER_TEMPLATE if is_partial else STATS_TEMPLATE, context
    )


@router.get(EXPORT_PATH)
def export_stats(
    session: SessionDep,
    clock: ClockDep,
    section: RawQuery = "",
    from_: RawFrom = "",
    to: RawQuery = "",
) -> Response:
    """Download one section of the statistics as a CSV file."""
    try:
        chosen = StatsSection(section)
    except ValueError as error:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail=ui_messages.INVALID_SECTION_ERROR
        ) from error
    try:
        report = _load_report(session, clock, from_, to)
    except StatsRequestError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    table = SECTION_BUILDERS[chosen](report)
    filename = ui_messages.STATS_CSV_FILENAME.format(
        section=chosen.value, date_from=report.date_from, date_to=report.date_to
    )
    return csv_export.csv_download(csv_export.to_csv(table.headers, table.rows), filename)
