"""POST /incidents/{key}/priority: marks or unmarks a ticket in Jira from the incidents grid."""

import html as html_lib
import json
import re
from collections.abc import Callable

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from contrast import contrast_ratio
from css_rules import compiled_css, one_rule
from html_tree import has_class, parse_elements
from jira_fakes import JIRA_TOKEN, FakeJira, issue_json
from person_sql import set_account
from radar_equipo.domain import catalog
from radar_equipo.web import routes_incidents, ui_messages

type JiraClientFactory = Callable[..., TestClient]

OK_STATUS = 200
SEE_OTHER_STATUS = 303
BAD_REQUEST_STATUS = 400
FORBIDDEN_STATUS = 403
NOT_FOUND_STATUS = 404
METHOD_NOT_ALLOWED_STATUS = 405
INCIDENTS_PATH = "/incidents"
APP_URL = "http://127.0.0.1:8000"
HTMX = {"HX-Request": "true"}
LABEL = "LLT_Priorizado"
ANA_ACCOUNT = "acc-ana"
TAB_FIELD = "incidents-tab"
UNASSIGNED_TAB = "unassigned"
ON = "on"
OFF = "off"
KEY_ANA = "OPS-1"
KEY_UNASSIGNED = "OPS-2"
KEY_OUTSIDE = "OPS-3"
OPEN_FILTER = {"date_from": "2026-11-16", "date_to": "2026-11-22"}
MONTH_FILTER = {"include_closed": "on", "date_from": "2026-11-01", "date_to": "2026-11-30"}
OPEN_QUERY = "date_from=2026-11-16&date_to=2026-11-22"
MONTH_QUERY = "date_from=2026-11-01&date_to=2026-11-30&include_closed=on"
FOREIGN_ORIGIN = "http://evil.example"
ORIGIN_ERROR_BODY = {"detail": "Cross-origin request rejected"}
JIRA_DETAILS = "Field 'labels' cannot be set"
CHECK_ICON = "check"
PRESSED_CLASS = "text-caution"
UNPRESSED_CLASS = "text-muted"
TOGGLE_CLASS = "c-priority-toggle"
NON_TEXT_CONTRAST = 3
PRESS_LABEL = "Priorizar"
UNPRESS_LABEL = "Quitar prioridad"
SERVICE_UNAVAILABLE = 503
FORM_CLASS = "c-inline-form"
HX_INCLUDE = "#incident-results input[name='incidents-tab']:checked"
HX_SYNC = "closest .c-card-stack:replace"
RESULTS_ID = "#incident-results"
JIRA_AUTH_TEXT = "Revise `JIRA_EMAIL`/`JIRA_API_TOKEN`."
JIRA_UNAVAILABLE_TEXT = "Jira no respondió."
INVALID_FILTER_TEXT = ui_messages.INVALID_DATE_RANGE_ERROR
PRIORITY_SAVED_TEXT = "El cambio de prioridad se guardó en Jira."
PRIORITY_FORBIDDEN_TEXT = "El usuario de Jira no tiene permiso para editar este ticket."
PRIORITY_NOT_FOUND_TEXT = "El ticket no existe o el usuario de Jira no puede verlo."
PRIORITY_UNAVAILABLE_TEXT = "Jira no está disponible; el cambio no se guardó."
PRIORITY_REJECTED_TEXT = "Jira rechazó el cambio: {details}"
PRIORITY_REJECTED_UNKNOWN_TEXT = "Jira rechazó el cambio sin dar detalles."
JIRA_CACHE_STALE_TEXT = "Jira guardó el cambio, pero esta tabla lo mostrará cuando venza la caché."
PRIORITY_NOT_AVAILABLE_TEXT = (
    "Marcar tickets priorizados no está disponible con esta configuración."
)
PRIORITY_TICKET_NOT_IN_VIEW_TEXT = "El ticket no está en esta vista."
INVALID_ISSUE_KEY_TEXT = "La clave del ticket no es válida."
INVALID_PRIORITY_STATE_TEXT = "El estado de prioridad elegido no existe."


def priority_path(issue_key: str) -> str:
    return f"/incidents/{issue_key}/priority"


@pytest.fixture
def ana(session: Session) -> None:
    person = catalog.create_person(session, "Ana Gómez")
    set_account(session, person.id, ANA_ACCOUNT)


def serve(fake_jira: FakeJira, ana_labels: object = None, other_labels: object = None) -> None:
    """Serve one ticket per tab: Ana's, unassigned (with ``other_labels``) and outside."""
    fake_jira.search_body = {
        "issues": [
            issue_json(KEY_ANA, labels=ana_labels),
            issue_json(KEY_UNASSIGNED, account_id=None, labels=other_labels),
            issue_json(KEY_OUTSIDE, "acc-out", "Out"),
        ]
    }


def post_priority(
    client: TestClient,
    issue_key: str = KEY_UNASSIGNED,
    *,
    prioritized: str = ON,
    filters: dict[str, str] = OPEN_FILTER,
    tab: str | None = UNASSIGNED_TAB,
    htmx: bool = True,
    origin: str | None = APP_URL,
) -> httpx.Response:
    data = {"prioritized": prioritized, **filters}
    if tab is not None:
        data[TAB_FIELD] = tab
    headers = {**(HTMX if htmx else {}), **({} if origin is None else {"Origin": origin})}
    return client.post(priority_path(issue_key), data=data, headers=headers, follow_redirects=False)


def put_bodies(fake_jira: FakeJira) -> list[dict]:
    return [json.loads(request.content) for request in fake_jira.label_requests]


def alerts(html: str) -> dict[str, list[str]]:
    """Return the text of each ``c-alert`` by kind."""
    found: dict[str, list[str]] = {}
    for match in re.finditer(r'<p class="c-alert c-alert--(\w+)" role="(\w+)">(.*?)</p>', html):
        found.setdefault(match.group(1), []).append(html_lib.unescape(match.group(3)))
    return found


def priority_form(html: str, issue_key: str) -> dict:
    forms = [
        form
        for form in parse_elements(html, "form")
        if form["attrs"].get("action") == priority_path(issue_key)
    ]
    assert len(forms) == 1
    return forms[0]


def button_of(html: str, issue_key: str) -> dict:
    form = priority_form(html, issue_key)
    buttons = [
        button
        for button in parse_elements(html, "button")
        if button["ancestors"] and button["ancestors"][-1][1] == form["attrs"]
    ]
    assert len(buttons) == 1
    return buttons[0]


def hidden_values(html: str, issue_key: str) -> dict[str, str]:
    form = priority_form(html, issue_key)
    return {
        element["attrs"]["name"]: element["attrs"]["value"]
        for element in parse_elements(html, "input")
        if element["attrs"].get("type") == "hidden"
        and element["ancestors"]
        and element["ancestors"][-1][1] == form["attrs"]
    }


def checked_tab(html: str) -> list[str]:
    return [
        radio["attrs"]["value"]
        for radio in parse_elements(html, "input")
        if has_class(radio["attrs"], "c-tabs__radio") and "checked" in radio["attrs"]
    ]


def only_alert(html: str, kind: str) -> str:
    found = alerts(html)
    assert found.get(kind) is not None, found
    assert len(found[kind]) == 1
    return found[kind][0]


# --- happy paths ---------------------------------------------------------------------------


def test_marking_with_htmx_writes_to_jira_and_returns_the_page_with_a_success_alert(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    client = new_jira_client(priority_label=LABEL)

    response = post_priority(client)

    assert response.status_code == OK_STATUS
    assert len(fake_jira.label_requests) == 1
    assert fake_jira.label_requests[0].method == "PUT"
    assert fake_jira.label_requests[0].url.path == "/rest/api/3/issue/OPS-2"
    assert put_bodies(fake_jira) == [{"update": {"labels": [{"add": LABEL}]}}]
    assert only_alert(response.text, "success") == PRIORITY_SAVED_TEXT
    assert "danger" not in alerts(response.text)
    assert "warning" not in alerts(response.text)
    assert len(fake_jira.jqls()) == 1


def test_after_marking_the_row_shows_a_pressed_button_that_asks_to_unmark(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    html = post_priority(new_jira_client(priority_label=LABEL)).text

    button = button_of(html, KEY_UNASSIGNED)["attrs"]
    assert button["aria-pressed"] == "true"
    assert button["aria-label"] == UNPRESS_LABEL
    assert hidden_values(html, KEY_UNASSIGNED)["prioritized"] == OFF
    other = button_of(html, KEY_ANA)["attrs"]
    assert other["aria-pressed"] == "false"


def test_the_tab_sent_with_the_post_stays_checked_in_the_response(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    html = post_priority(new_jira_client(priority_label=LABEL)).text

    assert checked_tab(html) == [UNASSIGNED_TAB]


def test_without_htmx_a_success_redirects_to_the_screen_with_filter_and_tab(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = post_priority(new_jira_client(priority_label=LABEL), htmx=False)

    assert response.status_code == SEE_OTHER_STATUS
    assert response.headers["location"] == f"/incidents?{OPEN_QUERY}&incidents-tab=unassigned"
    assert len(fake_jira.label_requests) == 1


def test_the_redirect_keeps_the_filter_that_was_sent(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = post_priority(
        new_jira_client(priority_label=LABEL), htmx=False, filters=MONTH_FILTER
    )

    assert response.headers["location"] == f"/incidents?{MONTH_QUERY}&incidents-tab=unassigned"


def test_a_tab_of_the_view_stays_in_the_redirect(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = post_priority(new_jira_client(priority_label=LABEL), htmx=False, tab="outside")

    assert response.headers["location"] == f"/incidents?{OPEN_QUERY}&incidents-tab=outside"


@pytest.mark.parametrize("tab", [None, "", "person-999", "<script>", "Outside"])
def test_the_redirect_leaves_out_a_tab_that_is_not_one_of_the_view(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None, tab: str | None
):
    serve(fake_jira)

    response = post_priority(new_jira_client(priority_label=LABEL), htmx=False, tab=tab)

    assert response.status_code == SEE_OTHER_STATUS
    assert response.headers["location"] == f"/incidents?{OPEN_QUERY}"


def test_blank_dates_mean_the_current_week_in_the_redirect(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = post_priority(new_jira_client(priority_label=LABEL), htmx=False, filters={})

    assert response.headers["location"] == f"/incidents?{OPEN_QUERY}&incidents-tab=unassigned"


def test_unmarking_sends_a_remove_and_the_button_goes_back_to_unpressed(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira, other_labels=[LABEL])

    html = post_priority(new_jira_client(priority_label=LABEL), prioritized=OFF).text

    assert put_bodies(fake_jira) == [{"update": {"labels": [{"remove": LABEL}]}}]
    button = button_of(html, KEY_UNASSIGNED)["attrs"]
    assert button["aria-pressed"] == "false"
    assert button["aria-label"] == PRESS_LABEL
    assert hidden_values(html, KEY_UNASSIGNED)["prioritized"] == ON


def test_unmarking_removes_in_jira_the_variant_the_ticket_has(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira, other_labels=["llt_priorizado"])

    post_priority(new_jira_client(priority_label=LABEL), prioritized=OFF)

    assert put_bodies(fake_jira) == [{"update": {"labels": [{"remove": "llt_priorizado"}]}}]


def test_a_ticket_of_the_closed_view_can_be_marked(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = post_priority(new_jira_client(priority_label=LABEL), filters=MONTH_FILTER)

    assert response.status_code == OK_STATUS
    assert len(fake_jira.label_requests) == 1
    hidden = hidden_values(response.text, KEY_UNASSIGNED)
    assert {name: hidden[name] for name in MONTH_FILTER} == MONTH_FILTER


# --- guards ---------------------------------------------------------------------------------


def test_without_jira_the_route_does_not_exist_and_nothing_is_called(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = new_jira_client(configured=False, priority_label=LABEL)

    response = post_priority(client)

    assert response.status_code == NOT_FOUND_STATUS
    assert response.json() == {"detail": PRIORITY_NOT_AVAILABLE_TEXT}
    assert fake_jira.label_requests == []
    assert fake_jira.requests == []


def test_without_the_priority_label_the_route_does_not_exist_and_nothing_is_called(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = post_priority(new_jira_client())

    assert response.status_code == NOT_FOUND_STATUS
    assert response.json() == {"detail": PRIORITY_NOT_AVAILABLE_TEXT}
    assert fake_jira.label_requests == []
    assert fake_jira.requests == []


def test_a_missing_configuration_wins_over_an_invalid_key(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = post_priority(new_jira_client(), "ops-1", prioritized="maybe")

    assert response.status_code == NOT_FOUND_STATUS
    assert response.json() == {"detail": PRIORITY_NOT_AVAILABLE_TEXT}


@pytest.mark.parametrize(
    "issue_key", ["ops-1", "OPS-0", "A-1", "ABCDEFGHIJK-1", "OPS-01", "OPS-1%3Fx", "OPS-1%20"]
)
def test_an_invalid_issue_key_is_rejected_with_400_and_nothing_is_written(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None, issue_key: str
):
    serve(fake_jira)

    response = post_priority(new_jira_client(priority_label=LABEL), issue_key)

    assert response.status_code == BAD_REQUEST_STATUS
    assert response.json() == {"detail": INVALID_ISSUE_KEY_TEXT}
    assert fake_jira.label_requests == []
    assert fake_jira.requests == []


def test_a_key_with_an_encoded_slash_never_reaches_jira(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = post_priority(new_jira_client(priority_label=LABEL), "OPS-1%2F..")

    assert response.status_code in {BAD_REQUEST_STATUS, NOT_FOUND_STATUS}
    assert fake_jira.label_requests == []


@pytest.mark.parametrize("prioritized", ["maybe", "", "ON", "true", "1"])
def test_an_invalid_state_is_rejected_with_400_and_nothing_is_written(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None, prioritized: str
):
    serve(fake_jira)

    response = post_priority(new_jira_client(priority_label=LABEL), prioritized=prioritized)

    assert response.status_code == BAD_REQUEST_STATUS
    assert response.json() == {"detail": INVALID_PRIORITY_STATE_TEXT}
    assert fake_jira.label_requests == []
    assert fake_jira.requests == []


def test_a_missing_state_field_is_rejected_with_400(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    client = new_jira_client(priority_label=LABEL)

    response = client.post(priority_path(KEY_ANA), headers={"Origin": APP_URL})

    assert response.status_code == BAD_REQUEST_STATUS
    assert fake_jira.label_requests == []


@pytest.mark.parametrize(
    "filters",
    [
        {"date_from": "2026-02-30"},
        {"date_from": "2026-12-10", "date_to": "2026-12-01"},
        {"date_from": "2024-01-01", "date_to": "2026-11-20"},
    ],
)
def test_invalid_dates_are_rejected_with_400(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None, filters: dict[str, str]
):
    serve(fake_jira)

    response = post_priority(new_jira_client(priority_label=LABEL), filters=filters)

    assert response.status_code == BAD_REQUEST_STATUS
    assert response.json() == {"detail": INVALID_FILTER_TEXT}
    assert fake_jira.label_requests == []
    assert fake_jira.requests == []


CLOSED_ONLY_KEY = "OPS-77"


def serve_with_a_closed_ticket(fake_jira: FakeJira) -> None:
    """Serve the usual tickets, plus a resolved one only the open-or-resolved search returns."""
    serve(fake_jira)
    resolved = issue_json(CLOSED_ONLY_KEY, status="Hecho", status_category="done")
    fake_jira.search_by_jql = {"OR (resolutiondate": {"issues": [resolved]}}


def test_a_ticket_only_in_the_closed_view_is_marked_when_the_checkbox_is_sent(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve_with_a_closed_ticket(fake_jira)

    response = post_priority(
        new_jira_client(priority_label=LABEL), CLOSED_ONLY_KEY, filters=MONTH_FILTER
    )

    assert response.status_code == OK_STATUS
    assert len(fake_jira.label_requests) == 1


def test_a_ticket_only_in_the_closed_view_is_a_404_without_the_checkbox(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve_with_a_closed_ticket(fake_jira)

    response = post_priority(new_jira_client(priority_label=LABEL), CLOSED_ONLY_KEY)

    assert response.status_code == NOT_FOUND_STATUS
    assert fake_jira.label_requests == []


def test_a_checkbox_value_other_than_on_is_rejected_with_400(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = post_priority(
        new_jira_client(priority_label=LABEL), filters={**OPEN_FILTER, "include_closed": "yes"}
    )

    assert response.status_code == BAD_REQUEST_STATUS
    assert response.json() == {"detail": ui_messages.INVALID_INCLUDE_CLOSED_ERROR}
    assert fake_jira.requests == []


def test_a_valid_key_that_is_not_in_the_view_is_a_404_and_nothing_is_written(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = post_priority(new_jira_client(priority_label=LABEL), "OTHER-9")

    assert response.status_code == NOT_FOUND_STATUS
    assert response.json() == {"detail": PRIORITY_TICKET_NOT_IN_VIEW_TEXT}
    assert fake_jira.label_requests == []


def test_a_dismissed_ticket_is_hidden_from_the_view_so_it_is_a_404(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    fake_jira.search_body = {"issues": [issue_json(KEY_ANA, status="Desestimado")]}

    response = post_priority(new_jira_client(priority_label=LABEL), KEY_ANA)

    assert response.status_code == NOT_FOUND_STATUS
    assert response.json() == {"detail": PRIORITY_TICKET_NOT_IN_VIEW_TEXT}
    assert fake_jira.label_requests == []


# --- Jira failures --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("jira_status", "text"),
    [
        pytest.param(403, PRIORITY_FORBIDDEN_TEXT, id="forbidden"),
        pytest.param(404, PRIORITY_NOT_FOUND_TEXT, id="not-found"),
        pytest.param(401, JIRA_AUTH_TEXT, id="auth"),
        pytest.param(SERVICE_UNAVAILABLE, PRIORITY_UNAVAILABLE_TEXT, id="unavailable"),
    ],
)
def test_a_jira_failure_shows_a_danger_alert_in_spanish_and_keeps_the_mark(
    new_jira_client: JiraClientFactory,
    fake_jira: FakeJira,
    ana: None,
    jira_status: int,
    text: str,
):
    serve(fake_jira)
    fake_jira.label_status = jira_status

    response = post_priority(new_jira_client(priority_label=LABEL))

    assert response.status_code == OK_STATUS
    assert only_alert(response.text, "danger") == text
    assert "success" not in alerts(response.text)
    button = button_of(response.text, KEY_UNASSIGNED)["attrs"]
    assert button["aria-pressed"] == "false"
    assert button["aria-label"] == PRESS_LABEL
    assert hidden_values(response.text, KEY_UNASSIGNED)["prioritized"] == ON
    assert checked_tab(response.text) == [UNASSIGNED_TAB]
    assert JIRA_TOKEN not in response.text


def test_a_rejected_update_shows_the_details_of_jira(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    fake_jira.label_status = BAD_REQUEST_STATUS
    fake_jira.label_body = {"errorMessages": [JIRA_DETAILS]}

    response = post_priority(new_jira_client(priority_label=LABEL))

    assert response.status_code == OK_STATUS
    assert only_alert(response.text, "danger") == PRIORITY_REJECTED_TEXT.format(
        details=JIRA_DETAILS
    )
    assert JIRA_TOKEN not in response.text


def test_a_rejected_update_without_details_says_so(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    fake_jira.label_status = BAD_REQUEST_STATUS
    fake_jira.label_body = {}

    response = post_priority(new_jira_client(priority_label=LABEL))

    assert only_alert(response.text, "danger") == PRIORITY_REJECTED_UNKNOWN_TEXT


def test_a_jira_failure_without_htmx_also_renders_the_page_with_the_alert(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    fake_jira.label_status = 403

    response = post_priority(new_jira_client(priority_label=LABEL), htmx=False)

    assert response.status_code == OK_STATUS
    assert only_alert(response.text, "danger") == PRIORITY_FORBIDDEN_TEXT


def test_when_the_view_cannot_be_loaded_the_page_shows_the_jira_error_and_nothing_is_written(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    response = post_priority(new_jira_client(priority_label=LABEL))

    assert response.status_code == OK_STATUS
    assert only_alert(response.text, "danger") == JIRA_UNAVAILABLE_TEXT
    assert fake_jira.label_requests == []
    assert parse_elements(response.text, "table") == []


def test_a_database_failure_after_jira_accepted_shows_a_warning_next_to_the_success(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None, session: Session
):
    serve(fake_jira)
    client = new_jira_client(priority_label=LABEL)
    client.get(INCIDENTS_PATH)

    def refuse(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("UPDATE JIRA_SNAPSHOT"):
            raise OperationalError(statement, parameters, Exception("database is locked"))

    event.listen(session.get_bind(), "before_cursor_execute", refuse)

    response = post_priority(client, htmx=False)

    assert response.status_code == OK_STATUS
    assert len(fake_jira.label_requests) == 1
    assert only_alert(response.text, "success") == PRIORITY_SAVED_TEXT
    assert only_alert(response.text, "warning") == JIRA_CACHE_STALE_TEXT


# --- security -------------------------------------------------------------------------------


def test_a_foreign_origin_is_rejected_by_the_middleware_and_nothing_is_written(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = post_priority(new_jira_client(priority_label=LABEL), origin=FOREIGN_ORIGIN)

    assert response.status_code == FORBIDDEN_STATUS
    assert response.json() == ORIGIN_ERROR_BODY
    assert fake_jira.label_requests == []
    assert fake_jira.requests == []


def test_a_post_without_origin_nor_referer_is_rejected_and_nothing_is_written(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = post_priority(new_jira_client(priority_label=LABEL), origin=None)

    assert response.status_code == FORBIDDEN_STATUS
    assert fake_jira.label_requests == []


def test_a_get_never_writes(new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None):
    serve(fake_jira)

    response = new_jira_client(priority_label=LABEL).get(priority_path(KEY_ANA))

    assert response.status_code == METHOD_NOT_ALLOWED_STATUS
    assert fake_jira.label_requests == []


# --- markup ---------------------------------------------------------------------------------


def test_each_row_has_a_form_with_the_htmx_attributes_of_the_post(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira, ana_labels=[LABEL])
    html = new_jira_client(priority_label=LABEL).get(INCIDENTS_PATH).text

    attrs = priority_form(html, KEY_ANA)["attrs"]

    assert attrs["method"] == "post"
    assert attrs["action"] == "/incidents/OPS-1/priority"
    assert attrs["hx-post"] == "/incidents/OPS-1/priority"
    assert attrs["hx-target"] == RESULTS_ID
    assert attrs["hx-select"] == RESULTS_ID
    assert attrs["hx-swap"] == "outerHTML"
    assert attrs["hx-push-url"] == "false"
    assert attrs["hx-include"] == HX_INCLUDE
    assert attrs["hx-sync"] == HX_SYNC
    assert attrs["class"] == FORM_CLASS
    assert set(attrs) == {
        "method",
        "action",
        "class",
        "hx-post",
        "hx-target",
        "hx-select",
        "hx-swap",
        "hx-push-url",
        "hx-include",
        "hx-sync",
    }


def test_there_is_one_form_per_ticket_in_the_response(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    html = new_jira_client(priority_label=LABEL).get(INCIDENTS_PATH).text

    actions = [
        form["attrs"]["action"]
        for form in parse_elements(html, "form")
        if form["attrs"].get("action", "").endswith("/priority")
    ]

    assert actions == [
        priority_path(KEY_ANA),
        priority_path(KEY_UNASSIGNED),
        priority_path(KEY_OUTSIDE),
    ]


def test_the_hidden_fields_carry_the_filters_of_the_response_and_the_desired_state(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira, ana_labels=[LABEL])
    html = new_jira_client(priority_label=LABEL).get(INCIDENTS_PATH, params=MONTH_FILTER).text

    assert hidden_values(html, KEY_ANA) == {**MONTH_FILTER, "prioritized": OFF}
    assert hidden_values(html, KEY_UNASSIGNED) == {**MONTH_FILTER, "prioritized": ON}
    assert "filter" not in hidden_values(html, KEY_ANA)


def test_a_prioritized_ticket_has_a_pressed_orange_icon_only_button(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira, ana_labels=[LABEL])
    html = new_jira_client(priority_label=LABEL).get(INCIDENTS_PATH).text

    button = button_of(html, KEY_ANA)["attrs"]

    assert button["type"] == "submit"
    assert button["aria-pressed"] == "true"
    assert button["aria-label"] == UNPRESS_LABEL
    assert button["title"] == UNPRESS_LABEL
    assert button["class"] == f"{TOGGLE_CLASS} {PRESSED_CLASS}"


def test_a_ticket_without_the_label_has_an_unpressed_muted_button(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    html = new_jira_client(priority_label=LABEL).get(INCIDENTS_PATH).text

    button = button_of(html, KEY_ANA)["attrs"]

    assert button["type"] == "submit"
    assert button["aria-pressed"] == "false"
    assert button["aria-label"] == PRESS_LABEL
    assert button["title"] == PRESS_LABEL
    assert button["class"] == f"{TOGGLE_CLASS} {UNPRESSED_CLASS}"


def test_the_button_draws_the_check_icon_and_no_text(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    html = new_jira_client(priority_label=LABEL).get(INCIDENTS_PATH).text
    form = re.search(
        rf'<form method="post" action="{priority_path(KEY_ANA)}".*?</form>', html, re.DOTALL
    )

    assert form is not None
    icons = parse_elements(form.group(0), "svg")
    assert [icon["attrs"]["data-icon"] for icon in icons] == [CHECK_ICON]
    button_html = re.search(r"<button.*?</button>", form.group(0), re.DOTALL)
    assert button_html is not None
    assert re.sub(r"<svg.*?</svg>|<[^>]+>", "", button_html.group(0), flags=re.DOTALL).strip() == ""


def test_the_priority_cell_is_centered_and_holds_only_the_form(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    html = new_jira_client(priority_label=LABEL).get(INCIDENTS_PATH).text

    form = priority_form(html, KEY_ANA)

    assert form["parent"][0] == "td"
    assert form["parent"][1] == {"class": "c-nowrap c-cell-center"}


def test_without_the_label_no_form_posts_to_the_priority_route(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira, ana_labels=[LABEL])

    html = new_jira_client().get(INCIDENTS_PATH).text

    assert "/priority" not in html
    assert TOGGLE_CLASS not in html


def test_without_jira_no_form_posts_to_the_priority_route(new_jira_client: JiraClientFactory):
    html = new_jira_client(configured=False, priority_label=LABEL).get(INCIDENTS_PATH).text

    assert "/priority" not in html


def test_the_refresh_element_keeps_its_attributes(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    html = new_jira_client(priority_label=LABEL).get(INCIDENTS_PATH).text

    refresh = next(
        div for div in parse_elements(html, "div") if div["attrs"].get("id") == "incidents-refresh"
    )

    assert refresh["attrs"] == {
        "id": "incidents-refresh",
        "hidden": None,
        "hx-get": "/incidents",
        "hx-trigger": "every 60s [document.visibilityState === 'visible']",
        "hx-include": f"#incidents-filter-form, {HX_INCLUDE}",
        "hx-target": RESULTS_ID,
        "hx-select": RESULTS_ID,
        "hx-swap": "outerHTML",
        "hx-push-url": "false",
        "hx-sync": "closest .c-card-stack:drop",
    }


def test_the_priority_route_is_published_with_its_fixed_path():
    assert routes_incidents.PRIORITY_PATH == "/incidents/{issue_key}/priority"
    assert [state.value for state in routes_incidents.PriorityState] == [ON, OFF]


def test_the_toggle_button_has_its_rules_in_the_compiled_css():
    body = one_rule(compiled_css(), f".{TOGGLE_CLASS}")

    assert "border:1px solid var(--c-border)" in body
    assert "var(--c-surface-alt)" in one_rule(compiled_css(), f".{TOGGLE_CLASS}:hover")
    pressed = one_rule(compiled_css(), f'.{TOGGLE_CLASS}[aria-pressed="true"]')
    assert "border-color:var(--c-caution)" in pressed
    assert "background-color:var(--c-caution-soft)" in pressed
    assert "--c-success" not in pressed


def _palette_color(token: str, scope_start: str) -> str:
    """Return the hex value of ``--c-<token>`` in the first block after ``scope_start``."""
    css = compiled_css()
    block = css[css.index(scope_start) :]
    return re.search(rf"--c-{token}:(#[0-9a-fA-F]{{6}})", block).group(1)


@pytest.mark.parametrize("scope_start", ["[data-theme=light]{", "[data-theme=dark]{"])
def test_the_orange_check_on_its_soft_background_meets_the_non_text_contrast(scope_start):
    icon = _palette_color("caution", scope_start)
    background = _palette_color("caution-soft", scope_start)

    assert contrast_ratio(icon, background) >= NON_TEXT_CONTRAST


def test_the_ui_messages_hold_the_texts_of_the_priority_actions():
    assert ui_messages.PRIORITIZE_BUTTON_LABEL == PRESS_LABEL
    assert ui_messages.UNPRIORITIZE_BUTTON_LABEL == UNPRESS_LABEL
    assert ui_messages.PRIORITY_SAVED_TEXT == PRIORITY_SAVED_TEXT
    assert ui_messages.PRIORITY_FORBIDDEN_TEXT == PRIORITY_FORBIDDEN_TEXT
    assert ui_messages.PRIORITY_NOT_FOUND_TEXT == PRIORITY_NOT_FOUND_TEXT
    assert ui_messages.PRIORITY_UNAVAILABLE_TEXT == PRIORITY_UNAVAILABLE_TEXT
    assert ui_messages.PRIORITY_REJECTED_TEXT == PRIORITY_REJECTED_TEXT
    assert ui_messages.PRIORITY_REJECTED_UNKNOWN_TEXT == PRIORITY_REJECTED_UNKNOWN_TEXT
    assert ui_messages.JIRA_CACHE_STALE_TEXT == JIRA_CACHE_STALE_TEXT
    assert ui_messages.PRIORITY_NOT_AVAILABLE_TEXT == PRIORITY_NOT_AVAILABLE_TEXT
    assert ui_messages.PRIORITY_TICKET_NOT_IN_VIEW_TEXT == PRIORITY_TICKET_NOT_IN_VIEW_TEXT
    assert ui_messages.INVALID_ISSUE_KEY_TEXT == INVALID_ISSUE_KEY_TEXT
    assert ui_messages.INVALID_PRIORITY_STATE_TEXT == INVALID_PRIORITY_STATE_TEXT


def test_the_page_after_a_change_still_hides_the_dismissed_tickets(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    fake_jira.search_body = {
        "issues": [
            issue_json(KEY_UNASSIGNED, account_id=None),
            issue_json("OPS-4", account_id=None, status="Desestimado"),
        ]
    }

    response = post_priority(new_jira_client(priority_label=LABEL))

    assert response.status_code == OK_STATUS
    assert "OPS-4" not in response.text
    assert KEY_UNASSIGNED in response.text
