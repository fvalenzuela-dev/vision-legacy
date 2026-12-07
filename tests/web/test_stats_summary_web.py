import datetime as dt
import re
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from html_tree import without_theme_form
from jira_fakes import ANA_ACCOUNT, JIRA_EMAIL, JIRA_TOKEN, FakeJira, issue_json
from person_sql import set_account
from radar_equipo.domain import catalog, records, summary
from radar_equipo.web import ui_messages

type JiraClientFactory = Callable[..., TestClient]

OK_STATUS = 200
BAD_REQUEST_STATUS = 400
SUMMARY_PATH = "/stats/summary.json"
STATS_PATH = "/stats"
NOW = dt.datetime(2026, 11, 20, 15, 0)
LATER = NOW + dt.timedelta(hours=2)
PERIOD = {"date_from": "2026-11-01", "date_to": "2026-11-30"}
HTMX_HEADERS = {"HX-Request": "true"}
TICKETS_HEADING = "Tickets de Jira por persona"
NOT_CONFIGURED_TEXT = "Jira no está configurado."
UNAVAILABLE_TEXT = "Jira no respondió."
SERVICE_UNAVAILABLE = 503
OPEN_CLAUSE = "statusCategory != Done"
SEARCHES_WITHOUT_HISTORY = 2  # the open snapshot and the resolved tickets
MONTH_RANGE_JQL = 'created >= "2026-11-01" AND created < "2026-12-01"'
WEEK_RANGE_JQL = 'created >= "2026-11-16" AND created < "2026-11-23"'
YEAR_RANGE_JQL = 'created >= "2026-01-01" AND created < "2027-01-01"'
STATS_FILTER_FIELDS = ["date_from", "date_to"]
JIRA_FILTER_LABEL_TEXT = "Filtro de Jira"
IGNORED_JIRA_FILTERS = ["open", "foo", "current_month", "current_year", "week", "month", "year"]
EXPORT_LABEL = "Exportar resumen para correo"
OLD_EXPORT_LABEL = "Exportar resumen (JSON)"
EMAIL_HREF = 'href="/stats/summary.html?date_from={date_from}&amp;date_to={date_to}"'
INVALID_PERIOD_TEXT = ui_messages.INVALID_DATE_RANGE_ERROR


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
    assert MONTH_RANGE_JQL in fake_jira.jqls()[0]


def test_summary_json_without_jira_has_a_null_jira_section(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = new_jira_client(configured=False).get(SUMMARY_PATH, params=PERIOD)

    parsed = summary.PeriodSummary.model_validate_json(response.text)
    assert response.status_code == OK_STATUS
    assert parsed.jira is None
    assert parsed.meta.jira_status == "not_configured"
    assert fake_jira.requests == []


@pytest.mark.parametrize("value", IGNORED_JIRA_FILTERS)
def test_summary_json_ignores_the_jira_filter_and_always_asks_for_the_range(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, value: str
):
    params = {"period": "current_week", "jira_filter": value}

    response = new_jira_client().get(SUMMARY_PATH, params=params)

    assert response.status_code == OK_STATUS
    parsed = summary.PeriodSummary.model_validate_json(response.text)
    assert parsed.meta.jira_filter == "range"
    assert parsed.meta.date_from == dt.date(2026, 11, 16)
    assert parsed.meta.date_to == dt.date(2026, 11, 22)
    assert WEEK_RANGE_JQL in fake_jira.jqls()[0]


@pytest.mark.parametrize(
    "params",
    [
        {"date_from": "2026-02-30"},
        {"date_to": "<script>"},
        {"date_from": "2026-11-20", "date_to": "2026-11-19"},
        {"date_from": "2024-01-01", "date_to": "2026-11-20"},
    ],
)
def test_summary_json_rejects_invalid_ranges(
    new_jira_client: JiraClientFactory, params: dict[str, str]
):
    response = new_jira_client().get(SUMMARY_PATH, params=params)

    assert response.status_code == BAD_REQUEST_STATUS
    assert INVALID_PERIOD_TEXT in response.text


def test_summary_json_defaults_to_the_current_week(new_jira_client: JiraClientFactory):
    response = new_jira_client().get(SUMMARY_PATH)

    assert response.status_code == OK_STATUS
    assert "resumen_2026-11-16_2026-11-22.json" in response.headers["content-disposition"]


def test_summary_json_ignores_the_removed_from_and_to_parameters(
    new_jira_client: JiraClientFactory,
):
    response = new_jira_client().get(SUMMARY_PATH, params={"from": "ayer", "to": "2020-01-01"})

    assert response.status_code == OK_STATUS
    assert "resumen_2026-11-16_2026-11-22.json" in response.headers["content-disposition"]


def test_summary_json_for_the_current_week_has_its_monday_and_sunday(
    new_jira_client: JiraClientFactory,
):
    params = {"date_from": "2026-11-16", "date_to": "2026-11-22"}

    response = new_jira_client().get(SUMMARY_PATH, params=params)

    parsed = summary.PeriodSummary.model_validate_json(response.text)
    assert response.status_code == OK_STATUS
    assert parsed.meta.date_from == dt.date(2026, 11, 16)
    assert parsed.meta.date_to == dt.date(2026, 11, 22)


def test_stats_page_links_the_email_export_with_only_the_dates(
    new_jira_client: JiraClientFactory, session: Session
):
    create_team(session)

    text = new_jira_client().get(STATS_PATH, params=PERIOD).text

    assert EXPORT_LABEL in text
    assert EMAIL_HREF.format(date_from="2026-11-01", date_to="2026-11-30") in text
    assert "summary.json" not in text
    assert OLD_EXPORT_LABEL not in text
    assert "jira_filter" not in text
    assert "period=" not in text
    assert "include_closed" not in text


def test_email_export_link_follows_the_dates_chosen_with_htmx(
    new_jira_client: JiraClientFactory, session: Session
):
    create_team(session)

    response = new_jira_client().get(
        STATS_PATH,
        params={"date_from": "2026-11-16", "date_to": "2026-11-22"},
        headers={"HX-Request": "true"},
    )

    assert EMAIL_HREF.format(date_from="2026-11-16", date_to="2026-11-22") in response.text
    assert "summary.json" not in response.text


def test_an_invalid_range_is_rejected_and_has_no_export_button(new_jira_client: JiraClientFactory):
    response = new_jira_client().get(STATS_PATH, params={"date_from": "x"})

    assert response.status_code == BAD_REQUEST_STATUS
    assert EXPORT_LABEL not in response.text


def test_export_summary_link_constant_was_removed():
    assert not hasattr(ui_messages, "EXPORT_SUMMARY_LINK")
    assert ui_messages.EXPORT_SUMMARY_EMAIL_LINK == EXPORT_LABEL


@pytest.mark.parametrize(
    ("params", "range_jql"),
    [
        ({"date_from": "2026-11-16", "date_to": "2026-11-22"}, WEEK_RANGE_JQL),
        ({"date_from": "2026-11-01", "date_to": "2026-11-30"}, MONTH_RANGE_JQL),
        ({"date_from": "2026-01-01", "date_to": "2026-12-31"}, YEAR_RANGE_JQL),
    ],
)
def test_stats_page_does_not_search_the_ticket_range_of_the_selected_dates(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, params: dict[str, str], range_jql: str
):
    response = new_jira_client().get(STATS_PATH, params=params)

    assert response.status_code == OK_STATUS
    assert not any(range_jql in jql for jql in fake_jira.jqls())


def test_stats_page_shares_the_incidents_cache(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = new_jira_client()

    client.get("/incidents")
    response = client.get(STATS_PATH, params=PERIOD)

    open_searches = [jql for jql in fake_jira.jqls() if OPEN_CLAUSE in jql]
    assert response.status_code == OK_STATUS
    assert len(open_searches) == 1
    assert len(fake_jira.jqls()) == SEARCHES_WITHOUT_HISTORY


def test_stats_page_works_without_jira(new_jira_client: JiraClientFactory, fake_jira: FakeJira):
    response = new_jira_client(configured=False).get(STATS_PATH, params=PERIOD)

    assert response.status_code == OK_STATUS
    assert NOT_CONFIGURED_TEXT in response.text
    assert TICKETS_HEADING not in response.text
    assert fake_jira.requests == []


def test_stats_page_works_with_jira_down(new_jira_client: JiraClientFactory, fake_jira: FakeJira):
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    response = new_jira_client().get(STATS_PATH, params=PERIOD)

    assert response.status_code == OK_STATUS
    assert UNAVAILABLE_TEXT in response.text


def test_ignored_person_id_with_htmx_queries_jira_once_within_the_ttl(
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
    assert all(TICKETS_HEADING not in response.text for response in responses)
    assert len(fake_jira.requests) == SEARCHES_WITHOUT_HISTORY


def test_stats_form_has_only_the_two_date_fields(new_jira_client: JiraClientFactory):
    html = new_jira_client().get(STATS_PATH, params=PERIOD).text

    assert "<select" not in html
    names = re.findall(r'<input type="date" name="([^"]*)"', html)
    assert names == STATS_FILTER_FIELDS
    assert JIRA_FILTER_LABEL_TEXT not in html
    assert "jira_filter" not in html


@pytest.mark.parametrize("value", IGNORED_JIRA_FILTERS)
def test_stats_page_ignores_the_jira_filter_in_the_url(
    new_jira_client: JiraClientFactory, value: str
):
    client = new_jira_client()
    baseline = without_theme_form(client.get(STATS_PATH, params=PERIOD).text)

    response = client.get(STATS_PATH, params={**PERIOD, "jira_filter": value})

    assert response.status_code == OK_STATUS
    assert without_theme_form(response.text) == baseline


@pytest.mark.parametrize("value", IGNORED_JIRA_FILTERS)
def test_stats_page_never_asks_jira_for_the_range_whatever_the_filter_in_the_url(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, value: str
):
    response = new_jira_client().get(STATS_PATH, params={**PERIOD, "jira_filter": value})

    assert response.status_code == OK_STATUS
    assert not any("created >=" in jql for jql in fake_jira.jqls())
    assert not any("-7d" in jql for jql in fake_jira.jqls())


PRIORITY_LABEL = "LLT_Priorizado"
LABELS_KEY = "labels"


def test_summary_json_tickets_keep_their_keys_with_a_priority_label(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_body = {"issues": [issue_json("OPS-1", labels=[PRIORITY_LABEL])]}

    response = new_jira_client(priority_label=PRIORITY_LABEL).get(SUMMARY_PATH, params=PERIOD)

    assert response.status_code == OK_STATUS
    tickets = response.json()["jira"]["tickets"]
    assert len(tickets) == 1
    assert set(tickets[0]) == set(summary.SummaryTicket.model_fields)
    assert LABELS_KEY not in tickets[0]


AGENT_LABEL = "LLT_Agent_Resolved"
AGENT_TITLE = "Tickets resueltos por agentes"


def test_summary_json_does_not_expose_the_agent_figure(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_body = {"issues": [issue_json("OPS-1", labels=[AGENT_LABEL])]}

    with_label = new_jira_client(agent_label=AGENT_LABEL).get(SUMMARY_PATH, params=PERIOD)
    without = new_jira_client().get(SUMMARY_PATH, params=PERIOD)

    assert with_label.status_code == OK_STATUS
    assert with_label.json().keys() == without.json().keys()
    assert with_label.json()["jira"].keys() == without.json()["jira"].keys()
    assert AGENT_TITLE not in with_label.text
