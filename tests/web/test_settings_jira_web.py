import html
import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from html_tree import has_class, parse_elements
from jira_fakes import ANA_ACCOUNT, SEARCH_PATH, FakeJira, issue_json
from radar_equipo.domain import catalog
from radar_equipo.models import Person

type JiraClientFactory = Callable[..., TestClient]

OK_STATUS = 200
NOT_FOUND_STATUS = 404
FORBIDDEN_STATUS = 403
UNPROCESSABLE_STATUS = 422
SETTINGS_PATH = "/settings"
TEST_PATH = "/settings/jira/test"
NOT_CONFIGURED_TEXT = "Jira no está configurado."
VALID_TEXT = "JQL válida"
UNCHECKED_TEXT = "Sin verificar"
INVALID_JQL_TEXT = "La JQL no es válida"
CONNECTION_BUTTON_TEXT = "Probar conexión"
REMOVED_STATE_TEXTS = (
    VALID_TEXT,
    UNCHECKED_TEXT,
    INVALID_JQL_TEXT,
    CONNECTION_BUTTON_TEXT,
    'action="/settings/jira/test"',
)
AUTH_TEXT = "Revise `JIRA_EMAIL`/`JIRA_API_TOKEN`."
UNAVAILABLE_TEXT = "Jira no respondió."
TOKEN_VALUE = "secret-token-xyz"
SERVICE_UNAVAILABLE = 503
BAD_REQUEST_STATUS = 400
SYNC_PATH = "/settings/jira/sync"
METHOD_NOT_ALLOWED_STATUS = 405
NO_PROJECT_TEXT = "Defina `JIRA_PROJECT` para sincronizar las personas."
TRUNCATED_TEXT = "Se alcanzó el tope de páginas; es posible que falten personas."
SYNC_FORM = 'method="post" action="/settings/jira/sync"'
STATUS_ROLE = 'role="status"'
INACTIVE_TEXT = "Inactiva"
SEARCH_PAGES = 20
PROJECT = "OPS"
PEOPLE_JQL = 'project = "OPS" AND assignee IS NOT EMPTY AND updated >= -90d'
PEOPLE_FIELDS = ["assignee"]
ASSIGNABLE_PATH = "/rest/api/3/user/assignable/search"
INVALID_PROJECT_TEXT = (
    "La JQL no es válida: The value 'OPS' does not exist for the field 'project'."
)


def post_form(
    client: TestClient, app_url: str, path: str, data: dict[str, str], origin: bool = True
) -> httpx.Response:
    headers = {"Origin": app_url} if origin else {}
    return client.post(path, data=data, headers=headers, follow_redirects=False)


def test_settings_without_jira_shows_not_configured(new_jira_client: JiraClientFactory):
    response = new_jira_client(configured=False).get(SETTINGS_PATH)

    assert response.status_code == OK_STATUS
    assert NOT_CONFIGURED_TEXT in response.text


def test_settings_with_jira_shows_only_the_title_and_the_sync_form(
    new_jira_client: JiraClientFactory,
):
    response = new_jira_client().get(SETTINGS_PATH)

    assert response.status_code == OK_STATUS
    assert "<h2>Jira</h2>" in response.text
    assert SYNC_FORM in response.text
    for absent in (*REMOVED_STATE_TEXTS, NOT_CONFIGURED_TEXT):
        assert absent not in response.text


def test_startup_makes_no_request_to_jira(new_jira_client: JiraClientFactory, fake_jira: FakeJira):
    with new_jira_client() as client:
        response = client.get(SETTINGS_PATH)

    assert response.status_code == OK_STATUS
    assert fake_jira.requests == []


def test_lifespan_without_jira_makes_no_request(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    with new_jira_client(configured=False) as client:
        client.get(SETTINGS_PATH)

    assert fake_jira.requests == []


def test_settings_without_jira_says_so_once_and_keeps_the_sync_form(
    new_jira_client: JiraClientFactory,
):
    response = new_jira_client(configured=False).get(SETTINGS_PATH)

    assert response.status_code == OK_STATUS
    assert response.text.count(NOT_CONFIGURED_TEXT) == 1
    assert SYNC_FORM in response.text
    assert CONNECTION_BUTTON_TEXT not in response.text


def test_the_connection_test_route_is_gone_and_changes_nothing(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira, session: Session
):
    add_person(session, "Ana Gómez", ANA_ACCOUNT)
    before = catalog.list_people(session)

    response = post_form(new_jira_client(), app_url, TEST_PATH, {})

    assert response.status_code == NOT_FOUND_STATUS
    assert fake_jira.requests == []
    assert catalog.list_people(session) == before


def test_the_connection_test_route_without_origin_is_forbidden(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    response = post_form(new_jira_client(), app_url, TEST_PATH, {}, origin=False)

    assert response.status_code == FORBIDDEN_STATUS
    assert fake_jira.requests == []


def test_getting_the_connection_test_route_is_not_found(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = new_jira_client().get(TEST_PATH)

    assert response.status_code == NOT_FOUND_STATUS
    assert fake_jira.requests == []


def assigned(
    key: str, account_id: str | None, name: str, account_type: str | None = "atlassian"
) -> dict[str, Any]:
    """A ticket as the people search returns it."""
    return issue_json(key, account_id, name, account_type=account_type)


def set_tickets(fake_jira: FakeJira, *tickets: dict[str, Any]) -> None:
    """Make the next search answer these tickets."""
    fake_jira.search_body = {"issues": list(tickets)}


def set_ana_and_bea(fake_jira: FakeJira) -> None:
    """Two tickets of Ana, one of Bea, one of a bot and one without assignee."""
    set_tickets(
        fake_jira,
        assigned("OPS-1", ANA_ACCOUNT, "Ana Gómez"),
        assigned("OPS-2", "acc-bea", "Bea Ruiz"),
        assigned("OPS-3", ANA_ACCOUNT, "Ana Gómez"),
        assigned("OPS-4", "app-1", "Some Bot", account_type="app"),
        assigned("OPS-5", None, "Nobody"),
    )


def add_person(session: Session, name: str, account_id: str | None = None) -> None:
    session.add(Person(name=name, jira_account_id=account_id, active=True))
    session.commit()


def block_every_candidate_name(session: Session, name: str, account_id: str) -> None:
    """Take the plain name and both suffixed names the sync would try for ``account_id``."""
    for taken in (name, f"{name} ({account_id[-6:]})", f"{name} ({account_id})"):
        add_person(session, taken)


def test_sync_creates_inactive_people_and_reports_the_counts(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    set_ana_and_bea(fake_jira)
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
    assert fake_jira.count(SEARCH_PATH) == 1


def test_sync_answers_with_the_status_notice_and_no_connection_state(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    set_ana_and_bea(fake_jira)

    response = post_form(new_jira_client(), app_url, SYNC_PATH, {})

    assert response.status_code == OK_STATUS
    assert STATUS_ROLE in response.text
    assert VALID_TEXT not in response.text
    assert UNCHECKED_TEXT not in response.text


def test_sync_searches_the_recent_assignees_of_the_configured_project(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    post_form(new_jira_client(), app_url, SYNC_PATH, {})

    (request,) = fake_jira.requests
    assert request.method == "POST"
    assert fake_jira.jqls()[-1] == PEOPLE_JQL
    assert json.loads(request.content)["fields"] == PEOPLE_FIELDS


def test_sync_reports_the_updated_and_skipped_counts(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira, session: Session
):
    for number in range(3):
        add_person(session, f"Old {number}", f"acc-old-{number}")
    block_every_candidate_name(session, "Bea Ruiz", "acc-bea")
    block_every_candidate_name(session, "Cy Lee", "acc-cyrus")
    set_tickets(
        fake_jira,
        *(assigned(f"OPS-{number}", f"acc-old-{number}", f"New {number}") for number in range(3)),
        assigned("OPS-10", "acc-bea", "Bea Ruiz"),
        assigned("OPS-11", "acc-cyrus", "Cy Lee"),
    )

    response = post_form(new_jira_client(), app_url, SYNC_PATH, {})

    assert "0 nuevas, 3 actualizadas, 0 sin cambios, 2 omitidas." in response.text


def test_sync_uses_the_singular_when_each_count_is_one(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira, session: Session
):
    add_person(session, "Old", "acc-old")
    add_person(session, "Same", "acc-same")
    block_every_candidate_name(session, "Bea Ruiz", "acc-bea")
    set_tickets(
        fake_jira,
        assigned("OPS-1", "acc-old", "New"),
        assigned("OPS-2", "acc-same", "Same"),
        assigned("OPS-3", "acc-bea", "Bea Ruiz"),
        assigned("OPS-4", "acc-new", "Cy Lee"),
    )

    response = post_form(new_jira_client(), app_url, SYNC_PATH, {})

    assert "1 nueva, 1 actualizada, 1 sin cambios, 1 omitida." in response.text


def test_syncing_twice_leaves_everything_unchanged(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    set_ana_and_bea(fake_jira)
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
    fake_jira.search_status = 401
    fake_jira.search_body = {}

    response = post_form(new_jira_client(), app_url, SYNC_PATH, {})

    assert response.status_code == UNPROCESSABLE_STATUS
    assert AUTH_TEXT in response.text
    assert TOKEN_VALUE not in response.text
    assert catalog.list_people(session) == []


def test_sync_with_an_unknown_project_shows_jiras_explanation_and_changes_nothing(
    new_jira_client: JiraClientFactory, app_url: str, session: Session, fake_jira: FakeJira
):
    fake_jira.search_status = BAD_REQUEST_STATUS
    fake_jira.search_body = {
        "errorMessages": ["The value 'OPS' does not exist for the field 'project'."]
    }

    response = post_form(new_jira_client(), app_url, SYNC_PATH, {})

    assert response.status_code == UNPROCESSABLE_STATUS
    assert html.unescape(response.text).count(INVALID_PROJECT_TEXT) == 1
    assert TOKEN_VALUE not in response.text
    assert catalog.list_people(session) == []


def test_sync_with_jira_down_shows_unavailable_and_changes_nothing(
    new_jira_client: JiraClientFactory, app_url: str, session: Session, fake_jira: FakeJira
):
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    response = post_form(new_jira_client(), app_url, SYNC_PATH, {})

    assert response.status_code == UNPROCESSABLE_STATUS
    assert UNAVAILABLE_TEXT in response.text
    assert catalog.list_people(session) == []


def test_sync_warns_when_the_page_cap_cut_the_list(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    fake_jira.search_pages = [
        {
            "issues": [assigned(f"OPS-{index}", f"acc-{index}", f"User {index}")],
            "nextPageToken": f"token-{index}",
        }
        for index in range(SEARCH_PAGES)
    ]

    response = post_form(new_jira_client(), app_url, SYNC_PATH, {})

    assert response.status_code == OK_STATUS
    assert TRUNCATED_TEXT in response.text
    assert f"{SEARCH_PAGES} nuevas" in response.text


def test_sync_without_truncation_does_not_warn(new_jira_client: JiraClientFactory, app_url: str):
    response = post_form(new_jira_client(), app_url, SYNC_PATH, {})

    assert response.status_code == OK_STATUS
    assert TRUNCATED_TEXT not in response.text


def test_sync_without_origin_is_forbidden_and_makes_no_request(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    response = post_form(new_jira_client(), app_url, SYNC_PATH, {}, origin=False)

    assert response.status_code == FORBIDDEN_STATUS
    assert fake_jira.requests == []


def test_syncing_with_get_is_not_allowed(new_jira_client: JiraClientFactory, fake_jira: FakeJira):
    response = new_jira_client().get(SYNC_PATH)

    assert response.status_code == METHOD_NOT_ALLOWED_STATUS
    assert fake_jira.requests == []


def test_settings_with_jira_has_the_sync_form(new_jira_client: JiraClientFactory):
    text = new_jira_client().get(SETTINGS_PATH).text

    assert SYNC_FORM in text
    assert "Sincronizar personas desde Jira" in text


def test_fake_jira_rejects_the_assignable_users_route(fake_jira: FakeJira):
    request = httpx.Request("GET", f"https://acme.atlassian.net{ASSIGNABLE_PATH}")

    with pytest.raises(AssertionError):
        fake_jira(request)


def test_sync_button_sits_inside_the_actions_container_of_a_compact_form(
    new_jira_client: JiraClientFactory,
):
    text = new_jira_client().get(SETTINGS_PATH).text

    forms = [f for f in parse_elements(text, "form") if f["attrs"].get("action") == SYNC_PATH]
    assert len(forms) == 1
    assert forms[0]["attrs"]["method"] == "post"
    assert has_class(forms[0]["attrs"], "c-form"), "sync form lacks class c-form"
    buttons = [b for b in parse_elements(text, "button") if b["parent"][0] == "div"]
    sync = [b for b in buttons if has_class(b["parent"][1], "c-actions")]
    assert len(sync) == 1
    assert sync[0]["attrs"]["type"] == "submit"
    assert ("form", forms[0]["attrs"]) in sync[0]["ancestors"]


def test_sync_success_notice_is_a_success_alert_with_status_role(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    set_ana_and_bea(fake_jira)

    response = post_form(new_jira_client(), app_url, SYNC_PATH, {})

    alerts = parse_elements(response.text, "p")
    (alert,) = [item for item in alerts if has_class(item["attrs"], "c-alert")]
    assert has_class(alert["attrs"], "c-alert--success")
    assert alert["attrs"]["role"] == "status"


def test_sync_failure_is_a_danger_alert_with_alert_role(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    response = post_form(new_jira_client(configured=False), app_url, SYNC_PATH, {})

    alerts = parse_elements(response.text, "p")
    (alert,) = [item for item in alerts if has_class(item["attrs"], "c-alert")]
    assert has_class(alert["attrs"], "c-alert--danger")
    assert alert["attrs"]["role"] == "alert"


def test_sync_button_is_a_primary_button_inside_the_actions_row(
    new_jira_client: JiraClientFactory,
):
    page = new_jira_client().get(SETTINGS_PATH).text

    (sync_form,) = [
        item for item in parse_elements(page, "form") if item["attrs"].get("action") == SYNC_PATH
    ]
    buttons = [
        item
        for item in parse_elements(page, "button")
        if any(attrs == sync_form["attrs"] for _, attrs in item["ancestors"])
    ]
    assert [button["attrs"]["class"] for button in buttons] == ["c-btn c-btn--primary"]
