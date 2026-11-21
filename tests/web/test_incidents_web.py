import datetime as dt
from collections.abc import Callable

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from html_tree import has_class, parse_elements, without_theme_form
from jira_fakes import FakeJira
from person_sql import set_account
from radar_equipo.domain import catalog
from radar_equipo.web import ui_messages

type JiraClientFactory = Callable[..., TestClient]

OK_STATUS = 200
BAD_REQUEST_STATUS = 400
FORBIDDEN_STATUS = 403
INCIDENTS_PATH = "/incidents"
REFRESH_PATH = "/incidents/refresh"
SEARCH_PATH = "/rest/api/3/search/jql"
JIRA_URL = "https://acme.atlassian.net"
ANA_ACCOUNT = "acc-ana"
NOW = dt.datetime(2026, 11, 20, 15, 0)
LATER = NOW + dt.timedelta(minutes=10)
NOT_CONFIGURED_TEXT = "Jira no está configurado."
AUTH_TEXT = "Revise `JIRA_EMAIL`/`JIRA_API_TOKEN`."
UPDATED_TEXT = "Actualizado a las 12:00"
STALE_TEXT = "Datos del 20-11-2026 12:00; Jira no respondió."
UNASSIGNED_HEADING = "Sin asignar"
OUTSIDE_HEADING = "Asignadas a personas fuera del catálogo"
TOKEN_VALUE = "secret-token-xyz"
JQL_ERROR_TEXT = "Field foo does not exist"
RAW_SUMMARY = "<img src=x onerror=alert(1)>"
ESCAPED_SUMMARY = "&lt;img src=x onerror=alert(1)&gt;"
SERVICE_UNAVAILABLE = 503
ENGLISH_REJECTION = "Jira rejected"
EXPECTED_COLUMNS = 6


def create_ana(session: Session) -> None:
    person = catalog.create_person(session, "Ana Gómez")
    set_account(session, person.id, ANA_ACCOUNT)


def post_form(
    client: TestClient, app_url: str, path: str, data: dict[str, str], origin: bool = True
) -> httpx.Response:
    headers = {"Origin": app_url} if origin else {}
    return client.post(path, data=data, headers=headers, follow_redirects=False)


def test_incidents_default_shows_the_three_sections_with_links(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    create_ana(session)

    response = new_jira_client().get(INCIDENTS_PATH)

    assert response.status_code == OK_STATUS
    text = response.text
    for expected in ("Ana Gómez", UNASSIGNED_HEADING, OUTSIDE_HEADING, "Zoe", UPDATED_TEXT):
        assert expected in text
    for key in ("OPS-1", "OPS-2", "OPS-3"):
        assert f'href="{JIRA_URL}/browse/{key}"' in text
    assert "statusCategory != Done" in fake_jira.jqls()[0]


def test_incidents_rows_have_no_register_time_link(
    new_jira_client: JiraClientFactory, session: Session
):
    create_ana(session)

    text = new_jira_client().get(INCIDENTS_PATH).text

    assert "/records/new?" not in text
    assert "Registrar tiempo" not in text


def test_incidents_tables_have_no_empty_header(
    new_jira_client: JiraClientFactory, session: Session
):
    create_ana(session)

    text = new_jira_client().get(INCIDENTS_PATH).text

    assert "<th></th>" not in text
    assert text.count("<th>") == text.count("<table>") * EXPECTED_COLUMNS


def test_register_time_link_text_was_removed():
    assert not hasattr(ui_messages, "REGISTER_TIME_LINK")


def test_incidents_shows_status_priority_and_dates_of_each_row(
    new_jira_client: JiraClientFactory, session: Session
):
    create_ana(session)

    text = new_jira_client().get(INCIDENTS_PATH).text

    assert "Summary of OPS-1" in text
    assert "Open" in text
    assert "High" in text
    assert "01-11-2026 10:00" in text
    assert "02-11-2026 10:00" in text


def test_incidents_rejects_a_filter_outside_the_enum(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = new_jira_client().get(INCIDENTS_PATH, params={"filter": "abiertas"})

    assert response.status_code == BAD_REQUEST_STATUS
    assert fake_jira.requests == []


def test_incidents_rejects_invalid_ranges(new_jira_client: JiraClientFactory, fake_jira: FakeJira):
    client = new_jira_client()
    reversed_range = {"filter": "range", "from": "2026-02-01", "to": "2026-01-01"}
    missing_dates = {"filter": "range"}
    bad_text = {"filter": "range", "from": "ayer", "to": "2026-01-01"}

    for params in (reversed_range, missing_dates, bad_text):
        assert client.get(INCIDENTS_PATH, params=params).status_code == BAD_REQUEST_STATUS

    assert fake_jira.requests == []


def test_incidents_range_filter_sends_the_range_jql(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    params = {"filter": "range", "from": "2026-01-01", "to": "2026-01-31"}

    response = new_jira_client().get(INCIDENTS_PATH, params=params)

    assert response.status_code == OK_STATUS
    assert 'created >= "2026-01-01" AND created < "2026-02-01"' in fake_jira.jqls()[0]
    assert "Del 2026-01-01 al 2026-01-31" in response.text


def test_incidents_without_jira_configured_makes_no_requests(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = new_jira_client(configured=False).get(INCIDENTS_PATH)

    assert response.status_code == OK_STATUS
    assert NOT_CONFIGURED_TEXT in response.text
    assert fake_jira.requests == []


def test_incidents_auth_error_shows_credentials_hint_without_the_token(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_status = 401
    fake_jira.search_body = {}

    response = new_jira_client().get(INCIDENTS_PATH)

    assert response.status_code == OK_STATUS
    assert AUTH_TEXT in response.text
    assert TOKEN_VALUE not in response.text


def test_incidents_query_error_shows_spanish_text_with_the_jira_details(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_status = BAD_REQUEST_STATUS
    fake_jira.search_body = {"errorMessages": [JQL_ERROR_TEXT]}

    response = new_jira_client().get(INCIDENTS_PATH)

    assert response.status_code == OK_STATUS
    assert f"La JQL no es válida: {JQL_ERROR_TEXT}" in response.text
    assert ENGLISH_REJECTION not in response.text


def test_incidents_query_error_without_details_shows_a_spanish_text(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_status = BAD_REQUEST_STATUS
    fake_jira.search_body = {}

    response = new_jira_client().get(INCIDENTS_PATH)

    assert "Jira rechazó la consulta sin dar detalles." in response.text
    assert ENGLISH_REJECTION not in response.text


def test_stats_page_query_error_shows_spanish_text(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_status = BAD_REQUEST_STATUS
    fake_jira.search_body = {"errorMessages": [JQL_ERROR_TEXT]}

    response = new_jira_client().get("/stats")

    assert response.status_code == OK_STATUS
    assert f"La JQL no es válida: {JQL_ERROR_TEXT}" in response.text
    assert ENGLISH_REJECTION not in response.text


def test_incidents_unavailable_without_snapshot_shows_a_message_and_no_error_page(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    response = new_jira_client().get(INCIDENTS_PATH)

    assert response.status_code == OK_STATUS
    assert "Jira no respondió." in response.text


def test_stale_snapshot_with_jira_down_keeps_rows_and_warns(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    create_ana(session)
    assert new_jira_client(now=NOW).get(INCIDENTS_PATH).status_code == OK_STATUS
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    response = new_jira_client(now=LATER).get(INCIDENTS_PATH)

    assert response.status_code == OK_STATUS
    assert STALE_TEXT in response.text
    assert "Summary of OPS-1" in response.text
    assert UPDATED_TEXT in response.text


def test_truncated_result_shows_the_cap_warning(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_body = {
        "issues": [],
        "nextPageToken": "same",
    }

    response = new_jira_client().get(INCIDENTS_PATH)

    assert "Se alcanzó el tope de 2000 tickets" in response.text


def test_refresh_forces_a_new_query_and_shows_the_results(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    client = new_jira_client()
    client.get(INCIDENTS_PATH)

    response = post_form(client, app_url, REFRESH_PATH, {"filter": "open"})

    assert response.status_code == OK_STATUS
    assert len(fake_jira.jqls()) == 2
    assert "Summary of OPS-1" in response.text


def test_refresh_keeps_the_selected_range(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    data = {"filter": "range", "from": "2026-01-01", "to": "2026-01-31"}

    response = post_form(new_jira_client(), app_url, REFRESH_PATH, data)

    assert response.status_code == OK_STATUS
    assert 'created < "2026-02-01"' in fake_jira.jqls()[0]


def test_refresh_without_origin_is_forbidden(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    response = post_form(new_jira_client(), app_url, REFRESH_PATH, {"filter": "open"}, origin=False)

    assert response.status_code == FORBIDDEN_STATUS
    assert fake_jira.requests == []


def test_refresh_rejects_an_invalid_filter(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    response = post_form(new_jira_client(), app_url, REFRESH_PATH, {"filter": "nope"})

    assert response.status_code == BAD_REQUEST_STATUS
    assert fake_jira.requests == []


def test_ticket_summary_is_escaped(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    create_ana(session)
    fake_jira.search_body["issues"][0]["fields"]["summary"] = RAW_SUMMARY

    text = new_jira_client().get(INCIDENTS_PATH).text

    assert ESCAPED_SUMMARY in text
    assert RAW_SUMMARY not in text


def test_startup_does_not_call_jira(new_jira_client: JiraClientFactory, fake_jira: FakeJira):
    with new_jira_client() as client:
        settings_page = client.get("/settings")
        form_page = client.get("/records/new")

    assert settings_page.status_code == OK_STATUS
    assert form_page.status_code == OK_STATUS
    assert fake_jira.requests == []


def test_screens_work_when_jira_is_down(new_jira_client: JiraClientFactory, fake_jira: FakeJira):
    fake_jira.search_status = SERVICE_UNAVAILABLE

    with new_jira_client() as client:
        statuses = [client.get(path).status_code for path in ("/records/new", "/records", "/stats")]

    assert statuses == [OK_STATUS] * 3


def test_menu_links_to_incidents(new_jira_client: JiraClientFactory):
    assert 'href="/incidents"' in new_jira_client(configured=False).get("/records/new").text


def test_incidents_rejects_a_range_longer_than_the_maximum(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    params = {"filter": "range", "from": "2020-01-01", "to": "2026-01-01"}

    response = new_jira_client().get(INCIDENTS_PATH, params=params)

    assert response.status_code == BAD_REQUEST_STATUS
    assert "El período no puede superar 731 días." in response.text
    assert fake_jira.requests == []


def test_ticket_dates_with_an_unexpected_format_are_shown_as_received(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    create_ana(session)
    fields = fake_jira.search_body["issues"][0]["fields"]
    fields["created"] = "not-a-date"
    fields["updated"] = None

    response = new_jira_client().get(INCIDENTS_PATH)

    assert response.status_code == OK_STATUS
    assert "not-a-date" in response.text


SCRIPT = '"><script>x</script>'
ESCAPED_SCRIPT = "&#34;&gt;&lt;script&gt;x&lt;/script&gt;"
RANGE_PARAMS = {"filter": "range", "from": "2026-01-01", "to": "2026-01-31"}
FILTER_NAMES = ["filter", "from", "to"]


def page_forms(html: str, method: str) -> list[dict]:
    """Return the forms of the page that use ``method``."""
    forms = parse_elements(without_theme_form(html), "form")
    return [form for form in forms if form["attrs"].get("method") == method]


def inside_form(element: dict, form: dict) -> bool:
    """Whether ``element`` is a descendant of a form with the attributes of ``form``."""
    return any(tag == "form" and attrs == form["attrs"] for tag, attrs in element["ancestors"])


def get_form_controls(html: str) -> list[dict]:
    """Return the inputs and selects of the filter form."""
    form = page_forms(html, "get")[0]
    return [
        control
        for tag in ("input", "select")
        for control in parse_elements(html, tag)
        if inside_form(control, form)
    ]


def test_incidents_filter_uses_the_compact_form_class_keeping_method_and_action(
    new_jira_client: JiraClientFactory,
):
    response = new_jira_client().get(INCIDENTS_PATH)

    forms = page_forms(response.text, "get")
    assert len(forms) == 1
    assert has_class(forms[0]["attrs"], "c-form")
    assert has_class(forms[0]["attrs"], "c-form--toolbar")
    assert forms[0]["attrs"]["action"] == INCIDENTS_PATH


def test_incidents_filter_fields_sit_inside_one_toolbar_row(new_jira_client: JiraClientFactory):
    response = new_jira_client().get(INCIDENTS_PATH, params=RANGE_PARAMS)

    form = page_forms(response.text, "get")[0]
    labels = [label for label in parse_elements(response.text, "label") if inside_form(label, form)]
    assert len(labels) == len(FILTER_NAMES)
    for label in labels:
        assert has_class(label["attrs"], "c-field")
        assert label["parent"][0] == "div"
        assert has_class(label["parent"][1], "c-row")
        assert has_class(label["parent"][1], "c-row--toolbar")
    controls = {c["attrs"]["name"]: c for c in get_form_controls(response.text)}
    assert sorted(controls) == sorted(FILTER_NAMES)
    assert controls["from"]["attrs"]["type"] == "date"
    assert controls["from"]["attrs"]["value"] == "2026-01-01"
    assert controls["to"]["attrs"]["type"] == "date"
    assert controls["to"]["attrs"]["value"] == "2026-01-31"


def test_incidents_filter_marks_the_chosen_option(new_jira_client: JiraClientFactory):
    response = new_jira_client().get(INCIDENTS_PATH, params=RANGE_PARAMS)

    form = page_forms(response.text, "get")[0]
    selected = [
        option["attrs"]["value"]
        for option in parse_elements(response.text, "option")
        if "selected" in option["attrs"] and inside_form(option, form)
    ]
    assert selected == ["range"]
    assert '<option value="range" selected>' in response.text


def test_incidents_filter_button_sits_inside_the_actions_of_the_same_row(
    new_jira_client: JiraClientFactory,
):
    response = new_jira_client().get(INCIDENTS_PATH)

    form = page_forms(response.text, "get")[0]
    buttons = [b for b in parse_elements(response.text, "button") if inside_form(b, form)]
    assert len(buttons) == 1
    assert buttons[0]["parent"][0] == "div"
    assert has_class(buttons[0]["parent"][1], "c-actions")
    assert has_class(buttons[0]["ancestors"][-2][1], "c-row--toolbar")


def test_refresh_form_carries_exactly_the_three_hidden_fields_of_the_query(
    new_jira_client: JiraClientFactory,
):
    response = new_jira_client().get(INCIDENTS_PATH, params=RANGE_PARAMS)

    form = page_forms(response.text, "post")[0]
    assert form["attrs"]["action"] == REFRESH_PATH
    hidden = [
        (i["attrs"]["name"], i["attrs"]["value"])
        for i in parse_elements(response.text, "input")
        if inside_form(i, form)
    ]
    assert hidden == [("filter", "range"), ("from", "2026-01-01"), ("to", "2026-01-31")]
    for name, value in hidden:
        assert f'<input type="hidden" name="{name}" value="{value}">' in response.text


def test_refresh_button_sits_inside_the_actions_container(new_jira_client: JiraClientFactory):
    response = new_jira_client().get(INCIDENTS_PATH)

    form = page_forms(response.text, "post")[0]
    buttons = [b for b in parse_elements(response.text, "button") if inside_form(b, form)]
    assert len(buttons) == 1
    assert buttons[0]["attrs"].get("type") == "submit"
    assert buttons[0]["parent"][0] == "div"
    assert has_class(buttons[0]["parent"][1], "c-actions")


def test_incidents_filter_escapes_the_invalid_date_value(new_jira_client: JiraClientFactory):
    response = new_jira_client().get(INCIDENTS_PATH, params={"filter": "range", "from": SCRIPT})

    assert response.status_code == BAD_REQUEST_STATUS
    assert SCRIPT not in response.text
    assert ESCAPED_SCRIPT in response.text
    assert has_class(page_forms(response.text, "get")[0]["attrs"], "c-form")


def test_ticket_cells_do_not_wrap_except_the_summary(new_jira_client: JiraClientFactory):
    response = new_jira_client().get(INCIDENTS_PATH)

    cells = parse_elements(response.text, "td")
    assert cells
    assert len(cells) % EXPECTED_COLUMNS == 0
    for index, cell in enumerate(cells):
        is_summary = index % EXPECTED_COLUMNS == 1
        assert has_class(cell["attrs"], "c-nowrap") is not is_summary


def test_refresh_form_shares_a_status_bar_with_the_updated_text(
    new_jira_client: JiraClientFactory,
):
    page = new_jira_client().get(INCIDENTS_PATH).text

    bar = page_forms(page, "post")[0]["parent"]
    assert bar[0] == "div"
    assert has_class(bar[1], "c-status-bar")
    bar_html = page.split('<div class="c-status-bar">', 1)[1]
    text_part, form_part = bar_html.split(f'<form method="post" action="{REFRESH_PATH}"', 1)
    assert "Incidencias abiertas" in text_part
    assert UPDATED_TEXT in text_part
    assert "<form" not in text_part
    assert "Incidencias abiertas" not in form_part.split("</form>", 1)[0]


def test_refresh_button_is_secondary_outline_and_keeps_its_form_attributes(
    new_jira_client: JiraClientFactory,
):
    response = new_jira_client().get(INCIDENTS_PATH, params=RANGE_PARAMS)

    form = page_forms(response.text, "post")[0]
    buttons = [b for b in parse_elements(response.text, "button") if inside_form(b, form)]
    assert len(buttons) == 1
    assert buttons[0]["attrs"].get("class") == "secondary outline"
    assert form["attrs"]["method"] == "post"
    assert form["attrs"]["action"] == REFRESH_PATH
