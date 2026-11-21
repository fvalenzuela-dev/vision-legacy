"""Jira incidents screen: tickets per team member, unassigned and outside the catalog."""

import datetime as dt
from typing import Annotated, NamedTuple

from fastapi import APIRouter, Depends, Form, Query, Request, status
from fastapi.responses import HTMLResponse

from radar_equipo.domain import periods
from radar_equipo.jira.connection import error_text
from radar_equipo.jira.incidents import (
    IncidentService,
    IncidentsStatus,
    IncidentsView,
    IncidentTab,
    IncidentTabKind,
    incident_tabs,
    local_time_text,
)
from radar_equipo.jira.jql import LABELS, JiraFilter
from radar_equipo.web import ui_messages
from radar_equipo.web.deps import get_incident_service
from radar_equipo.web.routes_records import optional_date
from radar_equipo.web.routes_settings import templates

INCIDENTS_PATH = "/incidents"
REFRESH_PATH = f"{INCIDENTS_PATH}/refresh"
INCIDENTS_TEMPLATE = "incidents.html"
DEFAULT_FILTER = JiraFilter.OPEN.value
MISSING_VALUE = ""
TABS_NAME = "incidents-tab"
FIXED_TAB_NAMES = {
    IncidentTabKind.UNASSIGNED: ui_messages.UNASSIGNED_HEADING,
    IncidentTabKind.OUTSIDE: ui_messages.OTHERS_TAB_LABEL,
}
FILTER_OPTION_LABELS = {**LABELS, JiraFilter.RANGE: ui_messages.FILTER_OPTION_RANGE}

router = APIRouter()
ServiceDep = Annotated[IncidentService, Depends(get_incident_service)]
RawQuery = Annotated[str, Query()]
RawFromQuery = Annotated[str, Query(alias="from")]
RawForm = Annotated[str, Form()]
RawFromForm = Annotated[str, Form(alias="from")]


class JiraRequestError(Exception):
    """Raised when the filter or the dates of a Jira request are not valid; the text is Spanish."""


class JiraSelection(NamedTuple):
    """Filter and range chosen on a screen that shows Jira data."""

    jira_filter: JiraFilter
    date_from: dt.date | None
    date_to: dt.date | None


def parse_selection(raw_filter: str, raw_from: str, raw_to: str) -> JiraSelection:
    """Read the Jira filter and range of a request.

    Args:
        raw_filter: Value of the filter parameter; blank means ``open``.
        raw_from: First day of the range, ISO text or blank.
        raw_to: Last day of the range, ISO text or blank.

    Returns:
        The selection; the dates are only meaningful for the ``range`` filter.

    Raises:
        JiraRequestError: With a Spanish text if the filter is not one of the closed set or a
            date is not valid.
    """
    try:
        jira_filter = JiraFilter(raw_filter or DEFAULT_FILTER)
    except ValueError as error:
        raise JiraRequestError(ui_messages.INVALID_INCIDENTS_FILTER_ERROR) from error
    try:
        return JiraSelection(jira_filter, optional_date(raw_from), optional_date(raw_to))
    except ValueError as error:
        raise JiraRequestError(ui_messages.INVALID_STATS_DATE_ERROR) from error


def load_view(
    service: IncidentService, selection: JiraSelection, force_refresh: bool = False
) -> IncidentsView:
    """Ask the service for the incidents of a selection.

    Raises:
        JiraRequestError: With a Spanish text if a range is missing, reversed or too long.
    """
    try:
        return service.get_incidents(
            selection.jira_filter, selection.date_from, selection.date_to, force_refresh
        )
    except periods.PeriodTooLongError as error:
        raise JiraRequestError(ui_messages.PERIOD_TOO_LONG_ERROR) from error
    except periods.PeriodOrderError as error:
        raise JiraRequestError(ui_messages.PERIOD_ORDER_ERROR) from error
    except periods.InvalidPeriodError as error:
        raise JiraRequestError(ui_messages.INVALID_STATS_DATE_ERROR) from error


def format_ticket_date(raw: str | None) -> str:
    """Write a Jira timestamp in Santiago time, or the raw text if it has another format."""
    if raw is None:
        return MISSING_VALUE
    try:
        moment = dt.datetime.strptime(raw, ui_messages.JIRA_DATE_FORMAT)
    except ValueError:
        return raw
    utc_moment = moment.astimezone(dt.UTC).replace(tzinfo=None)
    return local_time_text(utc_moment, ui_messages.TICKET_DATE_FORMAT)


def tab_label(tab: IncidentTab) -> str:
    """Write the label of a tab: its name and its ticket count, in Spanish.

    Persons use their own name; the unassigned and outside tabs use fixed texts.
    """
    name = FIXED_TAB_NAMES.get(tab.kind, tab.name)
    return ui_messages.TAB_LABEL_TEXT.format(name=name, count=tab.count)


def _render(
    request: Request,
    *,
    view: IncidentsView | None,
    raw_filter: str,
    raw_from: str,
    raw_to: str,
    error: str | None = None,
) -> HTMLResponse:
    """Render the screen with a view or with an error message."""
    updated_at = None
    if view is not None and view.fetched_at is not None:
        updated_at = ui_messages.UPDATED_AT_TEXT.format(
            time=local_time_text(view.fetched_at, ui_messages.UPDATED_TIME_FORMAT)
        )
    problem = error
    if view is not None and view.status is IncidentsStatus.ERROR:
        problem = error_text(view.error_kind, view.error_message) if view.error_kind else None
    tabs = incident_tabs(view) if view is not None else []
    context = {
        "view": view,
        "error": problem,
        "updated_at": updated_at,
        "selected_filter": raw_filter or DEFAULT_FILTER,
        "from_value": raw_from,
        "to_value": raw_to,
        "filters": list(JiraFilter),
        "filter_labels": FILTER_OPTION_LABELS,
        "has_data": view is not None and view.status is IncidentsStatus.OK,
        "tabs_name": TABS_NAME,
        "tab_items": [(tab.key, tab_label(tab), tab) for tab in tabs],
        "outside_kind": IncidentTabKind.OUTSIDE,
        "range_value": JiraFilter.RANGE.value,
        "incidents_path": INCIDENTS_PATH,
        "refresh_path": REFRESH_PATH,
        "format_date": format_ticket_date,
        "not_configured": view is not None and view.status is IncidentsStatus.NOT_CONFIGURED,
        "ui": ui_messages,
    }
    code = status.HTTP_400_BAD_REQUEST if view is None else status.HTTP_200_OK
    return templates.TemplateResponse(request, INCIDENTS_TEMPLATE, context, status_code=code)


def _show(
    request: Request,
    service: IncidentService,
    raw_filter: str,
    raw_from: str,
    raw_to: str,
    force_refresh: bool,
) -> HTMLResponse:
    """Parse the selection, query the service and render the screen (400 if invalid)."""
    try:
        selection = parse_selection(raw_filter, raw_from, raw_to)
        view = load_view(service, selection, force_refresh)
    except JiraRequestError as error:
        return _render(
            request,
            view=None,
            raw_filter=raw_filter,
            raw_from=raw_from,
            raw_to=raw_to,
            error=str(error),
        )
    return _render(request, view=view, raw_filter=raw_filter, raw_from=raw_from, raw_to=raw_to)


@router.get(INCIDENTS_PATH, response_class=HTMLResponse)
def show_incidents(
    request: Request,
    service: ServiceDep,
    filter_: Annotated[str, Query(alias="filter")] = "",
    from_: RawFromQuery = "",
    to: RawQuery = "",
) -> HTMLResponse:
    """Show the Jira incidents of a filter; invalid filters or ranges give status 400."""
    return _show(request, service, filter_, from_, to, force_refresh=False)


@router.post(REFRESH_PATH, response_class=HTMLResponse)
def refresh_incidents(
    request: Request,
    service: ServiceDep,
    filter_: Annotated[str, Form(alias="filter")] = "",
    from_: RawFromForm = "",
    to: RawForm = "",
) -> HTMLResponse:
    """Ask Jira again, skipping the cache, and show the result."""
    return _show(request, service, filter_, from_, to, force_refresh=True)
