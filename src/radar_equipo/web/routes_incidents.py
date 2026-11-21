"""Jira incidents screen: tickets per team member, unassigned and outside the catalog."""

import datetime as dt
from typing import Annotated, NamedTuple

from fastapi import APIRouter, Depends, Form, Query, Request, status
from fastapi.responses import HTMLResponse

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
INCIDENT_FILTERS = tuple(LABELS)
SHORT_NAME_MIN_WORDS = 3
PENULTIMATE_WORD = -2

router = APIRouter()
ServiceDep = Annotated[IncidentService, Depends(get_incident_service)]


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


def parse_incidents_filter(raw_filter: str) -> JiraFilter:
    """Read the filter of an incidents request, which offers no date range.

    Args:
        raw_filter: Value of the filter parameter; blank means ``open``.

    Returns:
        One of ``INCIDENT_FILTERS``.

    Raises:
        JiraRequestError: With a Spanish text if the value is not offered on this screen.
    """
    try:
        jira_filter = JiraFilter(raw_filter or DEFAULT_FILTER)
    except ValueError as error:
        raise JiraRequestError(ui_messages.INVALID_INCIDENTS_FILTER_ERROR) from error
    if jira_filter not in INCIDENT_FILTERS:
        raise JiraRequestError(ui_messages.INVALID_INCIDENTS_FILTER_ERROR)
    return jira_filter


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


def short_person_name(full_name: str) -> str:
    """Shorten a person name to first name and surname for a tab label.

    With three or more words it keeps the first and the penultimate one (``Fernando Andrés
    Valenzuela Soto`` becomes ``Fernando Valenzuela``); with fewer it keeps them all. Repeated
    and surrounding spaces are collapsed.
    """
    words = full_name.split()
    if len(words) < SHORT_NAME_MIN_WORDS:
        return " ".join(words)
    return f"{words[0]} {words[PENULTIMATE_WORD]}"


def tab_label(tab: IncidentTab) -> str:
    """Write the label of a tab: its name and its ticket count, in Spanish.

    Persons use their short name; the unassigned and outside tabs use fixed texts.
    """
    name = FIXED_TAB_NAMES.get(tab.kind) or short_person_name(tab.name)
    return ui_messages.TAB_LABEL_TEXT.format(name=name, count=tab.count)


def _render(
    request: Request,
    *,
    view: IncidentsView | None,
    raw_filter: str,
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
        "filters": INCIDENT_FILTERS,
        "filter_labels": LABELS,
        "has_data": view is not None and view.status is IncidentsStatus.OK,
        "tabs_name": TABS_NAME,
        "tab_items": [(tab.key, tab_label(tab), tab) for tab in tabs],
        "outside_kind": IncidentTabKind.OUTSIDE,
        "incidents_path": INCIDENTS_PATH,
        "refresh_path": REFRESH_PATH,
        "format_date": format_ticket_date,
        "not_configured": view is not None and view.status is IncidentsStatus.NOT_CONFIGURED,
        "ui": ui_messages,
    }
    code = status.HTTP_400_BAD_REQUEST if view is None else status.HTTP_200_OK
    return templates.TemplateResponse(request, INCIDENTS_TEMPLATE, context, status_code=code)


def _show(
    request: Request, service: IncidentService, raw_filter: str, force_refresh: bool
) -> HTMLResponse:
    """Parse the filter, query the service and render the screen (400 if invalid)."""
    try:
        jira_filter = parse_incidents_filter(raw_filter)
    except JiraRequestError as error:
        return _render(request, view=None, raw_filter=raw_filter, error=str(error))
    view = service.get_incidents(jira_filter, None, None, force_refresh)
    return _render(request, view=view, raw_filter=raw_filter)


@router.get(INCIDENTS_PATH, response_class=HTMLResponse)
def show_incidents(
    request: Request,
    service: ServiceDep,
    filter_: Annotated[str, Query(alias="filter")] = "",
) -> HTMLResponse:
    """Show the Jira incidents of a filter; a filter that is not offered gives status 400."""
    return _show(request, service, filter_, force_refresh=False)


@router.post(REFRESH_PATH, response_class=HTMLResponse)
def refresh_incidents(
    request: Request,
    service: ServiceDep,
    filter_: Annotated[str, Form(alias="filter")] = "",
) -> HTMLResponse:
    """Ask Jira again, skipping the cache, and show the result."""
    return _show(request, service, filter_, force_refresh=True)
