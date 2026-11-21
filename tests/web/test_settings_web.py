from collections.abc import Callable

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from radar_equipo.domain import catalog

type ClientFactory = Callable[[], TestClient]

OK_STATUS = 200
SEE_OTHER_STATUS = 303
FORBIDDEN_STATUS = 403
NOT_FOUND_STATUS = 404
UNPROCESSABLE_STATUS = 422
SETTINGS_PATH = "/settings"
HTMX_PATH = "/static/htmx.min.js"
DUPLICATE_PERSON_TEXT = "Ya existe una persona con ese nombre."
DUPLICATE_AREA_TEXT = "Ya existe un área con ese nombre."
DUPLICATE_JIRA_TEXT = "Esa cuenta de Jira ya está asignada a otra persona."
INVALID_NAME_TEXT = "El nombre debe tener entre 1 y 100 caracteres."
INACTIVE_TEXT = "Inactiva"
ACTIVE_TEXT = "Activa"
SCRIPT_NAME = "<script>alert(1)</script>"
ESCAPED_SCRIPT_NAME = "&lt;script&gt;alert(1)&lt;/script&gt;"


def post_form(client: TestClient, app_url: str, path: str, data: dict[str, str]) -> httpx.Response:
    """POST a form with the app ``Origin`` without following redirects."""
    return client.post(path, data=data, headers={"Origin": app_url}, follow_redirects=False)


def test_get_settings_lists_people_areas_and_loads_local_htmx(
    new_client: ClientFactory, session: Session
):
    client = new_client()
    catalog.create_person(session, "Ana Pérez")
    catalog.create_area(session, "Soporte")

    response = client.get(SETTINGS_PATH)

    assert response.status_code == OK_STATUS
    assert "Ana Pérez" in response.text
    assert "Soporte" in response.text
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


def test_post_person_redirects_and_person_appears_after_reload(
    new_client: ClientFactory, app_url: str
):
    client = new_client()
    response = post_form(client, app_url, "/settings/people", {"name": "Luis Soto"})

    assert response.status_code == SEE_OTHER_STATUS
    assert response.headers["location"] == SETTINGS_PATH
    assert "Luis Soto" in client.get(SETTINGS_PATH).text


def test_post_person_with_jira_account_id_shows_it(new_client: ClientFactory, app_url: str):
    client = new_client()
    post_form(
        client,
        app_url,
        "/settings/people",
        {"name": "Luis Soto", "email": "luis@example.com", "jira_account_id": "712020:abc"},
    )

    page = client.get(SETTINGS_PATH).text

    assert "712020:abc" in page
    assert "luis@example.com" in page


def test_duplicate_person_name_shows_spanish_message_and_creates_nothing(
    new_client: ClientFactory, app_url: str, session: Session
):
    client = new_client()
    catalog.create_person(session, "Ana Pérez")

    response = post_form(client, app_url, "/settings/people", {"name": "ana pérez"})

    assert response.status_code == UNPROCESSABLE_STATUS
    assert DUPLICATE_PERSON_TEXT in response.text
    assert len(catalog.list_people(session)) == 1


def test_blank_person_name_shows_spanish_message(new_client: ClientFactory, app_url: str):
    client = new_client()
    response = post_form(client, app_url, "/settings/people", {"name": "   "})

    assert response.status_code == UNPROCESSABLE_STATUS
    assert INVALID_NAME_TEXT in response.text


def test_duplicate_jira_account_shows_message_and_creates_no_person(
    new_client: ClientFactory, app_url: str, session: Session
):
    client = new_client()
    owner = catalog.create_person(session, "Ana Pérez")
    catalog.set_jira_account_id(session, owner.id, "712020:abc")

    response = post_form(
        client,
        app_url,
        "/settings/people",
        {"name": "Luis Soto", "jira_account_id": "712020:abc"},
    )

    assert response.status_code == UNPROCESSABLE_STATUS
    assert DUPLICATE_JIRA_TEXT in response.text
    assert [person.name for person in catalog.list_people(session)] == ["Ana Pérez"]


def test_person_name_with_script_is_rendered_escaped(new_client: ClientFactory, app_url: str):
    client = new_client()
    post_form(client, app_url, "/settings/people", {"name": SCRIPT_NAME})

    page = client.get(SETTINGS_PATH).text

    assert ESCAPED_SCRIPT_NAME in page
    assert SCRIPT_NAME not in page


def test_post_person_without_origin_is_forbidden(new_client: ClientFactory):
    client = new_client()
    response = client.post("/settings/people", data={"name": "Luis Soto"})

    assert response.status_code == FORBIDDEN_STATUS


def test_edit_person_updates_name_email_and_jira_account(
    new_client: ClientFactory, app_url: str, session: Session
):
    client = new_client()
    person = catalog.create_person(session, "Ana Pérez")

    response = post_form(
        client,
        app_url,
        f"/settings/people/{person.id}",
        {"name": "Ana Soto", "email": "ana@example.com", "jira_account_id": "712020:xyz"},
    )

    page = client.get(SETTINGS_PATH).text
    assert response.status_code == SEE_OTHER_STATUS
    assert "Ana Soto" in page
    assert "ana@example.com" in page
    assert "712020:xyz" in page


def test_edit_person_with_blank_jira_account_removes_it(
    new_client: ClientFactory, app_url: str, session: Session
):
    client = new_client()
    person = catalog.create_person(session, "Ana Pérez")
    catalog.set_jira_account_id(session, person.id, "712020:abc")

    post_form(
        client,
        app_url,
        f"/settings/people/{person.id}",
        {"name": "Ana Pérez", "jira_account_id": ""},
    )

    assert "712020:abc" not in client.get(SETTINGS_PATH).text


def test_edit_person_with_duplicate_jira_account_keeps_previous_data(
    new_client: ClientFactory, app_url: str, session: Session
):
    client = new_client()
    owner = catalog.create_person(session, "Ana Pérez")
    catalog.set_jira_account_id(session, owner.id, "712020:abc")
    other = catalog.create_person(session, "Luis Soto")

    response = post_form(
        client,
        app_url,
        f"/settings/people/{other.id}",
        {"name": "Luis Nuevo", "jira_account_id": "712020:abc"},
    )

    page = client.get(SETTINGS_PATH).text
    assert response.status_code == UNPROCESSABLE_STATUS
    assert DUPLICATE_JIRA_TEXT in response.text
    assert "Luis Soto" in page
    assert "Luis Nuevo" not in page


def test_edit_unknown_person_returns_404(new_client: ClientFactory, app_url: str):
    client = new_client()
    response = post_form(client, app_url, "/settings/people/999", {"name": "Nadie"})

    assert response.status_code == NOT_FOUND_STATUS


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


def test_post_area_redirects_and_area_appears_after_reload(new_client: ClientFactory, app_url: str):
    client = new_client()
    response = post_form(client, app_url, "/settings/areas", {"name": "Soporte"})

    assert response.status_code == SEE_OTHER_STATUS
    assert response.headers["location"] == SETTINGS_PATH
    assert "Soporte" in client.get(SETTINGS_PATH).text


def test_duplicate_area_name_shows_spanish_message(
    new_client: ClientFactory, app_url: str, session: Session
):
    client = new_client()
    catalog.create_area(session, "Soporte")

    response = post_form(client, app_url, "/settings/areas", {"name": "SOPORTE"})

    assert response.status_code == UNPROCESSABLE_STATUS
    assert DUPLICATE_AREA_TEXT in response.text
    assert len(catalog.list_areas(session)) == 1


def test_edit_area_renames_it(new_client: ClientFactory, app_url: str, session: Session):
    client = new_client()
    area = catalog.create_area(session, "Soporte")

    response = post_form(client, app_url, f"/settings/areas/{area.id}", {"name": "Plataforma"})

    page = client.get(SETTINGS_PATH).text
    assert response.status_code == SEE_OTHER_STATUS
    assert "Plataforma" in page


def test_edit_unknown_area_returns_404(new_client: ClientFactory, app_url: str):
    client = new_client()
    response = post_form(client, app_url, "/settings/areas/999", {"name": "Nada"})

    assert response.status_code == NOT_FOUND_STATUS


def test_deactivate_and_activate_area(new_client: ClientFactory, app_url: str, session: Session):
    client = new_client()
    area = catalog.create_area(session, "Soporte")

    post_form(client, app_url, f"/settings/areas/{area.id}", {"action": "deactivate"})
    deactivated_page = client.get(SETTINGS_PATH).text
    post_form(client, app_url, f"/settings/areas/{area.id}", {"action": "activate"})
    activated_page = client.get(SETTINGS_PATH).text

    assert INACTIVE_TEXT in deactivated_page
    assert INACTIVE_TEXT not in activated_page
