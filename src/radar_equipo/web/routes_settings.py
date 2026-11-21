"""Settings screen: activate or deactivate people and sync them from Jira."""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from radar_equipo.config import Settings
from radar_equipo.domain import catalog, people_sync
from radar_equipo.jira.client import JiraClient, JiraError
from radar_equipo.jira.connection import ConnectionState, check_connection, error_text
from radar_equipo.jira.incidents import classify_error, failure_message
from radar_equipo.messages import INVALID_ACTION_MESSAGE
from radar_equipo.web import ui_messages
from radar_equipo.web.deps import get_jira_client, get_session, get_settings

TEMPLATES_DIR = Path(__file__).parent / "templates"
SETTINGS_PATH = "/settings"
SETTINGS_TEMPLATE = "settings.html"
DEACTIVATE_ACTION = "deactivate"
ACTIVATE_ACTION = "activate"
PERSON_ACTIONS = {
    ACTIVATE_ACTION: catalog.activate_person,
    DEACTIVATE_ACTION: catalog.deactivate_person,
}

templates = Jinja2Templates(directory=TEMPLATES_DIR)
router = APIRouter()

SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
JiraClientDep = Annotated[JiraClient | None, Depends(get_jira_client)]
ActionForm = Annotated[str, Form()]


def _back_to_settings() -> RedirectResponse:
    """Redirect to the settings screen after a successful change (POST/redirect/GET)."""
    return RedirectResponse(SETTINGS_PATH, status_code=status.HTTP_303_SEE_OTHER)


def _render_settings(
    request: Request,
    session: Session,
    error: str | None = None,
    notice: str | None = None,
) -> HTMLResponse:
    """Render the settings screen with every person, optionally with an error or a notice.

    Args:
        request: Current request; its application state holds the Jira connection.
        session: Database session.
        error: Spanish error text; the response then has status 422.
        notice: Spanish text of a successful action, shown as a status message.
    """
    context = {
        "people": catalog.list_people(session),
        "error": error,
        "notice": notice,
        "jira": request.app.state.jira_connection,
        "states": ConnectionState,
        "ui": ui_messages,
    }
    code = status.HTTP_422_UNPROCESSABLE_CONTENT if error else status.HTTP_200_OK
    return templates.TemplateResponse(request, SETTINGS_TEMPLATE, context, status_code=code)


@router.get(SETTINGS_PATH, response_class=HTMLResponse)
def show_settings(request: Request, session: SessionDep) -> HTMLResponse:
    """Show the people catalog."""
    return _render_settings(request, session)


@router.post("/settings/people/{person_id}")
def set_person_status(person_id: int, session: SessionDep, action: ActionForm = "") -> Response:
    """Activate or deactivate a person; any other ``action`` is a client error.

    Raises:
        HTTPException: With status 400 if ``action`` is not allowed, or 404 if the person does
            not exist.
    """
    change = PERSON_ACTIONS.get(action)
    if change is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=INVALID_ACTION_MESSAGE)
    try:
        change(session, person_id)
    except catalog.NotFoundError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    return _back_to_settings()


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
    """Create or update people from the assignable users of the Jira project.

    Jira is not called when it is not configured or ``JIRA_PROJECT`` is missing.
    """
    if client is None:
        return _render_settings(request, session, ui_messages.JIRA_NOT_CONFIGURED_TEXT)
    if settings.jira_project is None:
        return _render_settings(request, session, ui_messages.SYNC_NO_PROJECT_TEXT)
    try:
        assignable = client.list_assignable_users(settings.jira_project)
    except JiraError as error:
        message = error_text(classify_error(error), failure_message(error))
        return _render_settings(request, session, message)
    result = people_sync.sync_people(session, assignable.users)
    notice = ui_messages.SYNC_RESULT_TEXT.format(
        created=result.created,
        updated=result.updated,
        unchanged=result.unchanged,
        skipped=result.skipped,
    )
    if assignable.truncated:
        notice = f"{notice} {ui_messages.SYNC_TRUNCATED_TEXT}"
    return _render_settings(request, session, notice=notice)
