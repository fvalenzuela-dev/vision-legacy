import datetime as dt
import re
from collections.abc import Callable

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from jira_fakes import FakeJira, issue_json
from radar_equipo.domain import catalog, records

type JiraClientFactory = Callable[..., TestClient]

OK_STATUS = 200
BAD_REQUEST_STATUS = 400
STATS_PATH = "/stats"
HTMX_HEADERS = {"HX-Request": "true"}
NOW = dt.datetime(2026, 11, 20, 15, 0)
PERIOD = {"period": "current_month"}
ARTICLE_PATTERN = re.compile(
    r'<article class="c-card c-stat c-stat--[a-z]+">(.*?)</article>', re.DOTALL
)
TONE_PATTERN = re.compile(r'<article class="c-card c-stat c-stat--([a-z]+)">')
JIRA_SUMMARY_MARKER = 'aria-labelledby="stats-jira-summary-heading"'
NOT_CONFIGURED_TEXT = "Jira no está configurado."
OLD_TOTALS_TEXT = "Registros: 3 · Minutos"
RESULTS_MARKER = 'id="stats-results"'
TOOLBAR_MARKUP = 'class="c-stats-toolbar"'
LABEL_PATTERN = re.compile(r'<p class="c-stat__label">(.*?)</p>', re.DOTALL)
JIRA_CARD_LABELS = [
    "Tickets resueltos",
    "Historias finalizadas",
    "Tickets desestimados",
    "Tickets pendientes",
]
REMOVED_LABELS = ["Horas-persona", "Registros", "Personas con registros", "Tickets de Jira"]
CARD_COUNT = 4
STORY_CARD_COUNT = 5
JIRA_QUERIES_WITHOUT_HISTORY = 2  # the open snapshot and the resolved tickets


def results_html(response_text: str) -> str:
    """Return the page markup from ``#stats-results`` on."""
    return response_text.split(RESULTS_MARKER, 1)[1]


def stat_labels(response_text: str) -> list[str]:
    """Return the label of every stat card of ``#stats-results``, in page order."""
    return [label.strip() for label in LABEL_PATTERN.findall(results_html(response_text))]


def add_record(session: Session, person_ids: list[int], duration_min: int) -> None:
    """Create a record of the given duration for the given people."""
    data = records.RecordInput.model_validate(
        {
            "kind": "meeting",
            "date": dt.date(2026, 11, 10),
            "duration_min": duration_min,
            "person_ids": person_ids,
            "description": "Sync",
        }
    )
    records.create_record(session, data, lambda: NOW)


def create_totals_case(session: Session) -> None:
    """Create 3 records, 105 clock minutes, 165 person minutes and 3 people with records."""
    ana, eva, luis = (catalog.create_person(session, name).id for name in ("Ana", "Eva", "Luis"))
    add_record(session, [ana, eva], 60)
    add_record(session, [luis], 30)
    add_record(session, [ana], 15)


def test_first_cards_are_the_jira_ones_in_order(new_jira_client: JiraClientFactory):
    response = new_jira_client().get(STATS_PATH, params=PERIOD)

    assert response.status_code == OK_STATUS
    assert stat_labels(response.text)[:CARD_COUNT] == JIRA_CARD_LABELS


def test_jira_cards_are_the_first_content_after_the_toolbar(new_jira_client: JiraClientFactory):
    response = new_jira_client().get(STATS_PATH, params=PERIOD)

    after_toolbar = results_html(response.text).split(TOOLBAR_MARKUP, 1)[1]
    assert after_toolbar.index(JIRA_SUMMARY_MARKER) < after_toolbar.index("c-card-grid")
    assert after_toolbar.index("c-card-grid") < after_toolbar.index("c-stat__label")
    assert after_toolbar.split(JIRA_SUMMARY_MARKER, 1)[0].count("<article") == 0


def test_only_the_jira_summary_grid_is_compact(new_jira_client: JiraClientFactory):
    response = new_jira_client().get(STATS_PATH, params=PERIOD)

    html = results_html(response.text)
    summary = html.split(JIRA_SUMMARY_MARKER, 1)[1].split("<section", 1)[0]
    assert 'class="c-card-grid c-card-grid--compact"' in summary
    assert html.count("c-card-grid--compact") == 1
    assert 'class="c-card-grid" id="stats-stories-cards"' in html
    assert 'class="c-card-grid" id="stats-progress-cards"' in html


def test_records_cards_are_gone(new_jira_client: JiraClientFactory, session: Session):
    create_totals_case(session)

    response = new_jira_client().get(STATS_PATH, params=PERIOD)

    labels = stat_labels(response.text)
    assert not set(labels) & set(REMOVED_LABELS)
    assert len(labels) == CARD_COUNT + STORY_CARD_COUNT
    assert "Personas con registros" not in response.text
    assert "165 minutos-persona" not in response.text
    assert "105 minutos de reloj" not in response.text


def test_without_jira_the_summary_block_comes_first_after_the_toolbar(
    new_jira_client: JiraClientFactory, session: Session
):
    create_totals_case(session)

    response = new_jira_client(configured=False).get(STATS_PATH, params=PERIOD)

    after_toolbar = results_html(response.text).split(TOOLBAR_MARKUP, 1)[1]
    summary_start = after_toolbar.index(JIRA_SUMMARY_MARKER)
    assert after_toolbar[:summary_start].count("c-stat") == 0
    assert NOT_CONFIGURED_TEXT in after_toolbar[summary_start:].split("</section>", 1)[0]
    assert not set(stat_labels(response.text)) & set(REMOVED_LABELS)


def test_each_jira_query_runs_once_per_page_load(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    new_jira_client().get(STATS_PATH, params=PERIOD)

    jqls = fake_jira.jqls()
    assert len(jqls) == len(set(jqls)) == JIRA_QUERIES_WITHOUT_HISTORY


def test_htmx_request_with_a_person_id_in_the_url_shows_the_jira_cards(
    new_jira_client: JiraClientFactory, session: Session
):
    create_totals_case(session)
    person_id = catalog.list_people(session)[0].id

    response = new_jira_client().get(
        STATS_PATH, params={**PERIOD, "person_id": str(person_id)}, headers=HTMX_HEADERS
    )

    assert response.status_code == OK_STATUS
    assert stat_labels(response.text)[:CARD_COUNT] == JIRA_CARD_LABELS


def test_invalid_period_page_has_no_cards(new_jira_client: JiraClientFactory):
    response = new_jira_client(configured=False).get(STATS_PATH, params={"period": "all"})

    assert response.status_code == BAD_REQUEST_STATUS
    assert "<article" not in response.text


def test_page_no_longer_shows_the_totals_line(new_jira_client: JiraClientFactory, session: Session):
    create_totals_case(session)

    response = new_jira_client(configured=False).get(STATS_PATH, params=PERIOD)

    assert OLD_TOTALS_TEXT not in response.text
    assert "Minutos-persona: 165" not in response.text


PRIORITY_LABEL = "LLT_Priorizado"
PRIORITIZED_TITLE = "Tickets priorizados"
OPS_RESOLVED = "(project = OPS) AND resolutiondate"
OPS_OPEN = "(project = OPS) AND statusCategory"
HISTORY_JQL = "project = HIST"
JIRA_QUERIES_WITH_HISTORY = 4
PRIORITIZED_VALUE_PATTERN = re.compile(r'<strong class="c-stat__value">(.*?)</strong>', re.DOTALL)
NOTE_MARKUP = "c-stat__note"
JIRA_CARD_COUNT_WITH_LABEL = 5
PRIORITIZED_POSITION = 4
SERVER_ERROR = 500
JIRA_SUMMARY_END = "</section>"


def resolved_on(day: int) -> str:
    """Return a ``resolutiondate`` of a day of November 2026 in the Santiago offset."""
    return f"2026-11-{day:02d}T12:00:00.000-0300"


def labeled_replies(label: str = PRIORITY_LABEL) -> dict[str, object]:
    """Replies with 1 pending and 1 resolved ticket labeled, 1 dismissed labeled and 1 unlabeled."""
    return {
        OPS_OPEN: {
            "issues": [
                issue_json("OPS-20", labels=[label]),
                issue_json("OPS-21", labels=["other"]),
            ]
        },
        OPS_RESOLVED: {
            "issues": [
                issue_json(
                    "OPS-10",
                    status="Done",
                    status_category="done",
                    resolved=resolved_on(10),
                    labels=[label],
                ),
                issue_json(
                    "OPS-11",
                    status="Desestimado",
                    status_category="done",
                    resolved=resolved_on(11),
                    labels=[label],
                ),
            ]
        },
    }


def jira_summary_cards(response_text: str) -> list[str]:
    """Return the markup of the articles of the Jira summary section."""
    section = results_html(response_text).split(JIRA_SUMMARY_MARKER, 1)[1]
    return ARTICLE_PATTERN.findall(section.split(JIRA_SUMMARY_END, 1)[0])


def prioritized_article(response_text: str) -> str:
    """Return the fifth card of the Jira summary, after checking that there are five."""
    cards = jira_summary_cards(response_text)
    assert len(cards) == JIRA_CARD_COUNT_WITH_LABEL
    return cards[PRIORITIZED_POSITION]


def test_with_a_label_the_jira_summary_has_five_cards(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = labeled_replies()

    response = new_jira_client(priority_label=PRIORITY_LABEL).get(STATS_PATH, params=PERIOD)

    assert response.status_code == OK_STATUS
    assert len(jira_summary_cards(response.text)) == JIRA_CARD_COUNT_WITH_LABEL


def test_the_prioritized_card_is_fifth_and_counts_pending_plus_resolved_without_dismissed(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = labeled_replies()

    response = new_jira_client(priority_label=PRIORITY_LABEL).get(STATS_PATH, params=PERIOD)

    article = prioritized_article(response.text)
    assert LABEL_PATTERN.findall(article)[0].strip() == PRIORITIZED_TITLE
    assert PRIORITIZED_VALUE_PATTERN.findall(article)[0].strip() == "2"


def test_the_prioritized_card_has_no_note(new_jira_client: JiraClientFactory, fake_jira: FakeJira):
    fake_jira.search_by_jql = labeled_replies()

    response = new_jira_client(priority_label=PRIORITY_LABEL).get(STATS_PATH, params=PERIOD)

    assert NOTE_MARKUP not in prioritized_article(response.text)


def test_the_first_four_cards_keep_their_order_with_a_label(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = labeled_replies()

    response = new_jira_client(priority_label=PRIORITY_LABEL).get(STATS_PATH, params=PERIOD)

    assert len(jira_summary_cards(response.text)) == JIRA_CARD_COUNT_WITH_LABEL
    assert stat_labels(response.text)[:CARD_COUNT] == JIRA_CARD_LABELS


def test_a_label_written_with_other_case_in_jira_counts(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = labeled_replies(PRIORITY_LABEL.lower())

    response = new_jira_client(priority_label=PRIORITY_LABEL).get(STATS_PATH, params=PERIOD)

    assert PRIORITIZED_VALUE_PATTERN.findall(prioritized_article(response.text))[0].strip() == "2"


def test_without_the_variable_there_are_four_cards_and_no_prioritized_text(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = labeled_replies()

    response = new_jira_client().get(STATS_PATH, params=PERIOD)

    assert len(jira_summary_cards(response.text)) == CARD_COUNT
    assert PRIORITIZED_TITLE not in response.text


def test_with_the_open_search_failing_the_prioritized_card_shows_a_dash(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = {
        **labeled_replies(),
        OPS_OPEN: httpx.Response(SERVER_ERROR, json={}),
    }

    response = new_jira_client(priority_label=PRIORITY_LABEL).get(STATS_PATH, params=PERIOD)

    article = prioritized_article(response.text)
    assert PRIORITIZED_VALUE_PATTERN.findall(article)[0].strip() == "—"
    assert NOTE_MARKUP not in article


def test_with_the_resolved_search_failing_the_prioritized_card_shows_a_dash(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = {
        **labeled_replies(),
        OPS_RESOLVED: httpx.Response(SERVER_ERROR, json={}),
    }

    response = new_jira_client(priority_label=PRIORITY_LABEL).get(STATS_PATH, params=PERIOD)

    article = prioritized_article(response.text)
    assert PRIORITIZED_VALUE_PATTERN.findall(article)[0].strip() == "—"
    assert NOTE_MARKUP not in article


def test_without_jira_the_block_has_no_prioritized_card(new_jira_client: JiraClientFactory):
    response = new_jira_client(configured=False, priority_label=PRIORITY_LABEL).get(
        STATS_PATH, params=PERIOD
    )

    section = results_html(response.text).split(JIRA_SUMMARY_MARKER, 1)[1]
    block = section.split(JIRA_SUMMARY_END, 1)[0]
    assert NOT_CONFIGURED_TEXT in block
    assert PRIORITIZED_TITLE not in response.text


def test_the_label_never_enters_a_jql_and_the_search_count_is_unchanged(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = labeled_replies()

    new_jira_client(priority_label=PRIORITY_LABEL, history_jql=HISTORY_JQL).get(
        STATS_PATH, params=PERIOD
    )

    jqls = fake_jira.jqls()
    assert len(jqls) == JIRA_QUERIES_WITH_HISTORY
    assert not any(PRIORITY_LABEL.casefold() in jql.casefold() for jql in jqls)


def test_the_search_count_without_history_is_unchanged_with_a_label(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = labeled_replies()

    new_jira_client(priority_label=PRIORITY_LABEL).get(STATS_PATH, params=PERIOD)

    assert len(fake_jira.jqls()) == JIRA_QUERIES_WITHOUT_HISTORY


LABELED_TONES = ["primary", "success", "neutral", "warning", "accent"]
UNLABELED_TONES = ["primary", "success", "neutral", "warning"]


def jira_summary_tones(response_text: str) -> list[str]:
    """Return the tone class of every card of the Jira summary section, in order."""
    section = results_html(response_text).split(JIRA_SUMMARY_MARKER, 1)[1]
    return TONE_PATTERN.findall(section.split(JIRA_SUMMARY_END, 1)[0])


def test_with_a_label_the_five_jira_cards_carry_their_tones_in_order(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = labeled_replies()

    response = new_jira_client(priority_label=PRIORITY_LABEL).get(STATS_PATH, params=PERIOD)

    assert jira_summary_tones(response.text) == LABELED_TONES


def test_without_the_variable_the_four_jira_cards_have_no_accent_tone(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = labeled_replies()

    response = new_jira_client().get(STATS_PATH, params=PERIOD)

    assert jira_summary_tones(response.text) == UNLABELED_TONES
    assert "c-stat--accent" not in response.text


AGENT_LABEL = "LLT_Agent_Resolved"
AGENT_TITLE = "Tickets resueltos por agentes"
AGENT_TONE = "primary"
JIRA_CARD_COUNT_WITH_AGENT = 5


def agent_replies() -> dict[str, object]:
    """Replies with 2 resolved agent tickets (one in caps), 1 unlabeled and 1 dismissed labeled."""
    resolved = {
        "status": "Done",
        "status_category": "done",
    }
    return {
        OPS_OPEN: {"issues": [issue_json("OPS-20", labels=[AGENT_LABEL])]},
        OPS_RESOLVED: {
            "issues": [
                issue_json("OPS-10", resolved=resolved_on(10), labels=[AGENT_LABEL], **resolved),
                issue_json(
                    "OPS-12", resolved=resolved_on(12), labels=[AGENT_LABEL.upper()], **resolved
                ),
                issue_json("OPS-13", resolved=resolved_on(13), labels=["other"], **resolved),
                issue_json(
                    "OPS-11",
                    resolved=resolved_on(11),
                    labels=[AGENT_LABEL],
                    status="Desestimado",
                    status_category="done",
                ),
            ]
        },
    }


def agent_article(response_text: str) -> str:
    """Return the last card of the Jira summary, after checking that there are five."""
    cards = jira_summary_cards(response_text)
    assert len(cards) == JIRA_CARD_COUNT_WITH_AGENT
    return cards[-1]


def test_with_the_agent_variable_the_last_card_counts_resolved_labeled_tickets(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = agent_replies()

    response = new_jira_client(agent_label=AGENT_LABEL).get(STATS_PATH, params=PERIOD)

    assert response.status_code == OK_STATUS
    article = agent_article(response.text)
    assert LABEL_PATTERN.findall(article)[0].strip() == AGENT_TITLE
    assert PRIORITIZED_VALUE_PATTERN.findall(article)[0].strip() == "2"
    section = results_html(response.text).split(JIRA_SUMMARY_MARKER, 1)[1]
    tones = TONE_PATTERN.findall(section.split(JIRA_SUMMARY_END, 1)[0])
    assert tones[-1] == AGENT_TONE
    assert NOTE_MARKUP not in article


def test_without_the_agent_variable_the_agent_text_does_not_appear(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = agent_replies()

    response = new_jira_client().get(STATS_PATH, params=PERIOD)

    assert AGENT_TITLE not in response.text


def test_with_the_resolved_search_failing_the_agent_card_shows_a_dash(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = {
        **agent_replies(),
        OPS_RESOLVED: httpx.Response(SERVER_ERROR, json={}),
    }

    response = new_jira_client(agent_label=AGENT_LABEL).get(STATS_PATH, params=PERIOD)

    article = agent_article(response.text)
    assert LABEL_PATTERN.findall(article)[0].strip() == AGENT_TITLE
    assert PRIORITIZED_VALUE_PATTERN.findall(article)[0].strip() == "—"


def test_without_jira_there_is_no_agent_card_even_with_the_variable(
    new_jira_client: JiraClientFactory,
):
    response = new_jira_client(configured=False, agent_label=AGENT_LABEL).get(
        STATS_PATH, params=PERIOD
    )

    assert NOT_CONFIGURED_TEXT in response.text
    assert AGENT_TITLE not in response.text
