"""Statistics screen: Jira summary and record cards, with the JSON summary download."""

import datetime as dt
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Annotated, NamedTuple
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, Response
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from radar_equipo.config import Settings
from radar_equipo.domain import catalog, periods, records, stats, summary
from radar_equipo.jira.incidents import IncidentService
from radar_equipo.jira.jql import JiraFilter
from radar_equipo.jira.team_summary import build_team_summary
from radar_equipo.web import downloads, email_style, email_view, stats_jira_view, ui_messages
from radar_equipo.web.deps import get_clock, get_incident_service, get_session, get_settings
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


def _summary_url(period: str) -> str:
    """Return the link that downloads the e-mail summary of the period on screen."""
    return f"{SUMMARY_HTML_PATH}?{urlencode({'period': period})}"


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
    period: str,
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
        "summary_url": _summary_url(period) if report else "",
        "report": report,
        "period": period,
        "period_options": PERIOD_OPTIONS,
        "error": error,
        "stats_path": STATS_PATH,
        "ui": ui_messages,
    }


class StatsPage(NamedTuple):
    """Everything the statistics views draw for one period, already formatted."""

    report: stats.StatsReport
    period: periods.RecordPeriod
    jira_summary: stats_jira_view.JiraSummaryView
    warroom: stats_jira_view.KindRecords
    other_kind_records: list[stats_jira_view.KindRecords]


def load_stats_page(
    session: Session,
    clock: records.Clock,
    service: IncidentService,
    settings: Settings,
    raw_period: str,
) -> StatsPage:
    """Build the view of the statistics for the requested period.

    Args:
        session: Database session.
        clock: Clock that tells the Santiago day.
        service: Incident service that reads Jira through its cache.
        settings: Application settings (Jira base URL for the issue links and priority label).
        raw_period: Period of the request; blank means the current month.

    Returns:
        The statistics report, the Jira summary and the record cards of the period.

    Raises:
        StatsRequestError: With a Spanish text if the period is not valid.
    """
    report = _load_report(session, clock, raw_period)
    issues = service.get_summary_issues(report.date_from, report.date_to)
    chosen_period = periods.RecordPeriod(raw_period.strip() or DEFAULT_PERIOD)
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
        priority_label=settings.jira_priority_label,
        agent_label=settings.jira_agent_label,
    )
    return StatsPage(
        report=report,
        period=chosen_period,
        jira_summary=stats_jira_view.build_jira_summary(
            issues,
            team,
            chosen_period,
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
    period: RawQuery = "",
) -> HTMLResponse:
    """Show the statistics of a period; HTMX requests get the full page too.

    The page also shows the Jira summary of the period (resolved, finished, dismissed and pending
    figures, resolved by day and person) and three record cards: the Warroom (emergency records,
    inside the unplanned incidents section), Meeting and Unofficial task, each with the count and
    the newest records of its kind.
    The period is one of ``STATS_PERIODS`` (blank means the current month); ``from``, ``to`` and
    any other query parameter (such as ``jira_filter``) are ignored. An invalid period gives
    status 400 with a Spanish message in the page.
    """
    try:
        page = load_stats_page(session, clock, service, settings, period)
    except StatsRequestError as error:
        context = _context(None, period=period, error=str(error))
        return templates.TemplateResponse(
            request, STATS_TEMPLATE, context, status_code=status.HTTP_400_BAD_REQUEST
        )
    context = _context(
        page.report,
        period=page.period.value,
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
    period: RawQuery = "",
) -> Response:
    """Download the JSON summary of a period: statistics, records and the Jira snapshot.

    Jira is always asked with the ``range`` filter over the period; ``jira_filter`` is ignored.
    """
    try:
        result = _run_for_period(
            period,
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
    period: RawQuery = "",
) -> HTMLResponse:
    """Download the summary of a period as a standalone HTML file to paste into an e-mail.

    The period rules are those of ``/stats``; every other query parameter is ignored. The file
    holds the blocks of the screen (Jira summary, resolved tickets by day and person, story
    summary and progress, Warroom, Meeting and Unofficial task), with inline styles only.
    """
    try:
        page = load_stats_page(session, clock, service, settings, period)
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
        "period_text": ui_messages.EMAIL_SUMMARY_PERIOD_TEXT.format(
            period=ui_messages.RECORD_PERIOD_LABELS[page.period],
            range=email_view.date_range_text(date_from, date_to),
        ),
    }
    filename = ui_messages.SUMMARY_HTML_FILENAME.format(date_from=date_from, date_to=date_to)
    return email_templates.TemplateResponse(
        request, EMAIL_TEMPLATE, context, headers=downloads.attachment_headers(filename)
    )
