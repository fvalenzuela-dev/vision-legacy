import datetime as dt
import json
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from jira_fakes import (
    ANA_ACCOUNT,
    LEAD_ACCOUNT,
    NOW,
    ZOE_ACCOUNT,
    FakeJira,
    issue_json,
    jira_settings,
)
from person_sql import set_account
from radar_equipo.config import Settings
from radar_equipo.domain import catalog
from radar_equipo.jira import incidents
from radar_equipo.jira.client import JiraClient
from radar_equipo.jira.incidents import (
    IncidentErrorKind,
    IncidentService,
    IncidentsStatus,
    IncidentsView,
    SummaryReason,
)
from radar_equipo.jira.jql import JiraFilter, build_open_jql
from radar_equipo.models import JiraSnapshot

HISTORY_JQL = "project = DEV AND issuetype = Story"
TTL_MIN = 5
DATE_FIELD = "created"
SUMMARY_FROM = dt.date(2026, 11, 9)
SUMMARY_TO = dt.date(2026, 11, 13)
EPIC_PARENT = {
    "key": "EP-1",
    "fields": {"summary": "Big epic", "issuetype": {"hierarchyLevel": 1}},
}
OPEN = JiraFilter.OPEN
EXPECTED_PAYLOAD_VERSION = 6


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> dt.datetime:
        return self.now

    def advance(self, minutes: float) -> None:
        self.now += dt.timedelta(minutes=minutes)


def make_service(
    session: Session,
    fake: FakeJira,
    clock: Clock | None = None,
    settings: Settings | None = None,
) -> IncidentService:
    settings = settings or jira_settings(JIRA_JQL_HISTORY=HISTORY_JQL, JIRA_CACHE_TTL_MIN=TTL_MIN)
    client = JiraClient(settings, transport=httpx.MockTransport(fake), sleep=lambda seconds: None)
    return IncidentService(session, settings, client, clock or Clock())


def story_keys(view: IncidentsView) -> list[str]:
    tickets = [*view.unassigned]
    tickets += [ticket for person in view.people for ticket in person.tickets]
    tickets += [ticket for group in view.outside for ticket in group.tickets]
    return sorted(ticket.issue_key for ticket in tickets)


def only_ticket(view: IncidentsView) -> incidents.IncidentTicket:
    (ticket,) = [*view.unassigned, *(t for g in view.outside for t in g.tickets)]
    return ticket


def comment_field(account_id: str, total: int = 1) -> dict[str, Any]:
    return {
        "comments": [
            {
                "created": "2026-11-19T12:21:54.473-0300",
                "author": {"accountId": account_id, "displayName": account_id},
            }
        ],
        "total": total,
        "startAt": 0,
        "maxResults": 20,
    }


def test_open_filter_searches_the_history_jql_and_returns_an_ok_view(session: Session):
    fake = FakeJira()

    view = make_service(session, fake).get_stories(OPEN, None, None)

    assert fake.jqls() == [build_open_jql(HISTORY_JQL, DATE_FIELD)]
    assert view.status is IncidentsStatus.OK
    assert view.reason is None


def test_stories_are_split_into_people_unassigned_and_outside(session: Session):
    ana = catalog.create_person(session, "Ana Pérez")
    set_account(session, ana.id, ANA_ACCOUNT)
    fake = FakeJira()
    fake.search_body = {
        "issues": [
            issue_json("DEV-1", ANA_ACCOUNT, "Ana Pérez"),
            issue_json("DEV-2", None),
            issue_json("DEV-3", ZOE_ACCOUNT, "Zoe Ríos"),
        ]
    }

    view = make_service(session, fake).get_stories(OPEN, None, None)

    assert [t.issue_key for p in view.people for t in p.tickets] == ["DEV-1"]
    assert [t.issue_key for t in view.unassigned] == ["DEV-2"]
    assert [(g.name, [t.issue_key for t in g.tickets]) for g in view.outside] == [
        ("Zoe Ríos", ["DEV-3"])
    ]


def test_current_month_wraps_the_history_jql_with_the_period_clause(session: Session):
    fake = FakeJira()

    make_service(session, fake).get_stories(JiraFilter.CURRENT_MONTH, None, None)

    (jql,) = fake.jqls()
    assert jql.startswith(f"({HISTORY_JQL}) AND ")
    assert f"{DATE_FIELD} >= startOfMonth()" in jql


def test_a_second_call_inside_the_ttl_makes_no_request(session: Session):
    fake = FakeJira()
    service = make_service(session, fake)
    service.get_stories(OPEN, None, None)

    service.get_stories(OPEN, None, None)

    assert len(fake.requests) == 1
    assert len(fake.myself_requests) == 1


def test_stories_reuse_the_open_snapshot_of_the_summary(session: Session):
    fake = FakeJira()
    service = make_service(session, fake)
    service.get_summary_issues(SUMMARY_FROM, SUMMARY_TO)
    searches = len(fake.requests)

    view = service.get_stories(OPEN, None, None)

    assert len(fake.requests) == searches
    assert view.status is IncidentsStatus.OK


def test_incidents_and_stories_use_separate_caches(session: Session):
    fake = FakeJira()
    service = make_service(session, fake)

    service.get_incidents(OPEN, None, None)
    service.get_stories(OPEN, None, None)

    assert len(fake.requests) == 2
    assert len(set(fake.jqls())) == 2


def test_without_history_jql_nothing_is_requested(session: Session):
    fake = FakeJira()
    settings = jira_settings(JIRA_CACHE_TTL_MIN=TTL_MIN)

    view = make_service(session, fake, settings=settings).get_stories(OPEN, None, None)

    assert view.status is IncidentsStatus.NOT_CONFIGURED
    assert view.reason is SummaryReason.NO_HISTORY_JQL
    assert fake.requests == []
    assert fake.myself_requests == []


def test_history_jql_without_jira_is_not_configured_with_no_jira_reason(session: Session):
    fake = FakeJira()
    settings = jira_settings(configured=False, JIRA_JQL_HISTORY=HISTORY_JQL)
    service = IncidentService(session, settings, None, Clock())

    view = service.get_stories(OPEN, None, None)

    assert view.status is IncidentsStatus.NOT_CONFIGURED
    assert view.reason is SummaryReason.NO_JIRA
    assert fake.requests == []


def test_incidents_without_jira_report_the_no_jira_reason(session: Session):
    settings = jira_settings(configured=False)
    service = IncidentService(session, settings, None, Clock())

    view = service.get_incidents(OPEN, None, None)

    assert view.status is IncidentsStatus.NOT_CONFIGURED
    assert view.reason is SummaryReason.NO_JIRA


def test_rejected_credentials_without_a_snapshot_give_an_auth_error(session: Session):
    fake = FakeJira()
    fake.search_status = 401
    fake.search_body = {}

    view = make_service(session, fake).get_stories(OPEN, None, None)

    assert view.status is IncidentsStatus.ERROR
    assert view.error_kind is IncidentErrorKind.AUTH


def test_jira_down_with_an_expired_snapshot_serves_it_as_stale(session: Session):
    fake = FakeJira()
    clock = Clock()
    service = make_service(session, fake, clock)
    service.get_stories(OPEN, None, None)
    clock.advance(TTL_MIN + 1)
    fake.search_status = 503
    fake.search_body = {}

    view = service.get_stories(OPEN, None, None)

    assert view.status is IncidentsStatus.OK
    assert view.stale is True
    assert "20-11-2026 12:00" in view.warnings[0]


def test_a_truncated_search_adds_the_cap_warning(session: Session):
    fake = FakeJira()
    fake.search_body = {"issues": [issue_json("DEV-1")], "nextPageToken": "same"}

    view = make_service(session, fake).get_stories(OPEN, None, None)

    assert view.truncated is True
    assert view.warnings == [incidents._truncated_text()]


@pytest.mark.parametrize(
    ("parent", "epic_key", "epic_summary"),
    [(EPIC_PARENT, "EP-1", "Big epic"), (None, None, None)],
    ids=["with-epic", "without-parent"],
)
def test_a_story_keeps_its_epic(
    session: Session, parent: dict[str, Any] | None, epic_key: str | None, epic_summary: str | None
):
    fake = FakeJira()
    fake.search_body = {"issues": [issue_json("DEV-1", None, parent=parent)]}

    view = make_service(session, fake).get_stories(OPEN, None, None)

    ticket = only_ticket(view)
    assert ticket.epic_key == epic_key
    assert ticket.epic_summary == epic_summary


@pytest.mark.parametrize(
    ("account", "unseen"), [(ZOE_ACCOUNT, True), (LEAD_ACCOUNT, False)], ids=["other", "own"]
)
def test_comment_unseen_follows_the_last_comment_author(
    session: Session, account: str, unseen: bool
):
    fake = FakeJira()
    fake.search_body = {"issues": [issue_json("DEV-1", None, comment=comment_field(account))]}

    view = make_service(session, fake).get_stories(OPEN, None, None)

    assert only_ticket(view).comment_unseen is unseen


def test_the_payload_version_stays_at_six_in_the_stored_snapshot(session: Session):
    make_service(session, FakeJira()).get_stories(OPEN, None, None)

    row = session.scalars(select(JiraSnapshot)).one()

    assert incidents.PAYLOAD_VERSION == EXPECTED_PAYLOAD_VERSION
    assert json.loads(row.issues_json or "")["version"] == EXPECTED_PAYLOAD_VERSION
    assert story_keys(make_service(session, FakeJira()).get_stories(OPEN, None, None)) == [
        "DEV-1",
        "DEV-2",
        "DEV-3",
    ]
