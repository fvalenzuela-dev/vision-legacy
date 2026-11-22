from collections.abc import Callable

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from html_tree import has_class, parse_elements
from radar_equipo.domain import catalog

type ClientFactory = Callable[[], TestClient]
type JiraClientFactory = Callable[..., TestClient]

OK_STATUS = 200
SEE_OTHER_STATUS = 303
FORBIDDEN_STATUS = 403
BAD_REQUEST_STATUS = 400
NOT_FOUND_STATUS = 404
UNPROCESSABLE_STATUS = 422
SETTINGS_PATH = "/settings"
HTMX_PATH = "/static/htmx.min.js"
AREAS_HEADING_TEXT = "Áreas"
AREAS_FORM_ACTION = 'action="/settings/areas'
GONE_ROUTE_STATUSES = (404, 405)
INACTIVE_TEXT = "Inactiva"
ACTIVE_TEXT = "Activa"
CREATE_PATH = "/settings/people"
MISSING_PERSON_PATH = "/settings/people/999"
GONE_JIRA_PATHS = ("/settings/jira/user-search", "/settings/jira/assign")
EDITABLE_MARKERS = ('<input name="name"', 'name="jira_account_id"', 'action="/settings/people"')
SCRIPT_NAME = "<script>alert(1)</script>"
ESCAPED_SCRIPT_NAME = "&lt;script&gt;alert(1)&lt;/script&gt;"


def post_form(client: TestClient, app_url: str, path: str, data: dict[str, str]) -> httpx.Response:
    """POST a form with the app ``Origin`` without following redirects."""
    return client.post(path, data=data, headers={"Origin": app_url}, follow_redirects=False)


def test_get_settings_lists_people_and_loads_local_htmx(
    new_client: ClientFactory, session: Session
):
    client = new_client()
    catalog.create_person(session, "Ana Pérez")

    response = client.get(SETTINGS_PATH)

    assert response.status_code == OK_STATUS
    assert "Ana Pérez" in response.text
    assert HTMX_PATH in response.text


def test_layout_is_spanish_with_a_settings_menu_link(new_client: ClientFactory):
    client = new_client()
    response = client.get(SETTINGS_PATH)

    assert '<html lang="es">' in response.text
    assert f'href="{SETTINGS_PATH}"' in response.text
    assert "Configuración" in response.text


def test_settings_page_loads_nothing_from_the_internet(new_client: ClientFactory):
    client = new_client()
    response = client.get(SETTINGS_PATH)

    assert "http://" not in response.text
    assert "https://" not in response.text


def test_htmx_is_served_from_static(new_client: ClientFactory):
    client = new_client()
    response = client.get(HTMX_PATH)

    assert response.status_code == OK_STATUS
    assert "htmx" in response.text


def test_deactivate_person_marks_it_as_inactive(
    new_client: ClientFactory, app_url: str, session: Session
):
    client = new_client()
    person = catalog.create_person(session, "Ana Pérez")
    assert INACTIVE_TEXT not in client.get(SETTINGS_PATH).text

    response = post_form(client, app_url, f"/settings/people/{person.id}", {"action": "deactivate"})

    assert response.status_code == SEE_OTHER_STATUS
    assert INACTIVE_TEXT in client.get(SETTINGS_PATH).text


def test_activate_person_marks_it_as_active_again(
    new_client: ClientFactory, app_url: str, session: Session
):
    client = new_client()
    person = catalog.create_person(session, "Ana Pérez")
    catalog.deactivate_person(session, person.id)

    post_form(client, app_url, f"/settings/people/{person.id}", {"action": "activate"})

    page = client.get(SETTINGS_PATH).text
    assert INACTIVE_TEXT not in page
    assert ACTIVE_TEXT in page


def test_settings_page_has_no_areas_section(new_client: ClientFactory):
    client = new_client()

    response = client.get(SETTINGS_PATH)

    assert AREAS_HEADING_TEXT not in response.text
    assert AREAS_FORM_ACTION not in response.text


@pytest.mark.parametrize("path", ["/settings/areas", "/settings/areas/1"])
def test_area_routes_no_longer_exist_and_write_nothing(
    new_client: ClientFactory, app_url: str, session: Session, path: str
):
    client = new_client()

    response = post_form(client, app_url, path, {"name": "Soporte"})

    area_count = session.scalar(text("SELECT count(*) FROM area"))
    assert response.status_code in GONE_ROUTE_STATUSES
    assert area_count == 0


def test_person_creation_route_no_longer_exists_and_writes_nothing(
    new_client: ClientFactory, app_url: str, session: Session
):
    response = post_form(new_client(), app_url, CREATE_PATH, {"name": "Ana"})

    assert response.status_code in GONE_ROUTE_STATUSES
    assert catalog.list_people(session) == []


def test_post_without_action_is_rejected_and_the_name_does_not_change(
    new_client: ClientFactory, app_url: str, session: Session
):
    person = catalog.create_person(session, "Ana Pérez")

    response = post_form(new_client(), app_url, f"/settings/people/{person.id}", {"name": "Otro"})

    session.expire_all()
    assert response.status_code == BAD_REQUEST_STATUS
    assert [item.name for item in catalog.list_people(session)] == ["Ana Pérez"]


def test_post_with_an_unknown_action_is_rejected(
    new_client: ClientFactory, app_url: str, session: Session
):
    person = catalog.create_person(session, "Ana Pérez")

    response = post_form(
        new_client(), app_url, f"/settings/people/{person.id}", {"action": "rename"}
    )

    assert response.status_code == BAD_REQUEST_STATUS


def test_changing_an_unknown_person_returns_404(new_client: ClientFactory, app_url: str):
    response = post_form(new_client(), app_url, MISSING_PERSON_PATH, {"action": "activate"})

    assert response.status_code == NOT_FOUND_STATUS


@pytest.mark.parametrize("path", GONE_JIRA_PATHS)
def test_account_search_and_assignment_routes_no_longer_exist(
    new_jira_client: JiraClientFactory, app_url: str, path: str
):
    response = post_form(new_jira_client(), app_url, path, {"query": "ana", "person_id": "1"})

    assert response.status_code in GONE_ROUTE_STATUSES


def test_settings_page_has_no_editable_person_fields_or_creation_form(
    new_jira_client: JiraClientFactory, session: Session
):
    catalog.create_person(session, "Ana Pérez")

    page = new_jira_client().get(SETTINGS_PATH).text

    assert [marker for marker in EDITABLE_MARKERS if marker in page] == []
    assert "user-search" not in page
    assert "Buscar usuario de Jira" not in page


def test_manual_person_is_listed_with_its_toggle_button(
    new_client: ClientFactory, session: Session
):
    person = catalog.create_person(session, "Ana Pérez")

    page = new_client().get(SETTINGS_PATH).text

    assert "Ana Pérez" in page
    assert f'action="/settings/people/{person.id}"' in page
    assert "Desactivar" in page


def test_person_name_with_script_is_rendered_escaped(new_client: ClientFactory, session: Session):
    catalog.create_person(session, SCRIPT_NAME)

    page = new_client().get(SETTINGS_PATH).text

    assert ESCAPED_SCRIPT_NAME in page
    assert SCRIPT_NAME not in page


def test_people_table_has_a_header_and_a_body_for_the_data_table_styles(
    new_client: ClientFactory, session: Session
):
    catalog.create_person(session, "Ana Pérez")
    html = new_client().get(SETTINGS_PATH).text

    tables = [t for t in parse_elements(html, "table") if has_class(t["attrs"], "c-table")]
    heads = [e for e in parse_elements(html, "thead") if e["parent"][0] == "table"]
    bodies = [e for e in parse_elements(html, "tbody") if e["parent"][0] == "table"]
    header_cells = [e for e in parse_elements(html, "th") if e["parent"][0] == "tr"]

    assert len(tables) == 1
    assert len(heads) == 1
    assert len(bodies) == 1
    assert header_cells
