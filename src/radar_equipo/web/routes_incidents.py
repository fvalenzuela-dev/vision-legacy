"""Jira incidents screen: tickets per team member, unassigned and outside the catalog."""

import datetime as dt
from collections.abc import Sequence
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import HTMLResponse

from radar_equipo.config import Settings
from radar_equipo.jira.connection import error_text
from radar_equipo.jira.incidents import (
    IncidentLink,
    IncidentService,
    IncidentsStatus,
    IncidentsView,
    IncidentTab,
    IncidentTabKind,
    LinkState,
    incident_tabs,
    local_time_text,
)
from radar_equipo.jira.jql import LABELS, JiraFilter
from radar_equipo.web import ui_messages
from radar_equipo.web.deps import get_incident_service, get_settings
from radar_equipo.web.names import short_person_name
from radar_equipo.web.routes_settings import templates

INCIDENTS_PATH = "/incidents"
INCIDENTS_TEMPLATE = "incidents.html"
DEFAULT_FILTER = JiraFilter.OPEN.value
MISSING_VALUE = ""
TABS_NAME = "incidents-tab"
INCIDENTS_REFRESH_SECONDS = 60
FIXED_TAB_NAMES = {
    IncidentTabKind.UNASSIGNED: ui_messages.UNASSIGNED_HEADING,
    IncidentTabKind.OUTSIDE: ui_messages.OTHERS_TAB_LABEL,
}
INCIDENT_FILTERS = (JiraFilter.OPEN, JiraFilter.CURRENT_MONTH, JiraFilter.CURRENT_YEAR)
LINK_BADGE_CLASSES = {
    LinkState.DONE: "c-badge--success",
    LinkState.REJECTED: "c-badge--danger",
    LinkState.OTHER: "c-badge--info",
}
LINK_STATE_TEXTS = {
    LinkState.DONE: ui_messages.LINK_DONE_TEXT,
    LinkState.REJECTED: ui_messages.LINK_REJECTED_TEXT,
    LinkState.OTHER: ui_messages.LINK_OTHER_TEXT,
}

router = APIRouter()
ServiceDep = Annotated[IncidentService, Depends(get_incident_service)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


class JiraRequestError(Exception):
    """Raised when the filter or the dates of a Jira request are not valid; the text is Spanish."""


def parse_offered_filter(raw_filter: str, offered: tuple[JiraFilter, ...]) -> JiraFilter:
    """Read the Jira filter of a request, accepting only the ones a screen offers.

    Args:
        raw_filter: Value of the filter parameter; blank means ``open``.
        offered: Filters the screen offers.

    Returns:
        The matching member of ``offered``.

    Raises:
        JiraRequestError: With a Spanish text if the value is not one of ``offered``.
    """
    try:
        jira_filter = JiraFilter(raw_filter or DEFAULT_FILTER)
    except ValueError as error:
        raise JiraRequestError(ui_messages.INVALID_INCIDENTS_FILTER_ERROR) from error
    if jira_filter not in offered:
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


def tab_label(tab: IncidentTab) -> str:
    """Write the label of a tab: its name and its ticket count, in Spanish.

    Persons use their short name; the unassigned and outside tabs use fixed texts.
    """
    name = FIXED_TAB_NAMES.get(tab.kind) or short_person_name(tab.name)
    return ui_messages.TAB_LABEL_TEXT.format(name=name, count=tab.count)


def selected_tab_key(items: Sequence[tuple[str, str, Any]], raw_tab: str) -> str | None:
    """Pick the tab to mark among the ones of a response.

    The raw value is only compared with keys the server generated, so it never reaches the page.

    Args:
        items: Tab triples ``(key, label, payload)`` of the response.
        raw_tab: Value of the tab parameter; may be anything.

    Returns:
        ``raw_tab`` if it is one of the keys, otherwise the first key, or ``None`` without tabs.
    """
    keys = [key for key, _label, _payload in items]
    if raw_tab in keys:
        return raw_tab
    return keys[0] if keys else None


def link_badge_class(link: IncidentLink) -> str:
    """Return the badge color class of a linked issue: green done, red rejected, blue otherwise."""
    return LINK_BADGE_CLASSES[link.state]


def link_status_text(link: IncidentLink) -> str:
    """Write the status of a linked issue: its Jira name, or the text of its state if blank."""
    if link.status.strip():
        return link.status
    return LINK_STATE_TEXTS[link.state]


def link_aria_label(link: IncidentLink) -> str:
    """Write the accessible name of a linked issue badge: its key and its status."""
    return ui_messages.LINKED_ISSUE_LABEL.format(key=link.issue_key, status=link_status_text(link))


def issues_page_context(
    view: IncidentsView | None, raw_filter: str, error: str | None = None
) -> dict[str, Any]:
    """Build the template context shared by the Jira issue screens.

    Args:
        view: The view to draw, or ``None`` when the request was not valid.
        raw_filter: The filter parameter as received; blank means ``open``.
        error: Error text to show when there is no view.

    Returns:
        The common context keys; each screen adds its own.
    """
    problem = error
    if view is not None and view.status is IncidentsStatus.ERROR:
        problem = error_text(view.error_kind, view.error_message) if view.error_kind else None
    tabs = incident_tabs(view) if view is not None else []
    return {
        "view": view,
        "error": problem,
        "selected_filter": raw_filter or DEFAULT_FILTER,
        "filters": INCIDENT_FILTERS,
        "filter_labels": LABELS,
        "has_data": view is not None and view.status is IncidentsStatus.OK,
        "tab_items": [(tab.key, tab_label(tab), tab) for tab in tabs],
        "outside_kind": IncidentTabKind.OUTSIDE,
        "format_date": format_ticket_date,
        "not_configured": view is not None and view.status is IncidentsStatus.NOT_CONFIGURED,
        "not_configured_text": ui_messages.JIRA_NOT_CONFIGURED_TEXT,
        "ui": ui_messages,
    }


def issues_status_code(view: IncidentsView | None) -> int:
    """Return the HTTP status of a Jira issue screen: 400 without a view, otherwise 200."""
    return status.HTTP_400_BAD_REQUEST if view is None else status.HTTP_200_OK


def _render(
    request: Request,
    *,
    view: IncidentsView | None,
    raw_filter: str,
    raw_tab: str,
    priority_enabled: bool,
    error: str | None = None,
) -> HTMLResponse:
    """Render the screen with a view or with an error message."""
    page_context = issues_page_context(view, raw_filter, error)
    context = {
        **page_context,
        "selected_tab": selected_tab_key(page_context["tab_items"], raw_tab),
        "tabs_name": TABS_NAME,
        "priority_enabled": priority_enabled,
        "refresh_seconds": INCIDENTS_REFRESH_SECONDS,
        "incidents_path": INCIDENTS_PATH,
        "link_badge_class": link_badge_class,
        "link_status_text": link_status_text,
        "link_aria_label": link_aria_label,
    }
    return templates.TemplateResponse(
        request, INCIDENTS_TEMPLATE, context, status_code=issues_status_code(view)
    )


@router.get(INCIDENTS_PATH, response_class=HTMLResponse)
def show_incidents(
    request: Request,
    service: ServiceDep,
    settings: SettingsDep,
    filter_: Annotated[str, Query(alias="filter")] = "",
    tab: Annotated[str, Query(alias=TABS_NAME)] = "",
) -> HTMLResponse:
    """Show the Jira incidents of a filter; a filter that is not offered gives status 400.

    The tab parameter only marks a tab of the response; an unknown one marks the first.
    """
    priority_enabled = settings.jira_configured and settings.jira_priority_label is not None
    try:
        jira_filter = parse_offered_filter(filter_, INCIDENT_FILTERS)
    except JiraRequestError as error:
        return _render(
            request,
            view=None,
            raw_filter=filter_,
            raw_tab=tab,
            priority_enabled=priority_enabled,
            error=str(error),
        )
    view = service.get_incidents(jira_filter, None, None, hide_dismissed=True)
    return _render(
        request, view=view, raw_filter=filter_, raw_tab=tab, priority_enabled=priority_enabled
    )
