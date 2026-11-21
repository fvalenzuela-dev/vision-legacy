"""Settings screen: people grid (filter, order, activate) and sync from Jira."""

from dataclasses import dataclass
from pathlib import Path
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from radar_equipo.config import Settings
from radar_equipo.domain import catalog, people_sync
from radar_equipo.jira.client import JiraClient, JiraError
from radar_equipo.jira.connection import ConnectionState, check_connection, error_text
from radar_equipo.jira.incidents import classify_error, failure_message
from radar_equipo.messages import INVALID_ACTION_MESSAGE, INVALID_FILTER_MESSAGE
from radar_equipo.web import ui_messages
from radar_equipo.web.deps import (
    HTMX_REQUEST_HEADER,
    get_jira_client,
    get_session,
    get_settings,
)

TEMPLATES_DIR = Path(__file__).parent / "templates"
SETTINGS_PATH = "/settings"
SETTINGS_TEMPLATE = "settings.html"
PEOPLE_GRID_TEMPLATE = "settings_people.html"
DEACTIVATE_ACTION = "deactivate"
ACTIVATE_ACTION = "activate"
PERSON_ACTIONS = {
    ACTIVATE_ACTION: catalog.activate_person,
    DEACTIVATE_ACTION: catalog.deactivate_person,
}
GRID_COLUMNS = (
    (catalog.PeopleSort.NAME, ui_messages.NAME_COLUMN),
    (catalog.PeopleSort.ACCOUNT, ui_messages.JIRA_ACCOUNT_COLUMN),
    (catalog.PeopleSort.STATUS, ui_messages.STATUS_COLUMN),
)
STATUS_OPTIONS = (
    (catalog.PeopleStatus.ALL, ui_messages.ALL_PEOPLE_OPTION),
    (catalog.PeopleStatus.ACTIVE, ui_messages.ACTIVE_PEOPLE_OPTION),
    (catalog.PeopleStatus.INACTIVE, ui_messages.INACTIVE_PEOPLE_OPTION),
)
ARIA_SORT_BY_ORDER = {
    catalog.SortOrder.ASC: "ascending",
    catalog.SortOrder.DESC: "descending",
}

templates = Jinja2Templates(directory=TEMPLATES_DIR)
router = APIRouter()

SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
JiraClientDep = Annotated[JiraClient | None, Depends(get_jira_client)]
ActionForm = Annotated[str, Form()]
StatusQuery = Annotated[str, Query(alias="status")]
SortQuery = Annotated[str, Query()]
OrderQuery = Annotated[str, Query()]
StatusForm = Annotated[str, Form(alias="status")]
SortForm = Annotated[str, Form()]
OrderForm = Annotated[str, Form()]


@dataclass(frozen=True)
class GridHeader:
    """A sortable column header: its link, its label and its ``aria-sort`` value."""

    title: str
    url: str
    label: str
    aria_sort: str | None


@dataclass(frozen=True)
class GridView:
    """Validated filter and order of the people grid."""

    status: catalog.PeopleStatus = catalog.PeopleStatus.ALL
    sort: catalog.PeopleSort = catalog.PeopleSort.NAME
    order: catalog.SortOrder = catalog.SortOrder.ASC

    def url(
        self, sort: catalog.PeopleSort | None = None, order: catalog.SortOrder | None = None
    ) -> str:
        """Settings URL with this view's filter and the given (or current) sort and order."""
        values = {
            "status": self.status,
            "sort": sort or self.sort,
            "order": order or self.order,
        }
        return f"{SETTINGS_PATH}?{urlencode({key: str(value) for key, value in values.items()})}"

    def headers(self) -> list[GridHeader]:
        """Sortable headers; the current column links to the opposite order."""
        headers = []
        for sort, title in GRID_COLUMNS:
            is_current = sort is self.sort
            ascending = is_current and self.order is catalog.SortOrder.ASC
            next_order = catalog.SortOrder.DESC if ascending else catalog.SortOrder.ASC
            label_text = (
                ui_messages.SORT_DESCENDING_LABEL
                if next_order is catalog.SortOrder.DESC
                else ui_messages.SORT_ASCENDING_LABEL
            )
            headers.append(
                GridHeader(
                    title=title,
                    url=self.url(sort, next_order),
                    label=label_text.format(column=title),
                    aria_sort=ARIA_SORT_BY_ORDER[self.order] if is_current else None,
                )
            )
        return headers


def parse_grid_view(status_value: str, sort: str, order: str) -> GridView:
    """Validate the three grid parameters against the closed enums of ``catalog``.

    Raises:
        HTTPException: With status 400 if any value is not allowed.
    """
    try:
        return GridView(
            catalog.PeopleStatus(status_value), catalog.PeopleSort(sort), catalog.SortOrder(order)
        )
    except ValueError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=INVALID_FILTER_MESSAGE) from error


def get_grid_view(
    status_value: StatusQuery = catalog.PeopleStatus.ALL,
    sort: SortQuery = catalog.PeopleSort.NAME,
    order: OrderQuery = catalog.SortOrder.ASC,
) -> GridView:
    """Read the grid view from the query string (400 if a value is not allowed)."""
    return parse_grid_view(status_value, sort, order)


GridViewDep = Annotated[GridView, Depends(get_grid_view)]


def _back_to_settings(view: GridView | None = None) -> RedirectResponse:
    """Redirect to the settings screen after a successful change (POST/redirect/GET).

    Args:
        view: Grid filter and order to keep in the URL; none means the plain screen.
    """
    path = SETTINGS_PATH if view is None else view.url()
    return RedirectResponse(path, status_code=status.HTTP_303_SEE_OTHER)


def _grid_context(session: Session, view: GridView) -> dict[str, object]:
    """Template context shared by the full screen and the grid partial."""
    return {
        "people": catalog.people_grid(session, view.status, view.sort, view.order),
        "view": view,
        "headers": view.headers(),
        "status_options": STATUS_OPTIONS,
        "all_status": catalog.PeopleStatus.ALL,
        "activate_action": ACTIVATE_ACTION,
        "deactivate_action": DEACTIVATE_ACTION,
        "ui": ui_messages,
    }


def _render_grid(request: Request, session: Session, view: GridView) -> HTMLResponse:
    """Render only the people grid partial."""
    return templates.TemplateResponse(request, PEOPLE_GRID_TEMPLATE, _grid_context(session, view))


def _render_settings(
    request: Request,
    session: Session,
    error: str | None = None,
    notice: str | None = None,
    view: GridView = GridView(),
) -> HTMLResponse:
    """Render the settings screen with the people grid, optionally with an error or a notice.

    Args:
        request: Current request; its application state holds the Jira connection.
        session: Database session.
        error: Spanish error text; the response then has status 422.
        notice: Spanish text of a successful action, shown as a status message.
        view: Filter and order of the people grid.
    """
    context = {
        **_grid_context(session, view),
        "error": error,
        "notice": notice,
        "jira": request.app.state.jira_connection,
        "states": ConnectionState,
    }
    code = status.HTTP_422_UNPROCESSABLE_CONTENT if error else status.HTTP_200_OK
    return templates.TemplateResponse(request, SETTINGS_TEMPLATE, context, status_code=code)


@router.get(SETTINGS_PATH, response_class=HTMLResponse)
def show_settings(request: Request, session: SessionDep, view: GridViewDep) -> HTMLResponse:
    """Show the people grid; an HTMX request gets only the grid."""
    if HTMX_REQUEST_HEADER in request.headers:
        return _render_grid(request, session, view)
    return _render_settings(request, session, view=view)


@router.post("/settings/people/{person_id}")
def set_person_status(
    person_id: int,
    request: Request,
    session: SessionDep,
    action: ActionForm = "",
    status_value: StatusForm = catalog.PeopleStatus.ALL,
    sort: SortForm = catalog.PeopleSort.NAME,
    order: OrderForm = catalog.SortOrder.ASC,
) -> Response:
    """Activate or deactivate a person and answer with the grid in the same filter and order.

    An HTMX request gets the grid partial; any other request is redirected to the settings
    screen with the same filter and order.

    Raises:
        HTTPException: With status 400 if ``action`` or a grid field is not allowed, or 404 if
            the person does not exist.
    """
    view = parse_grid_view(status_value, sort, order)
    change = PERSON_ACTIONS.get(action)
    if change is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=INVALID_ACTION_MESSAGE)
    try:
        change(session, person_id)
    except catalog.NotFoundError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    if HTMX_REQUEST_HEADER in request.headers:
        return _render_grid(request, session, view)
    return _back_to_settings(view)


@router.post("/settings/jira/test")
def test_jira_connection(
    request: Request, settings: SettingsDep, client: JiraClientDep
) -> Response:
    """Validate the base JQL again, keep the result and go back to the settings screen."""
    request.app.state.jira_connection = check_connection(settings, client)
    return _back_to_settings()


@router.post("/settings/jira/sync")
def sync_jira_people(
    request: Request, session: SessionDep, settings: SettingsDep, client: JiraClientDep
) -> Response:
    """Create or update people from those assigned to recent tickets of the Jira project.

    Jira is not called when it is not configured or ``JIRA_PROJECT`` is missing.
    """
    if client is None:
        return _render_settings(request, session, ui_messages.JIRA_NOT_CONFIGURED_TEXT)
    if settings.jira_project is None:
        return _render_settings(request, session, ui_messages.SYNC_NO_PROJECT_TEXT)
    try:
        assignees = client.list_project_assignees(settings.jira_project)
    except JiraError as error:
        message = error_text(classify_error(error), failure_message(error))
        return _render_settings(request, session, message)
    result = people_sync.sync_people(session, assignees.users)
    notice = ui_messages.sync_result_text(
        result.created, result.updated, result.unchanged, result.skipped
    )
    if assignees.truncated:
        notice = f"{notice} {ui_messages.SYNC_TRUNCATED_TEXT}"
    return _render_settings(request, session, notice=notice)
