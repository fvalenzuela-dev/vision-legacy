import datetime as dt
import re
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from jira_fakes import ANA_ACCOUNT, JIRA_EMAIL, JIRA_TOKEN, FakeJira
from person_sql import set_account
from radar_equipo.domain import catalog, records, summary

type JiraClientFactory = Callable[..., TestClient]

OK_STATUS = 200
BAD_REQUEST_STATUS = 400
SUMMARY_PATH = "/stats/summary.json"
STATS_PATH = "/stats"
NOW = dt.datetime(2026, 11, 20, 15, 0)
PERIOD = {"period": "current_month"}
HTMX_HEADERS = {"HX-Request": "true"}
TICKETS_HEADING = "Tickets de Jira por persona"
NOT_CONFIGURED_TEXT = "Jira no está configurado."
UNAVAILABLE_TEXT = "Jira no respondió."
SERVICE_UNAVAILABLE = 503
OPEN_CLAUSE = "statusCategory != Done"
OPEN_PLUS_RESOLVED_SEARCHES = 2
EXPORT_LABEL = "Exportar resumen (JSON)"
INVALID_PERIOD_TEXT = "El período elegido no es válido."
ROW_PATTERN = re.compile(r"<tr>\s*<td>(.*?)</td>\s*<td>(\d+)</td>\s*</tr>")


def add_record(session: Session, person_ids: list[int], **overrides: object) -> None:
    values: dict[str, object] = {
        "kind": "meeting",
        "date": dt.date(2026, 11, 10),
        "duration_min": 60,
        "person_ids": person_ids,
        "description": "Weekly sync",
    }
    values.update(overrides)
    records.create_record(session, records.RecordInput.model_validate(values), lambda: NOW)


def ticket_rows(page: str) -> dict[str, int]:
    """Read the name and ticket count of every row of the Jira tickets table."""
    section = page.split(TICKETS_HEADING, 1)[1].split("<h2>", 1)[0]
    return {name: int(count) for name, count in ROW_PATTERN.findall(section)}


def create_team(session: Session) -> None:
    ana = catalog.create_person(session, "Ana")
    set_account(session, ana.id, ANA_ACCOUNT)
    catalog.create_person(session, "Luis")
    add_record(session, [ana.id])


def test_summary_json_is_a_download_that_validates_against_the_model(
    new_jira_client: JiraClientFactory, session: Session
):
    create_team(session)

    response = new_jira_client().get(SUMMARY_PATH, params=PERIOD)

    assert response.status_code == OK_STATUS
    assert response.headers["content-type"].startswith("application/json")
    assert response.headers["content-disposition"] == (
        'attachment; filename="resumen_2026-11-01_2026-11-30.json"'
    )
    parsed = summary.PeriodSummary.model_validate_json(response.text)
    assert parsed.meta.record_count == 1
    assert parsed.jira is not None
    assert len(parsed.jira.tickets) == 3


def test_summary_json_never_contains_the_token_or_the_email(
    new_jira_client: JiraClientFactory, session: Session
):
    create_team(session)

    text = new_jira_client().get(SUMMARY_PATH, params=PERIOD).text

    assert summary.PeriodSummary.model_validate_json(text).jira is not None
    assert JIRA_TOKEN not in text
    assert JIRA_EMAIL not in text


def test_summary_json_with_range_filter_uses_the_period_in_the_jql(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    params = {**PERIOD, "jira_filter": "range"}

    response = new_jira_client().get(SUMMARY_PATH, params=params)

    assert response.status_code == OK_STATUS
    assert 'created >= "2026-11-01" AND created < "2026-12-01"' in fake_jira.jqls()[0]


def test_summary_json_without_jira_has_a_null_jira_section(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = new_jira_client(configured=False).get(SUMMARY_PATH, params=PERIOD)

    parsed = summary.PeriodSummary.model_validate_json(response.text)
    assert response.status_code == OK_STATUS
    assert parsed.jira is None
    assert parsed.meta.jira_status == "not_configured"
    assert fake_jira.requests == []


def test_summary_json_rejects_an_unknown_jira_filter(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = new_jira_client().get(SUMMARY_PATH, params={**PERIOD, "jira_filter": "foo"})

    assert response.status_code == BAD_REQUEST_STATUS
    assert fake_jira.requests == []


@pytest.mark.parametrize("period", ["all", "last_week", "<script>"])
def test_summary_json_rejects_periods_that_are_not_offered(
    new_jira_client: JiraClientFactory, period: str
):
    response = new_jira_client().get(SUMMARY_PATH, params={"period": period})

    assert response.status_code == BAD_REQUEST_STATUS
    assert INVALID_PERIOD_TEXT in response.text


def test_summary_json_defaults_to_the_current_month(new_jira_client: JiraClientFactory):
    response = new_jira_client().get(SUMMARY_PATH)

    assert response.status_code == OK_STATUS
    assert "resumen_2026-11-01_2026-11-30.json" in response.headers["content-disposition"]


def test_summary_json_ignores_the_removed_from_and_to_parameters(
    new_jira_client: JiraClientFactory,
):
    response = new_jira_client().get(SUMMARY_PATH, params={"from": "ayer", "to": "2020-01-01"})

    assert response.status_code == OK_STATUS
    assert "resumen_2026-11-01_2026-11-30.json" in response.headers["content-disposition"]


def test_summary_json_for_the_current_week_has_its_monday_and_sunday(
    new_jira_client: JiraClientFactory,
):
    params = {"period": "current_week", "jira_filter": "open"}

    response = new_jira_client().get(SUMMARY_PATH, params=params)

    parsed = summary.PeriodSummary.model_validate_json(response.text)
    assert response.status_code == OK_STATUS
    assert parsed.meta.date_from == dt.date(2026, 11, 16)
    assert parsed.meta.date_to == dt.date(2026, 11, 22)


def test_stats_page_range_filter_uses_the_selected_period(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    params = {"period": "current_year", "jira_filter": "range"}

    response = new_jira_client().get(STATS_PATH, params=params)

    assert response.status_code == OK_STATUS
    assert 'created >= "2026-01-01" AND created < "2027-01-01"' in fake_jira.jqls()[0]
    assert "Del 2026-01-01 al 2026-12-31" in response.text


def test_stats_page_shows_ticket_counts_per_person(
    new_jira_client: JiraClientFactory, session: Session
):
    create_team(session)

    response = new_jira_client().get(STATS_PATH, params=PERIOD)

    assert response.status_code == OK_STATUS
    assert ticket_rows(response.text) == {
        "Ana": 1,
        "Sin asignar": 1,
        "Fuera del catálogo": 1,
    }


def test_stats_page_links_the_summary_export_with_the_period_and_filter(
    new_jira_client: JiraClientFactory, session: Session
):
    create_team(session)

    text = new_jira_client().get(STATS_PATH, params=PERIOD).text

    assert EXPORT_LABEL in text
    assert "/stats/summary.json?period=current_month&amp;jira_filter=open" in text
    assert "summary.json?from=" not in text
    assert "&amp;to=" not in text


def test_stats_page_uses_the_selected_jira_filter(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    params = {**PERIOD, "jira_filter": "week"}

    response = new_jira_client().get(STATS_PATH, params=params)

    assert response.status_code == OK_STATUS
    assert "created >= -7d" in fake_jira.jqls()[0]
    assert '<option value="week" selected>' in response.text


def test_stats_page_range_filter_uses_the_period(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    params = {**PERIOD, "jira_filter": "range"}

    new_jira_client().get(STATS_PATH, params=params)

    assert 'created >= "2026-11-01" AND created < "2026-12-01"' in fake_jira.jqls()[0]


def test_stats_page_shares_the_incidents_cache(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = new_jira_client()

    client.get("/incidents")
    response = client.get(STATS_PATH, params=PERIOD)

    open_searches = [jql for jql in fake_jira.jqls() if OPEN_CLAUSE in jql]
    assert ticket_rows(response.text)["Sin asignar"] == 1
    assert len(open_searches) == 1
    assert len(fake_jira.jqls()) == OPEN_PLUS_RESOLVED_SEARCHES


def test_stats_page_rejects_an_unknown_jira_filter(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = new_jira_client().get(STATS_PATH, params={**PERIOD, "jira_filter": "foo"})

    assert response.status_code == BAD_REQUEST_STATUS
    assert fake_jira.requests == []


def test_stats_page_works_without_jira(new_jira_client: JiraClientFactory, fake_jira: FakeJira):
    response = new_jira_client(configured=False).get(STATS_PATH, params=PERIOD)

    assert response.status_code == OK_STATUS
    assert NOT_CONFIGURED_TEXT in response.text
    assert TICKETS_HEADING in response.text
    assert fake_jira.requests == []


def test_stats_page_works_with_jira_down(new_jira_client: JiraClientFactory, fake_jira: FakeJira):
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    response = new_jira_client().get(STATS_PATH, params=PERIOD)

    assert response.status_code == OK_STATUS
    assert UNAVAILABLE_TEXT in response.text


def test_changing_person_with_htmx_queries_jira_once_within_the_ttl(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    create_team(session)
    first, second = (person.id for person in catalog.list_people(session)[:2])
    client = new_jira_client()

    responses = [
        client.get(STATS_PATH, params={**PERIOD, "person_id": str(person)}, headers=HTMX_HEADERS)
        for person in (first, second)
    ]

    assert [response.status_code for response in responses] == [OK_STATUS, OK_STATUS]
    assert all(TICKETS_HEADING in response.text for response in responses)
    assert len(fake_jira.requests) == OPEN_PLUS_RESOLVED_SEARCHES


STATS_FILTER_VALUES = ["open", "week", "month", "year", "range"]
STATS_FILTER_LABELS = [
    "Incidencias abiertas",
    "Últimos 7 días",
    "Últimos 30 días",
    "Últimos 365 días",
    "Período seleccionado",
]
CALENDAR_FILTERS = ["current_month", "current_year"]
JIRA_SELECT_PATTERN = re.compile(r'<select[^>]*name="jira_filter"[^>]*>(.*?)</select>', re.DOTALL)
OPTION_VALUE_PATTERN = re.compile(r'<option value="([^"]*)"[^>]*>(.*?)</option>', re.DOTALL)


def test_stats_jira_selector_offers_exactly_its_five_filters(new_jira_client: JiraClientFactory):
    html = new_jira_client().get(STATS_PATH, params=PERIOD).text

    options = OPTION_VALUE_PATTERN.findall(JIRA_SELECT_PATTERN.search(html).group(1))
    assert [value for value, _ in options] == STATS_FILTER_VALUES
    assert [label.strip() for _, label in options] == STATS_FILTER_LABELS


def test_stats_page_rejects_the_calendar_filters(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = new_jira_client()

    for value in CALENDAR_FILTERS:
        response = client.get(STATS_PATH, params={**PERIOD, "jira_filter": value})

        assert response.status_code == BAD_REQUEST_STATUS
    assert fake_jira.requests == []


def test_summary_json_rejects_the_calendar_filters(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = new_jira_client()

    for value in CALENDAR_FILTERS:
        response = client.get(SUMMARY_PATH, params={**PERIOD, "jira_filter": value})

        assert response.status_code == BAD_REQUEST_STATUS
    assert fake_jira.requests == []


def test_stats_page_still_accepts_week_and_range(new_jira_client: JiraClientFactory):
    client = new_jira_client()

    for value in ("week", "range"):
        response = client.get(STATS_PATH, params={**PERIOD, "jira_filter": value})

        assert response.status_code == OK_STATUS
