import datetime as dt
import re
from collections.abc import Callable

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
ARTICLE_PATTERN = re.compile(r'<article class="c-card c-stat">(.*?)</article>', re.DOTALL)
JIRA_SUMMARY_MARKER = 'aria-labelledby="stats-jira-summary-heading"'
GRID_MARKUP = '<div class="c-card-grid">'
NOT_CONFIGURED_TEXT = "Jira no está configurado."
OLD_TOTALS_TEXT = "Registros: 3 · Minutos"
TRUNCATED_NOTICE = "Puede haber más tickets"
CARD_COUNT = 4
JIRA_QUERIES_WITHOUT_HISTORY = 3  # the period range, the open snapshot and the resolved tickets
JIRA_CARD = -1
TEXT_OCCURRENCES = 3  # the card, the alert of the Jira summary and the tickets table


def cards(response_text: str) -> list[str]:
    """Return the inner HTML of every ``<article>`` before the Jira summary (the records grid)."""
    return ARTICLE_PATTERN.findall(response_text.split(JIRA_SUMMARY_MARKER)[0])


def jira_card(response_text: str) -> str:
    """Return the Jira card, after checking that the page shows all four cards."""
    found = cards(response_text)
    assert len(found) == CARD_COUNT
    return found[JIRA_CARD]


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


def test_cards_show_the_totals_of_the_period_in_a_grid(
    new_jira_client: JiraClientFactory, session: Session
):
    create_totals_case(session)

    response = new_jira_client(configured=False).get(STATS_PATH, params=PERIOD)

    found = cards(response.text)
    assert response.status_code == OK_STATUS
    assert GRID_MARKUP in response.text
    assert len(found) == CARD_COUNT
    assert "Horas-persona" in found[0] and "2,8" in found[0]
    assert "165 minutos-persona" in found[0]
    assert "Registros" in found[1] and '<strong class="c-stat__value">3</strong>' in found[1]
    assert "105 minutos de reloj" in found[1]
    assert "Personas con registros" in found[2]
    assert '<strong class="c-stat__value">3</strong>' in found[2]


def test_cards_of_an_empty_period_show_zeros(new_jira_client: JiraClientFactory):
    response = new_jira_client(configured=False).get(STATS_PATH, params=PERIOD)

    found = cards(response.text)
    assert len(found) == CARD_COUNT
    assert '<strong class="c-stat__value">0,0</strong>' in found[0]
    assert '<strong class="c-stat__value">0</strong>' in found[1]
    assert '<strong class="c-stat__value">0</strong>' in found[2]


def test_jira_card_shows_the_period_ticket_count_and_dates(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_body = {"issues": [issue_json(f"OPS-{n}") for n in range(4)]}

    response = new_jira_client().get(STATS_PATH, params={**PERIOD, "jira_filter": "open"})

    card = jira_card(response.text)
    assert "Tickets de Jira" in card
    assert '<strong class="c-stat__value">4</strong>' in card
    assert "Del 2026-11-01 al 2026-11-30" in card
    assert "Incidencias abiertas" not in card
    assert TRUNCATED_NOTICE not in card


def test_jira_card_shows_the_period_dates_without_a_filter_parameter(
    new_jira_client: JiraClientFactory,
):
    response = new_jira_client().get(STATS_PATH, params=PERIOD)

    card = jira_card(response.text)
    assert "Del 2026-11-01 al 2026-11-30" in card


def test_jira_card_without_jira_shows_the_reason_and_no_count(
    new_jira_client: JiraClientFactory,
):
    response = new_jira_client(configured=False).get(STATS_PATH, params=PERIOD)

    card = jira_card(response.text)
    assert NOT_CONFIGURED_TEXT in card
    assert "c-stat__value" not in card


def test_jira_card_with_an_error_shows_the_text_of_the_table(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_status = BAD_REQUEST_STATUS
    fake_jira.search_body = {"errorMessages": ["Field foo does not exist"]}

    response = new_jira_client().get(STATS_PATH, params=PERIOD)

    card = jira_card(response.text)
    assert "La JQL no es válida: Field foo does not exist" in card
    assert "c-stat__value" not in card
    assert response.text.count("La JQL no es válida: Field foo does not exist") == TEXT_OCCURRENCES


def test_jira_card_of_a_truncated_snapshot_shows_the_count_and_the_notice(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_pages = [
        {"issues": [issue_json("OPS-1")], "nextPageToken": "same"},
        {"issues": [issue_json("OPS-2")], "nextPageToken": "same"},
    ]

    response = new_jira_client().get(STATS_PATH, params=PERIOD)

    card = jira_card(response.text)
    assert '<strong class="c-stat__value">2</strong>' in card
    assert TRUNCATED_NOTICE in card


def test_jira_card_with_zero_tickets_shows_the_zero_and_no_error(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_body = {"issues": []}

    response = new_jira_client().get(STATS_PATH, params=PERIOD)

    card = jira_card(response.text)
    assert '<strong class="c-stat__value">0</strong>' in card
    assert NOT_CONFIGURED_TEXT not in card
    assert "La JQL no es válida" not in card
    assert TRUNCATED_NOTICE not in card


def test_each_jira_query_runs_once_per_page_load(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    new_jira_client().get(STATS_PATH, params=PERIOD)

    jqls = fake_jira.jqls()
    assert len(jqls) == len(set(jqls)) == JIRA_QUERIES_WITHOUT_HISTORY


def test_htmx_request_with_person_shows_the_four_cards(
    new_jira_client: JiraClientFactory, session: Session
):
    create_totals_case(session)
    person_id = catalog.list_people(session)[0].id

    response = new_jira_client(configured=False).get(
        STATS_PATH, params={**PERIOD, "person_id": str(person_id)}, headers=HTMX_HEADERS
    )

    assert response.status_code == OK_STATUS
    assert len(cards(response.text)) == CARD_COUNT


def test_invalid_period_page_has_no_cards(new_jira_client: JiraClientFactory):
    response = new_jira_client(configured=False).get(STATS_PATH, params={"period": "all"})

    assert response.status_code == BAD_REQUEST_STATUS
    assert "<article" not in response.text


def test_page_no_longer_shows_the_totals_line(new_jira_client: JiraClientFactory, session: Session):
    create_totals_case(session)

    response = new_jira_client(configured=False).get(STATS_PATH, params=PERIOD)

    assert OLD_TOTALS_TEXT not in response.text
    assert "Minutos-persona: 165" not in response.text
