"""Jira summary of the stats screen: figures, resolved by day and person, Warroom and source."""

import datetime as dt
import re
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from jira_fakes import ANA_ACCOUNT, JIRA_URL, ZOE_ACCOUNT, FakeJira, issue_json
from person_sql import set_account
from radar_equipo.domain import catalog, records
from radar_equipo.web import ui_messages

type JiraClientFactory = Callable[..., TestClient]

OK_STATUS = 200
BAD_REQUEST = 400
SERVICE_UNAVAILABLE = 503
STATS_PATH = "/stats"
FRIDAY = dt.datetime(2026, 11, 13, 15, 0)
LATER = FRIDAY + dt.timedelta(minutes=10)
WEEK = {"date_from": "2026-11-09", "date_to": "2026-11-15"}
YEAR = {"date_from": "2026-01-01", "date_to": "2026-12-31"}
HISTORY_JQL = "project = HIST"
TICKETS_RESOLVED = "(project = OPS) AND resolutiondate"
TICKETS_OPEN = "(project = OPS) AND statusCategory"
STORIES_RESOLVED = "(project = HIST) AND resolutiondate"
STORIES_OPEN = "(project = HIST) AND statusCategory"
SUMMARY_ID = "stats-jira-summary-heading"
DAY_ID = "stats-resolved-day-heading"
PERSON_ID = "stats-resolved-person-heading"
WARROOM_ID = "stats-warroom-heading"
UNPLANNED_ID = "stats-unplanned-heading"
UNPLANNED_TEXT = "Incidencias no planeadas"
UNPLANNED_HEADING = f'<h2 id="{UNPLANNED_ID}" class="c-stats-heading">{UNPLANNED_TEXT}</h2>'
SOURCE_ID = "stats-source"
SOURCE_LABEL = "Fuente:"
DISMISSED_LABEL = "Desestimados:"
JIRA_SUMMARY_ID = "stats-jira-summary-heading"
FINISHED_ID = "stats-stories-finished-heading"
PROGRESS_ID = "stats-stories-progress-heading"
ARTICLE_PATTERN = re.compile(
    r"<article class=\"c-card c-stat c-stat--[a-z]+\">(.*?)</article>", re.DOTALL
)
ROW_PATTERN = re.compile(r"<tr[^>]*>(.*?)</tr>", re.DOTALL)
CELL_PATTERN = re.compile(r"<t[hd][^>]*>(.*?)</t[hd]>", re.DOTALL)
TAG_PATTERN = re.compile(r"<[^>]+>")
BAR_PATTERN = re.compile(r'<li class="c-bar">(.*?)</li>', re.DOTALL)
BAR_LABEL_PATTERN = re.compile(r'<span class="c-bar__label">(.*?)</span>', re.DOTALL)
BAR_VALUE_PATTERN = re.compile(
    r'<strong class="c-bar__value(?: c-bar__value--ai)?">(.*?)</strong>', re.DOTALL
)
BAR_AI_VALUE_PATTERN = re.compile(r'<strong class="c-bar__value c-bar__value--ai">(.*?)</strong>')
BAR_PLAIN_VALUE_PATTERN = re.compile(r'<strong class="c-bar__value">(.*?)</strong>')
RECT_PATTERN = re.compile(r"<rect\b")
BAR_FILL_PATTERN = re.compile(r'<rect class="c-bar__fill"[^>]*?\swidth="([^"]*)"')
BAR_TRACK_PATTERN = re.compile(r"<svg[^>]*c-bar__track[^>]*>")
RESOLVED_HEADER_TEXTS = ("Día", "Semana", "Tickets resueltos")
EXPECTED_BIG_BAR_COUNT = 200
NOT_CONFIGURED_TEXT = "Jira no está configurado."
UNAVAILABLE_TEXT = "Jira no respondió."
STORIES_NOT_CONFIGURED_TEXT = "Defina JIRA_JQL_HISTORY para ver las historias."
NO_DATA_TEXT = "Sin datos en el período."
SNAPSHOT_NOTE = "Pendientes: foto del momento de la consulta."
PENDING_NOTE = "2 en deploy · 1 en curso · 1 por hacer · 1 bloqueados · 1 otros"
EMPTY_CELL_TEXT = "—"
STORY_URL = f"{JIRA_URL}/browse/HIST-1"
PROGRESS_NOTE = "1 En desarrollo · 2 En QA · 3 Bloqueadas"
PROGRESS_CARDS_ID = "stats-progress-cards"
PROGRESS_TOTAL_CLASS = "c-stats-total"
PROGRESS_FINISHED_CLASS = "c-stats-finished"
PROGRESS_TOTAL_ROW_CLASS = "c-stats-total-row"
FINISHED_HEADERS = ["Clave", "Resumen", "Épica", "Asignado", "Finalizada"]
PROGRESS_HEADERS = [
    "Asignado",
    "En desarrollo",
    "En QA",
    "Bloqueadas",
    "Total",
    "Finalizadas (período)",
]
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


def bars(fragment: str) -> list[tuple[str, str, str | None]]:
    """Return the (label, figure, fill width) of every bar of a fragment, in order."""
    result = []
    for item in BAR_PATTERN.findall(fragment):
        fill = BAR_FILL_PATTERN.search(item)
        result.append(
            (
                BAR_LABEL_PATTERN.search(item).group(1).strip(),
                BAR_VALUE_PATTERN.search(item).group(1).strip(),
                fill.group(1) if fill else None,
            )
        )
    return result


def day_replies(per_day: dict[int, int]) -> dict[str, Any]:
    """Return the summary replies where each day of November 2026 resolves that many tickets."""
    issues = [
        issue_json(
            f"OPS-{day}{index:03d}",
            status="Done",
            status_category="done",
            resolved=resolved_on(day),
        )
        for day, count in per_day.items()
        for index in range(count)
    ]
    return summary_replies(**{TICKETS_RESOLVED: body(*issues)})


def progress_cells(section: str) -> list[list[tuple[str, list[str]]]]:
    """Return, per body row, the (tag, classes) of every cell of the in-progress table."""
    return [
        [
            (tag, (classes or "").split())
            for tag, classes in re.findall(r"<(t[hd])(?:[^>]*?class=\"([^\"]*)\")?[^>]*>", row)
        ]
        for row in ROW_PATTERN.findall(section)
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
        "3|Tickets resueltos",
        "1|Historias finalizadas",
        "1|Tickets desestimados",
        f"6|Tickets pendientes|{PENDING_NOTE}|{SNAPSHOT_NOTE}",
    ]


def test_resolved_by_day_draws_a_bar_per_day_scaled_to_the_busiest(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = day_replies({9: 4, 10: 2})

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    section = section_of(response.text, DAY_ID)
    assert '<ul class="c-bars">' in section
    assert bars(section) == [
        ("lun 09/11", "4", "100%"),
        ("mar 10/11", "2", "50%"),
        ("mié 11/11", "0", None),
        ("jue 12/11", "0", None),
        ("vie 13/11", "0", None),
    ]


def test_a_tiny_amount_next_to_a_huge_one_keeps_the_minimum_bar_of_two_percent(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = day_replies({9: EXPECTED_BIG_BAR_COUNT, 10: 1})

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    assert bars(section_of(response.text, DAY_ID))[:2] == [
        ("lun 09/11", str(EXPECTED_BIG_BAR_COUNT), "100%"),
        ("mar 10/11", "1", "2%"),
    ]


def test_resolved_on_a_saturday_adds_its_bar(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = day_replies({14: 1})

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    found = bars(section_of(response.text, DAY_ID))
    assert found[-1] == ("sáb 14/11", "1", "100%")
    assert len(found) == 6


def test_resolved_by_day_of_a_year_is_a_bar_per_iso_week(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies()

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=YEAR)

    found = bars(section_of(response.text, DAY_ID))
    assert found[0] == ("Semana del 29/12", "0", None)
    assert found[-1] == ("Semana del 09/11", "3", "100%")


def test_without_resolved_tickets_every_figure_is_zero_and_no_bar_is_filled(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies(**{TICKETS_RESOLVED: body()})

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    section = section_of(response.text, DAY_ID)
    assert [figure for _, figure, _ in bars(section)] == ["0"] * 5
    assert "<rect" not in section


def test_resolved_by_person_draws_a_bar_per_person_in_the_order_of_the_view(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    create_catalog(session)
    fake_jira.search_by_jql = summary_replies()

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    section = section_of(response.text, PERSON_ID)
    assert '<ul class="c-bars">' in section
    assert bars(section) == [("Ana Pérez", "2", "100%"), ("Zoe", "1", "50%")]


def test_resolved_sections_have_no_table_and_no_column_headers(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    create_catalog(session)
    fake_jira.search_by_jql = summary_replies()

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    for heading in (DAY_ID, PERSON_ID):
        section = section_of(response.text, heading)
        assert "<table" not in section
        assert "<th" not in section
        assert not any(f">{text}<" in section for text in RESOLVED_HEADER_TEXTS)


def test_every_bar_track_is_hidden_from_screen_readers_and_the_text_is_label_then_figure(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = day_replies({9: 4, 10: 2})

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    section = section_of(response.text, DAY_ID)
    items = BAR_PATTERN.findall(section)
    tracks = BAR_TRACK_PATTERN.findall(section)
    assert len(tracks) == len(items) == 5
    assert all('aria-hidden="true"' in track for track in tracks)
    assert [" ".join(TAG_PATTERN.sub(" ", item).split()) for item in items][:2] == [
        "lun 09/11 4",
        "mar 10/11 2",
    ]


def test_bar_width_is_an_attribute_and_never_an_inline_style(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = day_replies({9: 4, 10: 2})

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    section = section_of(response.text, DAY_ID)
    assert "style=" not in section
    assert '<rect class="c-bar__fill"' in section


def test_resolved_by_person_without_rows_says_there_is_no_data_and_draws_no_list(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies(**{TICKETS_RESOLVED: body()})

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    section = section_of(response.text, PERSON_ID)
    assert NO_DATA_TEXT in section
    assert "<ul" not in section
    assert "c-bars" not in section


def test_resolved_by_person_still_escapes_names_in_the_bar_label(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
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

    assert bars(section_of(response.text, PERSON_ID)) == [(ESCAPED_SCRIPT, "1", "100%")]


def test_with_an_invalid_period_the_page_answers_400_without_bars(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies()

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(
        STATS_PATH, params={"date_from": "x"}
    )

    assert response.status_code == BAD_REQUEST
    assert "c-bars" not in response.text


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
        ["Nombre", "Fecha", "Duración", "Descripción"],
        ["Person 2", "12/11/2026", "45 min", "Falla de pago"],
        ["Person 1", "10/11/2026", "30 min", "Caída del servicio"],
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


def test_the_source_line_and_the_dismissed_links_are_gone_but_the_card_keeps_its_figure(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies()

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    assert SOURCE_ID not in response.text
    assert SOURCE_LABEL not in response.text
    assert DISMISSED_LABEL not in response.text
    assert DISMISSED_URL not in response.text
    cards = [card_text(card) for card in summary_cards(response.text)]
    assert cards[2] == "1|Tickets desestimados"


def test_stats_still_counts_dismissed_tickets_when_they_are_the_only_resolved_ones(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies(
        **{
            TICKETS_RESOLVED: body(
                issue_json(
                    "OPS-13", status="Desestimado", status_category="done", resolved=resolved_on(11)
                )
            )
        }
    )

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    cards = [card_text(card) for card in summary_cards(response.text)]
    assert cards[0] == "0|Tickets resueltos"
    assert cards[2] == "1|Tickets desestimados"


def test_without_jira_there_is_no_source_line(new_jira_client: JiraClientFactory):
    response = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK)

    assert SOURCE_ID not in response.text
    assert SOURCE_LABEL not in response.text


def test_without_history_jql_the_stories_card_says_so_and_stories_are_not_searched(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies()

    response = new_jira_client(now=FRIDAY).get(STATS_PATH, params=WEEK)

    cards = [card_text(card) for card in summary_cards(response.text)]
    assert cards[0] == "3|Tickets resueltos"
    assert cards[1] == f"Historias finalizadas|{STORIES_NOT_CONFIGURED_TEXT}"
    assert cards[3].startswith("6|Tickets pendientes")
    assert not any("HIST" in jql for jql in fake_jira.jqls())
    assert len(fake_jira.requests) == 2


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
        "—|Tickets resueltos",
        "—|Historias finalizadas",
        "—|Tickets desestimados",
        "—|Tickets pendientes",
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
    assert cards[0] == "3|Tickets resueltos"
    assert cards[1] == "—|Historias finalizadas"
    assert 'class="c-alert c-alert--danger"' in section_of(response.text, SUMMARY_ID)


def test_cold_load_searches_four_times_whatever_the_jira_filter_in_the_url(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies()
    client = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL)

    client.get(STATS_PATH, params={**WEEK, "jira_filter": "open"})

    assert len(fake_jira.requests) == 4


def test_changing_the_period_searches_only_what_depends_on_the_period(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies()
    client = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL)
    client.get(STATS_PATH, params=WEEK)
    first = len(fake_jira.requests)

    client.get(STATS_PATH, params={"date_from": "2026-11-01", "date_to": "2026-11-30"})

    new_jqls = fake_jira.jqls()[first:]
    assert first == 4
    assert len(new_jqls) == 2
    assert all("resolutiondate" in jql for jql in new_jqls)


def test_htmx_request_with_a_person_id_in_the_url_reuses_the_cache_and_the_summary(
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


def test_warroom_shows_every_participant_ordered_by_name(
    new_jira_client: JiraClientFactory, session: Session
):
    zoe = catalog.create_person(session, "Zoe")
    ana = catalog.create_person(session, "Ana Pérez")
    add_record(session, kind="emergency", person_ids=[zoe.id, ana.id])

    response = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK)

    rows = table_rows(section_of(response.text, WARROOM_ID))
    assert rows[1][0] == "Ana Pérez, Zoe"


def test_warroom_participant_names_are_escaped(
    new_jira_client: JiraClientFactory, session: Session
):
    hacker = catalog.create_person(session, SCRIPT_NAME)
    add_record(session, kind="emergency", person_ids=[hacker.id])

    response = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK)

    assert SCRIPT_NAME not in response.text
    assert ESCAPED_SCRIPT in section_of(response.text, WARROOM_ID)


def test_warroom_ignores_deleted_emergencies_and_their_people(
    new_jira_client: JiraClientFactory, session: Session
):
    """Characterization: deleted records never show, with or without the people column."""
    person = catalog.create_person(session, "Borrada")
    data = records.RecordInput.model_validate(
        {
            "kind": "emergency",
            "date": dt.date(2026, 11, 10),
            "duration_min": 30,
            "person_ids": [person.id],
            "description": "Eliminada",
        }
    )
    deleted = records.create_record(session, data, lambda: FRIDAY)
    records.soft_delete_record(session, deleted.id, lambda: LATER)
    add_record(session, kind="emergency")

    response = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK)

    section = section_of(response.text, WARROOM_ID)
    assert '<strong class="c-stat__value">1</strong>' in section
    assert "Borrada" not in section
    assert len(table_rows(section)) == 2


def test_warroom_descriptions_are_escaped(new_jira_client: JiraClientFactory, session: Session):
    add_record(session, kind="emergency", description=SCRIPT_NAME)

    response = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK)

    assert SCRIPT_NAME not in response.text
    assert ESCAPED_SCRIPT in section_of(response.text, WARROOM_ID)


def epic(summary: str) -> dict[str, Any]:
    """Return the ``parent`` field of an issue whose parent is an epic."""
    return {"key": "EP-1", "fields": {"summary": summary, "issuetype": {"hierarchyLevel": 1}}}


def story_replies(**overrides: dict[str, Any]) -> dict[str, Any]:
    """Return the summary replies with finished and in-progress stories."""
    replies = summary_replies(
        **{
            STORIES_RESOLVED: body(
                issue_json(
                    "HIST-1",
                    summary="Pay online",
                    status="Done",
                    status_category="done",
                    resolved=resolved_on(12),
                    parent=epic("Payments"),
                ),
                issue_json(
                    "HIST-2",
                    ZOE_ACCOUNT,
                    "Zoe",
                    status="Done",
                    status_category="done",
                    resolved=resolved_on(10),
                ),
                issue_json(
                    "HIST-3", status="Rechazado", status_category="done", resolved=resolved_on(11)
                ),
            ),
            STORIES_OPEN: body(
                issue_json("HIST-10", status="En Desarrollo", status_category="indeterminate"),
                issue_json("HIST-11", status=" en qa ", status_category="indeterminate"),
                issue_json(
                    "HIST-12", ZOE_ACCOUNT, "Zoe", status="Review", status_category="indeterminate"
                ),
                issue_json("HIST-13", ZOE_ACCOUNT, "Zoe", status="To do", status_category="new"),
                issue_json("HIST-14", status="En QA", status_category="indeterminate"),
                issue_json(
                    "HIST-40", ZOE_ACCOUNT, "Zoe", status="Bloqueado", status_category="new"
                ),
                issue_json(
                    "HIST-41",
                    ZOE_ACCOUNT,
                    "Zoe",
                    status="Bloqueada",
                    status_category="indeterminate",
                ),
                issue_json("HIST-42", status="Bloqueado", status_category="indeterminate"),
            ),
        }
    )
    replies.update(overrides)
    return replies


def test_finished_stories_table_has_a_row_per_story_with_link_epic_and_date(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    create_catalog(session)
    fake_jira.search_by_jql = story_replies()

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    section = section_of(response.text, FINISHED_ID)
    assert table_rows(section) == [
        FINISHED_HEADERS,
        ["HIST-1", "Pay online", "Payments", "Ana Pérez", "12/11"],
        ["HIST-2", "Summary of HIST-2", EMPTY_CELL_TEXT, "Zoe", "10/11"],
    ]
    assert f'<a href="{STORY_URL}" target="_blank" rel="noopener noreferrer">HIST-1</a>' in section
    assert "c-table-wrap" in section


def test_an_epic_without_summary_shows_the_empty_cell_text(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = story_replies(
        **{
            STORIES_RESOLVED: body(
                issue_json(
                    "HIST-1",
                    status="Done",
                    status_category="done",
                    resolved=resolved_on(12),
                    parent=epic(""),
                )
            )
        }
    )

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    assert table_rows(section_of(response.text, FINISHED_ID))[1][2] == EMPTY_CELL_TEXT


def test_without_finished_stories_the_card_says_there_is_no_data_and_draws_no_table(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = story_replies(**{STORIES_RESOLVED: body()})

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    section = section_of(response.text, FINISHED_ID)
    assert NO_DATA_TEXT in section
    assert "<table" not in section


def test_in_progress_stories_show_the_three_state_cards_the_rows_and_the_total_row(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    create_catalog(session)
    fake_jira.search_by_jql = story_replies()

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    section = section_of(response.text, PROGRESS_ID)
    assert PROGRESS_CARDS_ID not in response.text
    assert PROGRESS_NOTE not in TAG_PATTERN.sub("", section)
    assert table_rows(section) == [
        PROGRESS_HEADERS,
        ["Ana Pérez", "1", "2", "1", "4", "1"],
        ["Zoe", "0", "0", "2", "2", "1"],
        ["Total", "1", "2", "3", "6", "2"],
    ]
    text = TAG_PATTERN.sub("", section)
    assert "Otros" not in text
    assert "otros" not in text
    assert "Total en curso" not in text
    assert '<th scope="row">Total</th>' in section
    assert section.count('scope="row"') == 1
    assert "c-table-wrap" in section


UNASSIGNED_IN_PROGRESS_STORIES = (
    issue_json("HIST-50", None, status="En Desarrollo", status_category="indeterminate"),
    issue_json("HIST-51", None, status="En QA", status_category="indeterminate"),
    issue_json("HIST-52", None, status="QA", status_category="indeterminate"),
    issue_json("HIST-53", None, status="Bloqueado", status_category="indeterminate"),
)
UNASSIGNED_FINISHED_STORY = issue_json(
    "HIST-54", None, status="Done", status_category="done", resolved=resolved_on(11)
)


def unassigned_progress_replies() -> dict[str, Any]:
    """Return story replies with unassigned stories open and finished."""
    base = story_replies()
    return story_replies(
        **{
            STORIES_OPEN: body(*base[STORIES_OPEN]["issues"], *UNASSIGNED_IN_PROGRESS_STORIES),
            STORIES_RESOLVED: body(*base[STORIES_RESOLVED]["issues"], UNASSIGNED_FINISHED_STORY),
        }
    )


def test_in_progress_table_leaves_out_unassigned_stories_and_the_total_adds_up_the_rows(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    create_catalog(session)
    fake_jira.search_by_jql = unassigned_progress_replies()

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    section = section_of(response.text, PROGRESS_ID)
    assert table_rows(section) == [
        PROGRESS_HEADERS,
        ["Ana Pérez", "1", "2", "1", "4", "1"],
        ["Zoe", "0", "0", "2", "2", "1"],
        ["Total", "1", "2", "3", "6", "2"],
    ]
    assert "Sin asignar" not in section


def test_cards_still_count_the_unassigned_in_progress_stories(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    create_catalog(session)
    fake_jira.search_by_jql = unassigned_progress_replies()

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    cards = story_cards(response.text)
    assert cards[0] == "3|Finalizados"
    assert cards[1] == "4|En QA"
    assert cards[2] == "2|En Desarrollo"
    assert cards[4] == "4|Bloqueados"
    assert PROGRESS_CARDS_ID not in response.text
    assert table_rows(section_of(response.text, PROGRESS_ID))[-1] == [
        "Total",
        "1",
        "2",
        "3",
        "6",
        "2",
    ]


def test_in_progress_cells_mark_the_total_and_finished_columns_of_each_person(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    create_catalog(session)
    fake_jira.search_by_jql = story_replies()

    html = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK).text

    rows = progress_cells(section_of(html, PROGRESS_ID))
    assert PROGRESS_TOTAL_CLASS in rows[1][4][1]
    assert PROGRESS_FINISHED_CLASS in rows[1][5][1]
    assert PROGRESS_TOTAL_CLASS in rows[2][4][1]
    assert PROGRESS_FINISHED_CLASS in rows[2][5][1]


def test_in_progress_state_cells_and_names_carry_neither_total_nor_finished_class(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    create_catalog(session)
    fake_jira.search_by_jql = story_replies()

    html = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK).text

    rows = progress_cells(section_of(html, PROGRESS_ID))
    assert PROGRESS_TOTAL_CLASS in rows[1][4][1]
    for row in rows[1:]:
        for _tag, classes in row[:4]:
            assert PROGRESS_TOTAL_CLASS not in classes
            assert PROGRESS_FINISHED_CLASS not in classes


def test_in_progress_total_row_is_bold_and_keeps_its_row_header_and_column_marks(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    create_catalog(session)
    fake_jira.search_by_jql = story_replies()

    html = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK).text

    section = section_of(html, PROGRESS_ID)
    assert f'<tr class="{PROGRESS_TOTAL_ROW_CLASS}">' in section
    assert section.count(PROGRESS_TOTAL_ROW_CLASS) == 1
    assert '<th scope="row">Total</th>' in section
    total_row = progress_cells(section)[-1]
    assert total_row[0] == ("th", [])
    assert PROGRESS_TOTAL_CLASS in total_row[4][1]
    assert PROGRESS_FINISHED_CLASS in total_row[5][1]


def test_in_progress_without_rows_says_there_is_no_data_and_draws_no_cards(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = story_replies(**{STORIES_OPEN: body(), STORIES_RESOLVED: body()})

    html = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK).text

    assert NO_DATA_TEXT in section_of(html, PROGRESS_ID)
    assert PROGRESS_CARDS_ID not in html


def test_in_progress_with_failing_open_stories_shows_the_alert_without_cards_or_table(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = story_replies(
        **{STORIES_OPEN: httpx.Response(SERVICE_UNAVAILABLE, json={})}
    )

    html = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK).text

    section = section_of(html, PROGRESS_ID)
    assert 'class="c-alert c-alert--danger"' in section
    assert PROGRESS_CARDS_ID not in html
    assert "<table" not in section


def test_in_progress_without_history_jql_says_so_without_cards(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = story_replies()

    html = new_jira_client(now=FRIDAY).get(STATS_PATH, params=WEEK).text

    assert STORIES_NOT_CONFIGURED_TEXT in TAG_PATTERN.sub("", section_of(html, PROGRESS_ID))
    assert PROGRESS_CARDS_ID not in html


def test_in_progress_without_jira_draws_no_cards(new_jira_client: JiraClientFactory):
    html = new_jira_client(now=FRIDAY, configured=False).get(STATS_PATH, params=WEEK).text

    assert PROGRESS_ID not in html
    assert PROGRESS_CARDS_ID not in html


BASE_OPEN_STORIES = ("HIST-10", "HIST-11")


def test_in_progress_stories_without_blocked_ones_show_zeros_in_the_blocked_column(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    create_catalog(session)
    open_stories = [
        issue
        for issue in story_replies()[STORIES_OPEN]["issues"]
        if issue["key"] in BASE_OPEN_STORIES
    ]
    fake_jira.search_by_jql = story_replies(**{STORIES_OPEN: body(*open_stories)})

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    section = section_of(response.text, PROGRESS_ID)
    rows = table_rows(section)
    assert PROGRESS_CARDS_ID not in response.text
    assert [row[BLOCKED_COLUMN] for row in rows[1:]] == ["0", "0", "0"]


def test_blocked_story_assignee_name_is_escaped(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = story_replies(
        **{
            STORIES_OPEN: body(
                issue_json(
                    "HIST-40", "acc-evil", SCRIPT_NAME, status="Bloqueado", status_category="new"
                )
            )
        }
    )

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    assert SCRIPT_NAME not in response.text
    assert ESCAPED_SCRIPT in section_of(response.text, PROGRESS_ID)


def test_without_in_progress_stories_the_card_says_there_is_no_data(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = story_replies(**{STORIES_OPEN: body(), STORIES_RESOLVED: body()})

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    section = section_of(response.text, PROGRESS_ID)
    assert NO_DATA_TEXT in section
    assert "<table" not in section


def test_story_texts_are_escaped(new_jira_client: JiraClientFactory, fake_jira: FakeJira):
    fake_jira.search_by_jql = story_replies(
        **{
            STORIES_RESOLVED: body(
                issue_json(
                    "HIST-1",
                    "acc-evil",
                    SCRIPT_NAME,
                    summary=SCRIPT_NAME,
                    status="Done",
                    status_category="done",
                    resolved=resolved_on(12),
                    parent=epic(SCRIPT_NAME),
                )
            ),
            STORIES_OPEN: body(
                issue_json(
                    "HIST-10",
                    "acc-evil",
                    SCRIPT_NAME,
                    status="En Desarrollo",
                    status_category="indeterminate",
                )
            ),
        }
    )

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    assert SCRIPT_NAME not in response.text
    assert table_rows(section_of(response.text, FINISHED_ID))[1][1:4] == [ESCAPED_SCRIPT] * 3
    assert ESCAPED_SCRIPT in section_of(response.text, FINISHED_ID)
    assert ESCAPED_SCRIPT in section_of(response.text, PROGRESS_ID)


def test_failing_open_stories_show_the_alert_and_finished_stories_remain(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = story_replies(
        **{STORIES_OPEN: httpx.Response(SERVICE_UNAVAILABLE, json={})}
    )

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    progress = section_of(response.text, PROGRESS_ID)
    assert 'class="c-alert c-alert--danger"' in progress
    assert "<table" not in progress
    assert table_rows(section_of(response.text, FINISHED_ID))[1][0] == "HIST-1"


def test_without_history_jql_both_story_cards_say_so(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = story_replies()

    response = new_jira_client(now=FRIDAY).get(STATS_PATH, params=WEEK)

    for heading in (FINISHED_ID, PROGRESS_ID):
        section = section_of(response.text, heading)
        assert STORIES_NOT_CONFIGURED_TEXT in section
        assert "<table" not in section


def test_without_jira_the_story_cards_are_not_drawn(new_jira_client: JiraClientFactory):
    response = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK)

    assert FINISHED_ID not in response.text
    assert PROGRESS_ID not in response.text


def test_warroom_comes_after_the_story_cards(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = story_replies()

    html = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK).text

    positions = [html.find(f'id="{item}"') for item in (FINISHED_ID, PROGRESS_ID, WARROOM_ID)]
    assert min(positions) >= 0
    assert positions == sorted(positions)


STORY_CARDS_ID = "stats-stories-cards"
STORY_CARD_LABELS = ["Finalizados", "En QA", "En Desarrollo", "Pendientes", "Bloqueados"]
PENDING_NOTE_TEXT = "Por hacer y sin persona asignada."
TOTAL_DEVELOPMENT_COLUMN = 1
TOTAL_QA_COLUMN = 2
BLOCKED_COLUMN = 3
BLOCKED_STORIES = 3
QA_STORIES = 2
DEVELOPMENT_STORIES = 1
UNASSIGNED_TODO_STORIES = (
    issue_json("HIST-20", None, status="To do", status_category="new"),
    issue_json("HIST-21", None, status="En QA", status_category="new"),
)


def story_cards(html: str) -> list[str]:
    """Return the visible text of the articles of the stories row, in order."""
    marker = f'id="{STORY_CARDS_ID}"'
    assert marker in html
    grid = html.split(marker, 1)[1].split("</div>", 1)[0]
    return [card_text(card) for card in ARTICLE_PATTERN.findall(grid)]


def open_stories_with_unassigned() -> dict[str, Any]:
    """Return story replies whose open stories add two unassigned ``new`` ones."""
    open_stories = story_replies()[STORIES_OPEN]["issues"]
    return story_replies(**{STORIES_OPEN: body(*open_stories, *UNASSIGNED_TODO_STORIES)})


EXTRA_IN_PROGRESS_STORIES = (
    issue_json("HIST-30", status="En curso", status_category="indeterminate"),
    issue_json("HIST-31", status=" EN CURSO ", status_category="indeterminate"),
    issue_json("HIST-33", ZOE_ACCOUNT, "Zoe", status="Bloqueado", status_category="new"),
)


def test_story_cards_show_the_five_figures_in_order_and_all_different(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    open_stories = open_stories_with_unassigned()[STORIES_OPEN]["issues"]
    fake_jira.search_by_jql = story_replies(
        **{STORIES_OPEN: body(*open_stories, *EXTRA_IN_PROGRESS_STORIES)}
    )

    response = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)

    assert response.status_code == OK_STATUS
    assert story_cards(response.text) == [
        "2|Finalizados",
        "2|En QA",
        "3|En Desarrollo",
        f"2|Pendientes|{PENDING_NOTE_TEXT}",
        "4|Bloqueados",
    ]
    assert 'class="c-card-grid" id="stats-stories-cards"' in response.text


def test_story_cards_match_the_summary_and_the_story_tables(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    create_catalog(session)
    open_stories = story_replies()[STORIES_OPEN]["issues"]
    fake_jira.search_by_jql = story_replies(
        **{STORIES_OPEN: body(*open_stories, *UNASSIGNED_TODO_STORIES)}
    )

    html = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK).text

    cards = story_cards(html)
    finished_rows = table_rows(section_of(html, FINISHED_ID))[1:]
    total_row = table_rows(section_of(html, PROGRESS_ID))[-1]
    assert cards[0] == f"{card_text(summary_cards(html)[1]).split('|')[0]}|Finalizados"
    assert cards[0] == f"{len(finished_rows)}|Finalizados"
    assert cards[1] == f"{total_row[TOTAL_QA_COLUMN]}|En QA"
    assert cards[2] == f"{total_row[TOTAL_DEVELOPMENT_COLUMN]}|En Desarrollo"
    assert cards[4] == f"{total_row[BLOCKED_COLUMN]}|Bloqueados"
    assert cards[4] == f"{BLOCKED_STORIES}|Bloqueados"
    assert cards[1] == f"{QA_STORIES}|En QA"
    assert cards[2] == f"{DEVELOPMENT_STORIES}|En Desarrollo"


def test_story_cards_come_before_the_finished_stories_and_warroom_follows_the_progress_table(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = story_replies()

    html = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK).text

    ids = (STORY_CARDS_ID, FINISHED_ID, PROGRESS_ID, WARROOM_ID)
    positions = [html.find(f'id="{item}"') for item in ids]
    assert min(positions) >= 0
    assert positions == sorted(positions)


def test_warroom_follows_the_jira_summary_without_jira(new_jira_client: JiraClientFactory):
    html = new_jira_client(configured=False).get(STATS_PATH, params=WEEK).text

    positions = [html.find(f'id="{item}"') for item in (JIRA_SUMMARY_ID, WARROOM_ID)]
    assert min(positions) >= 0
    assert positions == sorted(positions)


def test_story_cards_without_history_jql_have_no_figure_and_say_so(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = story_replies()

    html = new_jira_client(now=FRIDAY).get(STATS_PATH, params=WEEK).text

    assert story_cards(html) == [
        f"{label}|{STORIES_NOT_CONFIGURED_TEXT}" for label in STORY_CARD_LABELS
    ]


def test_story_cards_with_failing_open_stories_show_dashes_but_finished(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = story_replies(
        **{STORIES_OPEN: httpx.Response(SERVICE_UNAVAILABLE, json={})}
    )

    html = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK).text

    assert story_cards(html) == [
        "2|Finalizados",
        f"{EMPTY_CELL_TEXT}|En QA",
        f"{EMPTY_CELL_TEXT}|En Desarrollo",
        f"{EMPTY_CELL_TEXT}|Pendientes|{PENDING_NOTE_TEXT}",
        f"{EMPTY_CELL_TEXT}|Bloqueados",
    ]


def test_story_cards_with_failing_finished_stories_show_only_finished_as_a_dash(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = story_replies(
        **{STORIES_RESOLVED: httpx.Response(SERVICE_UNAVAILABLE, json={})}
    )

    html = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK).text

    assert story_cards(html) == [
        f"{EMPTY_CELL_TEXT}|Finalizados",
        "2|En QA",
        "1|En Desarrollo",
        f"0|Pendientes|{PENDING_NOTE_TEXT}",
        "3|Bloqueados",
    ]


def test_story_cards_without_jira_are_not_drawn_and_warroom_stays(
    new_jira_client: JiraClientFactory,
):
    html = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK).text

    assert STORY_CARDS_ID not in html
    assert WARROOM_ID in html


def test_story_cards_without_open_stories_show_zeros(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = story_replies(**{STORIES_OPEN: body()})

    html = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK).text

    assert story_cards(html)[1:] == [
        "0|En QA",
        "0|En Desarrollo",
        f"0|Pendientes|{PENDING_NOTE_TEXT}",
        "0|Bloqueados",
    ]


STORIES_SUMMARY_ID = "stats-stories-summary-heading"
STORIES_SUMMARY_TITLE = "Resumen de Historias"


def test_story_cards_sit_under_the_stories_summary_title(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = story_replies()

    html = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK).text

    section = section_of(html, STORIES_SUMMARY_ID)
    heading = f'<h2 id="{STORIES_SUMMARY_ID}" class="c-stats-heading">{STORIES_SUMMARY_TITLE}</h2>'
    assert heading in section
    assert section.index(heading) < section.index(f'id="{STORY_CARDS_ID}"')
    assert len(ARTICLE_PATTERN.findall(section)) == len(STORY_CARD_LABELS)
    assert html.index(STORIES_SUMMARY_ID) < html.index(f'id="{FINISHED_ID}"')
    assert html.index(f'aria-labelledby="{STORIES_SUMMARY_ID}"') < html.index(
        f'id="{STORY_CARDS_ID}"'
    )


def test_stories_summary_title_is_absent_without_jira(new_jira_client: JiraClientFactory):
    html = new_jira_client(configured=False).get(STATS_PATH, params=WEEK).text

    assert STORIES_SUMMARY_ID not in html
    assert STORIES_SUMMARY_TITLE not in html


def test_unplanned_title_wraps_the_warroom_card_after_the_progress_table(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = story_replies()

    html = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK).text

    assert UNPLANNED_HEADING in html
    ids = (PROGRESS_ID, UNPLANNED_ID, WARROOM_ID)
    positions = [html.find(f'id="{item}"') for item in ids]
    assert min(positions) >= 0
    assert positions == sorted(positions)
    assert WARROOM_ID in section_of(html, UNPLANNED_ID)


def test_unplanned_title_and_warroom_show_without_jira(new_jira_client: JiraClientFactory):
    html = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK).text

    assert UNPLANNED_HEADING in html
    assert html.find(f'id="{UNPLANNED_ID}"') < html.find(f'id="{WARROOM_ID}"')


MEETING_ID = "stats-meeting-heading"
UNOFFICIAL_ID = "stats-unofficial-heading"
KIND_HEADERS = ["Nombre", "Fecha", "Duración", "Descripción"]
EXTRA_MEETINGS = 2
EMERGENCY_FIGURE = 1
MEETING_FIGURE = 2
UNOFFICIAL_FIGURE = 3


def add_kind_fixture(session: Session) -> None:
    """Create 1 emergency, 2 meetings and 3 unofficial tasks in the week, with unique texts."""
    add_record(session, kind="emergency", description="emergency A")
    for number in range(MEETING_FIGURE):
        add_record(session, kind="meeting", description=f"meeting {number}")
    for number in range(UNOFFICIAL_FIGURE):
        add_record(session, kind="unofficial", description=f"unofficial {number}")


def figure(html: str, heading_id: str) -> str:
    """Return the figure of a kind card as text."""
    match = re.search(
        r'<strong class="c-stat__value">(.*?)</strong>', section_of(html, heading_id), re.DOTALL
    )
    assert match
    return match.group(1)


def descriptions(html: str, heading_id: str) -> list[str]:
    """Return the description cell of every row of a kind card."""
    return [row[3] for row in table_rows(section_of(html, heading_id))[1:]]


def test_each_kind_card_shows_its_own_figure_and_records_without_jira(
    new_jira_client: JiraClientFactory, session: Session
):
    add_kind_fixture(session)

    html = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK).text

    assert figure(html, WARROOM_ID) == str(EMERGENCY_FIGURE)
    assert figure(html, MEETING_ID) == str(MEETING_FIGURE)
    assert figure(html, UNOFFICIAL_ID) == str(UNOFFICIAL_FIGURE)
    assert descriptions(html, WARROOM_ID) == ["emergency A"]
    assert sorted(descriptions(html, MEETING_ID)) == ["meeting 0", "meeting 1"]
    assert sorted(descriptions(html, UNOFFICIAL_ID)) == [
        "unofficial 0",
        "unofficial 1",
        "unofficial 2",
    ]


def test_new_cards_have_their_titles_and_table_headers(
    new_jira_client: JiraClientFactory, session: Session
):
    add_kind_fixture(session)

    html = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK).text

    assert '<h2 id="stats-meeting-heading" class="c-notice__heading">Reunión</h2>' in html
    assert (
        '<h2 id="stats-unofficial-heading" class="c-notice__heading">Tarea no oficial</h2>' in html
    )
    assert '<h2 id="stats-warroom-heading" class="c-notice__heading">Warroom</h2>' in html
    for heading_id in (MEETING_ID, UNOFFICIAL_ID):
        assert table_rows(section_of(html, heading_id))[0] == KIND_HEADERS


def test_cards_come_in_order_and_only_warroom_is_inside_the_unplanned_section(
    new_jira_client: JiraClientFactory, session: Session
):
    add_kind_fixture(session)

    html = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK).text

    positions = [html.find(f'id="{item}"') for item in (WARROOM_ID, MEETING_ID, UNOFFICIAL_ID)]
    assert min(positions) >= 0
    assert positions == sorted(positions)
    unplanned = section_of(html, UNPLANNED_ID)
    assert WARROOM_ID in unplanned
    assert MEETING_ID not in unplanned
    assert UNOFFICIAL_ID not in unplanned


def test_new_cards_also_show_with_jira_configured_after_the_unplanned_section(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    add_kind_fixture(session)
    fake_jira.search_by_jql = story_replies()

    html = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK).text

    positions = [
        html.find(f'id="{item}"') for item in (PROGRESS_ID, WARROOM_ID, MEETING_ID, UNOFFICIAL_ID)
    ]
    assert min(positions) >= 0
    assert positions == sorted(positions)
    assert figure(html, MEETING_ID) == str(MEETING_FIGURE)
    assert figure(html, UNOFFICIAL_ID) == str(UNOFFICIAL_FIGURE)


def test_a_kind_without_records_shows_zero_and_no_table(
    new_jira_client: JiraClientFactory, session: Session
):
    add_record(session, kind="emergency")

    html = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK).text

    for heading_id in (MEETING_ID, UNOFFICIAL_ID):
        section = section_of(html, heading_id)
        assert figure(html, heading_id) == "0"
        assert NO_DATA_TEXT in section
        assert "<table" not in section
    for removed in ("stats-team-heading", "stats-requesters-heading", "stats-weekly-heading"):
        assert removed not in html


NOTICE_KINDS = [
    pytest.param("emergency", WARROOM_ID, "danger", id="warroom"),
    pytest.param("meeting", MEETING_ID, "accent", id="meeting"),
    pytest.param("unofficial", UNOFFICIAL_ID, "warning", id="unofficial"),
]
EXTRA_RECORDS = 2


def notice_tag(heading_id: str, tone: str) -> str:
    """Return the opening tag of a kind card written as a colored notice."""
    return f'<section class="c-card c-notice c-notice--{tone}" aria-labelledby="{heading_id}">'


@pytest.mark.parametrize(("kind", "heading_id", "tone"), NOTICE_KINDS)
def test_each_kind_card_is_a_notice_of_its_tone(
    new_jira_client: JiraClientFactory, session: Session, kind, heading_id, tone
):
    add_record(session, kind=kind)

    html = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK).text

    assert notice_tag(heading_id, tone) in html


@pytest.mark.parametrize(("kind", "heading_id", "tone"), NOTICE_KINDS)
def test_kind_notices_keep_their_tone_with_jira_configured(
    new_jira_client: JiraClientFactory,
    fake_jira: FakeJira,
    session: Session,
    kind,
    heading_id,
    tone,
):
    add_record(session, kind=kind)
    fake_jira.search_by_jql = story_replies()

    html = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK).text

    assert notice_tag(heading_id, tone) in html


@pytest.mark.parametrize(("kind", "heading_id", "tone"), NOTICE_KINDS)
def test_a_kind_notice_without_records_keeps_its_tone_zero_and_no_data(
    new_jira_client: JiraClientFactory, kind, heading_id, tone
):
    html = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK).text

    assert notice_tag(heading_id, tone) in html
    assert figure(html, heading_id) == "0"
    assert NO_DATA_TEXT in section_of(html, heading_id)


@pytest.mark.parametrize(("kind", "heading_id", "tone"), NOTICE_KINDS)
def test_a_kind_notice_beyond_a_page_keeps_its_tone_and_counts_the_rest(
    new_jira_client: JiraClientFactory, session: Session, kind, heading_id, tone
):
    person = catalog.create_person(session, "Eva")
    for number in range(WARROOM_LIMIT + EXTRA_RECORDS):
        add_record(session, kind=kind, person_ids=[person.id], description=f"R {number}")

    html = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK).text

    assert notice_tag(heading_id, tone) in html
    assert f"y {EXTRA_RECORDS} más" in section_of(html, heading_id)


def test_a_deleted_meeting_neither_counts_nor_shows_its_person(
    new_jira_client: JiraClientFactory, session: Session
):
    person = catalog.create_person(session, "Borrada")
    data = records.RecordInput.model_validate(
        {
            "kind": "meeting",
            "date": dt.date(2026, 11, 10),
            "duration_min": 30,
            "person_ids": [person.id],
            "description": "Eliminada",
        }
    )
    deleted = records.create_record(session, data, lambda: FRIDAY)
    records.soft_delete_record(session, deleted.id, lambda: LATER)
    add_record(session, kind="meeting")

    html = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK).text

    assert figure(html, MEETING_ID) == "1"
    assert "Borrada" not in section_of(html, MEETING_ID)


def test_names_and_descriptions_of_the_new_cards_are_escaped(
    new_jira_client: JiraClientFactory, session: Session
):
    hacker = catalog.create_person(session, SCRIPT_NAME)
    add_record(session, kind="unofficial", person_ids=[hacker.id])
    add_record(session, kind="meeting", description=SCRIPT_NAME)

    html = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK).text

    assert SCRIPT_NAME not in html
    assert ESCAPED_SCRIPT in section_of(html, UNOFFICIAL_ID)
    assert ESCAPED_SCRIPT in section_of(html, MEETING_ID)


def test_meetings_beyond_a_page_list_fifty_and_count_the_rest_only_there(
    new_jira_client: JiraClientFactory, session: Session
):
    person = catalog.create_person(session, "Eva")
    for number in range(WARROOM_LIMIT + EXTRA_MEETINGS):
        add_record(session, kind="meeting", person_ids=[person.id], description=f"M {number}")

    html = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK).text

    section = section_of(html, MEETING_ID)
    assert len(table_rows(section)) == WARROOM_LIMIT + 1
    assert f"y {EXTRA_MEETINGS} más" in section
    assert " más" not in section_of(html, UNOFFICIAL_ID)
    assert " más" not in section_of(html, WARROOM_ID)


def test_a_person_id_in_the_url_does_not_filter_the_kind_cards(
    new_jira_client: JiraClientFactory, session: Session
):
    add_kind_fixture(session)
    person = catalog.list_people(session)[0]

    html = (
        new_jira_client(configured=False, now=FRIDAY)
        .get(STATS_PATH, params={**WEEK, "person_id": str(person.id)})
        .text
    )

    assert figure(html, WARROOM_ID) == str(EMERGENCY_FIGURE)
    assert figure(html, MEETING_ID) == str(MEETING_FIGURE)
    assert figure(html, UNOFFICIAL_ID) == str(UNOFFICIAL_FIGURE)


TONE_PATTERN = re.compile(r'<article class="c-card c-stat c-stat--([a-z]+)">')
H2_PATTERN = re.compile(r"<h2 ([^>]*)>")
RESULTS_MARKER = 'id="stats-results"'
FILTERS_HEADING = '<h2 id="stats-filters-heading">Filtros</h2>'
SECTION_HEADING_CLASS = 'class="c-stats-heading"'
NOTICE_HEADING_CLASS = 'class="c-notice__heading"'
MIN_SECTION_HEADINGS = 7
KIND_NOTICE_COUNT = 3
JIRA_TONES = ["primary", "success", "neutral", "warning"]
STORY_TONES = ["success", "qa", "development", "warning", "blocked"]
CARD_VALUE_MARKUP = 'class="c-stat__value"'
CARD_LABEL_MARKUP = 'class="c-stat__label"'
CARD_NOTE_MARKUP = 'class="c-stat__note"'


def jira_summary_tones(html: str) -> list[str]:
    """Return the tone class of every card of the Jira summary grid, in order."""
    return TONE_PATTERN.findall(section_of(html, SUMMARY_ID))


def story_tones(html: str) -> list[str]:
    """Return the tone class of every card of the stories row, in order."""
    marker = f'id="{STORY_CARDS_ID}"'
    assert marker in html
    return TONE_PATTERN.findall(html.split(marker, 1)[1].split("</div>", 1)[0])


def results_headings(html: str) -> list[str]:
    """Return the attributes of every ``h2`` from ``#stats-results`` on."""
    return H2_PATTERN.findall(html.split(RESULTS_MARKER, 1)[1])


def test_jira_summary_cards_carry_the_tone_of_their_figure_in_order(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies()

    html = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK).text

    assert jira_summary_tones(html) == JIRA_TONES


def test_jira_summary_cards_put_the_figure_before_the_label_and_the_notes(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies()

    html = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK).text

    pending = summary_cards(html)[3]
    assert pending.index(CARD_VALUE_MARKUP) < pending.index(CARD_LABEL_MARKUP)
    assert pending.index(CARD_LABEL_MARKUP) < pending.index(CARD_NOTE_MARKUP)


def test_jira_summary_cards_keep_their_tone_when_jira_is_down_with_a_stale_snapshot(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies()
    new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK)
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_by_jql = {}
    fake_jira.search_body = {}

    html = new_jira_client(now=LATER, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK).text

    assert jira_summary_tones(html) == JIRA_TONES
    assert 'class="c-alert c-alert--warning"' in section_of(html, SUMMARY_ID)


def test_jira_summary_cards_keep_their_tone_when_jira_is_down_without_a_snapshot(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    html = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK).text

    assert jira_summary_tones(html) == JIRA_TONES


def test_without_jira_no_card_has_a_tone_and_the_notices_stay(
    new_jira_client: JiraClientFactory,
):
    html = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK).text

    assert "c-stat--" not in html
    assert NOT_CONFIGURED_TEXT in section_of(html, SUMMARY_ID)
    assert html.count("c-card c-notice c-notice--") == KIND_NOTICE_COUNT


def test_story_cards_carry_the_tone_of_their_state_in_order(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = story_replies()

    html = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK).text

    assert story_tones(html) == STORY_TONES


def test_story_cards_without_history_jql_keep_their_tone_and_start_with_the_label(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = story_replies()

    html = new_jira_client(now=FRIDAY).get(STATS_PATH, params=WEEK).text

    marker = f'id="{STORY_CARDS_ID}"'
    grid = html.split(marker, 1)[1].split("</div>", 1)[0]
    cards = ARTICLE_PATTERN.findall(grid)
    assert story_tones(html) == STORY_TONES
    assert all(CARD_VALUE_MARKUP not in card for card in cards)
    assert all(card.strip().startswith(f"<p {CARD_LABEL_MARKUP}>") for card in cards)


def test_story_cards_keep_their_tone_when_the_open_stories_fail(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = story_replies(
        **{STORIES_OPEN: httpx.Response(SERVICE_UNAVAILABLE, json={})}
    )

    html = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK).text

    assert story_tones(html) == STORY_TONES


def test_every_section_heading_of_the_results_has_the_email_title_class(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = story_replies()

    html = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL).get(STATS_PATH, params=WEEK).text

    headings = results_headings(html)
    sections = [item for item in headings if NOTICE_HEADING_CLASS not in item]
    assert len(sections) >= MIN_SECTION_HEADINGS
    assert all(SECTION_HEADING_CLASS in item for item in sections)


def test_section_headings_keep_the_title_class_without_jira(new_jira_client: JiraClientFactory):
    html = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK).text

    sections = [item for item in results_headings(html) if NOTICE_HEADING_CLASS not in item]
    assert sections
    assert all(SECTION_HEADING_CLASS in item for item in sections)


def test_notice_headings_do_not_take_the_section_title_class(
    new_jira_client: JiraClientFactory,
):
    html = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK).text

    notices = [item for item in results_headings(html) if NOTICE_HEADING_CLASS in item]
    assert len(notices) == KIND_NOTICE_COUNT
    assert not any(SECTION_HEADING_CLASS in item for item in notices)


def test_the_filters_heading_keeps_its_plain_style(new_jira_client: JiraClientFactory):
    html = new_jira_client(configured=False, now=FRIDAY).get(STATS_PATH, params=WEEK).text

    assert FILTERS_HEADING in html
    assert FILTERS_HEADING not in html.split(RESULTS_MARKER, 1)[1]


AI_LABEL = "llt_agente"
AI_FILL_PATTERN = re.compile(r'<rect class="c-bar__fill-ai"([^>]*)>')
ANA_TICKETS = 8
ANA_AI_TICKETS = 3
ZOE_TICKETS = 2
AGENT_INDEX = -1
ANA_NAME = "Ana Pérez"
ZOE_NAME = "Zoe"


def ai_replies() -> dict[str, Any]:
    """Return replies where Ana resolves 8 tickets (3 with the AI label) and Zoe resolves 2."""
    issues = [
        issue_json(
            f"OPS-{index}",
            status="Done",
            status_category="done",
            resolved=resolved_on(9),
            labels=[AI_LABEL] if index <= ANA_AI_TICKETS else None,
        )
        for index in range(1, ANA_TICKETS + 1)
    ] + [
        issue_json(
            f"OPS-{100 + index}",
            ZOE_ACCOUNT,
            "Zoe",
            status="Done",
            status_category="done",
            resolved=resolved_on(10),
        )
        for index in range(ZOE_TICKETS)
    ]
    return summary_replies(**{TICKETS_RESOLVED: body(*issues)})


def person_items(
    new_jira_client: JiraClientFactory,
    fake_jira: FakeJira,
    session: Session,
    agent_label: str | None,
) -> tuple[str, list[str]]:
    """Return the person section and its bar items for the AI replies."""
    create_catalog(session)
    fake_jira.search_by_jql = ai_replies()
    client = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL, agent_label=agent_label)
    response = client.get(STATS_PATH, params=WEEK)
    section = section_of(response.text, PERSON_ID)
    return section, BAR_PATTERN.findall(section)


def test_the_agent_row_draws_a_single_green_rect_and_a_green_figure(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    _, items = person_items(new_jira_client, fake_jira, session, AI_LABEL)

    agent = items[AGENT_INDEX]
    green = AI_FILL_PATTERN.search(agent)
    assert BAR_LABEL_PATTERN.search(agent).group(1).strip() == ui_messages.AGENT_ROW_LABEL
    assert len(RECT_PATTERN.findall(agent)) == 1
    assert green is not None
    assert 'x="0"' in green.group(1)
    assert 'width="60%"' in green.group(1)
    assert BAR_AI_VALUE_PATTERN.search(agent).group(1).strip() == str(ANA_AI_TICKETS)
    assert "c-bar__ai" not in agent
    assert "con IA" not in agent


def test_a_person_with_agent_tickets_shows_only_her_own_in_a_plain_blue_bar(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    _, items = person_items(new_jira_client, fake_jira, session, AI_LABEL)

    ana = items[0]
    assert BAR_LABEL_PATTERN.search(ana).group(1).strip() == ANA_NAME
    assert len(RECT_PATTERN.findall(ana)) == 1
    assert BAR_FILL_PATTERN.search(ana).group(1) == "100%"
    assert BAR_PLAIN_VALUE_PATTERN.search(ana).group(1).strip() == str(ANA_TICKETS - ANA_AI_TICKETS)
    assert "c-bar__value--ai" not in ana
    assert "c-bar__fill-ai" not in ana
    assert "con IA" not in ana


def test_the_people_are_ordered_by_the_net_amount_and_the_agent_row_is_last(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    _, items = person_items(new_jira_client, fake_jira, session, AI_LABEL)

    labels = [BAR_LABEL_PATTERN.search(item).group(1).strip() for item in items]
    figures = [BAR_VALUE_PATTERN.search(item).group(1).strip() for item in items]
    assert labels == [ANA_NAME, ZOE_NAME, ui_messages.AGENT_ROW_LABEL]
    assert figures == ["5", "2", "3"]


def test_the_person_bars_add_up_to_the_resolved_tickets(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    _, items = person_items(new_jira_client, fake_jira, session, AI_LABEL)

    figures = [int(BAR_VALUE_PATTERN.search(item).group(1)) for item in items]
    assert sum(figures) == ANA_TICKETS + ZOE_TICKETS


def test_a_person_without_ai_tickets_has_no_green_part_and_no_text(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    _, items = person_items(new_jira_client, fake_jira, session, AI_LABEL)

    zoe = next(item for item in items if ZOE_NAME in item)
    assert "c-bar__fill-ai" not in zoe
    assert "c-bar__value--ai" not in zoe
    assert "c-bar__ai" not in zoe
    assert "con IA" not in zoe
    assert "c-bar__figures" in zoe


def test_without_the_agent_label_no_bar_has_a_green_part_or_the_text(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    section, items = person_items(new_jira_client, fake_jira, session, None)

    assert len(items) == 2
    assert ui_messages.AGENT_ROW_LABEL not in section
    assert "c-bar__fill-ai" not in section
    assert "c-bar__value--ai" not in section
    assert "con IA" not in section


def test_resolved_by_day_never_draws_the_ai_part_even_with_the_label(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    create_catalog(session)
    fake_jira.search_by_jql = ai_replies()
    client = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL, agent_label=AI_LABEL)

    response = client.get(STATS_PATH, params=WEEK)

    section = section_of(response.text, DAY_ID)
    assert BAR_PATTERN.findall(section)
    assert "c-bar__fill-ai" not in section
    assert "c-bar__value--ai" not in section
    assert "con IA" not in section


def test_the_ai_bars_keep_the_track_hidden_and_use_no_inline_style(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    section, items = person_items(new_jira_client, fake_jira, session, AI_LABEL)

    tracks = BAR_TRACK_PATTERN.findall(section)
    assert len(tracks) == len(items)
    assert all('aria-hidden="true"' in track for track in tracks)
    assert "style=" not in section


AGENT_KEYS_ID = "stats-agent-keys-heading"
AGENT_KEYS_HEADING = "Tickets resueltos por agente"
AGENT_KEYS_PER_ROW = 5
AGENT_LINK_PATTERN = re.compile(r"<a ([^>]*)>(.*?)</a>", re.DOTALL)
SECTION_ID_PATTERN = re.compile(r'<section[^>]*aria-labelledby="([^"]+)"')
HX_REQUEST = {"HX-Request": "true"}
AGENT_ORDER = ["OPS-3", "OPS-5", "OPS-11", "OPS-2", "OPS-4", "OPS-7", "OPS-8"]
AGENT_DAYS = {
    "OPS-3": 9,
    "OPS-5": 9,
    "OPS-11": 9,
    "OPS-2": 10,
    "OPS-4": 10,
    "OPS-7": 11,
    "OPS-8": 12,
}


def agent_replies(keys: dict[str, int]) -> dict[str, Any]:
    """Return replies resolving each key on its day with the AI label, plus an unlabeled ticket."""
    issues = [
        issue_json(
            key, status="Done", status_category="done", resolved=resolved_on(day), labels=[AI_LABEL]
        )
        for key, day in keys.items()
    ]
    issues.append(
        issue_json("OPS-99", status="Done", status_category="done", resolved=resolved_on(9))
    )
    return summary_replies(**{TICKETS_RESOLVED: body(*issues)})


def agent_page(
    new_jira_client: JiraClientFactory,
    fake_jira: FakeJira,
    replies: dict[str, Any],
    agent_label: str | None = AI_LABEL,
    **options: Any,
):
    """Return the stats response of the week with the given replies and agent label."""
    fake_jira.search_by_jql = replies
    client = new_jira_client(
        now=FRIDAY, history_jql=HISTORY_JQL, agent_label=agent_label, **options
    )
    return client.get(STATS_PATH, params=WEEK)


def test_agent_keys_come_right_after_the_person_section_with_their_heading(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = agent_page(new_jira_client, fake_jira, agent_replies(AGENT_DAYS))

    ids = SECTION_ID_PATTERN.findall(response.text)
    assert ids[ids.index(PERSON_ID) + 1] == AGENT_KEYS_ID
    section = section_of(response.text, AGENT_KEYS_ID)
    assert f'<h2 id="{AGENT_KEYS_ID}" class="c-stats-heading">{AGENT_KEYS_HEADING}</h2>' in (
        response.text
    )
    assert "<thead" not in section
    assert "<th" not in section


def test_agent_keys_fill_rows_of_five_in_order_and_leave_the_rest_blank(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = agent_page(new_jira_client, fake_jira, agent_replies(AGENT_DAYS))

    section = section_of(response.text, AGENT_KEYS_ID)
    rows = table_rows(section)
    assert rows == [AGENT_ORDER[:5], [*AGENT_ORDER[5:], "", "", ""]]
    assert len(ROW_PATTERN.findall(section)) == len(rows)
    assert section.count("<td></td>") == 3


def test_every_agent_key_links_to_jira_in_a_new_tab(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = agent_page(new_jira_client, fake_jira, agent_replies(AGENT_DAYS))

    links = AGENT_LINK_PATTERN.findall(section_of(response.text, AGENT_KEYS_ID))
    assert [text for _, text in links] == AGENT_ORDER
    for attributes, text in links:
        assert f'href="{JIRA_URL}/browse/{text}"' in attributes
        assert 'target="_blank"' in attributes
        assert 'rel="noopener noreferrer"' in attributes


def test_agent_keys_count_matches_the_agent_card(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = agent_page(new_jira_client, fake_jira, agent_replies(AGENT_DAYS))

    links = AGENT_LINK_PATTERN.findall(section_of(response.text, AGENT_KEYS_ID))
    cards = [card_text(card) for card in summary_cards(response.text)]
    assert cards[-1] == f"{len(links)}|Tickets resueltos por agentes"


def test_agent_keys_that_fill_the_last_row_leave_no_blank_cell(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    keys = {f"OPS-{index}": 9 for index in range(1, AGENT_KEYS_PER_ROW + 1)}

    response = agent_page(new_jira_client, fake_jira, agent_replies(keys))

    section = section_of(response.text, AGENT_KEYS_ID)
    assert len(table_rows(section)) == 1
    assert "<td></td>" not in section


def test_agent_keys_without_labeled_tickets_say_there_is_no_data(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = agent_page(new_jira_client, fake_jira, agent_replies({}))

    section = section_of(response.text, AGENT_KEYS_ID)
    assert NO_DATA_TEXT in section
    assert "<table" not in section
    assert AGENT_KEYS_HEADING in response.text


def test_agent_keys_are_absent_without_the_agent_label(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = agent_page(new_jira_client, fake_jira, agent_replies(AGENT_DAYS), agent_label=None)

    assert AGENT_KEYS_ID not in response.text
    assert AGENT_KEYS_HEADING not in response.text


def test_agent_keys_are_absent_without_jira(new_jira_client: JiraClientFactory):
    response = new_jira_client(configured=False, agent_label=AI_LABEL, now=FRIDAY).get(
        STATS_PATH, params=WEEK
    )

    assert AGENT_KEYS_ID not in response.text


def test_agent_keys_are_absent_when_resolved_tickets_fail(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    replies = summary_replies(**{TICKETS_RESOLVED: httpx.Response(SERVICE_UNAVAILABLE, json={})})

    response = agent_page(new_jira_client, fake_jira, replies)

    assert AGENT_KEYS_ID not in response.text
    assert PERSON_ID not in response.text
    assert DAY_ID not in response.text


def test_agent_keys_travel_inside_the_results_of_an_htmx_request(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = agent_replies(AGENT_DAYS)
    client = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL, agent_label=AI_LABEL)

    response = client.get(STATS_PATH, params=WEEK, headers=HX_REQUEST)

    assert AGENT_KEYS_ID in response.text.split(RESULTS_MARKER, 1)[1]


def test_a_row_with_a_zero_figure_draws_no_rect_and_a_plain_zero(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    create_catalog(session)
    fake_jira.search_by_jql = ai_replies()
    client = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL, agent_label=AI_LABEL)

    section = section_of(client.get(STATS_PATH, params=WEEK).text, DAY_ID)

    empty = [item for item in BAR_PATTERN.findall(section) if RECT_PATTERN.search(item) is None]
    assert empty
    assert all(BAR_PLAIN_VALUE_PATTERN.search(item).group(1).strip() == "0" for item in empty)


def test_the_ai_figure_is_green_only_on_the_agent_row(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    section, _ = person_items(new_jira_client, fake_jira, session, AI_LABEL)

    assert section.count("c-bar__value--ai") == 1
