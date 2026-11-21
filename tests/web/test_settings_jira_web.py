from collections.abc import Callable

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from jira_fakes import ASSIGNABLE_USERS_PATH, FakeJira
from radar_equipo.domain import catalog

type JiraClientFactory = Callable[..., TestClient]

OK_STATUS = 200
SEE_OTHER_STATUS = 303
FORBIDDEN_STATUS = 403
NOT_FOUND_STATUS = 404
UNPROCESSABLE_STATUS = 422
SETTINGS_PATH = "/settings"
TEST_PATH = "/settings/jira/test"
SEARCH_USER_PATH = "/settings/jira/user-search"
ASSIGN_PATH = "/settings/jira/assign"
PARSE_PATH = "/rest/api/3/jql/parse"
USERS_PATH = "/rest/api/3/user/search"
NOT_CONFIGURED_TEXT = "Jira no está configurado."
VALID_TEXT = "JQL válida"
UNCHECKED_TEXT = "Sin verificar"
AUTH_TEXT = "Revise `JIRA_EMAIL`/`JIRA_API_TOKEN`."
UNAVAILABLE_TEXT = "Jira no respondió."
JQL_ERROR_TEXT = "Field foo does not exist"
TOKEN_VALUE = "secret-token-xyz"
ANA_ACCOUNT = "acc-ana"
DUPLICATE_JIRA_TEXT = "Esa cuenta de Jira ya está asignada a otra persona."
MISSING_ID = "999"
SERVICE_UNAVAILABLE = 503
ENGLISH_REJECTION = "Jira rejected"
QUERY_MAX_LENGTH = 100
SYNC_PATH = "/settings/jira/sync"
METHOD_NOT_ALLOWED_STATUS = 405
NO_PROJECT_TEXT = "Defina `JIRA_PROJECT` para sincronizar las personas."
TRUNCATED_TEXT = "Se alcanzó el tope de páginas; es posible que falten personas."
SYNC_FORM = 'method="post" action="/settings/jira/sync"'
STATUS_ROLE = 'role="status"'
INACTIVE_TEXT = "Inactiva"
USER_PAGES = 20
PAGE_SIZE = 100


def post_form(
    client: TestClient, app_url: str, path: str, data: dict[str, str], origin: bool = True
) -> httpx.Response:
    headers = {"Origin": app_url} if origin else {}
    return client.post(path, data=data, headers=headers, follow_redirects=False)


def test_settings_without_jira_shows_not_configured(new_jira_client: JiraClientFactory):
    response = new_jira_client(configured=False).get(SETTINGS_PATH)

    assert response.status_code == OK_STATUS
    assert NOT_CONFIGURED_TEXT in response.text


def test_settings_before_the_check_shows_unchecked(new_jira_client: JiraClientFactory):
    assert UNCHECKED_TEXT in new_jira_client().get(SETTINGS_PATH).text


def test_lifespan_with_a_valid_jql_shows_it_and_never_the_token(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    with new_jira_client() as client:
        response = client.get(SETTINGS_PATH)

    assert VALID_TEXT in response.text
    assert TOKEN_VALUE not in response.text
    assert fake_jira.count(PARSE_PATH) == 1


def test_lifespan_without_jira_makes_no_request(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    with new_jira_client(configured=False) as client:
        client.get(SETTINGS_PATH)

    assert fake_jira.requests == []


def test_lifespan_with_auth_error_shows_the_credentials_hint(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.parse_status = 401
    fake_jira.parse_body = {}

    with new_jira_client() as client:
        response = client.get(SETTINGS_PATH)

    assert response.status_code == OK_STATUS
    assert AUTH_TEXT in response.text
    assert TOKEN_VALUE not in response.text


def test_lifespan_with_jira_down_shows_unavailable_and_starts(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.parse_status = SERVICE_UNAVAILABLE
    fake_jira.parse_body = {}

    with new_jira_client() as client:
        response = client.get(SETTINGS_PATH)

    assert response.status_code == OK_STATUS
    assert UNAVAILABLE_TEXT in response.text


def test_test_connection_revalidates_and_shows_the_new_state(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    fake_jira.parse_body = {"queries": [{"errors": [JQL_ERROR_TEXT]}]}
    with new_jira_client() as client:
        assert JQL_ERROR_TEXT in client.get(SETTINGS_PATH).text
        fake_jira.parse_body = {"queries": [{"errors": []}]}

        response = post_form(client, app_url, TEST_PATH, {})
        page = client.get(SETTINGS_PATH).text

    assert response.status_code == SEE_OTHER_STATUS
    assert response.headers["location"] == SETTINGS_PATH
    assert VALID_TEXT in page
    assert JQL_ERROR_TEXT not in page


def test_test_connection_without_jira_makes_no_request(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    client = new_jira_client(configured=False)

    response = post_form(client, app_url, TEST_PATH, {})

    assert response.status_code == SEE_OTHER_STATUS
    assert fake_jira.requests == []
    assert NOT_CONFIGURED_TEXT in client.get(SETTINGS_PATH).text


def test_test_connection_without_origin_is_forbidden(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    response = post_form(new_jira_client(), app_url, TEST_PATH, {}, origin=False)

    assert response.status_code == FORBIDDEN_STATUS
    assert fake_jira.requests == []


def test_user_search_lists_only_people_accounts(
    new_jira_client: JiraClientFactory, app_url: str, session: Session, fake_jira: FakeJira
):
    person = catalog.create_person(session, "Ana Pérez")

    response = post_form(
        new_jira_client(),
        app_url,
        SEARCH_USER_PATH,
        {"query": "ana", "person_id": str(person.id)},
    )

    assert response.status_code == OK_STATUS
    assert "Ana Gómez" in response.text
    assert ANA_ACCOUNT in response.text
    assert "Some Bot" not in response.text
    assert fake_jira.count(USERS_PATH) == 1


def test_choosing_a_candidate_saves_the_account_on_the_person(
    new_jira_client: JiraClientFactory, app_url: str, session: Session
):
    person = catalog.create_person(session, "Ana Pérez")
    client = new_jira_client()

    response = post_form(
        client, app_url, ASSIGN_PATH, {"person_id": str(person.id), "account_id": ANA_ACCOUNT}
    )

    assert response.status_code == SEE_OTHER_STATUS
    assert response.headers["location"] == SETTINGS_PATH
    session.expire_all()
    assert catalog.list_people(session)[0].jira_account_id == ANA_ACCOUNT
    assert ANA_ACCOUNT in client.get(SETTINGS_PATH).text


def test_choosing_an_account_already_in_use_shows_the_message(
    new_jira_client: JiraClientFactory, app_url: str, session: Session
):
    owner = catalog.create_person(session, "Luis Soto")
    catalog.set_jira_account_id(session, owner.id, ANA_ACCOUNT)
    person = catalog.create_person(session, "Ana Pérez")

    response = post_form(
        new_jira_client(),
        app_url,
        ASSIGN_PATH,
        {"person_id": str(person.id), "account_id": ANA_ACCOUNT},
    )

    assert response.status_code == UNPROCESSABLE_STATUS
    assert DUPLICATE_JIRA_TEXT in response.text


def test_assigning_to_a_missing_person_is_not_found(
    new_jira_client: JiraClientFactory, app_url: str
):
    response = post_form(
        new_jira_client(), app_url, ASSIGN_PATH, {"person_id": MISSING_ID, "account_id": "x"}
    )

    assert response.status_code == NOT_FOUND_STATUS


def test_assigning_with_a_non_numeric_person_is_a_client_error(
    new_jira_client: JiraClientFactory, app_url: str
):
    response = post_form(
        new_jira_client(), app_url, ASSIGN_PATH, {"person_id": "abc", "account_id": "x"}
    )

    assert response.status_code == UNPROCESSABLE_STATUS


def test_user_search_with_a_blank_query_is_rejected_without_calling_jira(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    response = post_form(new_jira_client(), app_url, SEARCH_USER_PATH, {"query": "   "})

    assert response.status_code == UNPROCESSABLE_STATUS
    assert fake_jira.requests == []


def test_user_search_without_jira_shows_not_configured(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    response = post_form(
        new_jira_client(configured=False), app_url, SEARCH_USER_PATH, {"query": "ana"}
    )

    assert response.status_code == UNPROCESSABLE_STATUS
    assert NOT_CONFIGURED_TEXT in response.text
    assert fake_jira.requests == []


def test_user_search_with_auth_error_shows_the_hint_without_the_token(
    new_jira_client: JiraClientFactory,
    app_url: str,
    session: Session,
    fake_jira: FakeJira,
):
    person = catalog.create_person(session, "Ana Pérez")
    fake_jira.users_status = 401
    fake_jira.users_body = {}

    response = post_form(
        new_jira_client(),
        app_url,
        SEARCH_USER_PATH,
        {"query": "ana", "person_id": str(person.id)},
    )

    assert response.status_code == UNPROCESSABLE_STATUS
    assert AUTH_TEXT in response.text
    assert TOKEN_VALUE not in response.text


def test_user_search_without_origin_is_forbidden(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    response = post_form(
        new_jira_client(), app_url, SEARCH_USER_PATH, {"query": "ana"}, origin=False
    )

    assert response.status_code == FORBIDDEN_STATUS
    assert fake_jira.requests == []


def test_user_search_without_a_person_is_rejected_without_calling_jira(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    response = post_form(new_jira_client(), app_url, SEARCH_USER_PATH, {"query": "ana"})

    assert response.status_code == UNPROCESSABLE_STATUS
    assert "Seleccione una persona." in response.text
    assert fake_jira.requests == []


def test_lifespan_with_a_rejected_parse_request_shows_the_jira_message(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.parse_status = 400
    fake_jira.parse_body = {"errorMessages": [JQL_ERROR_TEXT]}

    with new_jira_client() as client:
        response = client.get(SETTINGS_PATH)

    assert response.status_code == OK_STATUS
    assert JQL_ERROR_TEXT in response.text


def test_lifespan_with_a_rejected_parse_request_without_details_shows_a_spanish_text(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.parse_status = 400
    fake_jira.parse_body = {}

    with new_jira_client() as client:
        response = client.get(SETTINGS_PATH)

    assert "Jira rechazó la consulta sin dar detalles." in response.text
    assert ENGLISH_REJECTION not in response.text


def test_user_search_rejected_by_jira_shows_spanish_text(
    new_jira_client: JiraClientFactory, app_url: str, session: Session, fake_jira: FakeJira
):
    person = catalog.create_person(session, "Ana Pérez")
    fake_jira.users_status = 400
    fake_jira.users_body = {"errorMessages": ["bad query"]}

    response = post_form(
        new_jira_client(),
        app_url,
        SEARCH_USER_PATH,
        {"query": "ana", "person_id": str(person.id)},
    )

    assert "bad query" in response.text
    assert ENGLISH_REJECTION not in response.text


def test_user_search_longer_than_the_limit_shows_its_own_message(
    new_jira_client: JiraClientFactory, app_url: str, session: Session, fake_jira: FakeJira
):
    person = catalog.create_person(session, "Ana Pérez")

    response = post_form(
        new_jira_client(),
        app_url,
        SEARCH_USER_PATH,
        {"query": "a" * (QUERY_MAX_LENGTH + 1), "person_id": str(person.id)},
    )

    assert response.status_code == UNPROCESSABLE_STATUS
    assert f"La búsqueda puede tener hasta {QUERY_MAX_LENGTH} caracteres." in response.text
    assert "Escriba un nombre o correo" not in response.text
    assert fake_jira.requests == []


def test_assigning_a_blank_account_shows_its_own_message(
    new_jira_client: JiraClientFactory, app_url: str, session: Session
):
    person = catalog.create_person(session, "Ana Pérez")

    response = post_form(
        new_jira_client(), app_url, ASSIGN_PATH, {"person_id": str(person.id), "account_id": "  "}
    )

    assert response.status_code == UNPROCESSABLE_STATUS
    assert "Seleccione un usuario de Jira." in response.text
    assert "El nombre debe tener" not in response.text


def test_search_form_limits_the_query_length_with_the_same_constant(
    new_jira_client: JiraClientFactory,
):
    text = new_jira_client().get(SETTINGS_PATH).text

    assert f'maxlength="{QUERY_MAX_LENGTH}"' in text


def sync_page(index: int) -> list[dict[str, str]]:
    """A full page of Jira users, as long as the page size."""
    return [
        {
            "accountId": f"acc-{index}-{position}",
            "displayName": f"User {index}-{position}",
            "accountType": "atlassian",
        }
        for position in range(PAGE_SIZE)
    ]


def test_sync_creates_inactive_people_and_reports_the_counts(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    client = new_jira_client()

    response = post_form(client, app_url, SYNC_PATH, {})
    page = client.get(SETTINGS_PATH).text

    assert response.status_code == OK_STATUS
    assert STATUS_ROLE in response.text
    assert "2 nuevas" in response.text
    assert "Bea Ruiz" in page
    assert "Ana Gómez" in page
    assert "Some Bot" not in page
    assert page.count(INACTIVE_TEXT) == 2
    assert fake_jira.count(ASSIGNABLE_USERS_PATH) == 1


def test_syncing_twice_leaves_everything_unchanged(
    new_jira_client: JiraClientFactory, app_url: str
):
    client = new_jira_client()
    post_form(client, app_url, SYNC_PATH, {})

    response = post_form(client, app_url, SYNC_PATH, {})

    assert response.status_code == OK_STATUS
    assert "0 nuevas" in response.text
    assert "2 sin cambios" in response.text


def test_sync_without_jira_shows_not_configured_and_makes_no_request(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    response = post_form(new_jira_client(configured=False), app_url, SYNC_PATH, {})

    assert response.status_code == UNPROCESSABLE_STATUS
    assert NOT_CONFIGURED_TEXT in response.text
    assert 'role="alert"' in response.text
    assert fake_jira.requests == []


def test_sync_without_a_project_asks_for_it_and_makes_no_request(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    response = post_form(new_jira_client(project=None), app_url, SYNC_PATH, {})

    assert response.status_code == UNPROCESSABLE_STATUS
    assert NO_PROJECT_TEXT in response.text
    assert fake_jira.requests == []


def test_sync_with_auth_error_shows_the_hint_without_the_token_and_changes_nothing(
    new_jira_client: JiraClientFactory, app_url: str, session: Session, fake_jira: FakeJira
):
    fake_jira.assignable_status = 401
    fake_jira.assignable_body = {}

    response = post_form(new_jira_client(), app_url, SYNC_PATH, {})

    assert response.status_code == UNPROCESSABLE_STATUS
    assert AUTH_TEXT in response.text
    assert TOKEN_VALUE not in response.text
    assert catalog.list_people(session) == []


def test_sync_with_jira_down_shows_unavailable_and_changes_nothing(
    new_jira_client: JiraClientFactory, app_url: str, session: Session, fake_jira: FakeJira
):
    fake_jira.assignable_status = SERVICE_UNAVAILABLE
    fake_jira.assignable_body = {}

    response = post_form(new_jira_client(), app_url, SYNC_PATH, {})

    assert response.status_code == UNPROCESSABLE_STATUS
    assert UNAVAILABLE_TEXT in response.text
    assert catalog.list_people(session) == []


def test_sync_warns_when_the_page_cap_cut_the_list(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    fake_jira.assignable_pages = [sync_page(index) for index in range(USER_PAGES)]

    response = post_form(new_jira_client(), app_url, SYNC_PATH, {})

    assert response.status_code == OK_STATUS
    assert TRUNCATED_TEXT in response.text
    assert f"{USER_PAGES * PAGE_SIZE} nuevas" in response.text


def test_sync_without_truncation_does_not_warn(
    new_jira_client: JiraClientFactory, app_url: str
):
    response = post_form(new_jira_client(), app_url, SYNC_PATH, {})

    assert response.status_code == OK_STATUS
    assert TRUNCATED_TEXT not in response.text


def test_sync_without_origin_is_forbidden_and_makes_no_request(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    response = post_form(new_jira_client(), app_url, SYNC_PATH, {}, origin=False)

    assert response.status_code == FORBIDDEN_STATUS
    assert fake_jira.requests == []


def test_syncing_with_get_is_not_allowed(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = new_jira_client().get(SYNC_PATH)

    assert response.status_code == METHOD_NOT_ALLOWED_STATUS
    assert fake_jira.requests == []


def test_settings_with_jira_has_the_sync_form(new_jira_client: JiraClientFactory):
    text = new_jira_client().get(SETTINGS_PATH).text

    assert SYNC_FORM in text
    assert "Sincronizar personas desde Jira" in text
