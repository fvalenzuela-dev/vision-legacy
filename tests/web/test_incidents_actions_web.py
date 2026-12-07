"""POST /incidents/{key}/finish and /dismiss: finish or dismiss a ticket in Jira from the grid."""

import html as html_lib
import json
import re
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from html_tree import has_class, parse_elements
from jira_fakes import JIRA_TOKEN, FakeJira, issue_json
from person_sql import set_account
from radar_equipo.domain import catalog
from radar_equipo.jira.ticket_actions import TicketAction
from radar_equipo.web import routes_incidents, ui_messages

type JiraClientFactory = Callable[..., TestClient]

OK_STATUS = 200
SEE_OTHER_STATUS = 303
BAD_REQUEST_STATUS = 400
FORBIDDEN_STATUS = 403
NOT_FOUND_STATUS = 404
METHOD_NOT_ALLOWED_STATUS = 405
CONFLICT_STATUS = 409
SERVICE_UNAVAILABLE = 503
APP_URL = "http://127.0.0.1:8000"
FOREIGN_ORIGIN = "http://evil.example"
ORIGIN_ERROR_BODY = {"detail": "Cross-origin request rejected"}
HTMX = {"HX-Request": "true"}
ANA_ACCOUNT = "acc-ana"
TAB_FIELD = "incidents-tab"
UNASSIGNED_TAB = "unassigned"
KEY_ANA = "OPS-1"
KEY_UNASSIGNED = "OPS-2"
KEY_BUSY = "OPS-3"
EN_DEPLOY = "En Deploy"
OBSERVATION = "Desplegado"
OPEN_FILTER = {"date_from": "2026-11-16", "date_to": "2026-11-22"}
MONTH_FILTER = {"include_closed": "on", "date_from": "2026-11-01", "date_to": "2026-11-30"}
OPEN_QUERY = "date_from=2026-11-16&date_to=2026-11-22"
MONTH_QUERY = "date_from=2026-11-01&date_to=2026-11-30&include_closed=on"
BAD_FILTERS = [
    {"date_from": "2026-02-30"},
    {"date_from": "2026-12-10", "date_to": "2026-12-01"},
    {"date_from": "2024-01-01", "date_to": "2026-11-20"},
    {"date_from": "07/12/2026"},
]
FINISH = "finish"
DISMISS = "dismiss"
FINISH_ID = "31"
DISMISS_ID = "41"
JIRA_DETAILS = "Transition is not valid"
NOTHING_WRITTEN = " No se hizo ningún cambio en Jira."
FINISHED_TEXT = "El ticket OPS-2 se finalizó en Jira."
DISMISSED_TEXT = "El ticket OPS-2 se desestimó en Jira."
NOT_AVAILABLE_TEXT = "Finalizar y desestimar tickets no está disponible con esta configuración."
NOT_IN_VIEW_TEXT = "El ticket ya no está disponible en esta vista."
FINISH_NOT_ALLOWED_TEXT = "El ticket ya no está en «En Deploy»; no se puede finalizar."
DISMISS_NOT_ALLOWED_TEXT = "El ticket ya está cerrado; no se puede desestimar."
INVALID_KEY_TEXT = "La clave del ticket no es válida."
INVALID_FILTER_TEXT = ui_messages.INVALID_DATE_RANGE_ERROR
OBSERVATION_EMPTY_TEXT = "La observación es obligatoria para desestimar."
OBSERVATION_TOO_LONG_TEXT = "La observación puede tener hasta 2000 caracteres."
OBSERVATION_CONTROL_TEXT = "La observación contiene caracteres no permitidos."
TRANSITION_UNAVAILABLE_TEXT = "Jira no ofrece pasar este ticket a «Finalizado»." + NOTHING_WRITTEN
NEEDS_FIELDS_TEXT = (
    "Jira pide completar campos para pasar este ticket a «Finalizado» (Resolución), "
    "y la aplicación no puede enviarlos." + NOTHING_WRITTEN
)
TRANSITION_FORBIDDEN_TEXT = (
    "El usuario de Jira no tiene permiso para cambiar el estado de este ticket." + NOTHING_WRITTEN
)
ASSIGN_FORBIDDEN_TEXT = (
    "El usuario de Jira no tiene permiso para asignarse este ticket." + NOTHING_WRITTEN
)
ASSIGNED_SUFFIX = " El ticket quedó asignado a la cuenta del token."
ASSIGN_STEP = "assign"
TRANSITION_STEP = "transition"
COMMENT_ADDED_MARK = "El comentario se agregó"
TRANSITION_UNKNOWN_TEXT = (
    "Jira no respondió al cambiar el estado; revise el ticket antes de reintentar."
)
CACHE_STALE_TEXT = "Jira guardó el cambio, pero esta tabla lo mostrará cuando venza la caché."
JIRA_UNAVAILABLE_TEXT = "Jira no respondió."


def path_of(issue_key: str, action: str) -> str:
    return f"/incidents/{issue_key}/{action}"


def transition(transition_id: str, to_name: str, category: str, fields: Any = None) -> dict:
    body: dict[str, Any] = {
        "id": transition_id,
        "name": f"Go to {to_name}",
        "to": {"name": to_name, "statusCategory": {"key": category}},
    }
    if fields is not None:
        body["fields"] = fields
    return body


@pytest.fixture
def ana(session: Session) -> None:
    person = catalog.create_person(session, "Ana Gómez")
    set_account(session, person.id, ANA_ACCOUNT)


def serve(fake_jira: FakeJira) -> None:
    """Serve two tickets En Deploy (Ana's and unassigned) and one En curso without owner."""
    fake_jira.search_body = {
        "issues": [
            issue_json(KEY_ANA, status=EN_DEPLOY, status_category="indeterminate"),
            issue_json(
                KEY_UNASSIGNED, account_id=None, status=EN_DEPLOY, status_category="indeterminate"
            ),
            issue_json(
                KEY_BUSY, "acc-out", "Out", status="En curso", status_category="indeterminate"
            ),
        ]
    }
    fake_jira.transitions_body = {
        "transitions": [
            transition("21", "En QA", "indeterminate"),
            transition(FINISH_ID, "Finalizado", "done"),
            transition(DISMISS_ID, "Desestimado", "done"),
        ]
    }


def post_action(
    client: TestClient,
    issue_key: str = KEY_UNASSIGNED,
    action: str = FINISH,
    *,
    observation: str | None = OBSERVATION,
    filters: dict[str, str] = OPEN_FILTER,
    tab: str | None = UNASSIGNED_TAB,
    htmx: bool = True,
    origin: str | None = APP_URL,
) -> httpx.Response:
    data = dict(filters)
    if observation is not None:
        data["observation"] = observation
    if tab is not None:
        data[TAB_FIELD] = tab
    headers = {**(HTMX if htmx else {}), **({} if origin is None else {"Origin": origin})}
    response = client.post(
        path_of(issue_key, action), data=data, headers=headers, follow_redirects=False
    )
    assert JIRA_TOKEN not in response.text
    return response


def alerts(html: str) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for match in re.finditer(r'<p class="c-alert c-alert--(\w+)" role="(\w+)">(.*?)</p>', html):
        found.setdefault(match.group(1), []).append(html_lib.unescape(match.group(3)))
    return found


def only_alert(html: str, kind: str) -> str:
    found = alerts(html)
    assert found.get(kind) is not None, found
    assert len(found[kind]) == 1
    return found[kind][0]


def checked_tab(html: str) -> list[str]:
    return [
        radio["attrs"]["value"]
        for radio in parse_elements(html, "input")
        if has_class(radio["attrs"], "c-tabs__radio") and "checked" in radio["attrs"]
    ]


def listed_keys(html: str) -> list[str]:
    return re.findall(r'href="[^"]*/browse/(OPS-\d+)"', html)


def writes(fake_jira: FakeJira) -> int:
    return len(fake_jira.transition_requests)


class TaggedRequests(list[httpx.Request]):
    """List of requests that also tells a shared journal which kind of write arrived."""

    def __init__(self, journal: list[str], tag: str) -> None:
        super().__init__()
        self._journal = journal
        self._tag = tag

    def append(self, request: httpx.Request) -> None:
        self._journal.append(self._tag)
        super().append(request)


def journal_writes(fake_jira: FakeJira) -> list[str]:
    """Make ``fake_jira`` note the order of its assignments and transitions."""
    journal: list[str] = []
    fake_jira.assignee_requests = TaggedRequests(journal, ASSIGN_STEP)
    fake_jira.transition_requests = TaggedRequests(journal, TRANSITION_STEP)
    return journal


def comment_text(request: httpx.Request) -> str:
    """Return the observation a transition request carries in ``update.comment``."""
    body = json.loads(request.content)
    assert "update" in body, body
    added = body["update"]["comment"]
    paragraphs = added[0]["add"]["body"]["content"]
    return "\n".join(item["content"][0]["text"] for item in paragraphs)


# --- happy paths ---------------------------------------------------------------------------


def test_finishing_with_htmx_comments_transitions_and_returns_the_page_with_a_success_alert(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = post_action(new_jira_client())

    assert response.status_code == OK_STATUS
    assert [comment_text(r) for r in fake_jira.transition_requests] == [OBSERVATION]
    assert [json.loads(r.content)["transition"] for r in fake_jira.transition_requests] == [
        {"id": FINISH_ID}
    ]
    assert only_alert(response.text, "success") == FINISHED_TEXT
    assert "danger" not in alerts(response.text)
    assert "warning" not in alerts(response.text)
    assert len(fake_jira.jqls()) == 1


def test_after_finishing_with_htmx_the_row_is_gone_and_the_tab_is_kept(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    html = post_action(new_jira_client()).text

    keys = re.findall(r"OPS-\d+", html)
    assert KEY_UNASSIGNED not in listed_keys(html)
    assert KEY_BUSY in keys
    assert checked_tab(html) == [UNASSIGNED_TAB]


def test_the_page_after_a_success_has_an_empty_dialog_container_outside_the_results(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    html = post_action(new_jira_client()).text

    dialogs = [d for d in parse_elements(html, "div") if d["attrs"].get("id") == "incident-dialog"]
    assert len(dialogs) == 1
    assert 'id="incident-dialog"></div>' in html
    assert html.index('id="incident-dialog"') < html.index('id="incident-results"')


def test_without_htmx_a_success_redirects_with_the_filter_and_the_tab(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = post_action(new_jira_client(), htmx=False)

    assert response.status_code == SEE_OTHER_STATUS
    assert response.headers["location"] == f"/incidents?{OPEN_QUERY}&incidents-tab=unassigned"
    assert len(fake_jira.transition_requests) == 1


def test_a_tab_that_is_not_in_the_view_stays_out_of_the_redirect(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = post_action(new_jira_client(), htmx=False, tab="person-999")

    assert response.headers["location"] == f"/incidents?{OPEN_QUERY}"


def test_dismissing_sends_the_observation_inside_the_single_transition(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = post_action(new_jira_client(), action=DISMISS)

    assert response.status_code == OK_STATUS
    assert only_alert(response.text, "success") == DISMISSED_TEXT
    assert [json.loads(r.content)["transition"] for r in fake_jira.transition_requests] == [
        {"id": DISMISS_ID}
    ]
    assert [comment_text(r) for r in fake_jira.transition_requests] == [OBSERVATION]


def test_dismissing_an_unassigned_ticket_assigns_it_and_then_transitions(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    journal = journal_writes(fake_jira)

    response = post_action(new_jira_client(), KEY_UNASSIGNED, DISMISS)

    assert response.status_code == OK_STATUS
    assert only_alert(response.text, "success") == DISMISSED_TEXT
    assert journal == [ASSIGN_STEP, TRANSITION_STEP]
    assert [json.loads(r.content) for r in fake_jira.assignee_requests] == [
        {"accountId": "acc-lead"}
    ]


def test_a_dismissal_that_cannot_assign_says_so_and_does_not_transition(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    fake_jira.assignee_status = FORBIDDEN_STATUS

    response = post_action(new_jira_client(), KEY_UNASSIGNED, DISMISS)

    assert response.status_code == OK_STATUS
    assert only_alert(response.text, "danger") == ASSIGN_FORBIDDEN_TEXT
    assert "success" not in alerts(response.text)
    assert writes(fake_jira) == 0
    assert JIRA_TOKEN not in response.text


def test_finishing_never_assigns_the_ticket(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = post_action(new_jira_client())

    assert response.status_code == OK_STATUS
    assert fake_jira.assignee_requests == []
    assert fake_jira.issue_requests == []


@pytest.mark.parametrize("observation", [None, "", "  \n "])
def test_finishing_without_an_observation_sends_no_comment(
    new_jira_client: JiraClientFactory,
    fake_jira: FakeJira,
    ana: None,
    observation: str | None,
):
    serve(fake_jira)

    response = post_action(new_jira_client(), observation=observation, htmx=False)

    assert response.status_code == SEE_OTHER_STATUS
    assert [json.loads(r.content) for r in fake_jira.transition_requests] == [
        {"transition": {"id": FINISH_ID}}
    ]


# --- guards ---------------------------------------------------------------------------------


@pytest.mark.parametrize("action", [FINISH, DISMISS])
def test_without_jira_the_routes_do_not_exist_and_nothing_is_called(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, action: str
):
    response = post_action(new_jira_client(configured=False), action=action)

    assert response.status_code == NOT_FOUND_STATUS
    assert response.json() == {"detail": NOT_AVAILABLE_TEXT}
    assert fake_jira.requests == []
    assert writes(fake_jira) == 0


@pytest.mark.parametrize("action", [FINISH, DISMISS])
@pytest.mark.parametrize("issue_key", ["ops-1", "OPS-0", "A-1", "OPS-1%3Fx", "OPS-1%20"])
def test_an_invalid_key_is_a_400_and_nothing_is_called(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None, action: str, issue_key: str
):
    serve(fake_jira)

    response = post_action(new_jira_client(), issue_key, action)

    assert response.status_code == BAD_REQUEST_STATUS
    assert response.json() == {"detail": INVALID_KEY_TEXT}
    assert fake_jira.requests == []
    assert fake_jira.transition_list_requests == []
    assert writes(fake_jira) == 0


def test_a_key_with_an_encoded_slash_never_reaches_jira(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = post_action(new_jira_client(), "OPS-1%2F..")

    assert response.status_code == NOT_FOUND_STATUS
    assert fake_jira.requests == []
    assert writes(fake_jira) == 0


@pytest.mark.parametrize("filters", BAD_FILTERS)
def test_invalid_filters_are_a_400_and_nothing_is_called(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None, filters: dict[str, str]
):
    serve(fake_jira)

    response = post_action(new_jira_client(), filters=filters)

    assert response.status_code == BAD_REQUEST_STATUS
    assert response.json() == {"detail": INVALID_FILTER_TEXT}
    assert fake_jira.requests == []
    assert writes(fake_jira) == 0


@pytest.mark.parametrize("observation", [None, "", "   \n "])
def test_dismissing_without_an_observation_is_a_400_and_nothing_is_called(
    new_jira_client: JiraClientFactory,
    fake_jira: FakeJira,
    ana: None,
    observation: str | None,
):
    serve(fake_jira)

    response = post_action(new_jira_client(), action=DISMISS, observation=observation)

    assert response.status_code == BAD_REQUEST_STATUS
    assert response.json() == {"detail": OBSERVATION_EMPTY_TEXT}
    assert fake_jira.requests == []
    assert writes(fake_jira) == 0


@pytest.mark.parametrize("action", [FINISH, DISMISS])
def test_an_observation_longer_than_the_limit_is_a_400_and_nothing_is_called(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None, action: str
):
    serve(fake_jira)

    response = post_action(new_jira_client(), action=action, observation="x" * 2001)

    assert response.status_code == BAD_REQUEST_STATUS
    assert response.json() == {"detail": OBSERVATION_TOO_LONG_TEXT}
    assert fake_jira.requests == []
    assert writes(fake_jira) == 0


@pytest.mark.parametrize("action", [FINISH, DISMISS])
def test_an_observation_with_a_control_character_is_a_400_and_nothing_is_called(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None, action: str
):
    serve(fake_jira)

    response = post_action(new_jira_client(), action=action, observation="a\x00b")

    assert response.status_code == BAD_REQUEST_STATUS
    assert response.json() == {"detail": OBSERVATION_CONTROL_TEXT}
    assert fake_jira.requests == []
    assert writes(fake_jira) == 0


def test_a_missing_configuration_wins_over_an_invalid_key(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = post_action(new_jira_client(configured=False), "ops-1", filters={"date_from": "x"})

    assert response.status_code == NOT_FOUND_STATUS
    assert response.json() == {"detail": NOT_AVAILABLE_TEXT}


@pytest.mark.parametrize("action", [FINISH, DISMISS])
def test_a_key_that_is_not_in_the_view_is_a_404_without_htmx_and_nothing_is_written(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None, action: str
):
    serve(fake_jira)

    response = post_action(new_jira_client(), "OTHER-9", action, htmx=False)

    assert response.status_code == NOT_FOUND_STATUS
    assert response.json() == {"detail": NOT_IN_VIEW_TEXT}
    assert writes(fake_jira) == 0


def test_a_dismissed_ticket_is_hidden_so_it_is_a_404_without_htmx(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    fake_jira.search_body = {
        "issues": [issue_json(KEY_ANA, status="Desestimado", status_category="done")]
    }

    response = post_action(new_jira_client(), KEY_ANA, htmx=False)

    assert response.status_code == NOT_FOUND_STATUS
    assert response.json() == {"detail": NOT_IN_VIEW_TEXT}
    assert writes(fake_jira) == 0


def test_a_key_that_is_not_in_the_view_with_htmx_shows_a_danger_alert_and_writes_nothing(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = post_action(new_jira_client(), "OTHER-9")

    assert response.status_code == OK_STATUS
    assert only_alert(response.text, "danger") == NOT_IN_VIEW_TEXT
    assert "success" not in alerts(response.text)
    assert writes(fake_jira) == 0
    assert checked_tab(response.text) == [UNASSIGNED_TAB]


def test_finishing_a_ticket_not_in_deploy_is_a_409_without_htmx_and_writes_nothing(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = post_action(new_jira_client(), KEY_BUSY, htmx=False)

    assert response.status_code == CONFLICT_STATUS
    assert response.json() == {"detail": FINISH_NOT_ALLOWED_TEXT}
    assert writes(fake_jira) == 0
    assert fake_jira.transition_list_requests == []


def test_finishing_a_ticket_not_in_deploy_with_htmx_shows_a_danger_alert_and_writes_nothing(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = post_action(new_jira_client(), KEY_BUSY)

    assert response.status_code == OK_STATUS
    assert only_alert(response.text, "danger") == FINISH_NOT_ALLOWED_TEXT
    assert writes(fake_jira) == 0


def test_dismissing_a_closed_ticket_is_a_409_without_htmx_and_an_alert_with_htmx(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    fake_jira.search_body = {
        "issues": [issue_json(KEY_ANA, status="Finalizado", status_category="done")]
    }
    client = new_jira_client()

    plain = post_action(client, KEY_ANA, DISMISS, htmx=False)
    htmx = post_action(client, KEY_ANA, DISMISS)

    assert plain.status_code == CONFLICT_STATUS
    assert plain.json() == {"detail": DISMISS_NOT_ALLOWED_TEXT}
    assert htmx.status_code == OK_STATUS
    assert only_alert(htmx.text, "danger") == DISMISS_NOT_ALLOWED_TEXT
    assert writes(fake_jira) == 0


# --- Jira failures --------------------------------------------------------------------------


def test_when_the_view_cannot_be_loaded_the_page_shows_the_jira_error_and_nothing_is_written(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    response = post_action(new_jira_client())

    assert response.status_code == OK_STATUS
    assert only_alert(response.text, "danger") == JIRA_UNAVAILABLE_TEXT
    assert writes(fake_jira) == 0
    assert parse_elements(response.text, "table") == []


def test_without_a_transition_to_the_target_the_page_says_so_and_nothing_is_written(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    fake_jira.transitions_body = {"transitions": [transition("21", "En QA", "indeterminate")]}

    response = post_action(new_jira_client())

    assert response.status_code == OK_STATUS
    assert only_alert(response.text, "danger") == TRANSITION_UNAVAILABLE_TEXT
    assert writes(fake_jira) == 0
    assert KEY_UNASSIGNED in listed_keys(response.text)


def test_a_transition_that_asks_for_fields_names_them_and_nothing_is_written(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    fake_jira.transitions_body = {
        "transitions": [
            transition(
                FINISH_ID,
                "Finalizado",
                "done",
                {"resolution": {"required": True, "hasDefaultValue": False, "name": "Resolución"}},
            )
        ]
    }

    response = post_action(new_jira_client())

    assert response.status_code == OK_STATUS
    assert only_alert(response.text, "danger") == NEEDS_FIELDS_TEXT
    assert writes(fake_jira) == 0


def test_a_transition_without_permission_shows_the_permission_text(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    fake_jira.transition_post_status = FORBIDDEN_STATUS

    response = post_action(new_jira_client())

    assert response.status_code == OK_STATUS
    assert only_alert(response.text, "danger") == TRANSITION_FORBIDDEN_TEXT
    assert JIRA_TOKEN not in response.text


def test_a_rejected_dismissal_after_assigning_quotes_jira_and_says_it_was_assigned(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    fake_jira.transition_post_status = BAD_REQUEST_STATUS
    fake_jira.transition_post_body = {"errorMessages": [JIRA_DETAILS]}

    response = post_action(new_jira_client(), action=DISMISS)

    assert response.status_code == OK_STATUS
    assert only_alert(response.text, "danger") == (
        f"Jira rechazó el cambio: {JIRA_DETAILS}" + ASSIGNED_SUFFIX
    )
    assert "success" not in alerts(response.text)
    assert COMMENT_ADDED_MARK not in response.text
    assert JIRA_TOKEN not in response.text


def test_a_rejected_transition_says_nothing_changed_and_quotes_jira(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    fake_jira.transition_post_status = BAD_REQUEST_STATUS
    fake_jira.transition_post_body = {"errorMessages": [JIRA_DETAILS]}

    response = post_action(new_jira_client())

    assert response.status_code == OK_STATUS
    assert only_alert(response.text, "danger") == (
        f"Jira rechazó el cambio: {JIRA_DETAILS}" + NOTHING_WRITTEN
    )
    assert "success" not in alerts(response.text)
    assert JIRA_TOKEN not in response.text


def test_a_transition_without_answer_asks_to_check_the_ticket_before_retrying(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    fake_jira.transition_post_status = SERVICE_UNAVAILABLE

    response = post_action(new_jira_client(), observation=None)

    assert response.status_code == OK_STATUS
    assert only_alert(response.text, "danger") == TRANSITION_UNKNOWN_TEXT
    assert len(fake_jira.transition_requests) == 1
    assert JIRA_TOKEN not in response.text


def test_a_jira_failure_without_htmx_also_renders_the_page_with_the_alert(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    fake_jira.transition_post_status = FORBIDDEN_STATUS

    response = post_action(new_jira_client(), htmx=False)

    assert response.status_code == OK_STATUS
    assert only_alert(response.text, "danger") == TRANSITION_FORBIDDEN_TEXT


@pytest.mark.parametrize("htmx", [True, False])
def test_a_database_failure_after_jira_accepted_shows_a_warning_next_to_the_success(
    new_jira_client: JiraClientFactory,
    fake_jira: FakeJira,
    ana: None,
    session: Session,
    htmx: bool,
):
    serve(fake_jira)
    client = new_jira_client()
    client.get("/incidents")

    def refuse(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("UPDATE JIRA_SNAPSHOT"):
            raise OperationalError(statement, parameters, Exception("database is locked"))

    event.listen(session.get_bind(), "before_cursor_execute", refuse)

    response = post_action(client, htmx=htmx)

    assert response.status_code == OK_STATUS
    assert len(fake_jira.transition_requests) == 1
    assert only_alert(response.text, "success") == FINISHED_TEXT
    assert only_alert(response.text, "warning") == CACHE_STALE_TEXT


# --- security -------------------------------------------------------------------------------


@pytest.mark.parametrize("action", [FINISH, DISMISS])
def test_a_foreign_origin_is_rejected_by_the_middleware_and_nothing_is_called(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None, action: str
):
    serve(fake_jira)

    response = post_action(new_jira_client(), action=action, origin=FOREIGN_ORIGIN)

    assert response.status_code == FORBIDDEN_STATUS
    assert response.json() == ORIGIN_ERROR_BODY
    assert fake_jira.requests == []
    assert writes(fake_jira) == 0


@pytest.mark.parametrize("action", [FINISH, DISMISS])
def test_a_post_without_origin_nor_referer_is_rejected_and_nothing_is_called(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None, action: str
):
    serve(fake_jira)

    response = post_action(new_jira_client(), action=action, origin=None)

    assert response.status_code == FORBIDDEN_STATUS
    assert fake_jira.requests == []
    assert writes(fake_jira) == 0


def test_the_priority_route_still_works_and_its_get_is_still_405(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    client = new_jira_client(priority_label="LLT_Priorizado")

    posted = client.post(
        "/incidents/OPS-2/priority",
        data={"prioritized": "on", **OPEN_FILTER},
        headers={**HTMX, "Origin": APP_URL},
    )
    got = client.get("/incidents/OPS-2/priority")

    assert posted.status_code == OK_STATUS
    assert len(fake_jira.label_requests) == 1
    assert got.status_code == METHOD_NOT_ALLOWED_STATUS


def test_action_path_builds_the_route_of_each_action():
    assert routes_incidents.action_path(KEY_ANA, TicketAction.FINISH) == "/incidents/OPS-1/finish"
    assert routes_incidents.action_path(KEY_ANA, TicketAction.DISMISS) == "/incidents/OPS-1/dismiss"


@pytest.mark.parametrize("action", [FINISH, DISMISS])
def test_a_post_without_dates_nor_tab_means_the_week_and_redirects_without_a_tab(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None, action: str
):
    serve(fake_jira)
    client = new_jira_client()

    response = client.post(
        path_of(KEY_UNASSIGNED, action),
        data={"observation": OBSERVATION},
        headers={"Origin": APP_URL},
        follow_redirects=False,
    )

    assert response.status_code == SEE_OTHER_STATUS
    assert response.headers["location"] == f"/incidents?{OPEN_QUERY}"


def test_the_page_after_dismissing_hides_the_dismissed_ticket_of_a_closed_view(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = post_action(new_jira_client(), action=DISMISS, filters=MONTH_FILTER)

    assert response.status_code == OK_STATUS
    assert only_alert(response.text, "success") == DISMISSED_TEXT
    assert KEY_UNASSIGNED not in listed_keys(response.text)
    assert KEY_ANA in listed_keys(response.text)
