"""The dashboard page: filters, per-person table, totals that match the stats, and the menu."""

import datetime as dt
import json
import re
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from jira_fakes import ANA_ACCOUNT, ZOE_ACCOUNT, FakeJira, issue_json
from person_sql import set_account
from radar_equipo.domain import catalog
from radar_equipo.web import ui_messages

type JiraClientFactory = Callable[..., TestClient]

OK_STATUS = 200
BAD_REQUEST = 400
METHOD_NOT_ALLOWED = 405
DASHBOARD_PATH = "/dashboard"
STATS_PATH = "/stats"
WEDNESDAY = dt.datetime(2026, 11, 11, 15, 0)
WEEK = {"date_from": "2026-11-09", "date_to": "2026-11-15"}
HISTORY_JQL = "project = HIST"
TICKETS_RESOLVED = "(project = OPS) AND resolutiondate"
TICKETS_OPEN = "(project = OPS) AND statusCategory"
STORIES_RESOLVED = "(project = HIST) AND resolutiondate"
STORIES_OPEN = "(project = HIST) AND statusCategory"
HEADERS = [
    "Persona",
    "Tickets abiertos",
    "Tickets resueltos",
    "Historias abiertas",
    "Historias resueltas",
]
ROW_PATTERN = re.compile(r"<tr[^>]*>(.*?)</tr>", re.DOTALL)
CELL_PATTERN = re.compile(r"<t[hd][^>]*>(.*?)</t[hd]>", re.DOTALL)
TAG_PATTERN = re.compile(r"<[^>]+>")
CARD_PATTERN = re.compile(
    r'<article class="c-card c-stat c-stat--[a-z]+">(.*?)</article>', re.DOTALL
)
HX_ATTRIBUTES = [
    'hx-get="/dashboard"',
    'hx-trigger="change"',
    'hx-select="#dashboard-results"',
    'hx-target="#dashboard-results"',
    'hx-swap="outerHTML"',
    'hx-push-url="true"',
]
INVALID_RANGES = [
    {"date_from": "no-fecha"},
    {"date_from": "2026-11-15", "date_to": "2026-11-09"},
]


def resolved_on(day: int) -> str:
    return f"2026-11-{day:02d}T12:00:00.000-0300"


def body(*issues: dict[str, Any]) -> dict[str, Any]:
    return {"issues": list(issues)}


def replies() -> dict[str, Any]:
    return {
        TICKETS_RESOLVED: body(
            issue_json(
                "OPS-10",
                account_id=None,
                status="Done",
                status_category="done",
                resolved=resolved_on(9),
            ),
            issue_json(
                "OPS-11",
                ANA_ACCOUNT,
                "Ana",
                status="Done",
                status_category="done",
                resolved=resolved_on(10),
            ),
            issue_json(
                "OPS-12",
                ZOE_ACCOUNT,
                "Zoe",
                status="Done",
                status_category="done",
                resolved=resolved_on(13),
            ),
            issue_json(
                "OPS-13", status=" Desestimado ", status_category="done", resolved=resolved_on(11)
            ),
        ),
        TICKETS_OPEN: body(
            issue_json("OPS-20", ANA_ACCOUNT, "Ana", status="En Deploy", status_category="new"),
            issue_json(
                "OPS-21", account_id=None, status="Bloqueado", status_category="indeterminate"
            ),
            issue_json("OPS-22", ZOE_ACCOUNT, "Zoe", status="Weird", status_category=""),
        ),
        STORIES_RESOLVED: body(
            issue_json(
                "HIST-1",
                account_id=None,
                status="Done",
                status_category="done",
                resolved=resolved_on(12),
            )
        ),
        STORIES_OPEN: body(
            issue_json(
                "HIST-2", ANA_ACCOUNT, "Ana", status="En QA", status_category="indeterminate"
            )
        ),
    }


def table_rows(html: str) -> list[list[str]]:
    return [
        [TAG_PATTERN.sub("", cell).strip() for cell in CELL_PATTERN.findall(row)]
        for row in ROW_PATTERN.findall(html)
    ]


def register_person(session: Session, name: str, account_id: str):
    person = catalog.create_person(session, name)
    set_account(session, person.id, account_id)
    return person


def get_dashboard(client: TestClient, status: int = OK_STATUS, **params: str):
    response = client.get(DASHBOARD_PATH, params=params or WEEK)
    assert response.status_code == status
    return response


def test_default_range_is_the_current_week_and_the_table_has_the_five_columns(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = replies()

    response = new_jira_client(now=WEDNESDAY, history_jql=HISTORY_JQL).get(DASHBOARD_PATH)

    assert response.status_code == OK_STATUS
    assert 'value="2026-11-09"' in response.text
    assert 'value="2026-11-15"' in response.text
    assert table_rows(response.text)[0] == HEADERS
    assert "c-app-header" in response.text


def test_rows_use_active_catalog_people_with_unassigned_after_and_total_last(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    register_person(session, "Ana Pérez", ANA_ACCOUNT)
    fake_jira.search_by_jql = replies()

    response = get_dashboard(new_jira_client(now=WEDNESDAY, history_jql=HISTORY_JQL))

    rows = table_rows(response.text)[1:]
    assert rows == [
        ["Ana Pérez", "1", "1", "1", "0"],
        [ui_messages.UNASSIGNED_HEADING, "1", "1", "0", "1"],
        [ui_messages.TOTAL_HEADING, "2", "2", "1", "1"],
    ]
    assert "Zoe" not in response.text
    assert '<th scope="row"' in response.text
    assert "c-stats-total-row" in response.text


def test_an_inactive_catalog_person_has_no_row_under_any_name(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    register_person(session, "Ana Pérez", ANA_ACCOUNT)
    zoe = register_person(session, "Zoe Catálogo", ZOE_ACCOUNT)
    catalog.deactivate_person(session, zoe.id)
    fake_jira.search_by_jql = replies()

    response = get_dashboard(new_jira_client(now=WEDNESDAY, history_jql=HISTORY_JQL))

    assert [row[0] for row in table_rows(response.text)[1:]] == [
        "Ana Pérez",
        ui_messages.UNASSIGNED_HEADING,
        ui_messages.TOTAL_HEADING,
    ]
    assert "Zoe" not in response.text


def test_stats_keeps_the_catalog_name_of_an_inactive_person(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    zoe = register_person(session, "Zoe Catálogo", ZOE_ACCOUNT)
    catalog.deactivate_person(session, zoe.id)
    fake_jira.search_by_jql = replies()

    response = new_jira_client(now=WEDNESDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    assert "Zoe Catálogo" in response.text


@pytest.mark.parametrize("params", INVALID_RANGES)
def test_an_invalid_range_is_a_400_without_searching_jira(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, params: dict[str, str]
):
    response = get_dashboard(new_jira_client(now=WEDNESDAY), BAD_REQUEST, **params)

    assert response.status_code == BAD_REQUEST
    assert ui_messages.INVALID_DATE_RANGE_ERROR in response.text
    assert fake_jira.requests == []


@pytest.mark.parametrize("params", INVALID_RANGES)
def test_an_invalid_range_with_htmx_is_a_200_alert_inside_the_results(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, params: dict[str, str]
):
    client = new_jira_client(now=WEDNESDAY)

    response = client.get(DASHBOARD_PATH, params=params, headers={"HX-Request": "true"})

    assert response.status_code == OK_STATUS
    results = response.text.split('id="dashboard-results"', 1)[1]
    assert "c-alert--danger" in results
    assert ui_messages.INVALID_DATE_RANGE_ERROR in results
    assert fake_jira.requests == []


def test_the_filter_form_uses_htmx_and_keeps_filter_inside_noscript(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = replies()

    html = get_dashboard(new_jira_client(now=WEDNESDAY, history_jql=HISTORY_JQL)).text

    for attribute in HX_ATTRIBUTES:
        assert attribute in html
    noscript = html.split("<noscript>", 1)[1].split("</noscript>", 1)[0]
    assert "Filtrar" in noscript
    assert html.count("Filtrar") == 1


def test_a_second_request_with_the_same_range_makes_no_new_search(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = replies()
    client = new_jira_client(now=WEDNESDAY, history_jql=HISTORY_JQL)
    get_dashboard(client)
    searches = len(fake_jira.requests)

    get_dashboard(client)

    assert searches > 0
    assert len(fake_jira.requests) == searches


def test_totals_match_the_cards_of_the_stats_page(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    register_person(session, "Ana Pérez", ANA_ACCOUNT)
    register_person(session, "Zoe Catálogo", ZOE_ACCOUNT)
    fake_jira.search_by_jql = replies()
    client = new_jira_client(now=WEDNESDAY, history_jql=HISTORY_JQL)

    dashboard = table_rows(get_dashboard(client).text)[-1]
    cards = {
        lines[-1]: lines[0]
        for lines in (
            [part.strip() for part in TAG_PATTERN.sub("\n", card).split("\n") if part.strip()]
            for card in CARD_PATTERN.findall(client.get(STATS_PATH, params=WEEK).text)
        )
        if len(lines) >= 2
    }

    assert dashboard[2] == cards["Tickets resueltos"]
    assert dashboard[4] == cards["Historias finalizadas"]


def test_total_of_open_tickets_equals_the_pending_card_of_the_stats_page(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    register_person(session, "Ana Pérez", ANA_ACCOUNT)
    register_person(session, "Zoe Catálogo", ZOE_ACCOUNT)
    fake_jira.search_by_jql = replies()
    client = new_jira_client(now=WEDNESDAY, history_jql=HISTORY_JQL)

    total = table_rows(get_dashboard(client).text)[-1][1]

    stats = client.get(STATS_PATH, params=WEEK).text
    assert f">{total}</" in stats.split("Tickets pendientes", 1)[0].rsplit("<article", 1)[1]


def test_without_history_jql_the_story_columns_are_dashes_and_say_why(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = replies()

    response = get_dashboard(new_jira_client(now=WEDNESDAY))

    total = table_rows(response.text)[-1]
    assert total[3:] == [ui_messages.EMPTY_CELL_TEXT, ui_messages.EMPTY_CELL_TEXT]
    assert ui_messages.STORIES_NOT_CONFIGURED_TEXT in response.text


def test_without_jira_the_page_says_so_and_draws_no_table(new_jira_client: JiraClientFactory):
    response = get_dashboard(new_jira_client(configured=False, now=WEDNESDAY))

    assert response.status_code == OK_STATUS
    assert ui_messages.JIRA_NOT_CONFIGURED_TEXT in response.text
    assert "<table" not in response.text


def test_the_menu_marks_the_dashboard_with_its_icon_after_stats(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = replies()

    html = get_dashboard(new_jira_client(now=WEDNESDAY, history_jql=HISTORY_JQL)).text

    link = re.search(r'<a [^>]*href="/dashboard"[^>]*>.*?</a>', html, re.DOTALL)
    assert link is not None
    assert 'aria-current="page"' in link.group(0)
    assert 'data-icon="dashboard"' in link.group(0)
    assert html.index('href="/stats"') < html.index('href="/dashboard"')


def test_post_is_not_allowed_and_a_foreign_host_is_rejected(new_jira_client: JiraClientFactory):
    client = new_jira_client(now=WEDNESDAY)

    posted = client.post(DASHBOARD_PATH, headers={"Origin": "http://127.0.0.1:8000"})
    foreign = client.get(DASHBOARD_PATH, headers={"Host": "evil.example"})

    assert posted.status_code == METHOD_NOT_ALLOWED
    assert foreign.status_code == BAD_REQUEST


AGENT_LABEL = "llt_ai_resolved"
RESOLUTION_ANCHOR = 'id="dashboard-resolution-heading"'


def label_replies() -> dict[str, Any]:
    data = replies()
    resolved = [
        issue_json(
            "OPS-30",
            status="Done",
            status_category="done",
            resolved=resolved_on(10),
            labels=[AGENT_LABEL],
        ),
        issue_json("OPS-31", status="Done", status_category="done", resolved=resolved_on(11)),
    ]
    data[TICKETS_RESOLVED] = body(*data[TICKETS_RESOLVED]["issues"], *resolved)
    return data


def resolution_rows(html: str) -> list[list[str]]:
    section = html.split(RESOLUTION_ANCHOR, 1)[1].split("</section>", 1)[0]
    return table_rows(section)


def test_resolution_section_compares_agents_and_people(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = label_replies()
    client = new_jira_client(now=WEDNESDAY, history_jql=HISTORY_JQL, agent_label=AGENT_LABEL)

    html = get_dashboard(client).text

    rows = resolution_rows(html)
    assert rows[0] == ["Tipo", "Grupo", "Tickets", "Mediana", "Promedio"]
    assert [row[:2] for row in rows[1:]] == [
        ["Bloqueo de documentos", "Resueltos por agentes"],
        ["Bloqueo de documentos", "Resueltos por personas"],
        ["Bloqueo de mail", "Resueltos por agentes"],
        ["Bloqueo de mail", "Resueltos por personas"],
        ["Otros", "Resueltos por agentes"],
        ["Otros", "Resueltos por personas"],
    ]
    assert [row[2] for row in rows[1:]] == ["0", "0", "0", "0", "1", "4"]
    assert html.index("dashboard-people-heading") < html.index(RESOLUTION_ANCHOR)
    assert "Tiempos de resolución" in html


def test_resolution_counts_match_the_stats_cards(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = label_replies()
    client = new_jira_client(now=WEDNESDAY, history_jql=HISTORY_JQL, agent_label=AGENT_LABEL)

    rows = resolution_rows(get_dashboard(client).text)
    stats = client.get(STATS_PATH, params=WEEK).text

    assert sum(int(row[2]) for row in rows[1:]) == 5
    assert re.search(r"c-stat__value[^>]*>5<", stats)
    assert re.search(r"c-stat__value[^>]*>1<", stats)


def test_no_resolution_section_without_the_label(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = label_replies()

    html = get_dashboard(new_jira_client(now=WEDNESDAY, history_jql=HISTORY_JQL)).text

    assert RESOLUTION_ANCHOR not in html


def test_no_resolution_section_without_jira(new_jira_client: JiraClientFactory):
    html = get_dashboard(new_jira_client(configured=False, agent_label=AGENT_LABEL)).text

    assert RESOLUTION_ANCHOR not in html


def test_resolution_section_shows_dashes_and_alert_when_resolved_search_fails(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    data = label_replies()
    data[TICKETS_RESOLVED] = httpx.Response(500)
    fake_jira.search_by_jql = data
    client = new_jira_client(now=WEDNESDAY, history_jql=HISTORY_JQL, agent_label=AGENT_LABEL)

    html = get_dashboard(client).text

    rows = resolution_rows(html)
    assert len(rows) == 7
    assert all(row[2:] == [ui_messages.EMPTY_CELL_TEXT] * 3 for row in rows[1:])
    assert "c-alert c-alert--danger" in html.split(RESOLUTION_ANCHOR, 1)[1]


def test_resolution_section_with_a_warm_cache_makes_no_new_search(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = label_replies()
    client = new_jira_client(now=WEDNESDAY, history_jql=HISTORY_JQL, agent_label=AGENT_LABEL)
    get_dashboard(client)
    searches = len(fake_jira.requests)

    get_dashboard(client)

    assert len(fake_jira.requests) == searches


def test_resolution_section_is_inside_the_results_for_htmx(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = label_replies()
    client = new_jira_client(now=WEDNESDAY, history_jql=HISTORY_JQL, agent_label=AGENT_LABEL)

    response = client.get(
        DASHBOARD_PATH,
        params={"date_from": "2026-11-10", "date_to": "2026-11-10"},
        headers={"HX-Request": "true"},
    )

    results = response.text.split('id="dashboard-results"', 1)[1]
    assert RESOLUTION_ANCHOR in results
    assert resolution_rows(response.text)[5][:3] == ["Otros", "Resueltos por agentes", "1"]


def test_mail_ticket_resolved_by_an_agent_falls_in_the_mail_agents_row(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    data = label_replies()
    mail_ticket = issue_json(
        "OPS-32",
        status="Done",
        status_category="done",
        resolved=resolved_on(10),
        labels=[AGENT_LABEL, "LLT_Bloqueo_Mail"],
    )
    data[TICKETS_RESOLVED] = body(*data[TICKETS_RESOLVED]["issues"], mail_ticket)
    fake_jira.search_by_jql = data
    client = new_jira_client(now=WEDNESDAY, history_jql=HISTORY_JQL, agent_label=AGENT_LABEL)

    rows = resolution_rows(get_dashboard(client).text)

    assert rows[3][:3] == ["Bloqueo de mail", "Resueltos por agentes", "1"]


DEPLOYED_ON_THE_10TH = "2026-11-10T09:00:00.000-0300"
RESOLUTION_WARNING = "c-alert c-alert--warning"


def deploy_all(data: dict[str, Any]) -> dict[str, Any]:
    for raw in data[TICKETS_RESOLVED]["issues"]:
        raw["changelog"] = issue_json("X", deployed=DEPLOYED_ON_THE_10TH)["changelog"]
    return data


def resolution_section(html: str) -> str:
    return html.split(RESOLUTION_ANCHOR, 1)[1].split("</section>", 1)[0]


def test_resolution_section_explains_the_measure_and_warns_about_missing_deploys(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = label_replies()
    client = new_jira_client(now=WEDNESDAY, history_jql=HISTORY_JQL, agent_label=AGENT_LABEL)

    section = resolution_section(get_dashboard(client).text)

    assert ui_messages.DASHBOARD_RESOLUTION_HINT in section
    assert "creación" in section
    assert "«En Deploy»" in section
    assert RESOLUTION_WARNING in section
    assert "5 tickets no tienen fecha de paso a «En Deploy»" in section


def test_resolution_section_measures_up_to_the_first_deploy_and_has_no_warning(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = deploy_all(label_replies())
    client = new_jira_client(now=WEDNESDAY, history_jql=HISTORY_JQL, agent_label=AGENT_LABEL)

    html = get_dashboard(client).text

    rows = resolution_rows(html)
    assert rows[5][2:] == ["1", "8 d 23 h", "8 d 23 h"]
    assert RESOLUTION_WARNING not in resolution_section(html)


def test_resolution_section_requests_the_changelog_of_the_resolved_tickets_only(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = label_replies()
    client = new_jira_client(now=WEDNESDAY, history_jql=HISTORY_JQL, agent_label=AGENT_LABEL)

    get_dashboard(client)

    expanded = [
        json.loads(request.content)["jql"]
        for request in fake_jira.requests
        if json.loads(request.content).get("expand") == "changelog"
    ]
    assert len(expanded) == 1
    assert expanded[0].startswith(TICKETS_RESOLVED)


def test_no_resolution_hint_or_warning_without_the_label(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = label_replies()

    html = get_dashboard(new_jira_client(now=WEDNESDAY, history_jql=HISTORY_JQL)).text

    assert ui_messages.DASHBOARD_RESOLUTION_HINT not in html
    assert "no tienen fecha de paso" not in html
