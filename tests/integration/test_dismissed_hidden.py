import datetime as dt

import httpx
import pytest
from sqlalchemy.orm import Session

from jira_fakes import ANA_ACCOUNT, NOW, ZOE_ACCOUNT, FakeJira, issue_json, jira_settings
from person_sql import set_account
from radar_equipo.domain import catalog
from radar_equipo.domain import summary
from radar_equipo.jira import incidents, team_summary
from radar_equipo.jira.client import JiraClient
from radar_equipo.jira.incidents import IncidentService, IncidentsView
from radar_equipo.jira.jql import JiraFilter

HISTORY_JQL = "project = DEV AND issuetype = Story"
TTL_MIN = 5
DISMISSED = "Desestimado"
REJECTED_PADDED = " rechazado "
ACTIVE = "En curso"
FILTERS = [JiraFilter.OPEN, JiraFilter.CURRENT_MONTH, JiraFilter.CURRENT_YEAR]
SUMMARY_FROM = dt.date(2026, 11, 1)
SUMMARY_TO = dt.date(2026, 11, 30)


def make_service(session: Session, fake: FakeJira) -> IncidentService:
    settings = jira_settings(JIRA_JQL_HISTORY=HISTORY_JQL, JIRA_CACHE_TTL_MIN=TTL_MIN)
    client = JiraClient(settings, transport=httpx.MockTransport(fake), sleep=lambda seconds: None)
    return IncidentService(session, settings, client, lambda: NOW)


def serve_mixed(fake: FakeJira) -> None:
    fake.search_body = {
        "issues": [
            issue_json("OPS-1", status=DISMISSED),
            issue_json("OPS-2", status=REJECTED_PADDED),
            issue_json("OPS-3", status=ACTIVE),
        ]
    }


def view_keys(view: IncidentsView) -> list[str]:
    tickets = [*view.unassigned]
    tickets += [ticket for person in view.people for ticket in person.tickets]
    tickets += [ticket for group in view.outside for ticket in group.tickets]
    return sorted(ticket.issue_key for ticket in tickets)


def tab_counts(view: IncidentsView) -> list[tuple[str, int]]:
    return [(entry.key, entry.count) for entry in incidents.incident_tabs(view)]


@pytest.mark.parametrize("jira_filter", FILTERS)
def test_incidents_omit_dismissed_issues_in_every_filter(session: Session, jira_filter):
    fake = FakeJira()
    serve_mixed(fake)

    view = make_service(session, fake).get_incidents(jira_filter, None, None, hide_dismissed=True)

    assert view_keys(view) == ["OPS-3"]


@pytest.mark.parametrize("jira_filter", FILTERS)
def test_stories_omit_dismissed_issues_in_every_filter(session: Session, jira_filter):
    fake = FakeJira()
    serve_mixed(fake)

    view = make_service(session, fake).get_stories(jira_filter, None, None, hide_dismissed=True)

    assert view_keys(view) == ["OPS-3"]


def test_tab_counts_leave_out_dismissed_issues(session: Session):
    ana = catalog.create_person(session, "Ana Pérez")
    set_account(session, ana.id, ANA_ACCOUNT)
    fake = FakeJira()
    fake.search_body = {
        "issues": [
            issue_json("OPS-1", ANA_ACCOUNT, status=DISMISSED),
            issue_json("OPS-2", ANA_ACCOUNT, status=ACTIVE),
            issue_json("OPS-3", None, status=DISMISSED),
        ]
    }

    view = make_service(session, fake).get_incidents(
        JiraFilter.OPEN, None, None, hide_dismissed=True
    )

    assert tab_counts(view) == [(f"person-{ana.id}", 1), ("unassigned", 0)]


def test_active_person_with_only_dismissed_keeps_a_zero_tab_and_outside_disappears(
    session: Session,
):
    ana = catalog.create_person(session, "Ana Pérez")
    set_account(session, ana.id, ANA_ACCOUNT)
    fake = FakeJira()
    fake.search_body = {
        "issues": [
            issue_json("OPS-1", ANA_ACCOUNT, status=DISMISSED),
            issue_json("OPS-2", ZOE_ACCOUNT, "Zoe", status=REJECTED_PADDED),
        ]
    }

    view = make_service(session, fake).get_incidents(
        JiraFilter.OPEN, None, None, hide_dismissed=True
    )

    assert tab_counts(view) == [(f"person-{ana.id}", 0), ("unassigned", 0)]
    assert view.outside == []


def test_summary_issues_still_carry_the_dismissed_issues(session: Session):
    fake = FakeJira()
    serve_mixed(fake)

    summary = make_service(session, fake).get_summary_issues(SUMMARY_FROM, SUMMARY_TO)

    assert [issue.issue_key for issue in summary.tickets_open.issues] == [
        "OPS-1",
        "OPS-2",
        "OPS-3",
    ]


def test_period_summary_keeps_dismissed_tickets_and_counts_them(session: Session):
    fake = FakeJira()
    serve_mixed(fake)

    result = summary.build_period_summary(
        session,
        SUMMARY_FROM,
        SUMMARY_TO,
        JiraFilter.OPEN,
        make_service(session, fake),
        lambda: NOW,
    )

    assert result.jira is not None
    assert [ticket.issue_key for ticket in result.jira.tickets] == ["OPS-1", "OPS-2", "OPS-3"]
    assert result.meta.ticket_count == 3


def test_views_keep_dismissed_issues_by_default(session: Session):
    fake = FakeJira()
    serve_mixed(fake)

    view = make_service(session, fake).get_incidents(JiraFilter.OPEN, None, None)

    assert view_keys(view) == ["OPS-1", "OPS-2", "OPS-3"]


def test_dismissed_names_are_defined_once_in_incidents():
    assert incidents.DISMISSED_STATUS_NAMES == {"desestimado", "rechazado"}
    assert not hasattr(team_summary, "DISMISSED_STATUS_NAMES")
