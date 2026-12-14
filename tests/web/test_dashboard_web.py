"""The dashboard page: filters, per-person table, totals that match the stats, and the menu."""

import datetime as dt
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
UNASSIGNED_SECTION_MARK = 'id="dashboard-unassigned-heading"'
UNASSIGNED_HEADERS = ["Clave", "Resumen", "Tipo", "Estado", "Creación"]
CREATED_TEXT = "01-11-2026 10:00"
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
    """Return the rows of the per-person table, the section before the unassigned one."""
    people_html = html.split(UNASSIGNED_SECTION_MARK, 1)[0]
    return [
        [TAG_PATTERN.sub("", cell).strip() for cell in CELL_PATTERN.findall(row)]
        for row in ROW_PATTERN.findall(people_html)
    ]


def unassigned_rows(html: str) -> list[list[str]]:
    """Return the rows of the unassigned table, or an empty list when it is not drawn."""
    if UNASSIGNED_SECTION_MARK not in html:
        return []
    section = html.split(UNASSIGNED_SECTION_MARK, 1)[1]
    return [
        [TAG_PATTERN.sub("", cell).strip() for cell in CELL_PATTERN.findall(row)]
        for row in ROW_PATTERN.findall(section)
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


def unassigned_replies() -> dict[str, Any]:
    """Open tickets and stories: assigned, unassigned and dismissed-unassigned ones."""
    return {
        TICKETS_RESOLVED: body(),
        TICKETS_OPEN: body(
            issue_json("OPS-30", account_id=None, status="Bloqueado"),
            issue_json("OPS-31", ANA_ACCOUNT, "Ana"),
            issue_json("OPS-32", account_id=None, status="Desestimado", status_category="done"),
        ),
        STORIES_RESOLVED: body(),
        STORIES_OPEN: body(
            issue_json("HIST-30", account_id=None, status="En QA"),
            issue_json("HIST-31", ANA_ACCOUNT, "Ana"),
        ),
    }


def test_the_unassigned_section_lists_open_tickets_and_stories_with_links(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = unassigned_replies()

    html = get_dashboard(new_jira_client(now=WEDNESDAY, history_jql=HISTORY_JQL)).text

    section = html.split(UNASSIGNED_SECTION_MARK, 1)[1]
    assert html.index("dashboard-people-heading") < html.index(UNASSIGNED_SECTION_MARK)
    assert 'class="c-stats-heading"' in html.split(UNASSIGNED_SECTION_MARK, 1)[1][:80]
    rows = unassigned_rows(html)
    assert rows[0] == UNASSIGNED_HEADERS
    assert rows[1:] == [
        ["HIST-30", "Summary of HIST-30", "Historia", "En QA", CREATED_TEXT],
        ["OPS-30", "Summary of OPS-30", "Ticket", "Bloqueado", CREATED_TEXT],
    ]
    assert 'href="https://acme.atlassian.net/browse/OPS-30"' in section
    assert 'target="_blank"' in section
    assert 'rel="noopener noreferrer"' in section
    assert '<td class="c-ticket-summary">' in section


def test_the_unassigned_rows_match_the_unassigned_row_of_the_people_table(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = unassigned_replies()

    html = get_dashboard(new_jira_client(now=WEDNESDAY, history_jql=HISTORY_JQL)).text

    people = {row[0]: row for row in table_rows(html)}
    kinds = [row[2] for row in unassigned_rows(html)[1:]]
    assert str(kinds.count("Ticket")) == people[ui_messages.UNASSIGNED_HEADING][1]
    assert str(kinds.count("Historia")) == people[ui_messages.UNASSIGNED_HEADING][3]


def test_the_unassigned_section_survives_a_hot_cache_and_htmx(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = unassigned_replies()
    client = new_jira_client(now=WEDNESDAY, history_jql=HISTORY_JQL)
    get_dashboard(client)
    searches = len(fake_jira.requests)

    response = client.get(
        DASHBOARD_PATH,
        params={"date_from": "2026-11-02", "date_to": "2026-11-08"},
        headers={"HX-Request": "true"},
    )

    assert len(fake_jira.requests) == searches + 2
    assert len(unassigned_rows(response.text)) == 3


def test_without_unassigned_issues_the_section_says_so_and_draws_no_table(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = {
        TICKETS_RESOLVED: body(),
        TICKETS_OPEN: body(issue_json("OPS-31", ANA_ACCOUNT, "Ana")),
        STORIES_RESOLVED: body(),
        STORIES_OPEN: body(),
    }

    html = get_dashboard(new_jira_client(now=WEDNESDAY, history_jql=HISTORY_JQL)).text

    assert ui_messages.NO_UNASSIGNED_TEXT in html
    assert unassigned_rows(html) == []


def test_without_history_jql_the_unassigned_table_has_only_tickets(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = unassigned_replies()

    html = get_dashboard(new_jira_client(now=WEDNESDAY)).text

    assert [row[2] for row in unassigned_rows(html)[1:]] == ["Ticket"]


def test_a_failed_story_search_keeps_the_ticket_rows_and_alerts(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    replies_ = unassigned_replies()
    replies_[STORIES_OPEN] = httpx.Response(500)
    fake_jira.search_by_jql = replies_

    html = get_dashboard(new_jira_client(now=WEDNESDAY, history_jql=HISTORY_JQL)).text

    assert [row[0] for row in unassigned_rows(html)[1:]] == ["OPS-30"]
    assert "c-alert--danger" in html


def test_without_jira_the_unassigned_section_is_not_drawn(new_jira_client: JiraClientFactory):
    html = get_dashboard(new_jira_client(configured=False, now=WEDNESDAY)).text

    assert UNASSIGNED_SECTION_MARK not in html
    assert ui_messages.JIRA_NOT_CONFIGURED_TEXT in html
