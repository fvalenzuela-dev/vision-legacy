"""Jira stories screen: stories per team member, unassigned and outside the catalog."""

from functools import partial
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse

from radar_equipo.config import Settings
from radar_equipo.jira.incidents import (
    IncidentService,
    IncidentsView,
    IncidentTicket,
    SummaryReason,
    browse_url,
)
from radar_equipo.jira.team_summary import (
    BLOCKED_STATUS_NAMES,
    DEPLOY_STATUS_NAMES,
    DEV_STATUS_NAMES,
    QA_STATUS_NAMES,
)
from radar_equipo.web import ui_messages
from radar_equipo.web.deps import get_incident_service, get_settings
from radar_equipo.web.routes_incidents import (
    INCIDENT_FILTERS,
    JiraRequestError,
    issues_page_context,
    issues_status_code,
    parse_offered_filter,
)
from radar_equipo.web.routes_settings import templates

HISTORY_PATH = "/history"
HISTORY_TEMPLATE = "history.html"
TABS_NAME = "history-tab"
READY_FOR_QA_STATUS_NAMES = frozenset({"listo para qa"})
TO_DO_STATUS_NAMES = frozenset({"tareas por hacer"})
READY_FOR_DEPLOY_STATUS_NAMES = frozenset({"listo para deploy"})
STATUS_BADGE_GROUPS: tuple[tuple[frozenset[str], str], ...] = (
    (QA_STATUS_NAMES | READY_FOR_QA_STATUS_NAMES, "c-badge--warning"),
    (DEV_STATUS_NAMES | TO_DO_STATUS_NAMES, "c-badge--info"),
    (DEPLOY_STATUS_NAMES | READY_FOR_DEPLOY_STATUS_NAMES, "c-badge--success"),
    (BLOCKED_STATUS_NAMES, "c-badge--caution"),
)
STATUS_BADGE_CLASSES = {name: badge for names, badge in STATUS_BADGE_GROUPS for name in names}

router = APIRouter()
ServiceDep = Annotated[IncidentService, Depends(get_incident_service)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def epic_cell(ticket: IncidentTicket, base_url: str) -> tuple[str, str] | None:
    """Return the link and the text of the epic cell of a story, or ``None`` without epic.

    The text is always the epic key; the epic summary is not shown.

    Args:
        ticket: The story to draw.
        base_url: Base URL of the Jira site.

    Returns:
        A ``(url, key)`` pair, or ``None`` when the story has no epic.
    """
    if not ticket.epic_key:
        return None
    return browse_url(base_url, ticket.epic_key), ticket.epic_key


def status_badge_class(status: str) -> str | None:
    """Return the badge color class of a story status, or ``None`` to show it as plain text.

    Names compare after ``strip`` and ``casefold``: QA yellow, in progress and to do blue,
    deploy green, blocked orange.

    Args:
        status: The Jira status name of the story.

    Returns:
        A ``c-badge--<type>`` class, or ``None`` for any other status.
    """
    return STATUS_BADGE_CLASSES.get(status.strip().casefold())


def _not_configured_text(view: IncidentsView | None) -> str:
    """Pick the text of a view that was not queried: no history JQL, or no Jira at all."""
    if view is not None and view.reason is SummaryReason.NO_HISTORY_JQL:
        return ui_messages.STORIES_NOT_CONFIGURED_TEXT
    return ui_messages.JIRA_NOT_CONFIGURED_TEXT


def _render(
    request: Request,
    settings: Settings,
    *,
    view: IncidentsView | None,
    raw_filter: str,
    error: str | None = None,
) -> HTMLResponse:
    """Render the screen with a view or with an error message."""
    context = {
        **issues_page_context(view, raw_filter, error),
        "tabs_name": TABS_NAME,
        "history_path": HISTORY_PATH,
        "not_configured_text": _not_configured_text(view),
        "epic_cell": partial(epic_cell, base_url=settings.jira_base_url or ""),
        "status_badge_class": status_badge_class,
    }
    return templates.TemplateResponse(
        request, HISTORY_TEMPLATE, context, status_code=issues_status_code(view)
    )


@router.get(HISTORY_PATH, response_class=HTMLResponse)
def show_history(
    request: Request,
    service: ServiceDep,
    settings: SettingsDep,
    filter_: Annotated[str, Query(alias="filter")] = "",
) -> HTMLResponse:
    """Show the Jira stories of a filter; a filter that is not offered gives status 400."""
    try:
        jira_filter = parse_offered_filter(filter_, INCIDENT_FILTERS)
    except JiraRequestError as error:
        return _render(request, settings, view=None, raw_filter=filter_, error=str(error))
    view = service.get_stories(jira_filter, None, None, hide_dismissed=True)
    return _render(request, settings, view=view, raw_filter=filter_)
