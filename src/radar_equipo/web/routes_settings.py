"""Settings screen: create, edit and deactivate people."""

from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from radar_equipo.config import Settings
from radar_equipo.domain import catalog, people_sync
from radar_equipo.jira.client import JiraClient, JiraError, JiraUser
from radar_equipo.jira.connection import ConnectionState, check_connection, error_text
from radar_equipo.jira.incidents import classify_error, failure_message
from radar_equipo.messages import NOT_FOUND_MESSAGE
from radar_equipo.models import Person
from radar_equipo.web import ui_messages
from radar_equipo.web.deps import get_jira_client, get_session, get_settings

TEMPLATES_DIR = Path(__file__).parent / "templates"
SETTINGS_PATH = "/settings"
SETTINGS_TEMPLATE = "settings.html"
DEACTIVATE_ACTION = "deactivate"
ACTIVATE_ACTION = "activate"

templates = Jinja2Templates(directory=TEMPLATES_DIR)
router = APIRouter()

SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
JiraClientDep = Annotated[JiraClient | None, Depends(get_jira_client)]
NameForm = Annotated[str, Form()]
OptionalForm = Annotated[str, Form()]


def _back_to_settings() -> RedirectResponse:
    """Redirect to the settings screen after a successful change (POST/redirect/GET)."""
    return RedirectResponse(SETTINGS_PATH, status_code=status.HTTP_303_SEE_OTHER)


def _error_text(error: catalog.CatalogError, duplicate_name_text: str) -> str:
    """Translate a catalog domain error into the Spanish text shown on screen."""
    if isinstance(error, catalog.DuplicateNameError):
        return duplicate_name_text
    if isinstance(error, catalog.DuplicateJiraAccountError):
        return ui_messages.DUPLICATE_JIRA_ACCOUNT_ERROR
    return ui_messages.INVALID_NAME_ERROR


def _render_settings(
    request: Request,
    session: Session,
    error: str | None = None,
    notice: str | None = None,
    jira_users: list[JiraUser] | None = None,
    search_person_id: int | None = None,
) -> HTMLResponse:
    """Render the settings screen with every person, optionally with an error.

    Args:
        request: Current request; its application state holds the Jira connection.
        session: Database session.
        error: Spanish error text; the response then has status 422.
        notice: Spanish text of a successful action, shown as a status message.
        jira_users: Candidates of a Jira user search, or ``None`` if none was made.
        search_person_id: Person the candidates are meant for.
    """
    context = {
        "people": catalog.list_people(session),
        "error": error,
        "notice": notice,
        "jira": request.app.state.jira_connection,
        "states": ConnectionState,
        "user_query_max_length": ui_messages.USER_QUERY_MAX_LENGTH,
        "jira_users": jira_users,
        "search_person_id": search_person_id,
        "ui": ui_messages,
    }
    code = status.HTTP_422_UNPROCESSABLE_CONTENT if error else status.HTTP_200_OK
    return templates.TemplateResponse(request, SETTINGS_TEMPLATE, context, status_code=code)


def _blank_to_none(value: str) -> str | None:
    """Turn blank form text into ``None``."""
    return value.strip() or None


def _create_person_with_account(
    session: Session, name: str, email: str, jira_account_id: str
) -> None:
    """Create a person and assign the Jira account, leaving no person behind on failure."""
    person = catalog.create_person(session, name, _blank_to_none(email))
    try:
        catalog.set_jira_account_id(session, person.id, _blank_to_none(jira_account_id))
    except catalog.CatalogError:
        session.delete(person)
        session.commit()
        raise


def _update_person_with_account(
    session: Session, person_id: int, name: str, email: str, jira_account_id: str
) -> None:
    """Update a person and their Jira account, restoring the old data on failure."""
    person = session.get(Person, person_id)
    if person is None:
        raise catalog.NotFoundError(NOT_FOUND_MESSAGE)
    previous = (person.name, person.email)
    catalog.update_person(session, person_id, name, _blank_to_none(email))
    try:
        catalog.set_jira_account_id(session, person_id, _blank_to_none(jira_account_id))
    except catalog.CatalogError:
        catalog.update_person(session, person_id, *previous)
        raise


def _apply_change(
    request: Request,
    session: Session,
    change: Callable[[], object],
    duplicate_name_text: str,
) -> Response:
    """Run a catalog change and answer with a redirect, a 404 or the error on screen.

    Args:
        request: Current request, used to render the error.
        session: Database session.
        change: Function that performs the change and may raise catalog errors.
        duplicate_name_text: Spanish text for a duplicate name of this kind of entry.

    Returns:
        A redirect to the settings screen on success, or the screen with the error.

    Raises:
        HTTPException: With status 404 if the entry does not exist.
    """
    try:
        change()
    except catalog.NotFoundError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except catalog.CatalogError as error:
        return _render_settings(request, session, _error_text(error, duplicate_name_text))
    return _back_to_settings()


@router.get(SETTINGS_PATH, response_class=HTMLResponse)
def show_settings(request: Request, session: SessionDep) -> HTMLResponse:
    """Show the people catalog."""
    return _render_settings(request, session)


@router.post("/settings/people")
def create_person(
    request: Request,
    session: SessionDep,
    name: NameForm,
    email: OptionalForm = "",
    jira_account_id: OptionalForm = "",
) -> Response:
    """Create a person, or show the validation error in Spanish."""
    return _apply_change(
        request,
        session,
        partial(_create_person_with_account, session, name, email, jira_account_id),
        ui_messages.PERSON_DUPLICATE_NAME_ERROR,
    )


@router.post("/settings/people/{person_id}")
def edit_person(
    person_id: int,
    request: Request,
    session: SessionDep,
    name: OptionalForm = "",
    email: OptionalForm = "",
    jira_account_id: OptionalForm = "",
    action: OptionalForm = "",
) -> Response:
    """Edit a person or, with ``action``, activate or deactivate them."""
    change: Callable[[], object]
    if action == DEACTIVATE_ACTION:
        change = partial(catalog.deactivate_person, session, person_id)
    elif action == ACTIVATE_ACTION:
        change = partial(catalog.activate_person, session, person_id)
    else:
        change = partial(
            _update_person_with_account, session, person_id, name, email, jira_account_id
        )
    return _apply_change(request, session, change, ui_messages.PERSON_DUPLICATE_NAME_ERROR)


def _parse_person_id(raw: str) -> int | None:
    """Return the person id in a form value, ``None`` if it is not a number."""
    try:
        return int(raw)
    except ValueError:
        return None


@router.post("/settings/jira/test")
def test_jira_connection(
    request: Request, settings: SettingsDep, client: JiraClientDep
) -> Response:
    """Validate the base JQL again, keep the result and go back to the settings screen."""
    request.app.state.jira_connection = check_connection(settings, client)
    return _back_to_settings()


@router.post("/settings/jira/user-search")
def search_jira_users(
    request: Request,
    session: SessionDep,
    client: JiraClientDep,
    query: OptionalForm = "",
    person_id: OptionalForm = "",
) -> Response:
    """Search Jira accounts by name or email to complete a person's ``accountId``."""
    text = query.strip()
    chosen = _parse_person_id(person_id)
    if client is None:
        return _render_settings(request, session, ui_messages.JIRA_NOT_CONFIGURED_TEXT)
    if not text:
        return _render_settings(request, session, ui_messages.BLANK_USER_QUERY_ERROR)
    if len(text) > ui_messages.USER_QUERY_MAX_LENGTH:
        return _render_settings(request, session, ui_messages.USER_QUERY_TOO_LONG_ERROR)
    if chosen is None:
        return _render_settings(request, session, ui_messages.SELECT_PERSON_ERROR)
    try:
        users = client.search_users(text)
    except JiraError as error:
        message = error_text(classify_error(error), failure_message(error))
        return _render_settings(request, session, message)
    return _render_settings(request, session, jira_users=users, search_person_id=chosen)


@router.post("/settings/jira/assign")
def assign_jira_account(
    request: Request,
    session: SessionDep,
    person_id: OptionalForm = "",
    account_id: OptionalForm = "",
) -> Response:
    """Save the chosen Jira account on a person."""
    chosen = _parse_person_id(person_id)
    if chosen is None:
        return _render_settings(request, session, ui_messages.SELECT_PERSON_ERROR)
    if not account_id.strip():
        return _render_settings(request, session, ui_messages.BLANK_JIRA_ACCOUNT_ERROR)
    return _apply_change(
        request,
        session,
        partial(catalog.set_jira_account_id, session, chosen, account_id),
        ui_messages.PERSON_DUPLICATE_NAME_ERROR,
    )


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
