import datetime as dt
import json
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from jira_fakes import (
    NOW,
    SEARCH_PATH,
    FakeJira,
    issue_json,
    jira_settings,
)
from radar_equipo.config import Settings
from radar_equipo.domain.periods import InvalidPeriodError
from radar_equipo.jira import incidents
from radar_equipo.jira.client import JiraClient
from radar_equipo.jira.incidents import (
    IncidentErrorKind,
    IncidentService,
    IncidentsStatus,
)
from radar_equipo.jira.jql import JiraFilter, cache_key
from radar_equipo.models import JiraSnapshot
from radar_equipo.web import ui_messages

HISTORY_JQL = "project = HIST"
DATE_FROM = dt.date(2026, 11, 9)
DATE_TO = dt.date(2026, 11, 13)
OTHER_FROM = dt.date(2026, 10, 5)
OTHER_TO = dt.date(2026, 10, 9)
TICKETS_RESOLVED_JQL = (
    '(project = OPS) AND resolutiondate >= "2026-11-08" AND resolutiondate < "2026-11-15"'
    " ORDER BY priority DESC, resolutiondate DESC"
)
TICKETS_OPEN_JQL = "(project = OPS) AND statusCategory != Done ORDER BY priority DESC, created DESC"
STORIES_RESOLVED_JQL = (
    '(project = HIST) AND resolutiondate >= "2026-11-08" AND resolutiondate < "2026-11-15"'
    " ORDER BY priority DESC, resolutiondate DESC"
)
STORIES_OPEN_JQL = (
    "(project = HIST) AND statusCategory != Done ORDER BY priority DESC, created DESC"
)
TICKETS_RESOLVED_FRAGMENT = "(project = OPS) AND resolutiondate"
TICKETS_OPEN_FRAGMENT = "(project = OPS) AND statusCategory"
STORIES_RESOLVED_FRAGMENT = "(project = HIST) AND resolutiondate"
STORIES_OPEN_FRAGMENT = "(project = HIST) AND statusCategory"
TTL_MIN = 5
OLD_PAYLOAD_VERSION = 8
SEARCHES_WITH_HISTORY = 4
SEARCHES_WITHOUT_HISTORY = 2
SEARCHES_WITH_SHARED_OPEN = 3
OTHER_AUTHOR = "acc-other"
ALL_SECTIONS = ("tickets_resolved", "tickets_open", "stories_resolved", "stories_open")


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> dt.datetime:
        return self.now

    def advance(self, minutes: float) -> None:
        self.now += dt.timedelta(minutes=minutes)


def issues_body(*keys: str, comment: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"issues": [issue_json(key, comment=comment) for key in keys]}


def make_fake() -> FakeJira:
    fake = FakeJira()
    fake.search_by_jql = {
        TICKETS_RESOLVED_FRAGMENT: issues_body("OPS-1", "OPS-2"),
        TICKETS_OPEN_FRAGMENT: issues_body("OPS-3"),
        STORIES_RESOLVED_FRAGMENT: issues_body("HIST-1"),
        STORIES_OPEN_FRAGMENT: issues_body("HIST-2", "HIST-3"),
    }
    return fake


def make_service(
    session: Session,
    fake: FakeJira,
    clock: Clock | None = None,
    settings: Settings | None = None,
) -> IncidentService:
    settings = settings or jira_settings(JIRA_JQL_HISTORY=HISTORY_JQL, JIRA_CACHE_TTL_MIN=TTL_MIN)
    client = JiraClient(settings, transport=httpx.MockTransport(fake), sleep=lambda seconds: None)
    return IncidentService(session, settings, client, clock or Clock())


def keys(section: incidents.SummarySection) -> list[str]:
    return [issue.issue_key for issue in section.issues]


def test_four_searches_with_the_exact_jqls_and_each_section_ok(session: Session):
    fake = make_fake()

    summary = make_service(session, fake).get_summary_issues(DATE_FROM, DATE_TO)

    assert fake.jqls() == [
        TICKETS_RESOLVED_JQL,
        TICKETS_OPEN_JQL,
        STORIES_RESOLVED_JQL,
        STORIES_OPEN_JQL,
    ]
    assert keys(summary.tickets_resolved) == ["OPS-1", "OPS-2"]
    assert keys(summary.tickets_open) == ["OPS-3"]
    assert keys(summary.stories_resolved) == ["HIST-1"]
    assert keys(summary.stories_open) == ["HIST-2", "HIST-3"]
    for name in ALL_SECTIONS:
        section = getattr(summary, name)
        assert section.status is IncidentsStatus.OK
        assert section.reason is None
        assert section.fetched_at == NOW
        assert section.stale is False
        assert section.truncated is False
        assert section.warnings == []
        assert section.error_message is None


def test_the_four_jqls_have_four_different_cache_keys(session: Session):
    make_service(session, make_fake()).get_summary_issues(DATE_FROM, DATE_TO)

    stored = set(session.scalars(select(JiraSnapshot.cache_key)))

    assert stored == {
        cache_key(jql)
        for jql in (TICKETS_RESOLVED_JQL, TICKETS_OPEN_JQL, STORIES_RESOLVED_JQL, STORIES_OPEN_JQL)
    }


def test_after_the_open_filter_the_summary_makes_only_three_searches(session: Session):
    fake = make_fake()
    service = make_service(session, fake)
    view = service.get_incidents(JiraFilter.OPEN, None, None)

    summary = service.get_summary_issues(DATE_FROM, DATE_TO)

    assert len(fake.requests) == SEARCHES_WITH_SHARED_OPEN + 1
    assert TICKETS_OPEN_JQL not in fake.jqls()[1:]
    assert keys(summary.tickets_open) == [
        ticket.issue_key for ticket in incidents.all_tickets(view)
    ]


def test_after_the_summary_the_open_filter_makes_no_search_and_keeps_comment_unseen(
    session: Session,
):
    fake = make_fake()
    comment = {
        "comments": [
            {
                "created": "2026-11-19T12:21:54.473-0300",
                "author": {
                    "accountId": OTHER_AUTHOR,
                    "displayName": "Other",
                    "accountType": "atlassian",
                },
            }
        ],
        "total": 1,
    }
    fake.search_by_jql[TICKETS_OPEN_FRAGMENT] = issues_body("OPS-3", comment=comment)
    service = make_service(session, fake)
    service.get_summary_issues(DATE_FROM, DATE_TO)

    view = service.get_incidents(JiraFilter.OPEN, None, None)

    assert len(fake.requests) == SEARCHES_WITH_HISTORY
    ticket = incidents.all_tickets(view)[0]
    assert ticket.issue_key == "OPS-3"
    assert ticket.comment_unseen is True
    assert len(fake.myself_requests) == 1


def test_a_second_call_inside_the_ttl_makes_no_search(session: Session):
    fake = make_fake()
    service = make_service(session, fake)
    service.get_summary_issues(DATE_FROM, DATE_TO)

    again = service.get_summary_issues(DATE_FROM, DATE_TO)

    assert len(fake.requests) == SEARCHES_WITH_HISTORY
    assert keys(again.tickets_resolved) == ["OPS-1", "OPS-2"]


def test_another_period_only_repeats_the_two_resolved_searches(session: Session):
    fake = make_fake()
    service = make_service(session, fake)
    service.get_summary_issues(DATE_FROM, DATE_TO)

    service.get_summary_issues(OTHER_FROM, OTHER_TO)

    assert len(fake.requests) == SEARCHES_WITH_HISTORY + 2
    new_jqls = fake.jqls()[SEARCHES_WITH_HISTORY:]
    assert all("resolutiondate >=" in jql for jql in new_jqls)
    assert all('"2026-10-04"' in jql for jql in new_jqls)


def test_without_history_jql_only_tickets_are_searched(session: Session):
    fake = make_fake()
    settings = jira_settings(JIRA_CACHE_TTL_MIN=TTL_MIN)

    summary = make_service(session, fake, settings=settings).get_summary_issues(DATE_FROM, DATE_TO)

    assert fake.jqls() == [TICKETS_RESOLVED_JQL, TICKETS_OPEN_JQL]
    assert len(fake.requests) == SEARCHES_WITHOUT_HISTORY
    assert summary.tickets_resolved.status is IncidentsStatus.OK
    for section in (summary.stories_resolved, summary.stories_open):
        assert section.status is IncidentsStatus.NOT_CONFIGURED
        assert section.reason is incidents.SummaryReason.NO_HISTORY_JQL
        assert section.issues == []


def test_without_jira_every_section_is_not_configured_and_nothing_is_searched(session: Session):
    fake = make_fake()
    settings = jira_settings(configured=False, JIRA_JQL_HISTORY=HISTORY_JQL)
    service = IncidentService(session, settings, None, Clock())

    summary = service.get_summary_issues(DATE_FROM, DATE_TO)

    for name in ALL_SECTIONS:
        section = getattr(summary, name)
        assert section.status is IncidentsStatus.NOT_CONFIGURED
        assert section.reason is incidents.SummaryReason.NO_JIRA
        assert section.issues == []
    assert fake.requests == []


def test_a_reversed_period_raises_before_calling_jira(session: Session):
    fake = make_fake()

    with pytest.raises(InvalidPeriodError):
        make_service(session, fake).get_summary_issues(DATE_TO, DATE_FROM)

    assert fake.requests == []


def test_jira_down_with_previous_snapshots_serves_every_section_as_stale(session: Session):
    fake = make_fake()
    clock = Clock()
    service = make_service(session, fake, clock)
    service.get_summary_issues(DATE_FROM, DATE_TO)
    clock.advance(TTL_MIN + 1)
    fake.search_by_jql = {"project": httpx.Response(500, json={})}

    summary = service.get_summary_issues(DATE_FROM, DATE_TO)

    expected_warning = ui_messages.STALE_WARNING.format(fetched_at=incidents.local_time_text(NOW))
    for name in ALL_SECTIONS:
        section = getattr(summary, name)
        assert section.status is IncidentsStatus.OK
        assert section.stale is True
        assert section.error_kind is IncidentErrorKind.UNAVAILABLE
        assert section.warnings == [expected_warning]
        assert section.fetched_at == NOW
    assert keys(summary.tickets_resolved) == ["OPS-1", "OPS-2"]


def test_jira_down_without_snapshots_reports_an_error_in_every_section(session: Session):
    fake = make_fake()
    fake.search_by_jql = {"project": httpx.Response(500, json={})}

    summary = make_service(session, fake).get_summary_issues(DATE_FROM, DATE_TO)

    for name in ALL_SECTIONS:
        section = getattr(summary, name)
        assert section.status is IncidentsStatus.ERROR
        assert section.error_kind is IncidentErrorKind.UNAVAILABLE
        assert section.error_message
        assert section.issues == []
        assert section.fetched_at is None


def test_one_failing_section_does_not_affect_the_others(session: Session):
    fake = make_fake()
    fake.search_by_jql[STORIES_RESOLVED_FRAGMENT] = httpx.Response(500, json={})

    summary = make_service(session, fake).get_summary_issues(DATE_FROM, DATE_TO)

    assert summary.stories_resolved.status is IncidentsStatus.ERROR
    assert summary.stories_resolved.error_message
    for section in (summary.tickets_resolved, summary.tickets_open, summary.stories_open):
        assert section.status is IncidentsStatus.OK
        assert section.error_message is None


def test_a_truncated_section_is_flagged_with_its_warning(session: Session):
    fake = make_fake()
    page = {"issues": [issue_json("HIST-9")], "nextPageToken": "same"}
    fake.search_by_jql[STORIES_OPEN_FRAGMENT] = page

    summary = make_service(session, fake).get_summary_issues(DATE_FROM, DATE_TO)

    assert summary.stories_open.truncated is True
    assert summary.stories_open.warnings == [
        ui_messages.TRUNCATED_WARNING.format(max_tickets=incidents.MAX_TICKETS)
    ]
    assert keys(summary.stories_open)[0] == "HIST-9"
    for section in (summary.tickets_resolved, summary.tickets_open, summary.stories_resolved):
        assert section.truncated is False
        assert section.warnings == []


def test_a_stale_truncated_section_lists_the_stale_warning_first(session: Session):
    fake = make_fake()
    clock = Clock()
    fake.search_by_jql[STORIES_OPEN_FRAGMENT] = {
        "issues": [issue_json("HIST-9")],
        "nextPageToken": "same",
    }
    service = make_service(session, fake, clock)
    service.get_summary_issues(DATE_FROM, DATE_TO)
    clock.advance(TTL_MIN + 1)
    fake.search_by_jql = {"project": httpx.Response(500, json={})}

    summary = service.get_summary_issues(DATE_FROM, DATE_TO)

    assert summary.stories_open.warnings == [
        ui_messages.STALE_WARNING.format(fetched_at=incidents.local_time_text(NOW)),
        ui_messages.TRUNCATED_WARNING.format(max_tickets=incidents.MAX_TICKETS),
    ]


def test_the_summary_uses_myself_once_and_searches_with_the_incidents_client(session: Session):
    fake = make_fake()

    make_service(session, fake).get_summary_issues(DATE_FROM, DATE_TO)

    assert len(fake.myself_requests) == 1
    assert {request.url.path for request in fake.requests} == {SEARCH_PATH}


def expand_of(request: httpx.Request) -> Any:
    return json.loads(request.content).get("expand")


def test_only_the_resolved_tickets_search_asks_for_the_changelog(session: Session):
    fake = make_fake()

    make_service(session, fake).get_summary_issues(DATE_FROM, DATE_TO)

    assert [expand_of(request) for request in fake.requests] == ["changelog", None, None, None]


def test_the_resolved_tickets_keep_the_deploy_date_through_the_cache(session: Session):
    fake = make_fake()
    deployed = "2026-11-10T09:00:00.000-0300"
    fake.search_by_jql[TICKETS_RESOLVED_FRAGMENT] = {
        "issues": [issue_json("OPS-1", deployed=deployed)]
    }
    service = make_service(session, fake)
    service.get_summary_issues(DATE_FROM, DATE_TO)

    cached = service.get_summary_issues(DATE_FROM, DATE_TO)

    assert [issue.deployed for issue in cached.tickets_resolved.issues] == [deployed]
    assert len(fake.requests) == SEARCHES_WITH_HISTORY


def test_a_version_eight_snapshot_within_the_ttl_is_requested_again(session: Session):
    fake = make_fake()
    service = make_service(session, fake)
    service.get_summary_issues(DATE_FROM, DATE_TO)
    for row in session.scalars(select(JiraSnapshot)):
        payload = json.loads(row.issues_json or "")
        payload["version"] = OLD_PAYLOAD_VERSION
        row.issues_json = json.dumps(payload)
    session.commit()

    service.get_summary_issues(DATE_FROM, DATE_TO)

    assert len(fake.requests) == 2 * SEARCHES_WITH_HISTORY
