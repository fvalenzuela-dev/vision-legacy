"""Statistics screen: Jira summary and record cards, with the JSON summary download."""

import datetime as dt
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Annotated, NamedTuple
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, Response
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from radar_equipo.config import Settings
from radar_equipo.domain import catalog, periods, records, stats, summary
from radar_equipo.jira.incidents import IncidentService
from radar_equipo.jira.jql import JiraFilter
from radar_equipo.jira.team_summary import build_team_summary
from radar_equipo.web import (
    downloads,
    email_style,
    email_view,
    issue_filters,
    stats_jira_view,
    ui_messages,
)
from radar_equipo.web.deps import (
    ClockDep,
    get_incident_service,
    get_session,
    get_settings,
)
from radar_equipo.web.routes_settings import templates

STATS_PATH = "/stats"
SUMMARY_PATH = f"{STATS_PATH}/summary.json"
JSON_MEDIA_TYPE = "application/json"
JSON_INDENT = 2
STATS_TEMPLATE = "stats.html"
SUMMARY_HTML_PATH = f"{STATS_PATH}/summary.html"
EMAIL_TEMPLATE = "stats_summary.html"
EMAIL_TEMPLATES_DIR = Path(__file__).parent / "email_templates"

email_templates = Jinja2Templates(directory=EMAIL_TEMPLATES_DIR)
email_templates.env.globals["email_style"] = email_style

router = APIRouter()
SessionDep = Annotated[Session, Depends(get_session)]
QueryFilters = Annotated[issue_filters.RawFilters, Depends(issue_filters.raw_query_filters)]
STATS_JIRA_FILTER = JiraFilter.RANGE
SCREEN_BAR_MAX_PERCENT = 100
ServiceDep = Annotated[IncidentService, Depends(get_incident_service)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


class ResolvedBars(NamedTuple):
    """The bars of the resolved tickets, by day (or week) and by person."""

    by_day: list[email_view.BarRow]
    by_person: list[email_view.BarRow]


EMPTY_BARS = ResolvedBars([], [])


class StatsRequestError(Exception):
    """Raised when the request of the statistics screen is not valid; the text is Spanish."""


def run_for_range[T](
    raw_from: str, raw_to: str, clock: records.Clock, query: Callable[[dt.date, dt.date], T]
) -> T:
    """Run ``query`` over the requested dates, translating their errors into a Spanish text.

    Blank dates mean the current week (Santiago day).

    Raises:
        StatsRequestError: With a Spanish text if a date is not valid, the range is reversed or
            too long.
    """
    try:
        date_from, date_to = periods.parse_date_range(
            raw_from, raw_to, records.santiago_today(clock)
        )
    except periods.InvalidPeriodError as error:
        raise StatsRequestError(ui_messages.INVALID_DATE_RANGE_ERROR) from error
    return query(date_from, date_to)


def catalog_account_names(session: Session, *, active_only: bool = False) -> dict[str, str]:
    """Return the catalog names of the people linked to Jira, by Jira account id.

    Args:
        session: Database session.
        active_only: When true, inactive people are left out.

    Returns:
        The catalog name of each person with a Jira account, by account id.
    """
    return {
        person.jira_account_id: person.name
        for person in catalog.list_people(session, active_only=active_only)
        if person.jira_account_id
    }


def _load_report(
    session: Session, clock: records.Clock, raw_from: str, raw_to: str
) -> stats.StatsReport:
    """Compute the statistics of the requested dates.

    Raises:
        StatsRequestError: With a Spanish text if the dates are not valid.
    """
    return run_for_range(raw_from, raw_to, clock, partial(stats.compute_stats, session))


def _summary_url(date_from: dt.date, date_to: dt.date) -> str:
    """Return the link that downloads the e-mail summary of the dates on screen."""
    params = {
        issue_filters.DATE_FROM_FIELD: date_from.isoformat(),
        issue_filters.DATE_TO_FIELD: date_to.isoformat(),
    }
    return f"{SUMMARY_HTML_PATH}?{urlencode(params)}"


def _resolved_bars(jira_summary: stats_jira_view.JiraSummaryView, max_width: int) -> ResolvedBars:
    """Build the bars of the resolved tickets by day and by person.

    The screen and the e-mail share this helper; only the width given to the largest amount
    differs.

    Args:
        jira_summary: The Jira summary block, with its resolved counts.
        max_width: Width given to the largest amount (a percentage or pixels).

    Returns:
        The bars by day and by person, in display order.
    """
    return ResolvedBars(
        email_view.bar_rows(jira_summary.by_day, max_width),
        email_view.bar_rows(jira_summary.by_person, max_width),
    )


def _context(
    report: stats.StatsReport | None,
    *,
    raw_from: str,
    raw_to: str,
    error: str | None = None,
    jira_summary: stats_jira_view.JiraSummaryView | None = None,
    warroom: stats_jira_view.KindRecords | None = None,
    other_kind_records: list[stats_jira_view.KindRecords] | None = None,
) -> dict[str, object]:
    """Build the template context of the stats page."""
    bars = _resolved_bars(jira_summary, SCREEN_BAR_MAX_PERCENT) if jira_summary else EMPTY_BARS
    return {
        "resolved_by_day_bars": bars.by_day,
        "resolved_by_person_bars": bars.by_person,
        "jira_summary": jira_summary,
        "warroom": warroom,
        "other_kind_records": other_kind_records or [],
        "summary_url": _summary_url(report.date_from, report.date_to) if report else "",
        "report": report,
        "date_from_value": report.date_from.isoformat() if report else raw_from,
        "date_to_value": report.date_to.isoformat() if report else raw_to,
        "date_from_field": issue_filters.DATE_FROM_FIELD,
        "date_to_field": issue_filters.DATE_TO_FIELD,
        "error": error,
        "stats_path": STATS_PATH,
        "ui": ui_messages,
    }


class StatsPage(NamedTuple):
    """Everything the statistics views draw for one period, already formatted."""

    report: stats.StatsReport
    jira_summary: stats_jira_view.JiraSummaryView
    warroom: stats_jira_view.KindRecords
    other_kind_records: list[stats_jira_view.KindRecords]


def load_stats_page(
    session: Session,
    clock: records.Clock,
    service: IncidentService,
    settings: Settings,
    raw_from: str,
    raw_to: str,
) -> StatsPage:
    """Build the view of the statistics for the requested period.

    Args:
        session: Database session.
        clock: Clock that tells the Santiago day.
        service: Incident service that reads Jira through its cache.
        settings: Application settings (Jira base URL for the issue links and priority label).
        raw_from: First day of the request as received; blank means the Monday of this week.
        raw_to: Last day of the request as received; blank means the Sunday of this week.

    Returns:
        The statistics report, the Jira summary and the record cards of the dates.

    Raises:
        StatsRequestError: With a Spanish text if the dates are not valid.
    """
    report = _load_report(session, clock, raw_from, raw_to)
    issues = service.get_summary_issues(report.date_from, report.date_to)
    team = build_team_summary(
        issues,
        report.date_from,
        report.date_to,
        records.santiago_today(clock),
        catalog_account_names(session),
        priority_label=settings.jira_priority_label,
        agent_label=settings.jira_agent_label,
    )
    return StatsPage(
        report=report,
        jira_summary=stats_jira_view.build_jira_summary(
            issues,
            team,
            report.date_from,
            report.date_to,
            settings.jira_base_url or "",
        ),
        warroom=stats_jira_view.build_kind_records(session, report, records.RecordKind.EMERGENCY),
        other_kind_records=[
            stats_jira_view.build_kind_records(session, report, kind)
            for kind in stats_jira_view.OTHER_KIND_CARDS
        ],
    )


@router.get(STATS_PATH, response_class=HTMLResponse)
def show_stats(
    request: Request,
    session: SessionDep,
    clock: ClockDep,
    service: ServiceDep,
    settings: SettingsDep,
    raw: QueryFilters,
) -> HTMLResponse:
    """Show the statistics of a date range; HTMX requests get the full page too.

    The page also shows the Jira summary of the period (resolved, finished, dismissed and pending
    figures, resolved by day and person) and three record cards: the Warroom (emergency records,
    inside the unplanned incidents section), Meeting and Unofficial task, each with the count and
    the newest records of its kind.
    The range is ``date_from`` and ``date_to`` (a blank end takes the current week's); every other
    query parameter (``period``, ``jira_filter``, ``person_id``...) is ignored. An invalid range
    gives status 400 with a Spanish message in the page, or 200 with the same message for HTMX
    (which does not swap 4xx), and Jira is not asked.
    """
    try:
        page = load_stats_page(session, clock, service, settings, raw.date_from, raw.date_to)
    except StatsRequestError as error:
        context = _context(None, raw_from=raw.date_from, raw_to=raw.date_to, error=str(error))
        return templates.TemplateResponse(
            request, STATS_TEMPLATE, context, status_code=issue_filters.error_status_code(request)
        )
    context = _context(
        page.report,
        raw_from=raw.date_from,
        raw_to=raw.date_to,
        jira_summary=page.jira_summary,
        warroom=page.warroom,
        other_kind_records=page.other_kind_records,
    )
    return templates.TemplateResponse(request, STATS_TEMPLATE, context)


@router.get(SUMMARY_PATH)
def export_summary(
    session: SessionDep,
    clock: ClockDep,
    service: ServiceDep,
    raw: QueryFilters,
) -> Response:
    """Download the JSON summary of a date range: statistics, records and the Jira snapshot.

    Jira is always asked with the ``range`` filter over the dates; ``jira_filter`` is ignored.
    """
    try:
        result = run_for_range(
            raw.date_from,
            raw.date_to,
            clock,
            lambda date_from, date_to: summary.build_period_summary(
                session, date_from, date_to, STATS_JIRA_FILTER, service, clock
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
        headers=downloads.attachment_headers(filename),
    )


@router.get(SUMMARY_HTML_PATH, response_class=HTMLResponse)
def export_summary_html(
    request: Request,
    session: SessionDep,
    clock: ClockDep,
    service: ServiceDep,
    settings: SettingsDep,
    raw: QueryFilters,
) -> HTMLResponse:
    """Download the summary of a date range as a standalone HTML file to paste into an e-mail.

    The range rules are those of ``/stats``; every other query parameter is ignored. The file
    holds the blocks of the screen (Jira summary, resolved tickets by day and person, story
    summary and progress, Warroom, Meeting and Unofficial task), with inline styles only.
    """
    try:
        page = load_stats_page(session, clock, service, settings, raw.date_from, raw.date_to)
    except StatsRequestError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    date_from, date_to = page.report.date_from, page.report.date_to
    bars = _resolved_bars(page.jira_summary, email_view.BAR_MAX_WIDTH)
    context = {
        "ui": ui_messages,
        "jira_summary": page.jira_summary,
        "resolved_by_day_bars": bars.by_day,
        "resolved_by_person_bars": bars.by_person,
        "warroom": page.warroom,
        "other_kind_records": page.other_kind_records,
        "period_text": email_view.date_range_text(date_from, date_to),
    }
    filename = ui_messages.SUMMARY_HTML_FILENAME.format(date_from=date_from, date_to=date_to)
    return email_templates.TemplateResponse(
        request, EMAIL_TEMPLATE, context, headers=downloads.attachment_headers(filename)
    )
