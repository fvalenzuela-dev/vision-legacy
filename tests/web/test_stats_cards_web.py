import datetime as dt
import re
from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from jira_fakes import FakeJira
from radar_equipo.domain import catalog, records

type JiraClientFactory = Callable[..., TestClient]

OK_STATUS = 200
BAD_REQUEST_STATUS = 400
STATS_PATH = "/stats"
HTMX_HEADERS = {"HX-Request": "true"}
NOW = dt.datetime(2026, 11, 20, 15, 0)
PERIOD = {"period": "current_month"}
ARTICLE_PATTERN = re.compile(r'<article class="c-card c-stat">(.*?)</article>', re.DOTALL)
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
STORY_CARD_COUNT = 4
JIRA_QUERIES_WITHOUT_HISTORY = 3  # the period range, the open snapshot and the resolved tickets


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


def test_htmx_request_with_person_shows_the_jira_cards(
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
