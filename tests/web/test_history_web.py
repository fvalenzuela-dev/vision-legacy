import datetime as dt
import re
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from html_tree import has_class, parse_elements
from jira_fakes import ZOE_ACCOUNT, FakeJira, issue_json
from person_sql import set_account
from radar_equipo.domain import catalog
from radar_equipo.web import ui_messages
from radar_equipo.web.routes_history import status_badge_class

type JiraClientFactory = Callable[..., TestClient]

OK_STATUS = 200
BAD_REQUEST_STATUS = 400
METHOD_NOT_ALLOWED_STATUS = 405
SERVICE_UNAVAILABLE = 503
HISTORY_PATH = "/history"
JIRA_URL = "https://acme.atlassian.net"
HISTORY_JQL = "project = HIST"
TICKETS_JQL = "project = OPS"
ANA_ACCOUNT = "acc-ana"
OUTSIDE_ACCOUNT = "acc-out"
NOT_CONFIGURED_TEXT = "Jira no está configurado."
NO_HISTORY_JQL_TEXT = "Defina JIRA_JQL_HISTORY para ver las historias."
INVALID_FILTER_TEXT = ui_messages.INVALID_DATE_RANGE_ERROR
AUTH_TEXT = "Revise `JIRA_EMAIL`/`JIRA_API_TOKEN`."
TOKEN_VALUE = "secret-token-xyz"
STALE_TEXT = "Datos del 20-11-2026 12:00; Jira no respondió."
NO_STORIES_TEXT = "Sin historias."
EMPTY_CELL = "—"
RAW_SUMMARY = "<script>alert(1)</script>"
ESCAPED_SUMMARY = "&lt;script&gt;alert(1)&lt;/script&gt;"
EXPECTED_HEADERS = ["Clave", "Resumen", "Épica", "Estado", "Creación"]
EPIC_COLUMN = 2
CREATED_COLUMN = 4
STATE_COLUMN = 3
CREATED_TEXT = "01-11-2026 10:00"
COMMENT_DATE = "2026-11-19T10:21:54.473-0500"
RESULTS_ID = "history-results"
NOW = dt.datetime(2026, 11, 20, 15, 0)
LATER = NOW + dt.timedelta(minutes=10)
TABLE_PATTERN = re.compile(r'<table class="c-table">.*?</table>', re.DOTALL)
ROW_PATTERN = re.compile(r"<tr>(.*?)</tr>", re.DOTALL)
CELL_PATTERN = re.compile(r"<td[^>]*>(.*?)</td>", re.DOTALL)
HEADER_PATTERN = re.compile(r"<th[^>]*>(.*?)</th>", re.DOTALL)
LABEL_PATTERN = re.compile(r'<label class="c-tabs__tab"[^>]*>(.*?)</label>', re.DOTALL)
PANEL_PATTERN = re.compile(
    r'<div class="c-tabs__panel"[^>]*>(.*?)(?=<input type="radio"|</fieldset>)', re.DOTALL
)
TAG_PATTERN = re.compile(r"<[^>]+>")


def make_person(session: Session, name: str, account: str) -> int:
    person = catalog.create_person(session, name)
    set_account(session, person.id, account)
    return person.id


def plain(cell: str) -> str:
    """Return the text of a cell without tags and with single spaces."""
    return " ".join(TAG_PATTERN.sub(" ", cell).split())


def labels_of(html: str) -> list[str]:
    return [label.strip() for label in LABEL_PATTERN.findall(html)]


def panels_of(html: str) -> list[str]:
    return PANEL_PATTERN.findall(html)


def radio_ids(html: str) -> list[str]:
    return [
        str(element["attrs"]["id"])  # type: ignore[index]
        for element in parse_elements(html, "input")
        if has_class(element["attrs"], "c-tabs__radio")  # type: ignore[arg-type]
    ]


def row_cells(html: str) -> list[list[str]]:
    rows = [
        CELL_PATTERN.findall(match.group(1))
        for table in TABLE_PATTERN.findall(html)
        for match in ROW_PATTERN.finditer(table)
    ]
    return [cells for cells in rows if cells]


def serve_story(fake_jira: FakeJira, **overrides: object) -> None:
    fake_jira.search_body = {"issues": [issue_json("HIST-1", **overrides)]}  # type: ignore[arg-type]


def epic_cell_of(new_jira_client: JiraClientFactory, session: Session) -> str:
    make_person(session, "Ana Gómez", ANA_ACCOUNT)
    cells = row_cells(new_jira_client(history_jql=HISTORY_JQL).get(HISTORY_PATH).text)
    assert len(cells) == 1
    return cells[0][EPIC_COLUMN]


def epic_parent(key: str = "EP-1", summary: str | None = "Epic title") -> dict:
    fields: dict = {"issuetype": {"hierarchyLevel": 1}}
    if summary is not None:
        fields["summary"] = summary
    return {"key": key, "fields": fields}


def comment_json(account_id: str, name: str, total: int = 1) -> dict:
    author = {"accountType": "atlassian", "accountId": account_id, "displayName": name}
    return {
        "comments": [{"author": author, "created": COMMENT_DATE}],
        "total": total,
        "startAt": 0,
        "maxResults": 20,
    }


def test_tabs_group_stories_by_person_unassigned_and_outside(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    ana_id = make_person(session, "Ana Gómez", ANA_ACCOUNT)
    zoe_id = make_person(session, "Zoe Díaz", ZOE_ACCOUNT)
    fake_jira.search_body = {
        "issues": [
            issue_json("HIST-1"),
            issue_json("HIST-2", ZOE_ACCOUNT, "Zoe"),
            issue_json("HIST-3", account_id=None),
            issue_json("HIST-4", OUTSIDE_ACCOUNT, "Out"),
        ]
    }

    response = new_jira_client(history_jql=HISTORY_JQL).get(HISTORY_PATH)

    assert response.status_code == OK_STATUS
    assert labels_of(response.text) == [
        "Ana Gómez (1)",
        "Zoe Díaz (1)",
        "Sin asignar (1)",
        "Otros (1)",
    ]
    assert radio_ids(response.text) == [
        f"history-tab-person-{ana_id}",
        f"history-tab-person-{zoe_id}",
        "history-tab-unassigned",
        "history-tab-outside",
    ]


def test_search_uses_the_history_jql_and_not_the_tickets_jql(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    new_jira_client(history_jql=HISTORY_JQL).get(HISTORY_PATH)

    jqls = fake_jira.jqls()
    assert len(jqls) == 1
    assert HISTORY_JQL in jqls[0]
    assert TICKETS_JQL not in jqls[0]


def test_headers_follow_the_order_without_the_ticket_only_columns(
    new_jira_client: JiraClientFactory, session: Session
):
    make_person(session, "Ana Gómez", ANA_ACCOUNT)

    html = new_jira_client(history_jql=HISTORY_JQL).get(HISTORY_PATH).text

    tables = TABLE_PATTERN.findall(html)
    assert tables
    for table in tables:
        assert [plain(header) for header in HEADER_PATTERN.findall(table)] == EXPECTED_HEADERS
    for heading in ("Origen", "Estado origen", "Enlazados"):
        assert heading not in html


def test_key_links_to_the_issue_in_a_new_tab(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    serve_story(fake_jira)
    make_person(session, "Ana Gómez", ANA_ACCOUNT)

    cells = row_cells(new_jira_client(history_jql=HISTORY_JQL).get(HISTORY_PATH).text)

    assert len(cells) == 1
    key_cell = cells[0][0]
    assert f'href="{JIRA_URL}/browse/HIST-1"' in key_cell
    assert 'target="_blank"' in key_cell
    assert 'rel="noopener noreferrer"' in key_cell


def test_epic_with_summary_links_to_the_epic_with_the_key_as_text(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    serve_story(fake_jira, parent=epic_parent("EP-7", "Payments"))

    cell = epic_cell_of(new_jira_client, session)

    assert f'href="{JIRA_URL}/browse/EP-7"' in cell
    assert 'target="_blank"' in cell
    assert 'rel="noopener noreferrer"' in cell
    assert plain(cell) == "EP-7"


def test_epic_without_summary_shows_its_key(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    serve_story(fake_jira, parent=epic_parent("EP-7", None))

    cell = epic_cell_of(new_jira_client, session)

    assert f'href="{JIRA_URL}/browse/EP-7"' in cell
    assert plain(cell) == "EP-7"


def test_story_without_epic_shows_a_dash(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    serve_story(fake_jira)

    cell = epic_cell_of(new_jira_client, session)

    assert cell.strip() == EMPTY_CELL


def test_comment_column_and_last_badge_are_not_drawn(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    serve_story(fake_jira, comment=comment_json("acc-zoe", "Zoe"))
    make_person(session, "Ana Gómez", ANA_ACCOUNT)

    html = new_jira_client(history_jql=HISTORY_JQL).get(HISTORY_PATH).text

    assert "Comentario" not in html
    assert "Último" not in html
    assert "Zoe" not in "".join(cell for cells in row_cells(html) for cell in cells)


@pytest.mark.parametrize(
    ("status", "badge"),
    [
        ("En QA", "c-badge--warning"),
        ("QA", "c-badge--warning"),
        ("Listo para QA", "c-badge--warning"),
        ("En curso", "c-badge--info"),
        ("En desarrollo", "c-badge--info"),
        ("Tareas por hacer", "c-badge--info"),
        ("En deploy", "c-badge--success"),
        ("Deploy", "c-badge--success"),
        ("Listo para deploy", "c-badge--success"),
        ("Bloqueado", "c-badge--caution"),
        ("Bloqueada", "c-badge--caution"),
        ("  LISTO PARA QA ", "c-badge--warning"),
    ],
)
def test_status_badge_class_colors_each_status_group(status, badge):
    assert status_badge_class(status) == badge


@pytest.mark.parametrize("status", ["Finalizado", "Open", "", "Listo"])
def test_other_statuses_have_no_badge(status):
    assert status_badge_class(status) is None


def test_known_status_is_drawn_as_a_colored_badge(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    serve_story(fake_jira, status="Bloqueado", status_category="indeterminate")
    make_person(session, "Ana Gómez", ANA_ACCOUNT)

    cells = row_cells(new_jira_client(history_jql=HISTORY_JQL).get(HISTORY_PATH).text)

    assert len(cells) == 1
    assert cells[0][STATE_COLUMN] == '<span class="c-badge c-badge--caution">Bloqueado</span>'


def test_other_status_is_drawn_as_plain_text(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    serve_story(fake_jira, status="Open")
    make_person(session, "Ana Gómez", ANA_ACCOUNT)

    cells = row_cells(new_jira_client(history_jql=HISTORY_JQL).get(HISTORY_PATH).text)

    assert len(cells) == 1
    assert cells[0][STATE_COLUMN] == "Open"


def test_created_date_is_shown_in_santiago_time(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    serve_story(fake_jira)
    make_person(session, "Ana Gómez", ANA_ACCOUNT)

    cells = row_cells(new_jira_client(history_jql=HISTORY_JQL).get(HISTORY_PATH).text)

    assert len(cells) == 1
    assert cells[0][CREATED_COLUMN].strip() == CREATED_TEXT


def test_person_without_stories_has_an_empty_tab_with_the_empty_text(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    make_person(session, "Ana Gómez", ANA_ACCOUNT)
    make_person(session, "Zoe Díaz", ZOE_ACCOUNT)
    fake_jira.search_body = {"issues": [issue_json("HIST-1")]}

    html = new_jira_client(history_jql=HISTORY_JQL).get(HISTORY_PATH).text

    assert "Zoe Díaz (0)" in labels_of(html)
    zoe_panel = panels_of(html)[1]
    assert NO_STORIES_TEXT in zoe_panel
    assert "<table" not in zoe_panel


CLOSED_CLAUSE = (
    '(statusCategory != Done OR (resolutiondate >= "2026-12-01" AND resolutiondate < "2026-12-06"))'
)


def test_closed_included_adds_the_combined_clause_to_the_history_jql(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    params = {"include_closed": "on", "date_from": "2026-12-01", "date_to": "2026-12-05"}

    response = new_jira_client(history_jql=HISTORY_JQL).get(HISTORY_PATH, params=params)

    assert response.status_code == OK_STATUS
    jql = fake_jira.jqls()[0]
    assert HISTORY_JQL in jql
    assert CLOSED_CLAUSE in jql
    assert 'value="2026-12-01"' in response.text
    assert 'name="include_closed" value="on" checked' in response.text


def test_the_dates_alone_do_not_change_the_open_jql_and_the_hint_is_shown(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = new_jira_client(history_jql=HISTORY_JQL).get(
        HISTORY_PATH, params={"date_from": "2026-01-01", "date_to": "2026-01-31"}
    )

    assert "resolutiondate" not in fake_jira.jqls()[0]
    assert "statusCategory != Done ORDER BY" in fake_jira.jqls()[0]
    assert "Las fechas se aplican a los tickets cerrados." in response.text
    assert 'name="include_closed" value="on" checked' not in response.text


@pytest.mark.parametrize(
    "params",
    [
        {"date_from": "2026-02-30"},
        {"date_from": "2026-12-10", "date_to": "2026-12-01"},
        {"date_from": "2024-01-01", "date_to": "2026-11-20"},
        {"include_closed": "yes"},
    ],
    ids=["impossible", "reversed", "too-long", "bad-checkbox"],
)
def test_invalid_filters_answer_400_without_calling_jira(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, params: dict[str, str]
):
    response = new_jira_client(history_jql=HISTORY_JQL).get(HISTORY_PATH, params=params)

    assert response.status_code == BAD_REQUEST_STATUS
    assert fake_jira.requests == []


def test_invalid_dates_with_htmx_answer_200_with_the_alert_inside_the_results(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = new_jira_client(history_jql=HISTORY_JQL).get(
        HISTORY_PATH,
        params={"date_from": "2026-12-10", "date_to": "2026-12-01"},
        headers={"HX-Request": "true"},
    )

    assert response.status_code == OK_STATUS
    results = response.text.split(f'id="{RESULTS_ID}"', 1)[1]
    assert INVALID_FILTER_TEXT in results
    assert 'class="c-alert c-alert--danger"' in results
    assert fake_jira.requests == []


def test_the_old_filter_parameter_is_ignored(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = new_jira_client(history_jql=HISTORY_JQL).get(
        HISTORY_PATH, params={"filter": "current_year"}
    )

    assert response.status_code == OK_STATUS
    assert "startOfYear()" not in fake_jira.jqls()[0]


def test_without_a_filter_it_uses_open_and_shows_the_current_week(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    html = new_jira_client(history_jql=HISTORY_JQL).get(HISTORY_PATH).text

    assert "statusCategory != Done" in fake_jira.jqls()[0]
    assert 'name="date_from" value="2026-11-16"' in html
    assert 'name="date_to" value="2026-11-22"' in html
    assert 'name="filter"' not in html


def test_filter_form_uses_htmx_and_keeps_the_selector_outside_the_results(
    new_jira_client: JiraClientFactory,
):
    html = new_jira_client(history_jql=HISTORY_JQL).get(HISTORY_PATH).text

    forms = [
        element["attrs"]
        for element in parse_elements(html, "form")
        if element["attrs"].get("hx-get") == HISTORY_PATH  # type: ignore[union-attr]
    ]
    assert len(forms) == 1
    attrs = forms[0]
    assert attrs["hx-trigger"] == "change"  # type: ignore[index]
    assert attrs["hx-select"] == f"#{RESULTS_ID}"  # type: ignore[index]
    assert attrs["hx-target"] == f"#{RESULTS_ID}"  # type: ignore[index]
    assert attrs["hx-swap"] == "outerHTML"  # type: ignore[index]
    assert attrs["hx-push-url"] == "true"  # type: ignore[index]
    assert attrs["action"] == HISTORY_PATH  # type: ignore[index]
    assert html.count(f'id="{RESULTS_ID}"') == 1
    assert html.index('name="date_from"') < html.index(f'id="{RESULTS_ID}"')
    assert re.search(r"<noscript>.*?<button[^>]*>Filtrar</button>.*?</noscript>", html, re.DOTALL)


def test_headings_name_the_page_and_the_cards(new_jira_client: JiraClientFactory):
    html = new_jira_client(history_jql=HISTORY_JQL).get(HISTORY_PATH).text

    assert "<h1>Historias</h1>" in html
    assert 'id="history-filters-heading"' in html
    assert re.search(r'id="history-stories-heading">Historias de Jira</h2>', html)


def test_htmx_request_gets_the_same_full_page(new_jira_client: JiraClientFactory):
    client = new_jira_client(history_jql=HISTORY_JQL)

    plain_page = client.get(HISTORY_PATH).text
    htmx_page = client.get(HISTORY_PATH, headers={"HX-Request": "true"}).text

    assert htmx_page == plain_page
    assert "<h1>Historias</h1>" in htmx_page


def test_without_history_jql_it_says_so_and_never_calls_jira(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = new_jira_client().get(HISTORY_PATH)

    assert response.status_code == OK_STATUS
    assert NO_HISTORY_JQL_TEXT in response.text
    assert NOT_CONFIGURED_TEXT not in response.text
    assert "c-tabs" not in response.text
    assert fake_jira.requests == []


def test_without_jira_it_says_jira_is_not_configured(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = new_jira_client(configured=False).get(HISTORY_PATH)

    assert response.status_code == OK_STATUS
    assert NOT_CONFIGURED_TEXT in response.text
    assert NO_HISTORY_JQL_TEXT not in response.text
    assert fake_jira.requests == []


def test_credentials_error_shows_a_danger_alert_without_the_token(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_status = 401
    fake_jira.search_body = {}

    response = new_jira_client(history_jql=HISTORY_JQL).get(HISTORY_PATH)

    assert response.status_code == OK_STATUS
    assert AUTH_TEXT in response.text
    assert 'class="c-alert c-alert--danger"' in response.text
    assert TOKEN_VALUE not in response.text
    assert "c-tabs" not in response.text


def test_stale_snapshot_keeps_the_tabs_and_shows_a_warning(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    make_person(session, "Ana Gómez", ANA_ACCOUNT)
    new_jira_client(history_jql=HISTORY_JQL, now=NOW).get(HISTORY_PATH)
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    html = new_jira_client(history_jql=HISTORY_JQL, now=LATER).get(HISTORY_PATH).text

    assert STALE_TEXT in html
    assert 'class="c-alert c-alert--warning"' in html
    assert labels_of(html)


def test_summary_is_escaped(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    serve_story(fake_jira, summary=RAW_SUMMARY)
    make_person(session, "Ana Gómez", ANA_ACCOUNT)

    html = new_jira_client(history_jql=HISTORY_JQL).get(HISTORY_PATH).text

    assert RAW_SUMMARY not in html
    assert ESCAPED_SUMMARY in html


def test_foreign_host_is_rejected_by_the_middleware(new_jira_client: JiraClientFactory):
    response = new_jira_client(history_jql=HISTORY_JQL).get(
        HISTORY_PATH, headers={"Host": "evil.example"}
    )

    assert response.status_code == BAD_REQUEST_STATUS


def test_post_is_not_allowed(new_jira_client: JiraClientFactory, app_url: str):
    response = new_jira_client(history_jql=HISTORY_JQL).post(
        HISTORY_PATH, headers={"Origin": app_url}
    )

    assert response.status_code == METHOD_NOT_ALLOWED_STATUS


def test_history_page_hides_dismissed_stories_and_does_not_count_them(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    make_person(session, "Ana Gómez", ANA_ACCOUNT)
    fake_jira.search_body = {
        "issues": [
            issue_json("HIST-1", status="Desestimado"),
            issue_json("HIST-2", status=" rechazado "),
            issue_json("HIST-3", status="En curso"),
        ]
    }

    html = new_jira_client(history_jql=HISTORY_JQL).get(HISTORY_PATH).text

    assert "HIST-3" in html
    assert "HIST-1" not in html
    assert "HIST-2" not in html
    assert labels_of(html) == ["Ana Gómez (1)", "Sin asignar (0)"]


def test_history_ignores_the_tab_parameter_and_marks_only_the_first_radio(
    new_jira_client: JiraClientFactory, session: Session
):
    make_person(session, "Ana Gómez", ANA_ACCOUNT)

    html = (
        new_jira_client(history_jql=HISTORY_JQL)
        .get(HISTORY_PATH, params={"history-tab": "unassigned"})
        .text
    )

    radios = [
        element["attrs"]
        for element in parse_elements(html, "input")
        if has_class(element["attrs"], "c-tabs__radio")  # type: ignore[arg-type]
    ]
    assert ["checked" in radio for radio in radios] == [True, False, False]


def test_history_has_no_refresh_element_nor_every_trigger(
    new_jira_client: JiraClientFactory, session: Session
):
    make_person(session, "Ana Gómez", ANA_ACCOUNT)

    html = new_jira_client(history_jql=HISTORY_JQL).get(HISTORY_PATH).text

    ids = [element["attrs"].get("id") for element in parse_elements(html, "div")]
    triggers = [
        str(element["attrs"].get("hx-trigger"))
        for tag in ("form", "div", "section")
        for element in parse_elements(html, tag)
    ]
    assert "incidents-refresh" not in ids
    assert not any("every" in trigger for trigger in triggers)


def test_history_with_the_priority_label_has_no_priority_column_nor_check(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    make_person(session, "Ana Gómez", ANA_ACCOUNT)
    serve_story(fake_jira, labels=["LLT_Priorizado"])

    html = (
        new_jira_client(history_jql=HISTORY_JQL, priority_label="LLT_Priorizado")
        .get(HISTORY_PATH)
        .text
    )

    headings = [plain(match) for match in HEADER_PATTERN.findall(html)]
    assert headings[: len(EXPECTED_HEADERS)] == EXPECTED_HEADERS
    assert "Prioridad" not in html
    assert 'data-icon="check"' not in html
