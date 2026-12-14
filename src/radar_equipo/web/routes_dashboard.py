"""Dashboard screen: the per-person table of open and resolved tickets and stories."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from radar_equipo.config import Settings
from radar_equipo.jira.incidents import IncidentService
from radar_equipo.jira.team_summary import build_person_activity, build_resolution_times
from radar_equipo.web import dashboard_view, issue_filters, ui_messages
from radar_equipo.web.deps import ClockDep, get_incident_service, get_session, get_settings
from radar_equipo.web.routes_settings import templates
from radar_equipo.web.routes_stats import StatsRequestError, catalog_account_names, run_for_range

DASHBOARD_PATH = "/dashboard"
DASHBOARD_TEMPLATE = "dashboard.html"

router = APIRouter()
SessionDep = Annotated[Session, Depends(get_session)]
ServiceDep = Annotated[IncidentService, Depends(get_incident_service)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
QueryFilters = Annotated[issue_filters.RawFilters, Depends(issue_filters.raw_query_filters)]


def _context(
    *,
    date_from: str,
    date_to: str,
    error: str | None = None,
    dashboard: dashboard_view.DashboardView | None = None,
) -> dict[str, object]:
    """Build the template context of the dashboard page."""
    return {
        "dashboard": dashboard,
        "error": error,
        "date_from_value": date_from,
        "date_to_value": date_to,
        "date_from_field": issue_filters.DATE_FROM_FIELD,
        "date_to_field": issue_filters.DATE_TO_FIELD,
        "dashboard_path": DASHBOARD_PATH,
        "ui": ui_messages,
    }


@router.get(DASHBOARD_PATH, response_class=HTMLResponse)
def show_dashboard(
    request: Request,
    session: SessionDep,
    clock: ClockDep,
    service: ServiceDep,
    settings: SettingsDep,
    raw: QueryFilters,
) -> HTMLResponse:
    """Show the per-person table of a date range; it only reads, it never writes to Jira.

    The range rules are those of ``/stats`` (a blank end takes the current week's). An invalid
    range gives status 400 with a Spanish message in the page, or 200 with the same message for
    HTMX (which does not swap 4xx), and Jira is not asked. The figures come from the same cached
    sections as the statistics.
    """
    try:
        date_from, date_to, issues = run_for_range(
            raw.date_from,
            raw.date_to,
            clock,
            lambda start, end: (start, end, service.get_summary_issues(start, end)),
        )
    except StatsRequestError as error:
        context = _context(date_from=raw.date_from, date_to=raw.date_to, error=str(error))
        return templates.TemplateResponse(
            request,
            DASHBOARD_TEMPLATE,
            context,
            status_code=issue_filters.error_status_code(request),
        )
    activity = build_person_activity(
        issues, date_from, date_to, catalog_account_names(session, active_only=True)
    )
    agent_label = settings.jira_agent_label
    resolution_times = (
        build_resolution_times(issues, date_from, date_to, agent_label) if agent_label else None
    )
    context = _context(
        date_from=date_from.isoformat(),
        date_to=date_to.isoformat(),
        dashboard=dashboard_view.build_dashboard(
            issues, activity, resolution_times=resolution_times
        ),
    )
    return templates.TemplateResponse(request, DASHBOARD_TEMPLATE, context)
