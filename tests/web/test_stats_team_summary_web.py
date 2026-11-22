"""Jira summary of the stats screen: figures, resolved by day and person, Warroom and source."""

import datetime as dt
import re
from collections.abc import Callable
from typing import Any

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from jira_fakes import ANA_ACCOUNT, JIRA_URL, ZOE_ACCOUNT, FakeJira, issue_json
from person_sql import set_account
from radar_equipo.domain import catalog, records

type JiraClientFactory = Callable[..., TestClient]

OK_STATUS = 200
SERVICE_UNAVAILABLE = 503
STATS_PATH = "/stats"
FRIDAY = dt.datetime(2026, 11, 13, 15, 0)
LATER = FRIDAY + dt.timedelta(minutes=10)
WEEK = {"period": "current_week"}
YEAR = {"period": "current_year"}
HISTORY_JQL = "project = HIST"
TICKETS_RESOLVED = "(project = OPS) AND resolutiondate"
TICKETS_OPEN = "(project = OPS) AND statusCategory"
STORIES_RESOLVED = "(project = HIST) AND resolutiondate"
STORIES_OPEN = "(project = HIST) AND statusCategory"
SUMMARY_ID = "stats-jira-summary-heading"
DAY_ID = "stats-resolved-day-heading"
PERSON_ID = "stats-resolved-person-heading"
WARROOM_ID = "stats-warroom-heading"
SOURCE_ID = "stats-source"
ARTICLE_PATTERN = re.compile(r"<article class=\"c-card c-stat\">(.*?)</article>", re.DOTALL)
ROW_PATTERN = re.compile(r"<tr[^>]*>(.*?)</tr>", re.DOTALL)
CELL_PATTERN = re.compile(r"<t[hd][^>]*>(.*?)</t[hd]>", re.DOTALL)
TAG_PATTERN = re.compile(r"<[^>]+>")
NOT_CONFIGURED_TEXT = "Jira no está configurado."
UNAVAILABLE_TEXT = "Jira no respondió."
STORIES_NOT_CONFIGURED_TEXT = "Defina JIRA_JQL_HISTORY para ver las historias."
NO_DATA_TEXT = "Sin datos en el período."
SNAPSHOT_NOTE = "Pendientes: foto del momento de la consulta."
PENDING_NOTE = "2 en deploy · 1 en curso · 1 por hacer · 1 bloqueados · 1 otros"
SOURCE_TEXT = (
    "Fuente: Jira · tickets e historias con fecha de resolución entre el 09/11 y el 15/11/2026"
)
SCRIPT_NAME = "<script>alert(1)</script>"
ESCAPED_SCRIPT = "&lt;script&gt;alert(1)&lt;/script&gt;"
DISMISSED_URL = f"{JIRA_URL}/browse/OPS-13"
WARROOM_LIMIT = 50
EXTRA_EMERGENCIES = 2


def resolved_on(day: int, hour: int = 12) -> str:
    """Return a Jira ``resolutiondate`` of a day of November 2026 in the Santiago offset."""
    return f"2026-11-{day:02d}T{hour:02d}:00:00.000-0300"


def body(*issues: dict[str, Any]) -> dict[str, Any]:
    """Return the body of a search reply with the given issues."""
    return {"issues": list(issues)}


def summary_replies(**overrides: dict[str, Any]) -> dict[str, Any]:
    """Return the replies of the four summary searches of the week of the 9th of November."""
    replies = {
        TICKETS_RESOLVED: body(
            issue_json("OPS-10", status="Done", status_category="done", resolved=resolved_on(9)),
            issue_json("OPS-11", status="Done", status_category="done", resolved=resolved_on(10)),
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
            issue_json("OPS-20", status="En Deploy", status_category="new"),
            issue_json("OPS-21", status="Deploy", status_category="indeterminate"),
            issue_json("OPS-22", status="Bloqueado", status_category="indeterminate"),
            issue_json("OPS-23", status="Working", status_category="indeterminate"),
            issue_json("OPS-24", status="To do", status_category="new"),
            issue_json("OPS-25", status="Weird", status_category=""),
        ),
        STORIES_RESOLVED: body(
            issue_json("HIST-1", status="Done", status_category="done", resolved=resolved_on(12))
        ),
        STORIES_OPEN: body(),
    }
    replies.update(overrides)
    return replies


def section_of(html: str, heading_id: str) -> str:
    """Return the markup from the element that references ``heading_id`` to its ``</section>``."""
    marker = f'aria-labelledby="{heading_id}"'
    assert marker in html, heading_id
    return html.split(marker, 1)[1].split("</section>", 1)[0]


def table_rows(fragment: str) -> list[list[str]]:
    """Return the text of every cell of every row (headers included) of a fragment."""
    return [
        [TAG_PATTERN.sub("", cell).strip() for cell in CELL_PATTERN.findall(row)]
        for row in ROW_PATTERN.findall(fragment)
    ]


def summary_cards(html: str) -> list[str]:
    """Return the four articles of the Jira summary grid."""
    return ARTICLE_PATTERN.findall(section_of(html, SUMMARY_ID))


def card_text(card: str) -> str:
    """Return the visible text of a card, one line per element."""
    return "|".join(
        part.strip() for part in TAG_PATTERN.sub("\n", card).split("\n") if part.strip()
    )


def add_record(session: Session, **overrides: object) -> None:
    """Create a record of the week of the 9th of November, by a new person, with overrides."""
    person = catalog.create_person(session, f"Person {len(catalog.list_people(session))}")
    values: dict[str, object] = {
        "kind": "meeting",
        "date": dt.date(2026, 11, 10),
        "duration_min": 60,
        "person_ids": [person.id],
        "description": "Weekly sync",
    }
    values.update(overrides)
    records.create_record(session, records.RecordInput.model_validate(values), lambda: FRIDAY)


def create_catalog(session: Session) -> None:
    """Create Ana Pérez, linked to Jira, so her tickets show the catalog name."""
    ana = catalog.create_person(session, "Ana Pérez")
    set_account(session, ana.id, ANA_ACCOUNT)


def test_grid_shows_resolved_finished_dismissed_and_pending(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    fake_jira.search_by_jql = summary_replies()

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    cards = [card_text(card) for card in summary_cards(response.text)]
    assert response.status_code == OK_STATUS
    assert cards == [
        "Tickets resueltos|3",
        "Historias finalizadas|1",
        "Tickets desestimados|1",
        f"Tickets pendientes|6|{PENDING_NOTE}|{SNAPSHOT_NOTE}",
    ]


def test_resolved_by_day_has_a_row_per_working_day_of_the_week(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies()

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    section = section_of(response.text, DAY_ID)
    assert 'class="c-table-wrap"' in section
    assert table_rows(section) == [
        ["Día", "Tickets resueltos"],
        ["lun 09/11", "1"],
        ["mar 10/11", "1"],
        ["mié 11/11", "0"],
        ["jue 12/11", "0"],
        ["vie 13/11", "1"],
    ]


def test_resolved_on_a_saturday_adds_its_row(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies(
        **{
            TICKETS_RESOLVED: body(
                issue_json(
                    "OPS-30", status="Done", status_category="done", resolved=resolved_on(14)
                )
            )
        }
    )

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    rows = table_rows(section_of(response.text, DAY_ID))
    assert rows[-1] == ["sáb 14/11", "1"]
    assert len(rows) == 7


def test_resolved_by_day_of_a_year_is_a_row_per_iso_week(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies()

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=YEAR)

    rows = table_rows(section_of(response.text, DAY_ID))
    assert rows[0] == ["Semana", "Tickets resueltos"]
    assert rows[1] == ["Semana del 29/12", "0"]
    assert rows[-1] == ["Semana del 09/11", "3"]


def test_resolved_by_person_uses_catalog_names_most_first(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    create_catalog(session)
    fake_jira.search_by_jql = summary_replies()

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    section = section_of(response.text, PERSON_ID)
    assert 'class="c-table-wrap"' in section
    assert table_rows(section) == [
        ["Persona", "Tickets resueltos"],
        ["Ana Pérez", "2"],
        ["Zoe", "1"],
    ]


def test_warroom_lists_the_emergencies_of_the_period(
    new_jira_client: JiraClientFactory, session: Session
):
    add_record(session, kind="meeting")
    add_record(
        session,
        kind="emergency",
        date=dt.date(2026, 11, 10),
        duration_min=30,
        description="Caída del servicio",
    )
    add_record(
        session,
        kind="emergency",
        date=dt.date(2026, 11, 12),
        duration_min=45,
        description="Falla de pago",
    )
    add_record(session, kind="emergency", date=dt.date(2026, 10, 1))

    response = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK)

    section = section_of(response.text, WARROOM_ID)
    assert '<strong class="c-stat__value">2</strong>' in section
    assert table_rows(section) == [
        ["Fecha", "Duración", "Descripción"],
        ["12/11/2026", "45 min", "Falla de pago"],
        ["10/11/2026", "30 min", "Caída del servicio"],
    ]
    assert " más" not in section


def test_warroom_without_emergencies_says_there_is_no_data(
    new_jira_client: JiraClientFactory, session: Session
):
    add_record(session, kind="meeting")

    response = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK)

    section = section_of(response.text, WARROOM_ID)
    assert '<strong class="c-stat__value">0</strong>' in section
    assert NO_DATA_TEXT in section
    assert "<table" not in section


def test_warroom_lists_at_most_fifty_and_counts_the_rest(
    new_jira_client: JiraClientFactory, session: Session
):
    person = catalog.create_person(session, "Eva")
    for number in range(WARROOM_LIMIT + EXTRA_EMERGENCIES):
        add_record(
            session,
            kind="emergency",
            person_ids=[person.id],
            description=f"Emergency {number}",
        )

    response = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK)

    section = section_of(response.text, WARROOM_ID)
    assert f'<strong class="c-stat__value">{WARROOM_LIMIT + EXTRA_EMERGENCIES}</strong>' in section
    assert len(table_rows(section)) == WARROOM_LIMIT + 1
    assert f"y {EXTRA_EMERGENCIES} más" in section


def test_source_states_the_dates_and_links_every_dismissed_ticket(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies()

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    assert f'id="{SOURCE_ID}"' in response.text
    source = response.text.split(f'id="{SOURCE_ID}"', 1)[1].split("</p>", 1)[0]
    assert SOURCE_TEXT in TAG_PATTERN.sub("", source)
    assert (
        f'<a href="{DISMISSED_URL}" target="_blank" rel="noopener noreferrer">OPS-13</a>' in source
    )


def test_without_history_jql_the_stories_card_says_so_and_stories_are_not_searched(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies()

    response = new_jira_client(now=FRIDAY).get(STATS_PATH, params=WEEK)

    cards = [card_text(card) for card in summary_cards(response.text)]
    assert cards[0] == "Tickets resueltos|3"
    assert cards[1] == f"Historias finalizadas|{STORIES_NOT_CONFIGURED_TEXT}"
    assert cards[3].startswith("Tickets pendientes|6")
    assert not any("HIST" in jql for jql in fake_jira.jqls())
    assert len(fake_jira.requests) == 3


def test_without_jira_the_block_says_it_is_not_configured_and_warroom_still_shows(
    new_jira_client: JiraClientFactory, session: Session
):
    add_record(session, kind="emergency")

    response = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK)

    section = section_of(response.text, SUMMARY_ID)
    assert NOT_CONFIGURED_TEXT in section
    assert "<article" not in section
    assert DAY_ID not in response.text
    assert SOURCE_ID not in response.text
    assert '<strong class="c-stat__value">1</strong>' in section_of(response.text, WARROOM_ID)


def test_jira_down_without_a_snapshot_shows_one_danger_alert_and_no_figures(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    section = section_of(response.text, SUMMARY_ID)
    assert response.status_code == OK_STATUS
    assert section.count('class="c-alert c-alert--danger"') == 1
    assert UNAVAILABLE_TEXT in section
    assert [card_text(card) for card in summary_cards(response.text)] == [
        "Tickets resueltos|—",
        "Historias finalizadas|—",
        "Tickets desestimados|—",
        "Tickets pendientes|—",
    ]
    assert DAY_ID not in response.text
    assert SOURCE_ID not in response.text


def test_stale_snapshot_shows_warning_alerts_in_the_block(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies()
    new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_by_jql = {}
    fake_jira.search_body = {}

    response = new_jira_client(now=LATER, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    section = section_of(response.text, SUMMARY_ID)
    assert 'class="c-alert c-alert--warning"' in section
    assert "Datos del" in section
    assert "c-alert--danger" not in section
    assert summary_cards(response.text)[0].count("<strong") == 1


def test_truncated_snapshot_shows_a_warning_alert(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies(
        **{TICKETS_OPEN: {**body(issue_json("OPS-20")), "nextPageToken": "same"}}
    )

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    section = section_of(response.text, SUMMARY_ID)
    assert 'class="c-alert c-alert--warning"' in section
    assert "Se alcanzó el tope de" in section


def test_a_failing_section_does_not_hide_the_others(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies(
        **{STORIES_RESOLVED: httpx.Response(SERVICE_UNAVAILABLE, json={})}
    )

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    cards = [card_text(card) for card in summary_cards(response.text)]
    assert cards[0] == "Tickets resueltos|3"
    assert cards[1] == "Historias finalizadas|—"
    assert 'class="c-alert c-alert--danger"' in section_of(response.text, SUMMARY_ID)


def test_cold_load_searches_five_times_whatever_the_jira_filter_in_the_url(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies()
    client = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL)

    client.get(STATS_PATH, params={**WEEK, "jira_filter": "open"})

    assert len(fake_jira.requests) == 5


def test_changing_the_period_searches_only_what_depends_on_the_period(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies()
    client = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL)
    client.get(STATS_PATH, params=WEEK)
    first = len(fake_jira.requests)

    client.get(STATS_PATH, params={"period": "current_month"})

    new_jqls = fake_jira.jqls()[first:]
    assert first == 5
    assert len(new_jqls) == 3
    assert sum('created >= "2026-11-01"' in jql for jql in new_jqls) == 1
    assert sum("resolutiondate" in jql for jql in new_jqls) == 2


def test_htmx_request_for_another_person_reuses_the_cache_and_the_summary(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    add_record(session)
    other = catalog.create_person(session, "Luis")
    fake_jira.search_by_jql = summary_replies()
    client = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL)
    first = client.get(STATS_PATH, params=WEEK)
    searches = len(fake_jira.requests)

    second = client.get(
        STATS_PATH,
        params={**WEEK, "person_id": str(other.id)},
        headers={"HX-Request": "true"},
    )

    assert len(fake_jira.requests) == searches
    assert section_of(second.text, SUMMARY_ID) == section_of(first.text, SUMMARY_ID)
    assert section_of(second.text, DAY_ID) == section_of(first.text, DAY_ID)


def test_names_from_jira_are_escaped(new_jira_client: JiraClientFactory, fake_jira: FakeJira):
    fake_jira.search_by_jql = summary_replies(
        **{
            TICKETS_RESOLVED: body(
                issue_json(
                    "OPS-40",
                    "acc-evil",
                    SCRIPT_NAME,
                    status="Done",
                    status_category="done",
                    resolved=resolved_on(10),
                )
            )
        }
    )

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    assert SCRIPT_NAME not in response.text
    assert ESCAPED_SCRIPT in section_of(response.text, PERSON_ID)


def test_warroom_descriptions_are_escaped(new_jira_client: JiraClientFactory, session: Session):
    add_record(session, kind="emergency", description=SCRIPT_NAME)

    response = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK)

    assert SCRIPT_NAME not in response.text
    assert ESCAPED_SCRIPT in section_of(response.text, WARROOM_ID)
