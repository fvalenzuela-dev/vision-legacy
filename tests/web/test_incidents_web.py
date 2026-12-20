import datetime as dt
import json
import re
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from css_rules import compiled_css, one_rule
from html_tree import ElementTree, has_class, parse_elements, without_theme_form
from jira_fakes import LEAD_ACCOUNT, FakeJira, issue_json
from person_sql import set_account
from radar_equipo.domain import catalog
from radar_equipo.jira.incidents import (
    IncidentLink,
    IncidentTab,
    IncidentTabKind,
    LinkState,
)
from radar_equipo.models import JiraSnapshot
from radar_equipo.web import routes_incidents, ui_messages

type JiraClientFactory = Callable[..., TestClient]

OK_STATUS = 200
BAD_REQUEST_STATUS = 400
NOT_FOUND_STATUS = 404
INCIDENTS_PATH = "/incidents"
REFRESH_PATH = "/incidents/refresh"
SEARCH_PATH = "/rest/api/3/search/jql"
JIRA_URL = "https://acme.atlassian.net"
ANA_ACCOUNT = "acc-ana"
NOW = dt.datetime(2026, 11, 20, 15, 0)
LATER = NOW + dt.timedelta(minutes=10)
NOT_CONFIGURED_TEXT = "Jira no está configurado."
AUTH_TEXT = "Revise `JIRA_EMAIL`/`JIRA_API_TOKEN`."
UPDATED_WORD = "Actualizado"
STATUS_BAR_CLASS = "c-status-bar"
STALE_TEXT = "Datos del 20-11-2026 12:00; Jira no respondió."
UNASSIGNED_HEADING = "Sin asignar"
OUTSIDE_HEADING = "Asignadas a personas fuera del catálogo"
TOKEN_VALUE = "secret-token-xyz"
JQL_ERROR_TEXT = "Field foo does not exist"
RAW_SUMMARY = "<img src=x onerror=alert(1)>"
ESCAPED_SUMMARY = "&lt;img src=x onerror=alert(1)&gt;"
SERVICE_UNAVAILABLE = 503
ENGLISH_REJECTION = "Jira rejected"
EXPECTED_COLUMNS = 9
CREATED_COLUMN_INDEX = 3
SUMMARY_COLUMN = 1
ORIGIN_COLUMN = 4
ORIGIN_STATUS_COLUMN = 5
LINKED_COLUMN = 6
COMMENT_COLUMN = 7
EXPECTED_TAB_COUNT = 3
NOT_FOUND = -1
TABS_LEGEND = "Responsable"
INVALID_FILTER_TEXT = ui_messages.INVALID_DATE_RANGE_ERROR
WEEK_FROM = "2026-11-16"
WEEK_TO = "2026-11-22"
DATES_HINT = "Las fechas se aplican a los tickets cerrados."
INACTIVE_ACCOUNT = "acc-old"
SUMMARY_CLASS = "c-ticket-summary"
TABLE_CLASS = "c-table"
TABLE_WRAP_CLASS = "c-table-wrap"
TICKET_TABLE_TAG = f'<table class="{TABLE_CLASS}">'
PANEL_PATTERN = re.compile(
    r'<div class="c-tabs__panel"[^>]*>(.*?)(?=<input type="radio"|</fieldset>)', re.DOTALL
)
OPTION_PATTERN = re.compile(r"<option[^>]*>(.*?)</option>", re.DOTALL)
LABEL_PATTERN = re.compile(r'<label class="c-tabs__tab"[^>]*>(.*?)</label>', re.DOTALL)


def create_ana(session: Session) -> None:
    person = catalog.create_person(session, "Ana Gómez")
    set_account(session, person.id, ANA_ACCOUNT)


def panels_of(html: str) -> list[str]:
    """Return the HTML inside each tab panel, in document order."""
    return PANEL_PATTERN.findall(html)


def labels_of(html: str) -> list[str]:
    """Return the text of each tab label, in document order."""
    return [label.strip() for label in LABEL_PATTERN.findall(html)]


def radios_of(html: str) -> list[dict]:
    """Return the attributes of each tab radio, in document order."""
    return [
        element["attrs"]
        for element in parse_elements(html, "input")
        if has_class(element["attrs"], "c-tabs__radio")
    ]


def make_tab(kind: IncidentTabKind, name: str, count: int) -> IncidentTab:
    return IncidentTab(key="k", kind=kind, name=name, count=count, tickets=[], groups=[])


def post_form(
    client: TestClient, app_url: str, path: str, data: dict[str, str], origin: bool = True
) -> httpx.Response:
    headers = {"Origin": app_url} if origin else {}
    return client.post(path, data=data, headers=headers, follow_redirects=False)


def test_incidents_default_shows_one_tab_per_group_with_links_in_their_panels(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    create_ana(session)

    response = new_jira_client().get(INCIDENTS_PATH)

    assert response.status_code == OK_STATUS
    assert UPDATED_WORD not in response.text
    assert STATUS_BAR_CLASS not in response.text
    panels = panels_of(response.text)
    assert len(panels) == EXPECTED_TAB_COUNT
    for panel, key in zip(panels, ("OPS-1", "OPS-2", "OPS-3"), strict=True):
        assert f'href="{JIRA_URL}/browse/{key}"' in panel
        assert panel.count("/browse/") == 1
    assert "statusCategory != Done" in fake_jira.jqls()[0]


def test_incidents_sort_link_orders_keys_and_keeps_filters_and_tab(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_body = {
        "issues": [issue_json(f"OPS-{number}", account_id=None) for number in (10, 2, 1)]
    }
    client = new_jira_client()
    params = {"date_from": WEEK_FROM, "date_to": WEEK_TO, "include_closed": "on"}
    initial = client.get(INCIDENTS_PATH, params=params)

    def key_sort_link(html: str) -> str:
        heading = parse_elements(html, "th")[0]
        link = next(
            link
            for link in parse_elements(html, "a")
            if ("th", heading["attrs"]) in link["ancestors"]
        )
        assert link["attrs"]["hx-get"] == link["attrs"]["href"]
        return link["attrs"]["href"]

    ascending = client.get(key_sort_link(initial.text))
    descending = client.get(key_sort_link(ascending.text), headers={"HX-Request": "true"})

    assert dict(ascending.url.params) == {**params, "incidents-tab": "unassigned", "sort": "key"}
    assert descending.url.params["sort"] == "-key"
    assert re.findall(r"/browse/(OPS-\d+)", ascending.text) == ["OPS-1", "OPS-2", "OPS-10"]
    assert re.findall(r"/browse/(OPS-\d+)", descending.text) == ["OPS-10", "OPS-2", "OPS-1"]
    assert parse_elements(ascending.text, "th")[0]["attrs"]["aria-sort"] == "ascending"
    assert parse_elements(descending.text, "th")[0]["attrs"]["aria-sort"] == "descending"
    assert len(fake_jira.requests) == 1
    sort_fields = [
        field["attrs"]
        for field in parse_elements(descending.text, "input")
        if field["attrs"].get("name") == "sort"
    ]
    assert sort_fields == [
        {"type": "hidden", "form": "incidents-filter-form", "name": "sort", "value": "-key"}
    ]


@pytest.mark.parametrize(
    ("sort", "keys"),
    [
        ("summary", ["OPS-2", "OPS-1"]),
        ("state", ["OPS-2", "OPS-1"]),
        ("created", ["OPS-2", "OPS-1"]),
        ("-priority", ["OPS-2", "OPS-1"]),
        ("invalid", ["OPS-1", "OPS-2"]),
    ],
)
def test_incidents_sort_independently_within_each_outside_group(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, sort: str, keys: list[str]
):
    first = issue_json("OPS-1", "acc-out", "Out", summary="Zulu", status="Waiting")
    second = issue_json(
        "OPS-2", "acc-out", "Out", summary="alpha", status="Open", labels=["urgent"]
    )
    first["fields"]["created"] = "2026-11-01T10:00:00.000-0300"
    second["fields"]["created"] = "2026-11-01T12:00:00.000+0000"
    fake_jira.search_body = {"issues": [first, issue_json("OPS-3", "acc-other", "Other"), second]}

    response = new_jira_client(priority_label="urgent").get(
        INCIDENTS_PATH, params={"incidents-tab": "outside", "sort": sort}
    )

    assert response.status_code == OK_STATUS
    # The first group stays first, and only the rows of the second group change order.
    assert re.findall(r"/browse/(OPS-\d+)", response.text) == ["OPS-3", *keys]
    if sort == "invalid":
        assert 'name="sort"' not in response.text
        assert "aria-sort=" not in response.text


def test_incidents_priority_form_keeps_sort_after_non_htmx_redirect(
    new_jira_client: JiraClientFactory, app_url: str
):
    client = new_jira_client(priority_label="urgent")
    html = client.get(INCIDENTS_PATH, params={"sort": "-priority"}).text
    path = next(
        form["attrs"]["action"]
        for form in parse_elements(html, "form")
        if form["attrs"].get("action", "").startswith("/incidents/OPS-2/priority?")
    )

    response = post_form(client, app_url, path, {"prioritized": "on"})

    assert response.status_code == httpx.codes.SEE_OTHER
    assert httpx.URL(response.headers["location"]).params["sort"] == "-priority"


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
    assert len(parse_elements(text, "th")) == text.count(TICKET_TABLE_TAG) * EXPECTED_COLUMNS


def test_register_time_link_text_was_removed():
    assert not hasattr(ui_messages, "REGISTER_TIME_LINK")


def test_incidents_shows_summary_status_and_creation_date_of_each_row(
    new_jira_client: JiraClientFactory, session: Session
):
    create_ana(session)

    text = new_jira_client().get(INCIDENTS_PATH).text

    assert "Summary of OPS-1" in text
    assert "Open" in text
    assert "01-11-2026 10:00" in text
    assert "High" not in text
    assert "02-11-2026 10:00" not in text


INVALID_RANGES = [
    {"date_from": "2026-02-30"},
    {"date_from": "07/12/2026"},
    {"date_to": "hoy"},
    {"date_from": "2026-11-20", "date_to": "2026-11-19"},
    {"date_from": "2024-01-01", "date_to": "2026-11-20"},
    {"include_closed": "x"},
]


def test_incidents_rejects_invalid_dates_without_calling_jira(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = new_jira_client()

    for params in INVALID_RANGES:
        response = client.get(INCIDENTS_PATH, params=params)

        assert response.status_code == BAD_REQUEST_STATUS
        assert "AAAA-MM-DD" in response.text or "Incluir cerrados" in response.text
    assert fake_jira.requests == []


def test_incidents_invalid_dates_with_htmx_answer_200_with_the_alert_inside_the_results(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = new_jira_client().get(
        INCIDENTS_PATH,
        params={"date_from": "2026-11-20", "date_to": "2026-11-19"},
        headers=HTMX_REQUEST,
    )

    results = [
        d
        for d in parse_elements(response.text, "div")
        if d["attrs"].get("id") == "incident-results"
    ]
    assert response.status_code == OK_STATUS
    assert len(results) == 1
    assert 'class="c-alert c-alert--danger"' in response.text
    assert INVALID_FILTER_TEXT in response.text
    assert fake_jira.requests == []


def test_incidents_invalid_dates_are_drawn_back_as_typed_and_escaped(
    new_jira_client: JiraClientFactory,
):
    response = new_jira_client().get(INCIDENTS_PATH, params={"date_from": SCRIPT})

    assert response.status_code == BAD_REQUEST_STATUS
    assert SCRIPT not in response.text
    assert "&#34;&gt;&lt;script&gt;x&lt;/script&gt;" in response.text


def test_incidents_ignores_the_old_filter_parameter(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = new_jira_client().get(INCIDENTS_PATH, params={"filter": "current_month"})

    assert response.status_code == OK_STATUS
    assert "startOfMonth()" not in fake_jira.jqls()[-1]
    assert "statusCategory != Done ORDER BY" in fake_jira.jqls()[-1]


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
    assert UPDATED_WORD not in response.text
    assert STATUS_BAR_CLASS not in response.text


def test_truncated_result_shows_the_cap_warning(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_body = {
        "issues": [],
        "nextPageToken": "same",
    }

    response = new_jira_client().get(INCIDENTS_PATH)

    assert "Se alcanzó el tope de 2000 tickets" in response.text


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


def test_ticket_dates_with_an_unexpected_format_are_shown_as_received(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    create_ana(session)
    fields = fake_jira.search_body["issues"][0]["fields"]
    fields["created"] = "not-a-date"

    response = new_jira_client().get(INCIDENTS_PATH)

    assert response.status_code == OK_STATUS
    assert "not-a-date" in response.text


def test_ticket_without_a_creation_date_shows_an_empty_creation_cell(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    create_ana(session)
    fake_jira.search_body["issues"][0]["fields"]["created"] = None

    response = new_jira_client().get(INCIDENTS_PATH)

    cells = re.findall(r"<td[^>]*>(.*?)</td>", response.text, re.DOTALL)
    assert response.status_code == OK_STATUS
    assert cells[CREATED_COLUMN_INDEX].strip() == routes_incidents.MISSING_VALUE


SCRIPT = '"><script>x</script>'
MONTH_FROM = "2026-11-01"
MONTH_TO = "2026-11-30"
MONTH_PARAMS = {"include_closed": "on", "date_from": MONTH_FROM, "date_to": MONTH_TO}
FILTER_NAMES = ["date_from", "date_to", "include_closed"]
HTMX_REQUEST = {"HX-Request": "true"}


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
    response = new_jira_client().get(INCIDENTS_PATH, params=MONTH_PARAMS)

    form = page_forms(response.text, "get")[0]
    labels = [label for label in parse_elements(response.text, "label") if inside_form(label, form)]
    assert len(labels) == len(FILTER_NAMES)
    assert sorted(has_class(label["attrs"], "c-field") for label in labels) == [False, True, True]
    assert [has_class(label["attrs"], "c-chip") for label in labels].count(True) == 1
    for label in labels:
        assert label["parent"][0] == "div"
        assert has_class(label["parent"][1], "c-row")
        assert has_class(label["parent"][1], "c-row--toolbar")
    controls = {c["attrs"]["name"]: c for c in get_form_controls(response.text)}
    assert sorted(controls) == sorted(FILTER_NAMES)


def date_inputs(html: str) -> dict[str, dict]:
    """Return the date inputs of the filter form by name."""
    form = page_forms(html, "get")[0]
    return {
        item["attrs"]["name"]: item["attrs"]
        for item in parse_elements(html, "input")
        if inside_form(item, form) and item["attrs"].get("type") == "date"
    }


def closed_checkbox(html: str) -> dict:
    """Return the attributes of the include-closed checkbox."""
    form = page_forms(html, "get")[0]
    boxes = [
        item["attrs"]
        for item in parse_elements(html, "input")
        if inside_form(item, form) and item["attrs"].get("type") == "checkbox"
    ]
    assert len(boxes) == 1
    return boxes[0]


def test_incidents_without_parameters_show_the_current_week_and_no_closed(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    html = new_jira_client().get(INCIDENTS_PATH).text

    dates = date_inputs(html)
    assert dates["date_from"]["value"] == WEEK_FROM
    assert dates["date_to"]["value"] == WEEK_TO
    assert "checked" not in closed_checkbox(html)
    assert closed_checkbox(html)["name"] == "include_closed"
    assert closed_checkbox(html)["value"] == "on"
    assert parse_elements(html, "select") == []
    assert "statusCategory != Done ORDER BY" in fake_jira.jqls()[-1]
    assert "resolutiondate" not in fake_jira.jqls()[-1]


def test_incidents_with_closed_included_send_the_combined_jql_and_repeat_the_fields(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    params = {"include_closed": "on", "date_from": "2026-12-01", "date_to": "2026-12-05"}

    html = new_jira_client().get(INCIDENTS_PATH, params=params).text

    assert (
        '(statusCategory != Done OR (resolutiondate >= "2026-12-01" '
        'AND resolutiondate < "2026-12-06"))'
    ) in fake_jira.jqls()[-1]
    assert date_inputs(html)["date_from"]["value"] == "2026-12-01"
    assert date_inputs(html)["date_to"]["value"] == "2026-12-05"
    assert "checked" in closed_checkbox(html)


def test_incidents_dates_without_the_checkbox_do_not_change_the_jql_and_show_the_hint(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = new_jira_client()

    first = client.get(INCIDENTS_PATH)
    second = client.get(INCIDENTS_PATH, params={"date_from": "2026-01-01", "date_to": "2026-01-31"})

    assert len(fake_jira.jqls()) == 1
    assert DATES_HINT in first.text and DATES_HINT in second.text


def test_the_dates_hint_sits_inside_the_filter_form(new_jira_client: JiraClientFactory):
    html = new_jira_client().get(INCIDENTS_PATH).text

    form = page_forms(html, "get")[0]
    hints = [p for p in parse_elements(html, "p") if inside_form(p, form)]
    assert [has_class(p["attrs"], "text-muted") for p in hints] == [True]


def test_incidents_filter_has_no_filter_combo_and_no_old_labels(
    new_jira_client: JiraClientFactory,
):
    html = new_jira_client().get(INCIDENTS_PATH).text

    assert 'name="filter"' not in html
    assert "Mes en curso" not in html
    assert ui_messages.DATE_FROM_LABEL in html
    assert ui_messages.DATE_TO_LABEL in html
    assert ui_messages.INCLUDE_CLOSED_LABEL in html


RESULTS_ID = "incident-results"
RESULTS_SELECTOR = "#incident-results"


def inside_tag(element: dict, tag_name: str) -> bool:
    """Whether ``element`` has an ancestor with the tag ``tag_name``."""
    return any(tag == tag_name for tag, _ in element["ancestors"])


def test_incidents_filter_button_sits_inside_noscript_in_the_actions_of_the_same_row(
    new_jira_client: JiraClientFactory,
):
    response = new_jira_client().get(INCIDENTS_PATH)

    form = page_forms(response.text, "get")[0]
    buttons = [b for b in parse_elements(response.text, "button") if inside_form(b, form)]
    assert len(buttons) == 1
    assert buttons[0]["parent"][0] == "div"
    assert has_class(buttons[0]["parent"][1], "c-actions")
    assert buttons[0]["ancestors"][-2][0] == "noscript"
    assert any(
        tag == "div" and has_class(attrs, "c-row--toolbar")
        for tag, attrs in buttons[0]["ancestors"]
    )


def test_incidents_filter_has_no_visible_filter_button(new_jira_client: JiraClientFactory):
    html = new_jira_client().get(INCIDENTS_PATH, params=MONTH_PARAMS).text

    visible = [
        button
        for button in parse_elements(without_theme_form(html), "button")
        if not inside_tag(button, "noscript")
    ]
    form = page_forms(html, "get")[0]
    assert [b for b in visible if inside_form(b, form)] == []
    assert html.count("Filtrar") == 1


def test_incidents_filter_form_applies_with_htmx_to_the_results_container(
    new_jira_client: JiraClientFactory,
):
    html = new_jira_client().get(INCIDENTS_PATH, params=MONTH_PARAMS).text

    attrs = page_forms(html, "get")[0]["attrs"]
    assert attrs["hx-get"] == INCIDENTS_PATH
    assert attrs["hx-trigger"] == "change"
    assert attrs["hx-push-url"] == "true"
    assert attrs["hx-target"] == RESULTS_SELECTOR
    assert attrs["hx-select"] == RESULTS_SELECTOR
    assert attrs["hx-swap"] == "outerHTML"
    containers = [d for d in parse_elements(html, "div") if d["attrs"].get("id") == RESULTS_ID]
    assert len(containers) == 1


def date_inputs_all(html: str) -> list[dict]:
    """Return every date input of the page."""
    return [item for item in parse_elements(html, "input") if item["attrs"].get("type") == "date"]


def test_incidents_results_container_holds_tabs_and_no_status_bar_but_not_the_selector(
    new_jira_client: JiraClientFactory,
):
    html = new_jira_client().get(INCIDENTS_PATH, params=MONTH_PARAMS).text

    def in_results(element: dict) -> bool:
        return any(attrs.get("id") == RESULTS_ID for _, attrs in element["ancestors"])

    bars = [d for d in parse_elements(html, "div") if has_class(d["attrs"], STATUS_BAR_CLASS)]
    tabs = [f for f in parse_elements(html, "fieldset") if has_class(f["attrs"], "c-tabs")]
    selects = parse_elements(html, "select")
    assert bars == []
    assert len(tabs) == 1 and in_results(tabs[0])
    assert selects == []
    assert not any(in_results(item) for item in date_inputs_all(html))


def test_incidents_results_container_starts_after_the_selector(
    new_jira_client: JiraClientFactory,
):
    html = new_jira_client().get(INCIDENTS_PATH).text

    before, after = html.split(f'id="{RESULTS_ID}"', 1)
    assert 'type="date"' in before
    assert 'type="date"' not in after


def test_incidents_htmx_request_gets_the_same_full_page(new_jira_client: JiraClientFactory):
    client = new_jira_client()

    plain = client.get(INCIDENTS_PATH, params=MONTH_PARAMS)
    htmx = client.get(INCIDENTS_PATH, params=MONTH_PARAMS, headers={"HX-Request": "true"})

    assert htmx.status_code == OK_STATUS
    assert f'id="{RESULTS_ID}"' in htmx.text
    assert "<html" in htmx.text
    assert 'type="date"' in htmx.text
    assert htmx.text == plain.text


def test_ticket_cells_do_not_wrap_except_summary(
    new_jira_client: JiraClientFactory,
):
    response = new_jira_client().get(INCIDENTS_PATH)

    cells = parse_elements(response.text, "td")
    assert cells
    assert len(cells) % EXPECTED_COLUMNS == 0
    for index, cell in enumerate(cells):
        wraps = index % EXPECTED_COLUMNS == SUMMARY_COLUMN
        assert has_class(cell["attrs"], "c-nowrap") is not wraps


def ticket_links(html: str) -> list[dict]:
    return [
        link
        for link in parse_elements(html, "a")
        if "/browse/" in (link["attrs"].get("href") or "")
    ]


def test_ticket_links_open_in_a_new_tab_without_changing_the_href(
    new_jira_client: JiraClientFactory, session: Session
):
    create_ana(session)

    response = new_jira_client().get(INCIDENTS_PATH)

    links = ticket_links(response.text)
    assert len(links) == EXPECTED_TAB_COUNT
    for link, key in zip(links, ("OPS-1", "OPS-2", "OPS-3"), strict=True):
        assert link["attrs"]["href"] == f"{JIRA_URL}/browse/{key}"
        assert link["attrs"].get("target") == "_blank"
        assert link["attrs"].get("rel") == "noopener noreferrer"


def test_ticket_tables_scroll_sideways_and_give_the_summary_a_minimum_width(
    new_jira_client: JiraClientFactory,
):
    response = new_jira_client().get(INCIDENTS_PATH)

    tables = parse_elements(response.text, "table")
    assert tables
    for table in tables:
        assert table["attrs"].get("class") == TABLE_CLASS
        parent_tag, parent_attrs = table["parent"]
        assert parent_tag == "div"
        assert parent_attrs.get("class") == TABLE_WRAP_CLASS
    assert "overflow-auto" not in response.text
    headings = parse_elements(response.text, "th")
    cells = parse_elements(response.text, "td")
    assert len(headings) == EXPECTED_COLUMNS * len(tables)
    for index, heading in enumerate(headings):
        is_summary = index % EXPECTED_COLUMNS == 1
        assert has_class(heading["attrs"], SUMMARY_CLASS) is is_summary
    for index, cell in enumerate(cells):
        is_summary = index % EXPECTED_COLUMNS == 1
        assert has_class(cell["attrs"], SUMMARY_CLASS) is is_summary


def test_incidents_page_has_no_status_bar_nor_updated_text(
    new_jira_client: JiraClientFactory,
):
    html = new_jira_client().get(INCIDENTS_PATH).text

    assert STATUS_BAR_CLASS not in html
    assert UPDATED_WORD not in html


def test_incidents_shows_a_tab_fieldset_with_legend_and_counted_labels(
    new_jira_client: JiraClientFactory, session: Session
):
    create_ana(session)

    html = new_jira_client().get(INCIDENTS_PATH).text

    fieldsets = [e for e in parse_elements(html, "fieldset") if has_class(e["attrs"], "c-tabs")]
    assert len(fieldsets) == 1
    assert f"<legend>{TABS_LEGEND}</legend>" in html
    assert labels_of(html) == ["Ana Gómez (1)", "Sin asignar (1)", "Otros (1)"]


def test_incidents_marks_only_the_first_radio_as_checked(
    new_jira_client: JiraClientFactory, session: Session
):
    create_ana(session)

    radios = radios_of(new_jira_client().get(INCIDENTS_PATH).text)

    assert ["checked" in radio for radio in radios] == [True, False, False]


def test_incidents_radio_ids_and_names_use_only_constants_and_person_ids(
    new_jira_client: JiraClientFactory, session: Session
):
    create_ana(session)
    person_id = catalog.list_people(session)[0].id

    html = new_jira_client().get(INCIDENTS_PATH).text

    radios = radios_of(html)
    assert [radio["id"] for radio in radios] == [
        f"incidents-tab-person-{person_id}",
        "incidents-tab-unassigned",
        "incidents-tab-outside",
    ]
    assert {radio["name"] for radio in radios} == {"incidents-tab"}
    assert all("Ana" not in str(radio) for radio in radios)


def test_incidents_outside_panel_has_an_h2_per_group_and_no_old_heading(
    new_jira_client: JiraClientFactory, session: Session
):
    create_ana(session)

    html = new_jira_client().get(INCIDENTS_PATH).text

    outside = "".join(panels_of(html)[-1:])
    assert "<h3>Zoe</h3>" in outside
    assert TICKET_TABLE_TAG in outside
    assert '<div class="c-ticket-group">' in outside
    for panel in panels_of(html):
        assert "<h2" not in panel
    assert OUTSIDE_HEADING not in html


def test_incidents_without_outside_tickets_has_no_outside_tab_and_empty_unassigned(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    create_ana(session)
    fake_jira.search_body = {"issues": [issue_json("OPS-1")]}

    html = new_jira_client().get(INCIDENTS_PATH).text

    assert labels_of(html) == ["Ana Gómez (1)", "Sin asignar (0)"]
    assert "Sin tickets." in "".join(panels_of(html)[-1:])


def test_incidents_active_person_without_tickets_has_a_zero_tab(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    create_ana(session)
    fake_jira.search_body = {"issues": [issue_json("OPS-2", account_id=None)]}

    html = new_jira_client().get(INCIDENTS_PATH).text

    assert labels_of(html)[:1] == ["Ana Gómez (0)"]
    assert "Sin tickets." in "".join(panels_of(html)[:1])


def test_incidents_inactive_person_has_no_tab_and_its_tickets_go_to_outside(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    person = catalog.create_person(session, "Viejo Pérez Soto Díaz")
    set_account(session, person.id, INACTIVE_ACCOUNT)
    catalog.deactivate_person(session, person.id)
    fake_jira.search_body = {
        "issues": [issue_json("OPS-9", INACTIVE_ACCOUNT, "Viejo Pérez Soto Díaz")]
    }

    html = new_jira_client().get(INCIDENTS_PATH).text

    assert labels_of(html) == ["Sin asignar (0)", "Otros (1)"]
    outside = panels_of(html)[-1]
    assert "<h3>Viejo Pérez Soto Díaz</h3>" in outside
    assert "OPS-9" in outside


def test_incidents_inactive_person_without_tickets_has_no_tab_and_no_outside_tab(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    person = catalog.create_person(session, "Viejo")
    set_account(session, person.id, INACTIVE_ACCOUNT)
    catalog.deactivate_person(session, person.id)
    fake_jira.search_body = {"issues": []}

    html = new_jira_client().get(INCIDENTS_PATH).text

    assert labels_of(html) == ["Sin asignar (0)"]


def test_incidents_tabs_follow_the_name_order_ignoring_case(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    create_ana(session)
    other = catalog.create_person(session, "alberto")
    set_account(session, other.id, "acc-alberto")
    fake_jira.search_body = {"issues": [issue_json("OPS-1"), issue_json("OPS-4", "acc-alberto")]}

    labels = labels_of(new_jira_client().get(INCIDENTS_PATH).text)

    assert labels[:2] == ["alberto (1)", "Ana Gómez (1)"]


def test_incidents_tab_label_escapes_the_person_name(
    new_jira_client: JiraClientFactory, session: Session
):
    person = catalog.create_person(session, "<script>x</script>")
    set_account(session, person.id, ANA_ACCOUNT)

    html = new_jira_client().get(INCIDENTS_PATH).text

    assert labels_of(html)[:1] == ["&lt;script&gt;x&lt;/script&gt; (1)"]
    assert "<script>x" not in html


def test_incidents_stale_snapshot_keeps_the_warning_and_the_tabs(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    create_ana(session)
    new_jira_client(now=NOW).get(INCIDENTS_PATH)
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    html = new_jira_client(now=LATER).get(INCIDENTS_PATH).text

    assert STALE_TEXT in html
    assert len(labels_of(html)) == EXPECTED_TAB_COUNT


def test_incidents_without_data_draw_no_tabs(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_status = 401
    fake_jira.search_body = {}

    assert "c-tabs" not in new_jira_client().get(INCIDENTS_PATH).text
    assert "c-tabs" not in new_jira_client(configured=False).get(INCIDENTS_PATH).text


def test_tab_label_writes_name_and_count_for_each_kind():
    person = make_tab(IncidentTabKind.PERSON, "Ana Gómez", 2)
    unassigned = make_tab(IncidentTabKind.UNASSIGNED, "", 0)
    outside = make_tab(IncidentTabKind.OUTSIDE, "", 3)

    assert routes_incidents.tab_label(person) == "Ana Gómez (2)"
    assert routes_incidents.tab_label(unassigned) == "Sin asignar (0)"
    assert routes_incidents.tab_label(outside) == "Otros (3)"


def test_outside_heading_text_was_removed():
    assert not hasattr(ui_messages, "OUTSIDE_HEADING")


def test_incidents_person_tab_label_uses_the_short_name(
    new_jira_client: JiraClientFactory, session: Session
):
    person = catalog.create_person(session, "Fernando Andrés  Valenzuela Soto")
    set_account(session, person.id, ANA_ACCOUNT)

    html = new_jira_client().get(INCIDENTS_PATH).text

    assert labels_of(html)[:1] == ["Fernando Valenzuela (1)"]
    assert "Fernando Andrés" not in html.split('class="c-tabs__panel"')[0]


def test_tab_label_shortens_only_person_names():
    person = make_tab(IncidentTabKind.PERSON, "Fernando Andrés Valenzuela Soto", 2)

    assert routes_incidents.tab_label(person) == "Fernando Valenzuela (2)"


def test_each_closed_range_has_its_own_cache_entry(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = new_jira_client()

    client.get(INCIDENTS_PATH, params=MONTH_PARAMS)
    client.get(INCIDENTS_PATH, params=MONTH_PARAMS)
    assert len(fake_jira.jqls()) == 1
    client.get(INCIDENTS_PATH, params={**MONTH_PARAMS, "date_to": "2026-12-31"})

    assert len(fake_jira.jqls()) == 2


def test_incidents_without_filter_still_uses_open(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    new_jira_client().get(INCIDENTS_PATH)

    assert "statusCategory != Done" in fake_jira.jqls()[-1]


KEY_HEADING = "Clave"
SUMMARY_HEADING = "Resumen"
STATE_HEADING = "Estado"
CREATED_HEADING = "Creación"
PRIORITY_HEADING = "Prioridad"
UPDATED_HEADING = "Actualización"
ORIGIN_STATUS_HEADING = "Estado origen"
ORIGIN_STATUS_PATTERN = re.compile(
    r'<td[^>]*class="[^"]*\bc-origin-status-cell\b[^"]*"[^>]*>(.*?)</td>', re.DOTALL
)
COMMENT_HEADING = "Comentario"
ACTIONS_HEADING = "Acciones"
ORIGIN_HEADING = "Origen"
LINKED_HEADING = "Enlazados"
EMPTY_CELL = "—"
SCRIPT_PAYLOAD = "<script>alert(7)</script>"
ESCAPED_SCRIPT_PAYLOAD = "&lt;script&gt;alert(7)&lt;/script&gt;"
TABLE_PATTERN = re.compile(r"<table class=\"c-table\">.*?</table>", re.DOTALL)
ROW_PATTERN = re.compile(r"<tr>(.*?)</tr>", re.DOTALL)
DETAILS_PATTERN = re.compile(r"<details.*?</details>", re.DOTALL)
LIST_ITEM_PATTERN = re.compile(r"<li[^>]*>(.*?)</li>", re.DOTALL)
COUNT_FILTER_PATTERN = re.compile(r"\|\s*(?:length|count)\b|\blen\(")


ORIGIN_CELL_PATTERN = re.compile(
    r'<td[^>]*class="[^"]*\bc-origin-cell\b[^"]*"[^>]*>(.*?)</td>', re.DOTALL
)


def make_link(state: LinkState, status: str = "Open") -> IncidentLink:
    return IncidentLink(
        relation="blocks",
        issue_key="LLT-2",
        summary="s",
        status=status,
        done=state is not LinkState.OTHER,
        url=f"{JIRA_URL}/browse/LLT-2",
        state=state,
    )


def link_json(
    issue_key: str,
    category: str = "indeterminate",
    relation: str = "blocks",
    summary: str | None = None,
    status: str = "Some state",
    type_name: str = "Relates",
    side: str = "outwardIssue",
) -> dict:
    return {
        "type": {"name": type_name, "inward": "is blocked by", "outward": relation},
        side: {
            "key": issue_key,
            "fields": {
                "summary": summary or f"Summary of {issue_key}",
                "status": {"name": status, "statusCategory": {"key": category}},
            },
        },
    }


def serve_links(fake_jira: FakeJira, links: list[dict] | None) -> None:
    fake_jira.search_body = {"issues": [issue_json("OPS-1", links=links)]}


def row_cells(html: str) -> list[list[str]]:
    """Return the inner HTML of the cells of every ticket row, in document order."""
    rows = [
        CELL_PATTERN.findall(match.group(1))
        for table in TABLE_PATTERN.findall(html)
        for match in ROW_PATTERN.finditer(table)
    ]
    return [cells for cells in rows if cells]


def linked_cells(html: str) -> list[str]:
    """Return the inner HTML of the Enlazados cell of each ticket row."""
    return [cells[LINKED_COLUMN] for cells in row_cells(html)]


def test_incidents_headers_follow_the_final_order_with_acciones_last(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    create_ana(session)
    fake_jira.search_body = {
        "issues": [
            issue_json("OPS-1"),
            issue_json("OPS-2", account_id=None),
            issue_json("OPS-3", "acc-out", "Out"),
        ]
    }

    html = new_jira_client().get(INCIDENTS_PATH).text

    tables = TABLE_PATTERN.findall(html)
    assert len(tables) == EXPECTED_TAB_COUNT
    for table in tables:
        headings = [
            re.sub(r"<[^>]+>", "", match).strip()
            for match in re.findall(r"<th[^>]*>(.*?)</th>", table, re.DOTALL)
        ]
        assert headings == [
            KEY_HEADING,
            SUMMARY_HEADING,
            STATE_HEADING,
            CREATED_HEADING,
            ORIGIN_HEADING,
            ORIGIN_STATUS_HEADING,
            LINKED_HEADING,
            COMMENT_HEADING,
            ACTIONS_HEADING,
        ]


def linked_ticket_html(new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session):
    create_ana(session)
    serve_links(
        fake_jira,
        [
            link_json("DONE-1", "done", "relates to", "Closed one", "Closed"),
            link_json("OPS-10", "new", "blocks", "First open", "To Do"),
            link_json("OPS-11", "indeterminate", "is blocked by", "Second open", "In Progress"),
        ],
    )
    return new_jira_client().get(INCIDENTS_PATH).text


def linked_badges(html: str) -> list[dict]:
    return [
        element for element in parse_elements(html, "a") if has_class(element["attrs"], "c-badge")
    ]


def test_each_link_opens_jira_in_another_tab_safely(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    html = linked_ticket_html(new_jira_client, fake_jira, session)

    anchors = linked_badges(html)
    assert [a["attrs"]["href"] for a in anchors] == [
        f"{JIRA_URL}/browse/{key}" for key in ("OPS-10", "OPS-11", "DONE-1")
    ]
    for anchor in anchors:
        assert anchor["attrs"].get("target") == "_blank"
        assert anchor["attrs"].get("rel") == "noopener noreferrer"


def test_a_ticket_without_links_shows_a_dash_and_no_details(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    create_ana(session)
    serve_links(fake_jira, None)

    html = new_jira_client().get(INCIDENTS_PATH).text

    cells = linked_cells(html)
    assert cells
    assert all(cell.strip() == EMPTY_CELL for cell in cells)
    assert not parse_elements(html, "details")
    assert not linked_badges(html)


def test_tables_have_htmx_only_on_sortable_headers_and_action_links(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    html = linked_ticket_html(new_jira_client, fake_jira, session)

    tables = TABLE_PATTERN.findall(html)
    assert tables
    assert linked_badges(html)
    for table in tables:
        assert "onclick" not in table
        assert "<script" not in table
        parser = ElementTree()
        parser.feed(table)
        carriers = [e for e in parser.elements if any(k.startswith("hx-") for k in e["attrs"])]
        assert carriers
        assert all(
            e["tag"] == "a"
            and (has_class(e["attrs"], "c-btn") or any(tag == "th" for tag, _ in e["ancestors"]))
            for e in carriers
        )


def test_the_template_does_not_count_nor_use_safe():
    template = (
        Path(__file__).parents[2] / "src/radar_equipo/web/templates/incidents.html"
    ).read_text()

    assert "|safe" not in template
    assert "linked_total" not in template
    assert not COUNT_FILTER_PATTERN.search(template)


def test_a_stale_snapshot_without_links_shows_dashes_and_the_warning(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    create_ana(session)
    assert new_jira_client(now=NOW).get(INCIDENTS_PATH).status_code == OK_STATUS
    for snapshot in session.query(JiraSnapshot):
        payload = json.loads(snapshot.issues_json or "")
        payload.pop("version", None)
        snapshot.issues_json = json.dumps(payload)
    session.commit()
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    html = new_jira_client(now=LATER).get(INCIDENTS_PATH).text

    assert STALE_TEXT in html
    cells = linked_cells(html)
    assert cells
    assert all(cell.strip() == EMPTY_CELL for cell in cells)


LINK_TOP_TOLERANCE = 1
DONE_BADGE_CLASS = "c-badge--success"
REJECTED_BADGE_CLASS = "c-badge--danger"
OTHER_BADGE_CLASS = "c-badge--info"
BADGE_CLASSES = (DONE_BADGE_CLASS, REJECTED_BADGE_CLASS, OTHER_BADGE_CLASS)
REJECTED_STATUS = "Rechazado"
ESCAPED_BOLD_STATUS = "&lt;b&gt;x&lt;/b&gt;"
RAW_BOLD_STATUS = "<b>x</b>"
OTHER_STATE_TEXT = "Otro estado"
REMOVED_LINK_NAMES = ("links_summary", "SINGLE_OPEN_LINK")
REMOVED_LINK_TEXTS = ("LINKS_SUMMARY_TEXT", "OPEN_LINK_WORD", "OPEN_LINKS_WORD")
TEMPLATE_STATE_WORDS = ("link.status", "link.done", "link.state ==", "rechaz")


def linked_badges_of(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session, links: list[dict]
) -> list[dict]:
    create_ana(session)
    serve_links(fake_jira, links)
    return linked_badges(new_jira_client().get(INCIDENTS_PATH).text)


def test_a_done_link_is_a_green_badge_with_only_the_key_and_a_safe_link(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    links = [link_json("LLT-2", "done", status="Finalizado")]
    html = serve_origin_page(new_jira_client, fake_jira, session, links)

    badges = linked_badges(html)

    assert len(badges) == 1
    attrs = badges[0]["attrs"]
    assert has_class(attrs, DONE_BADGE_CLASS)
    assert attrs["href"] == f"{JIRA_URL}/browse/LLT-2"
    assert attrs["target"] == "_blank"
    assert attrs["rel"] == "noopener noreferrer"
    assert re.search(r"<a [^>]*c-badge[^>]*>\s*LLT-2\s*</a>", html)


def test_a_rejected_link_in_the_done_category_is_a_red_badge(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    links = [link_json("LLT-2", "done", status=REJECTED_STATUS)]

    badges = linked_badges_of(new_jira_client, fake_jira, session, links)

    assert has_class(badges[0]["attrs"], REJECTED_BADGE_CLASS)
    assert not has_class(badges[0]["attrs"], DONE_BADGE_CLASS)


def test_an_in_progress_link_is_a_blue_badge(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    links = [link_json("LLT-2", "indeterminate", status="En curso")]

    badges = linked_badges_of(new_jira_client, fake_jira, session, links)

    assert has_class(badges[0]["attrs"], OTHER_BADGE_CLASS)


def test_each_badge_has_the_jira_status_as_title_and_in_the_aria_label(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    links = [link_json("LLT-2", "done", status="Finalizado")]

    badges = linked_badges_of(new_jira_client, fake_jira, session, links)

    assert badges[0]["attrs"]["title"] == "Finalizado"
    assert badges[0]["attrs"]["aria-label"] == "LLT-2, estado Finalizado"


def test_a_link_without_status_names_its_state_in_title_and_aria_label(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    links = [link_json("LLT-2", "indeterminate", status="")]

    badges = linked_badges_of(new_jira_client, fake_jira, session, links)

    assert has_class(badges[0]["attrs"], OTHER_BADGE_CLASS)
    assert badges[0]["attrs"]["title"] == OTHER_STATE_TEXT
    assert badges[0]["attrs"]["aria-label"] == f"LLT-2, estado {OTHER_STATE_TEXT}"


def test_three_links_are_three_badges_in_one_plain_nowrap_cell_with_open_ones_first(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    html = linked_ticket_html(new_jira_client, fake_jira, session)

    badges = linked_badges(html)
    assert [a["attrs"]["href"].rsplit("/", 1)[1] for a in badges] == ["OPS-10", "OPS-11", "DONE-1"]
    cell = linked_cells(html)[0]
    for tag in ("details", "summary", "<ul", "<li", "blocks", "relates to", "First open"):
        assert tag not in cell
    assert badges[0]["parent"] == ("td", {"class": "c-nowrap"})


def test_an_escaped_status_stays_escaped_in_title_and_aria_label(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    links = [link_json("LLT-2", status=RAW_BOLD_STATUS)]
    create_ana(session)
    serve_links(fake_jira, links)

    html = new_jira_client().get(INCIDENTS_PATH).text

    assert RAW_BOLD_STATUS not in html
    assert f'title="{ESCAPED_BOLD_STATUS}"' in html
    assert f'aria-label="LLT-2, estado {ESCAPED_BOLD_STATUS}"' in html


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        (LinkState.DONE, DONE_BADGE_CLASS),
        (LinkState.REJECTED, REJECTED_BADGE_CLASS),
        (LinkState.OTHER, OTHER_BADGE_CLASS),
    ],
)
def test_link_badge_class_maps_each_state_to_its_color(state: LinkState, expected: str):
    assert routes_incidents.link_badge_class(make_link(state)) == expected


def test_the_badge_and_text_maps_have_one_entry_per_state():
    assert set(routes_incidents.LINK_BADGE_CLASSES) == set(LinkState)
    assert set(routes_incidents.LINK_STATE_TEXTS) == set(LinkState)
    assert routes_incidents.LINK_STATE_TEXTS == {
        LinkState.DONE: "Finalizado",
        LinkState.REJECTED: "Rechazado",
        LinkState.OTHER: OTHER_STATE_TEXT,
    }


@pytest.mark.parametrize("blank", ["", "   "])
def test_link_status_text_prefers_the_jira_status_and_falls_back_to_the_state_text(blank: str):
    assert routes_incidents.link_status_text(make_link(LinkState.DONE, "Closed")) == "Closed"
    assert routes_incidents.link_status_text(make_link(LinkState.REJECTED, blank)) == "Rechazado"


def test_link_aria_label_joins_the_key_and_the_status_text():
    link = make_link(LinkState.OTHER, "")

    assert routes_incidents.link_aria_label(link) == f"LLT-2, estado {OTHER_STATE_TEXT}"


def test_the_template_compares_no_states_nor_names():
    template = TEMPLATE_PATH.read_text().casefold()

    for word in TEMPLATE_STATE_WORDS:
        assert word.casefold() not in template
    assert "link_badge_class" in template


def test_the_links_summary_names_were_removed():
    for name in REMOVED_LINK_NAMES:
        assert not hasattr(routes_incidents, name)
    for name in REMOVED_LINK_TEXTS:
        assert not hasattr(ui_messages, name)
    assert ui_messages.LINKED_ISSUE_LABEL == "{key}, estado {status}"


LAST_BADGE = '<strong class="c-badge">Último</strong>'
UNKNOWN_COMMENT_TEXT = "Sin datos"
UNKNOWN_AUTHOR_TEXT = "Autor desconocido"
COMMENT_DATE_TEXT = "19-11-2026"
TAG_PATTERN = re.compile(r"<[^>]+>")
OFFSET_COMMENT_DATE = "2026-11-19T10:21:54.473-0500"
CELL_PATTERN = re.compile(r"<td[^>]*>(.*?)</td>", re.DOTALL)
TEMPLATE_PATH = Path(__file__).parents[2] / "src/radar_equipo/web/templates/incidents.html"
JIRA_ISSUES_COMPONENT_PATH = TEMPLATE_PATH.parent / "components/jira_issues.html"


def comment_json(
    account_id: str | None,
    name: str | None = None,
    total: int | None = None,
    account_type: str = "atlassian",
    text: str | None = None,
) -> dict:
    author: dict = {"accountType": account_type}
    if account_id is not None:
        author["accountId"] = account_id
    if name is not None:
        author["displayName"] = name
    comment: dict = {"author": author, "created": OFFSET_COMMENT_DATE}
    if text is not None:
        comment["body"] = {
            "type": "doc",
            "version": 1,
            "content": [{"type": "paragraph", "content": [{"type": "text", "text": text}]}],
        }
    return {
        "comments": [comment],
        "total": 1 if total is None else total,
        "startAt": 0,
        "maxResults": 20,
    }


def serve_comment(fake_jira: FakeJira, comment: dict | None) -> None:
    fake_jira.search_body = {"issues": [issue_json("OPS-1", comment=comment)]}


def comment_cells(html: str) -> list[str]:
    """Return the inner HTML of the Comentario cell of every row."""
    return [cells[COMMENT_COLUMN] for cells in row_cells(html)]


def comment_cell_of_ticket(new_jira_client: JiraClientFactory, session: Session) -> str:
    create_ana(session)
    cells = comment_cells(new_jira_client().get(INCIDENTS_PATH).text)
    assert len(cells) == 1
    return cells[0]


def plain(cell: str) -> str:
    """Return the text of a cell without tags and with single spaces."""
    return " ".join(TAG_PATTERN.sub(" ", cell).split())


def test_a_comment_from_another_person_shows_only_the_last_badge_and_the_author(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    serve_comment(fake_jira, comment_json("acc-zoe", "Zoe", text="Please restart"))

    cell = comment_cell_of_ticket(new_jira_client, session)

    assert LAST_BADGE in cell
    assert plain(cell) == "Último Zoe"
    assert COMMENT_DATE_TEXT not in cell
    assert "Please restart" not in cell
    assert "<p" not in cell
    assert "<details" not in cell


def test_my_own_last_comment_shows_only_the_author_without_the_badge(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    serve_comment(fake_jira, comment_json(LEAD_ACCOUNT, "Lead"))

    cell = comment_cell_of_ticket(new_jira_client, session)

    assert plain(cell) == "Lead"
    assert "<strong" not in cell
    assert "c-badge" not in cell


def test_a_ticket_without_comments_shows_a_dash(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    serve_comment(fake_jira, None)

    cell = comment_cell_of_ticket(new_jira_client, session)

    assert cell.strip() == EMPTY_CELL


def test_only_app_comments_show_a_dash(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    serve_comment(fake_jira, comment_json("acc-bot", "Bot", account_type="app"))

    cell = comment_cell_of_ticket(new_jira_client, session)

    assert cell.strip() == EMPTY_CELL


def test_cut_comments_show_unknown_data_and_no_badge(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    serve_comment(fake_jira, comment_json("acc-zoe", "Zoe", total=25))

    cell = comment_cell_of_ticket(new_jira_client, session)

    assert cell.strip() == UNKNOWN_COMMENT_TEXT


def test_a_comment_without_author_name_says_the_author_is_unknown(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    serve_comment(fake_jira, comment_json("acc-zoe"))

    cell = comment_cell_of_ticket(new_jira_client, session)

    assert plain(cell) == f"Último {UNKNOWN_AUTHOR_TEXT}"


def test_the_comment_author_is_escaped(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    serve_comment(fake_jira, comment_json("acc-zoe", SCRIPT_PAYLOAD))

    html = new_jira_client().get(INCIDENTS_PATH).text

    assert SCRIPT_PAYLOAD not in html
    assert ESCAPED_SCRIPT_PAYLOAD in html


def test_a_stale_snapshot_without_viewer_shows_the_author_but_no_badge(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    create_ana(session)
    serve_comment(fake_jira, comment_json("acc-zoe", "Zoe"))
    assert new_jira_client(now=NOW).get(INCIDENTS_PATH).status_code == OK_STATUS
    for snapshot in session.query(JiraSnapshot):
        payload = json.loads(snapshot.issues_json or "")
        payload.pop("viewer_account_id", None)
        snapshot.issues_json = json.dumps(payload)
    session.commit()
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    html = new_jira_client(now=LATER).get(INCIDENTS_PATH).text

    assert STALE_TEXT in html
    cells = comment_cells(html)
    assert len(cells) == 1
    assert plain(cells[0]) == "Zoe"
    assert "<strong" not in cells[0]


def test_the_template_takes_the_badge_from_the_domain_flag_and_compares_no_accounts():
    template = TEMPLATE_PATH.read_text() + JIRA_ISSUES_COMPONENT_PATH.read_text()

    assert "comment_unseen" in template
    assert "author_account_id" not in template
    assert "viewer" not in template
    assert "|safe" not in template


LONG_COMMENT_WORDS_COUNT = 80
REMOVED_COMMENT_NAMES = (
    "comment_text",
    "comment_excerpt",
    "CommentExcerpt",
    "COMMENT_EXCERPT_LENGTH",
    "ELLIPSIS",
    "LastComment",
    "WORD_SEPARATOR",
)
REMOVED_COMMENT_TEXTS = ("NEW_COMMENT_BADGE", "COMMENT_CELL_TEXT", "COMMENT_FULL_SUMMARY")


def test_a_long_comment_text_does_not_reach_the_page(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    full = " ".join(f"word{index}" for index in range(LONG_COMMENT_WORDS_COUNT))
    serve_comment(fake_jira, comment_json("acc-zoe", "Zoe", text=full))
    create_ana(session)

    html = new_jira_client().get(INCIDENTS_PATH).text

    assert "word0" not in html
    assert "…" not in html


def test_the_comment_cell_is_a_plain_nowrap_cell(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    serve_comment(fake_jira, comment_json("acc-zoe", "Zoe"))
    create_ana(session)

    html = new_jira_client().get(INCIDENTS_PATH).text

    cells = parse_elements(html, "td")
    assert len(cells) == EXPECTED_COLUMNS
    assert cells[COMMENT_COLUMN]["attrs"] == {"class": "c-nowrap"}
    assert plain(comment_cells(html)[0]) == "Último Zoe"


def test_the_page_has_no_new_nor_see_full_texts(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    serve_comment(fake_jira, comment_json("acc-zoe", "Zoe", text="x " * 200))
    create_ana(session)

    html = new_jira_client().get(INCIDENTS_PATH).text

    assert "Nuevo" not in html
    assert "Ver completo" not in html


def test_the_comment_texts_were_renamed_and_the_excerpt_names_removed():
    assert ui_messages.LAST_COMMENT_BADGE == "Último"
    assert ui_messages.COMMENT_HEADING == COMMENT_HEADING
    for name in REMOVED_COMMENT_TEXTS:
        assert not hasattr(ui_messages, name)
    for name in REMOVED_COMMENT_NAMES:
        assert not hasattr(routes_incidents, name)
    assert routes_incidents.format_ticket_date("2026-11-19T10:21:54.473-0500") == "19-11-2026 12:21"


ORIGIN_KEY = "COP-48087"
ORIGIN_STATUS = "Rechazado"
SECOND_ORIGIN_KEY = "COP-48088"


def origin_link(
    issue_key: str = ORIGIN_KEY, status: str = ORIGIN_STATUS, side: str = "outwardIssue"
) -> dict:
    return link_json(issue_key, status=status, type_name="Blocks", side=side)


def serve_origin_page(
    new_jira_client: JiraClientFactory,
    fake_jira: FakeJira,
    session: Session,
    links: list[dict] | None,
) -> str:
    create_ana(session)
    serve_links(fake_jira, links)
    return new_jira_client().get(INCIDENTS_PATH).text


def origin_cell(html: str) -> str:
    cells = ORIGIN_CELL_PATTERN.findall(html)
    assert len(cells) == 1
    return cells[0]


def origin_status_cell(html: str) -> str:
    cells = ORIGIN_STATUS_PATTERN.findall(html)
    assert len(cells) == 1
    return cells[0]


def test_the_origin_columns_and_linked_issues_go_right_before_the_last_comment(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    html = serve_origin_page(new_jira_client, fake_jira, session, [origin_link()])

    headings = [h["attrs"] for h in parse_elements(html, "th")]
    assert len(headings) == EXPECTED_COLUMNS
    text = re.findall(r"<th[^>]*>(.*?)</th>", html, re.DOTALL)
    assert text[ORIGIN_COLUMN : LINKED_COLUMN + 1] == [
        ORIGIN_HEADING,
        ORIGIN_STATUS_HEADING,
        LINKED_HEADING,
    ]
    assert text[COMMENT_COLUMN] == COMMENT_HEADING
    assert text[-1] == ACTIONS_HEADING
    assert len(ORIGIN_CELL_PATTERN.findall(html)) == 1
    row = re.search(r"<tr>\s*<td.*?</tr>", html, re.DOTALL)
    assert row
    cells = CELL_PATTERN.findall(row.group(0))
    assert len(cells) == EXPECTED_COLUMNS
    assert ORIGIN_KEY in cells[ORIGIN_COLUMN]
    assert ORIGIN_STATUS in cells[ORIGIN_STATUS_COLUMN]
    assert cells[LINKED_COLUMN].strip() == EMPTY_CELL


def test_an_origin_shows_its_key_as_a_safe_link_and_its_status(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    html = serve_origin_page(new_jira_client, fake_jira, session, [origin_link()])

    cell = origin_cell(html)
    anchors = parse_elements(cell, "a")
    assert len(anchors) == 1
    assert anchors[0]["attrs"]["href"] == f"{JIRA_URL}/browse/{ORIGIN_KEY}"
    assert anchors[0]["attrs"]["target"] == "_blank"
    assert anchors[0]["attrs"]["rel"] == "noopener noreferrer"
    assert " ".join(re.sub(r"<[^>]+>", "", cell).split()) == ORIGIN_KEY
    assert "<details" not in cell
    status_cell = origin_status_cell(html)
    assert " ".join(re.sub(r"<[^>]+>", "", status_cell).split()) == ORIGIN_STATUS
    assert not parse_elements(status_cell, "a")


def test_several_origins_go_one_per_line(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    links = [origin_link(), origin_link(SECOND_ORIGIN_KEY, "Abierto")]
    html = serve_origin_page(new_jira_client, fake_jira, session, links)

    items = LIST_ITEM_PATTERN.findall(origin_cell(html))
    status_items = LIST_ITEM_PATTERN.findall(origin_status_cell(html))
    assert len(items) == 2
    assert len(status_items) == 2
    assert ORIGIN_KEY in items[0]
    assert SECOND_ORIGIN_KEY in items[1]
    assert [item.strip() for item in status_items] == [ORIGIN_STATUS, "Abierto"]


def test_a_ticket_without_origin_shows_a_dash(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    html = serve_origin_page(new_jira_client, fake_jira, session, [link_json("OPS-10")])

    assert origin_cell(html).strip() == EMPTY_CELL
    assert origin_status_cell(html).strip() == EMPTY_CELL


def test_a_blocks_inward_link_stays_in_linked_issues_not_in_origin(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    html = serve_origin_page(
        new_jira_client, fake_jira, session, [origin_link("OPS-10", side="inwardIssue")]
    )

    assert origin_cell(html).strip() == EMPTY_CELL
    assert origin_status_cell(html).strip() == EMPTY_CELL
    assert "OPS-10" in linked_cells(html)[0]


def test_linked_issues_leave_out_the_origin(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    links = [origin_link(), link_json("OPS-10", "new")]
    html = serve_origin_page(new_jira_client, fake_jira, session, links)

    linked = linked_cells(html)[0]
    assert ORIGIN_KEY not in linked
    assert "OPS-10" in linked
    assert [a["attrs"]["href"] for a in linked_badges(html)] == [f"{JIRA_URL}/browse/OPS-10"]
    assert ORIGIN_KEY in origin_cell(html)


def test_a_ticket_with_only_an_origin_shows_a_dash_in_linked_issues(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    html = serve_origin_page(new_jira_client, fake_jira, session, [origin_link()])

    assert linked_cells(html)[0].strip() == EMPTY_CELL
    assert not linked_badges(html)


def test_origin_key_and_status_are_escaped(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    links = [origin_link(SCRIPT_PAYLOAD, SCRIPT_PAYLOAD)]
    html = serve_origin_page(new_jira_client, fake_jira, session, links)

    assert SCRIPT_PAYLOAD not in html
    assert ESCAPED_SCRIPT_PAYLOAD in origin_cell(html)
    assert ESCAPED_SCRIPT_PAYLOAD in origin_status_cell(html)


def test_an_origin_without_status_shows_a_dash_and_keeps_both_lists_aligned(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    links = [origin_link(), origin_link(SECOND_ORIGIN_KEY, "")]
    html = serve_origin_page(new_jira_client, fake_jira, session, links)

    items = LIST_ITEM_PATTERN.findall(origin_cell(html))
    status_items = LIST_ITEM_PATTERN.findall(origin_status_cell(html))
    assert len(items) == len(status_items) == 2
    assert SECOND_ORIGIN_KEY in items[1]
    assert status_items[0].strip() == ORIGIN_STATUS
    assert status_items[1].strip() == EMPTY_CELL


def test_origin_status_cell_is_nowrap_and_marked_with_its_class(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    html = serve_origin_page(new_jira_client, fake_jira, session, [origin_link()])

    cells = parse_elements(html, "td")
    status_cell = cells[ORIGIN_STATUS_COLUMN]
    assert status_cell["attrs"]["class"] == "c-nowrap c-origin-status-cell"


def test_a_ticket_without_origins_has_no_origin_list_in_either_cell(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    html = serve_origin_page(new_jira_client, fake_jira, session, [link_json("OPS-10")])

    assert "c-origin-list" not in origin_cell(html)
    assert "c-origin-list" not in origin_status_cell(html)


def test_the_page_has_no_priority_nor_update_columns(
    new_jira_client: JiraClientFactory, session: Session
):
    create_ana(session)

    html = new_jira_client().get(INCIDENTS_PATH).text

    headings = re.findall(r"<th[^>]*>(.*?)</th>", html, re.DOTALL)
    assert PRIORITY_HEADING not in headings
    assert UPDATED_HEADING not in headings
    assert PRIORITY_HEADING not in html
    assert "High" not in html


def test_ui_messages_have_the_origin_status_heading_and_lost_the_removed_texts():
    assert ui_messages.ORIGIN_STATUS_HEADING == ORIGIN_STATUS_HEADING
    for name in ("UPDATED_HEADING", "ORIGIN_TEXT_SEPARATOR"):
        assert not hasattr(ui_messages, name)


def test_the_origin_cell_has_no_handlers_and_the_template_filters_nothing():
    template = TEMPLATE_PATH.read_text()

    assert "|safe" not in template
    assert "onclick" not in template
    assert "origins" in template
    assert "selectattr" not in template
    assert "rejectattr" not in template


FILTERS_HEADING_ID = "incidents-filters-heading"
TICKETS_HEADING_ID = "incidents-tickets-heading"
FILTERS_HEADING_TEXT = "Filtros"
TICKETS_HEADING_TEXT = "Tickets de Jira"
NO_TICKETS_TEXT = "Sin tickets."
LONG_COMMENT_WORDS = 200
ALERT_CLASS = "c-alert"


def page_sections(html: str) -> list[dict]:
    """Return the ``section`` elements of the page body."""
    return parse_elements(without_theme_form(html), "section")


def alerts_of(html: str) -> list[dict]:
    """Return the ``p`` elements that use the alert component."""
    return [p for p in parse_elements(html, "p") if has_class(p["attrs"], ALERT_CLASS)]


def test_incidents_page_has_the_title_before_a_stack_of_one_card(
    new_jira_client: JiraClientFactory,
):
    html = new_jira_client().get(INCIDENTS_PATH).text

    stacks = [d for d in parse_elements(html, "div") if has_class(d["attrs"], "c-card-stack")]
    assert len(stacks) == 1
    sections = page_sections(html)
    assert len(sections) == 1
    assert sections[0]["parent"] == ("div", stacks[0]["attrs"])
    assert sections[0]["attrs"]["class"] == "c-card"
    assert html.index("<h1>") < html.index('class="c-card-stack"')
    assert FILTERS_HEADING_ID not in html
    assert f"<h2>{FILTERS_HEADING_TEXT}</h2>" not in html


def test_the_card_header_holds_the_filter_form_after_the_tickets_heading(
    new_jira_client: JiraClientFactory,
):
    html = new_jira_client().get(INCIDENTS_PATH).text

    section = page_sections(html)[0]
    assert section["attrs"]["aria-labelledby"] == TICKETS_HEADING_ID
    form = page_forms(html, "get")[0]
    headers = [d for d in parse_elements(html, "div") if has_class(d["attrs"], "c-card-header")]
    assert len(headers) == 1
    assert any(attrs == headers[0]["attrs"] for _, attrs in form["ancestors"])
    assert sorted(date_inputs(html)) == ["date_from", "date_to"]
    assert html.index(f'id="{TICKETS_HEADING_ID}"') < html.index('<form method="get"')
    assert html.index('<form method="get"') < html.index(f'id="{RESULTS_ID}"')
    assert not any(a.get("id") == RESULTS_ID for _, a in form["ancestors"])


def test_the_second_card_holds_the_only_results_block_under_the_tickets_heading(
    new_jira_client: JiraClientFactory,
):
    html = new_jira_client().get(INCIDENTS_PATH).text

    section = page_sections(html)[0]
    assert section["attrs"]["aria-labelledby"] == TICKETS_HEADING_ID
    assert f'<h2 id="{TICKETS_HEADING_ID}">{TICKETS_HEADING_TEXT}</h2>' in html
    results = [d for d in parse_elements(html, "div") if d["attrs"].get("id") == RESULTS_ID]
    assert len(results) == 1
    assert any(attrs == section["attrs"] for _, attrs in results[0]["ancestors"])
    assert html.index(TICKETS_HEADING_ID) < html.index(f'id="{RESULTS_ID}"')


def test_every_table_is_a_c_table_with_nine_scoped_headers_and_one_summary_column(
    new_jira_client: JiraClientFactory, session: Session
):
    create_ana(session)

    html = new_jira_client().get(INCIDENTS_PATH).text

    tables = parse_elements(html, "table")
    assert tables
    assert all(table["attrs"] == {"class": "c-table"} for table in tables)
    headings = parse_elements(html, "th")
    assert len(headings) == EXPECTED_COLUMNS * len(tables)
    for index, heading in enumerate(headings):
        assert heading["attrs"]["scope"] == "col"
        assert has_class(heading["attrs"], SUMMARY_CLASS) is (index % EXPECTED_COLUMNS == 1)
    assert "c-ticket-table" not in html
    assert "overflow-auto" not in html


def test_the_only_button_of_the_page_is_the_primary_filter_inside_noscript_actions(
    new_jira_client: JiraClientFactory,
):
    html = new_jira_client().get(INCIDENTS_PATH).text

    buttons = parse_elements(without_theme_form(html), "button")
    assert len(buttons) == 1
    assert buttons[0]["attrs"].get("class") == "c-btn c-btn--primary"
    assert buttons[0]["parent"][0] == "div"
    assert has_class(buttons[0]["parent"][1], "c-actions")
    assert buttons[0]["ancestors"][-2][0] == "noscript"


def form_action_buttons(html: str) -> list[dict]:
    """Return the buttons and inputs of the page that override the method or action of a form."""
    page = without_theme_form(html)
    return [
        element
        for tag in ("button", "input")
        for element in parse_elements(page, tag)
        if "formaction" in element["attrs"] or "formmethod" in element["attrs"]
    ]


def test_no_state_of_the_page_offers_refresh_in_any_form(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    ok = new_jira_client().get(INCIDENTS_PATH).text
    invalid = new_jira_client().get(INCIDENTS_PATH, params={"date_from": "x"}).text
    unconfigured = new_jira_client(configured=False).get(INCIDENTS_PATH).text
    fake_jira.search_status = 401
    fake_jira.search_body = {}
    failed = new_jira_client().get(INCIDENTS_PATH, params=MONTH_PARAMS).text

    for html in (ok, invalid, unconfigured, failed):
        assert form_action_buttons(html) == []
        assert "Refrescar" not in html
        assert 'data-icon="refresh"' not in html
        assert page_forms(html, "post") == []


def test_without_jira_the_filter_button_still_sits_inside_noscript_actions(
    new_jira_client: JiraClientFactory,
):
    html = new_jira_client(configured=False).get(INCIDENTS_PATH).text

    form = page_forms(html, "get")[0]
    buttons = [b for b in parse_elements(html, "button") if inside_form(b, form)]
    assert len(buttons) == 1
    assert has_class(buttons[0]["parent"][1], "c-actions")
    assert buttons[0]["ancestors"][-2][0] == "noscript"
    assert "Refrescar" not in html


def test_the_refresh_route_was_removed_and_does_not_reach_jira(
    new_jira_client: JiraClientFactory, app_url: str, fake_jira: FakeJira
):
    client = new_jira_client()

    posted = post_form(client, app_url, REFRESH_PATH, {"filter": "open"})
    fetched = client.get(REFRESH_PATH)

    assert posted.status_code == NOT_FOUND_STATUS
    assert fetched.status_code == NOT_FOUND_STATUS
    assert fake_jira.requests == []


def test_the_refresh_names_were_removed_from_the_code():
    assert not hasattr(ui_messages, "REFRESH_BUTTON")
    assert not hasattr(routes_incidents, "REFRESH_PATH")
    assert not hasattr(routes_incidents, "refresh_incidents")
    assert not hasattr(routes_incidents, "_show")


def test_two_incident_requests_inside_the_ttl_query_jira_once(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = new_jira_client()

    first = client.get(INCIDENTS_PATH)
    second = client.get(INCIDENTS_PATH)

    assert first.status_code == second.status_code == OK_STATUS
    assert len(fake_jira.jqls()) == 1


def test_the_filter_form_comes_before_the_tabs(
    new_jira_client: JiraClientFactory, session: Session
):
    create_ana(session)

    html = new_jira_client().get(INCIDENTS_PATH).text

    tabs_position = html.find("c-tabs")
    assert tabs_position != NOT_FOUND
    assert 0 <= html.find('<form method="get"') < tabs_position


def test_an_auth_error_is_a_danger_alert_inside_the_results(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_status = 401
    fake_jira.search_body = {}

    html = new_jira_client().get(INCIDENTS_PATH).text

    alerts = alerts_of(html)
    assert len(alerts) == 1
    assert alerts[0]["attrs"]["class"] == "c-alert c-alert--danger"
    assert alerts[0]["attrs"]["role"] == "alert"
    assert any(attrs.get("id") == RESULTS_ID for _, attrs in alerts[0]["ancestors"])
    assert AUTH_TEXT in html
    assert 'class="error"' not in html


def test_a_stale_snapshot_warning_is_a_warning_alert(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    create_ana(session)
    assert new_jira_client(now=NOW).get(INCIDENTS_PATH).status_code == OK_STATUS
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    html = new_jira_client(now=LATER).get(INCIDENTS_PATH).text

    alerts = alerts_of(html)
    assert [a["attrs"]["class"] for a in alerts] == ["c-alert c-alert--warning"]
    assert alerts[0]["attrs"]["role"] == "alert"
    assert 'class="error"' not in html


def test_the_cap_warning_is_a_warning_alert(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_body = {"issues": [], "nextPageToken": "same"}

    html = new_jira_client().get(INCIDENTS_PATH).text

    alerts = alerts_of(html)
    assert [a["attrs"]["class"] for a in alerts] == ["c-alert c-alert--warning"]
    assert alerts[0]["attrs"]["role"] == "alert"
    assert 'class="error"' not in html


def test_without_jira_the_tickets_card_says_so_in_a_paragraph_and_has_no_tabs_or_refresh(
    new_jira_client: JiraClientFactory,
):
    html = new_jira_client(configured=False).get(INCIDENTS_PATH).text

    assert f"<p>{NOT_CONFIGURED_TEXT}</p>" in html
    assert "c-tabs" not in html
    assert form_action_buttons(html) == []
    assert len(page_sections(html)) == 1


def test_a_tab_without_tickets_says_so_and_draws_no_table(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    create_ana(session)
    fake_jira.search_body = {"issues": [issue_json("OPS-3", "acc-zoe", "Zoe")]}

    html = new_jira_client().get(INCIDENTS_PATH).text

    first_panel = panels_of(html)[0]
    assert NO_TICKETS_TEXT in first_panel
    assert "c-table-wrap" not in first_panel


def test_an_outside_group_name_is_escaped_inside_its_heading(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_body = {"issues": [issue_json("OPS-3", "acc-zoe", SCRIPT_PAYLOAD)]}

    html = new_jira_client().get(INCIDENTS_PATH).text

    assert SCRIPT_PAYLOAD not in html
    assert f"<h3>{ESCAPED_SCRIPT_PAYLOAD}</h3>" in html


def test_the_filters_heading_text_is_shared_with_records(
    new_jira_client: JiraClientFactory,
):
    html = new_jira_client().get("/records").text

    assert f'<h2 id="records-filters-heading">{FILTERS_HEADING_TEXT}</h2>' in html
    assert ui_messages.FILTERS_HEADING == FILTERS_HEADING_TEXT
    assert not hasattr(ui_messages, "RECORDS_FILTERS_HEADING")


def test_incidents_page_hides_dismissed_tickets_and_does_not_count_them(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    create_ana(session)
    fake_jira.search_body = {
        "issues": [
            issue_json("OPS-1", status="Desestimado"),
            issue_json("OPS-2", status=" RECHAZADO "),
            issue_json("OPS-3", status="En curso"),
        ]
    }

    html = new_jira_client().get(INCIDENTS_PATH).text

    assert "OPS-3" in html
    assert "OPS-1" not in html
    assert "OPS-2" not in html
    assert labels_of(html) == ["Ana Gómez (1)", "Sin asignar (0)"]


def test_incidents_page_with_only_dismissed_keeps_zero_tab_and_no_outside_tab(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    create_ana(session)
    fake_jira.search_body = {
        "issues": [
            issue_json("OPS-1", status="Desestimado"),
            issue_json("OPS-2", INACTIVE_ACCOUNT, "Out", status="Rechazado"),
        ]
    }

    html = new_jira_client().get(INCIDENTS_PATH).text

    assert labels_of(html) == ["Ana Gómez (0)", "Sin asignar (0)"]


TAB_PARAM = "incidents-tab"
FILTER_FORM_ID = "incidents-filter-form"
RESULTS_INCLUDE = "#incident-results"
CHECKED_TAB_INCLUDE = "#incident-results input[name='incidents-tab']:checked"
SCRIPT_MARKER = "zz9marker"
UNKNOWN_TAB = "foo"


def checked_ids(html: str) -> list[str]:
    """Return the ids of the tab radios that are marked, in document order."""
    return [str(radio["id"]) for radio in radios_of(html) if "checked" in radio]


def test_incidents_marks_the_requested_unassigned_tab(
    new_jira_client: JiraClientFactory, session: Session
):
    create_ana(session)

    response = new_jira_client().get(INCIDENTS_PATH, params={TAB_PARAM: "unassigned"})

    assert response.status_code == OK_STATUS
    assert checked_ids(response.text) == ["incidents-tab-unassigned"]


def test_incidents_marks_the_requested_active_person_tab(
    new_jira_client: JiraClientFactory, session: Session
):
    create_ana(session)
    person_id = catalog.list_people(session)[0].id

    html = new_jira_client().get(INCIDENTS_PATH, params={TAB_PARAM: "unassigned"}).text
    assert checked_ids(html) == ["incidents-tab-unassigned"]
    response = new_jira_client().get(INCIDENTS_PATH, params={TAB_PARAM: f"person-{person_id}"})

    assert response.status_code == OK_STATUS
    assert checked_ids(response.text) == [f"incidents-tab-person-{person_id}"]


def test_incidents_marks_the_requested_outside_tab(
    new_jira_client: JiraClientFactory, session: Session
):
    create_ana(session)

    response = new_jira_client().get(INCIDENTS_PATH, params={TAB_PARAM: "outside"})

    assert response.status_code == OK_STATUS
    assert checked_ids(response.text) == ["incidents-tab-outside"]


def test_incidents_unknown_tab_marks_the_first_and_answers_200(
    new_jira_client: JiraClientFactory, session: Session
):
    create_ana(session)
    person_id = catalog.list_people(session)[0].id

    response = new_jira_client().get(INCIDENTS_PATH, params={TAB_PARAM: UNKNOWN_TAB})

    assert response.status_code == OK_STATUS
    assert checked_ids(response.text) == [f"incidents-tab-person-{person_id}"]


def test_incidents_empty_tab_marks_the_first_and_answers_200(
    new_jira_client: JiraClientFactory, session: Session
):
    create_ana(session)
    person_id = catalog.list_people(session)[0].id

    response = new_jira_client().get(INCIDENTS_PATH, params={TAB_PARAM: ""})

    assert response.status_code == OK_STATUS
    assert checked_ids(response.text) == [f"incidents-tab-person-{person_id}"]


def test_incidents_inactive_person_tab_marks_the_first_and_answers_200(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    person = catalog.create_person(session, "Viejo")
    set_account(session, person.id, INACTIVE_ACCOUNT)
    catalog.deactivate_person(session, person.id)
    fake_jira.search_body = {"issues": [issue_json("OPS-9", INACTIVE_ACCOUNT, "Viejo")]}

    response = new_jira_client().get(INCIDENTS_PATH, params={TAB_PARAM: f"person-{person.id}"})

    assert response.status_code == OK_STATUS
    assert checked_ids(response.text) == ["incidents-tab-unassigned"]


def test_incidents_absent_outside_tab_marks_the_first_and_answers_200(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    create_ana(session)
    person_id = catalog.list_people(session)[0].id
    fake_jira.search_body = {"issues": []}

    response = new_jira_client().get(INCIDENTS_PATH, params={TAB_PARAM: "outside"})

    assert response.status_code == OK_STATUS
    assert checked_ids(response.text) == [f"incidents-tab-person-{person_id}"]


def test_incidents_tab_value_is_never_written_to_the_page(new_jira_client: JiraClientFactory):
    raw = f"<script>{SCRIPT_MARKER}</script>"

    response = new_jira_client().get(INCIDENTS_PATH, params={TAB_PARAM: raw})

    assert response.status_code == OK_STATUS
    assert SCRIPT_MARKER not in without_theme_form(response.text)


def test_incidents_without_jira_ignores_the_tab_and_draws_no_radios(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = new_jira_client(configured=False).get(
        INCIDENTS_PATH, params={TAB_PARAM: "unassigned"}
    )

    assert response.status_code == OK_STATUS
    assert NOT_CONFIGURED_TEXT in response.text
    assert radios_of(response.text) == []
    assert fake_jira.requests == []


def test_incidents_jira_down_without_data_ignores_the_tab_and_draws_no_radios(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    response = new_jira_client().get(INCIDENTS_PATH, params={TAB_PARAM: "unassigned"})

    assert response.status_code == OK_STATUS
    assert "Jira no respondió." in response.text
    assert radios_of(response.text) == []


def test_incidents_jira_down_with_stale_data_keeps_the_requested_tab(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    create_ana(session)
    assert new_jira_client(now=NOW).get(INCIDENTS_PATH).status_code == OK_STATUS
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    response = new_jira_client(now=LATER).get(INCIDENTS_PATH, params={TAB_PARAM: "unassigned"})

    assert response.status_code == OK_STATUS
    assert STALE_TEXT in response.text
    assert checked_ids(response.text) == ["incidents-tab-unassigned"]


def test_incidents_invalid_dates_with_a_tab_still_answer_400(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = new_jira_client().get(
        INCIDENTS_PATH, params={"date_from": "x", TAB_PARAM: "unassigned"}
    )

    assert response.status_code == BAD_REQUEST_STATUS
    assert INVALID_FILTER_TEXT in response.text
    assert fake_jira.requests == []


def test_incidents_tab_value_never_reaches_the_jql_nor_the_cache_key(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = new_jira_client()

    client.get(INCIDENTS_PATH, params={TAB_PARAM: SCRIPT_MARKER})
    client.get(INCIDENTS_PATH, params={TAB_PARAM: "unassigned"})
    client.get(INCIDENTS_PATH, params={TAB_PARAM: "outside"})

    assert len(fake_jira.jqls()) == 1
    assert SCRIPT_MARKER not in fake_jira.jqls()[0]


def test_incidents_filter_form_includes_the_results_and_has_an_id(
    new_jira_client: JiraClientFactory,
):
    html = new_jira_client().get(INCIDENTS_PATH).text

    attrs = page_forms(html, "get")[0]["attrs"]
    assert attrs["id"] == FILTER_FORM_ID
    assert attrs["hx-include"] == CHECKED_TAB_INCLUDE
    assert attrs["hx-get"] == INCIDENTS_PATH
    assert attrs["hx-trigger"] == "change"
    assert attrs["hx-push-url"] == "true"
    assert attrs["hx-swap"] == "outerHTML"


REFRESH_ID = "incidents-refresh"
REFRESH_SECONDS = 60
OTHER_REFRESH_SECONDS = 90
REFRESH_TRIGGER = "every {seconds}s [document.visibilityState === 'visible']"
REFRESH_SYNC_DROP = "closest .c-card-stack:drop"
FILTER_SYNC_REPLACE = "closest .c-card-stack:replace"
STACK_CLASS = "c-card-stack"
HTMX_HEADERS = {"HX-Request": "true"}


def refresh_divs(html: str) -> list[dict]:
    """Return the elements with the id of the refresh trigger."""
    return [d for d in parse_elements(html, "div") if d["attrs"].get("id") == REFRESH_ID]


def refresh_attrs(html: str) -> dict:
    """Return the attributes of the single refresh element, failing if it is not drawn once."""
    divs = refresh_divs(html)
    assert len(divs) == 1
    return divs[0]["attrs"]


def test_incidents_refresh_interval_constant_is_sixty_seconds():
    assert routes_incidents.INCIDENTS_REFRESH_SECONDS == REFRESH_SECONDS


def test_incidents_refresh_triggers_every_interval_only_when_the_tab_is_visible(
    new_jira_client: JiraClientFactory,
):
    html = new_jira_client().get(INCIDENTS_PATH).text

    expected = REFRESH_TRIGGER.format(seconds=REFRESH_SECONDS)
    assert refresh_attrs(html)["hx-trigger"] == expected


def test_incidents_refresh_interval_comes_from_the_constant(
    new_jira_client: JiraClientFactory, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(routes_incidents, "INCIDENTS_REFRESH_SECONDS", OTHER_REFRESH_SECONDS)

    html = new_jira_client().get(INCIDENTS_PATH).text

    expected = REFRESH_TRIGGER.format(seconds=OTHER_REFRESH_SECONDS)
    assert refresh_attrs(html)["hx-trigger"] == expected


def test_incidents_refresh_gets_the_incidents_page(new_jira_client: JiraClientFactory):
    html = new_jira_client().get(INCIDENTS_PATH).text

    assert refresh_attrs(html)["hx-get"] == INCIDENTS_PATH


def test_incidents_refresh_sends_the_filter_form_and_the_results(
    new_jira_client: JiraClientFactory,
):
    html = new_jira_client().get(INCIDENTS_PATH).text

    include = refresh_attrs(html)["hx-include"]
    assert include == f"#{FILTER_FORM_ID}, {CHECKED_TAB_INCLUDE}"


def test_filter_and_refresh_includes_never_carry_the_row_fields(
    new_jira_client: JiraClientFactory,
):
    html = new_jira_client().get(INCIDENTS_PATH).text

    filter_include = page_forms(html, "get")[0]["attrs"]["hx-include"]
    refresh_include = refresh_attrs(html)["hx-include"]
    for include in (filter_include, refresh_include):
        assert include.endswith("input[name='incidents-tab']:checked")
    assert filter_include != RESULTS_INCLUDE
    assert not refresh_include.endswith(RESULTS_INCLUDE)


def test_incidents_refresh_targets_the_results(new_jira_client: JiraClientFactory):
    html = new_jira_client().get(INCIDENTS_PATH).text

    assert refresh_attrs(html)["hx-target"] == RESULTS_SELECTOR


def test_incidents_refresh_selects_the_results(new_jira_client: JiraClientFactory):
    html = new_jira_client().get(INCIDENTS_PATH).text

    assert refresh_attrs(html)["hx-select"] == RESULTS_SELECTOR


def test_incidents_refresh_replaces_the_results_element(new_jira_client: JiraClientFactory):
    html = new_jira_client().get(INCIDENTS_PATH).text

    assert refresh_attrs(html)["hx-swap"] == "outerHTML"


def test_incidents_refresh_does_not_change_the_url(new_jira_client: JiraClientFactory):
    html = new_jira_client().get(INCIDENTS_PATH).text

    assert refresh_attrs(html)["hx-push-url"] == "false"


def test_incidents_refresh_is_dropped_when_another_request_is_running(
    new_jira_client: JiraClientFactory,
):
    html = new_jira_client().get(INCIDENTS_PATH).text

    assert refresh_attrs(html)["hx-sync"] == REFRESH_SYNC_DROP


def test_incidents_refresh_is_hidden(new_jira_client: JiraClientFactory):
    html = new_jira_client().get(INCIDENTS_PATH).text

    assert "hidden" in refresh_attrs(html)


def test_incidents_refresh_sits_inside_the_card_stack_and_outside_the_results(
    new_jira_client: JiraClientFactory,
):
    html = new_jira_client().get(INCIDENTS_PATH).text

    divs = refresh_divs(html)
    assert len(divs) == 1
    ancestors = divs[0]["ancestors"]
    classes = [attrs.get("class") for _, attrs in ancestors]
    ids = [attrs.get("id") for _, attrs in ancestors]
    assert STACK_CLASS in classes
    assert RESULTS_ID not in ids


def test_incidents_filter_form_syncs_with_the_refresh_replacing_it(
    new_jira_client: JiraClientFactory,
):
    html = new_jira_client().get(INCIDENTS_PATH).text

    attrs = page_forms(html, "get")[0]["attrs"]
    assert attrs.get("hx-sync") == FILTER_SYNC_REPLACE
    assert attrs["hx-push-url"] == "true"


def test_incidents_refresh_request_answers_the_full_page_with_the_chosen_tab(
    new_jira_client: JiraClientFactory, session: Session
):
    create_ana(session)

    response = new_jira_client().get(
        INCIDENTS_PATH,
        params={"filter": "current_month", TAB_PARAM: "unassigned"},
        headers=HTMX_HEADERS,
    )

    assert response.status_code == OK_STATUS
    assert f'id="{RESULTS_ID}"' in response.text
    assert checked_ids(response.text) == ["incidents-tab-unassigned"]


def test_incidents_refresh_is_drawn_without_jira(new_jira_client: JiraClientFactory):
    response = new_jira_client(configured=False).get(INCIDENTS_PATH)

    assert response.status_code == OK_STATUS
    assert len(refresh_divs(response.text)) == 1


def test_incidents_refresh_is_drawn_when_jira_is_down_without_data(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    response = new_jira_client().get(INCIDENTS_PATH)

    assert response.status_code == OK_STATUS
    assert "Jira no respondió." in response.text
    assert len(refresh_divs(response.text)) == 1


def test_incidents_refresh_is_drawn_when_jira_is_down_with_stale_data(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    create_ana(session)
    assert new_jira_client(now=NOW).get(INCIDENTS_PATH).status_code == OK_STATUS
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    response = new_jira_client(now=LATER).get(INCIDENTS_PATH)

    assert response.status_code == OK_STATUS
    assert STALE_TEXT in response.text
    assert len(refresh_divs(response.text)) == 1


def test_incidents_refresh_is_drawn_with_an_unknown_tab_marking_the_first(
    new_jira_client: JiraClientFactory, session: Session
):
    create_ana(session)

    response = new_jira_client().get(INCIDENTS_PATH, params={TAB_PARAM: UNKNOWN_TAB})

    assert response.status_code == OK_STATUS
    assert len(refresh_divs(response.text)) == 1
    checked = checked_ids(response.text)
    assert len(checked) == 1
    assert checked[0].startswith("incidents-tab-person-")


def test_incidents_refresh_is_drawn_with_invalid_dates_answering_400(
    new_jira_client: JiraClientFactory,
):
    response = new_jira_client().get(INCIDENTS_PATH, params={"date_from": "x"})

    assert response.status_code == BAD_REQUEST_STATUS
    assert len(refresh_divs(response.text)) == 1


def test_incidents_refresh_requests_hit_jira_once_within_the_cache_ttl(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = new_jira_client()

    first = client.get(INCIDENTS_PATH, params=MONTH_PARAMS, headers=HTMX_HEADERS)
    second = client.get(INCIDENTS_PATH, params=MONTH_PARAMS, headers=HTMX_HEADERS)

    assert first.status_code == second.status_code == OK_STATUS
    assert len(fake_jira.jqls()) == 1


PRIORITY_LABEL = "LLT_Priorizado"
PRIORITY_COLUMNS = 10
PRIORITY_COLUMN = 3
PRIORITY_ICON_CLASS = "text-caution"
CHECK_ICON = "check"
PRIORITY_HEADINGS = [
    KEY_HEADING,
    SUMMARY_HEADING,
    STATE_HEADING,
    PRIORITY_HEADING,
    CREATED_HEADING,
    ORIGIN_HEADING,
    ORIGIN_STATUS_HEADING,
    LINKED_HEADING,
    COMMENT_HEADING,
    ACTIONS_HEADING,
]
PRIORITY_ACCOUNT_OUT = "acc-out"
ANA_PANEL = 0
UNASSIGNED_PANEL = 1
OUTSIDE_PANEL = 2


def serve_priority(fake_jira: FakeJira, ana: object = None, other: object = None) -> None:
    """Serve one ticket per tab: Ana's with ``ana`` labels, unassigned, outside with ``other``."""
    fake_jira.search_body = {
        "issues": [
            issue_json("OPS-1", labels=ana),
            issue_json("OPS-2", account_id=None),
            issue_json("OPS-3", PRIORITY_ACCOUNT_OUT, "Out", labels=other),
        ]
    }


def pressed_states(panel_html: str) -> list[str | None]:
    """Return ``aria-pressed`` of every priority toggle of a panel, in document order."""
    return [
        button["attrs"].get("aria-pressed")
        for button in parse_elements(panel_html, "button")
        if has_class(button["attrs"], "c-priority-toggle")
    ]


def test_the_ui_messages_have_the_priority_heading():
    assert ui_messages.PRIORITY_HEADING == PRIORITY_HEADING


def test_with_the_priority_label_every_table_has_ten_columns_with_priority_after_state(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    create_ana(session)
    serve_priority(fake_jira, ana=[PRIORITY_LABEL])

    html = new_jira_client(priority_label=PRIORITY_LABEL).get(INCIDENTS_PATH).text

    tables = TABLE_PATTERN.findall(html)
    assert len(tables) == EXPECTED_TAB_COUNT
    for table in tables:
        headings = [
            re.sub(r"<[^>]+>", "", match).strip()
            for match in re.findall(r"<th[^>]*>(.*?)</th>", table, re.DOTALL)
        ]
        assert headings == PRIORITY_HEADINGS
    for index, heading in enumerate(parse_elements(html, "th")):
        assert heading["attrs"]["scope"] == "col"
        assert has_class(heading["attrs"], SUMMARY_CLASS) is (index % PRIORITY_COLUMNS == 1)


def test_the_priority_mark_is_not_a_text_badge(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    create_ana(session)
    serve_priority(fake_jira, ana=[PRIORITY_LABEL])

    html = new_jira_client(priority_label=PRIORITY_LABEL).get(INCIDENTS_PATH).text

    assert "c-badge--caution" not in html
    assert not [b for b in parse_elements(html, "strong") if has_class(b["attrs"], "c-badge")]


@pytest.mark.parametrize(
    ("stored", "marked"),
    [
        ([" llt_priorizado "], True),
        (["LLT_PRIORIZADO", "other"], True),
        (["LLT_Priorizado_viejo"], False),
        ([], False),
    ],
)
def test_the_label_is_matched_without_case_or_edge_spaces_and_never_by_substring(
    new_jira_client: JiraClientFactory,
    fake_jira: FakeJira,
    session: Session,
    stored: list[str],
    marked: bool,
):
    create_ana(session)
    serve_priority(fake_jira, ana=stored)

    html = new_jira_client(priority_label=PRIORITY_LABEL).get(INCIDENTS_PATH).text

    assert pressed_states(panels_of(html)[ANA_PANEL]) == [("true" if marked else "false")]


def test_a_prioritized_ticket_in_the_outside_tab_has_a_pressed_toggle(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    create_ana(session)
    serve_priority(fake_jira, other=[PRIORITY_LABEL])

    html = new_jira_client(priority_label=PRIORITY_LABEL).get(INCIDENTS_PATH).text

    assert pressed_states(panels_of(html)[OUTSIDE_PANEL]) == ["true"]
    assert pressed_states(panels_of(html)[UNASSIGNED_PANEL]) == ["false"]


def test_a_stale_snapshot_keeps_the_column_and_the_pressed_toggle_when_jira_fails(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    create_ana(session)
    serve_priority(fake_jira, ana=[PRIORITY_LABEL])
    new_jira_client(now=NOW, priority_label=PRIORITY_LABEL).get(INCIDENTS_PATH)
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    html = new_jira_client(now=LATER, priority_label=PRIORITY_LABEL).get(INCIDENTS_PATH).text

    assert STALE_TEXT in html
    assert len(parse_elements(html, "th")) == PRIORITY_COLUMNS * EXPECTED_TAB_COUNT
    assert pressed_states(panels_of(html)[ANA_PANEL]) == ["true"]


def test_without_the_priority_label_the_table_keeps_nine_columns_and_no_check(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    create_ana(session)
    serve_priority(fake_jira, ana=[PRIORITY_LABEL])

    html = new_jira_client().get(INCIDENTS_PATH).text

    assert len(parse_elements(html, "th")) == EXPECTED_COLUMNS * EXPECTED_TAB_COUNT
    assert PRIORITY_HEADING not in html
    assert f'data-icon="{CHECK_ICON}"' not in html
    assert PRIORITY_ICON_CLASS not in html


def test_without_jira_there_is_no_priority_column_even_with_the_label(
    new_jira_client: JiraClientFactory,
):
    html = new_jira_client(configured=False, priority_label=PRIORITY_LABEL).get(INCIDENTS_PATH).text

    assert NOT_CONFIGURED_TEXT in html
    assert parse_elements(html, "th") == []
    assert PRIORITY_HEADING not in html
    assert f'data-icon="{CHECK_ICON}"' not in html


def test_the_priority_column_does_not_appear_with_invalid_dates(
    new_jira_client: JiraClientFactory,
):
    response = new_jira_client(priority_label=PRIORITY_LABEL).get(
        INCIDENTS_PATH, params={"date_from": "x"}
    )

    assert response.status_code == BAD_REQUEST_STATUS
    assert PRIORITY_HEADING not in response.text
    assert f'data-icon="{CHECK_ICON}"' not in response.text


def test_the_orange_check_color_is_the_caution_token_in_the_compiled_css():
    body = one_rule(compiled_css(), f".{PRIORITY_ICON_CLASS}")

    assert "color:var(--c-caution)" in body
