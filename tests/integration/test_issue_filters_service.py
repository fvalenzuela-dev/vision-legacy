"""The service with ``IssueFilters``: the open-or-resolved view and the ticket-in-view control."""

import datetime as dt
import json
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from jira_fakes import NOW, FakeJira, issue_json, jira_settings
from radar_equipo.jira.client import JiraClient
from radar_equipo.jira.incidents import (
    IncidentService,
    IncidentsView,
    PriorityErrorKind,
    TicketActionErrorKind,
    all_tickets,
)
from radar_equipo.jira.jql import IssueFilters, JiraFilter
from radar_equipo.jira.ticket_actions import TicketAction
from radar_equipo.jira.ticket_comments import CommentErrorKind, CommentsErrorKind
from radar_equipo.models import JiraSnapshot

DATE_FROM = dt.date(2026, 12, 7)
DATE_TO = dt.date(2026, 12, 13)
OPEN_FILTERS = IssueFilters(False, DATE_FROM, DATE_TO)
CLOSED_FILTERS = IssueFilters(True, DATE_FROM, DATE_TO)
COMBINED_FRAGMENT = "OR (resolutiondate"
OPEN_JQL_FRAGMENT = ") AND statusCategory"
LABEL = "LLT_Prioridad"
OPEN_KEY = "OPS-1"
RESOLVED_KEY = "OPS-9"
EN_DEPLOY = "En Deploy"
FINISHED = "Finalizado"
FINISH_ID = "31"


def make_fake() -> FakeJira:
    """A Jira whose open view holds ``OPS-1`` and whose combined view also holds ``OPS-9``."""
    fake = FakeJira()
    open_issue = issue_json(OPEN_KEY, status=EN_DEPLOY, status_category="indeterminate")
    resolved = issue_json(RESOLVED_KEY, status="Hecho", status_category="done")
    fake.search_body = {"issues": [open_issue]}
    fake.search_by_jql = {COMBINED_FRAGMENT: {"issues": [open_issue, resolved]}}
    fake.transitions_body = {
        "transitions": [
            {
                "id": FINISH_ID,
                "name": "Finish",
                "to": {"name": FINISHED, "statusCategory": {"key": "done"}},
            }
        ]
    }
    return fake


def make_service(session: Session, fake: FakeJira) -> IncidentService:
    settings = jira_settings(JIRA_PRIORITY_LABEL=LABEL)
    client = JiraClient(settings, transport=httpx.MockTransport(fake), sleep=lambda seconds: None)
    return IncidentService(session, settings, client, lambda: NOW)


def view_of(service: IncidentService, filters: IssueFilters) -> IncidentsView:
    return service.get_incidents(filters.jira_filter, filters.date_from, filters.date_to)


def stored(session: Session, fragment: str) -> list[dict[str, Any]]:
    session.expire_all()
    for row in session.scalars(select(JiraSnapshot)):
        if fragment in row.final_jql:
            assert row.issues_json is not None
            return json.loads(row.issues_json)["issues"]
    raise AssertionError(fragment)


def test_the_closed_view_sends_the_combined_jql_and_keeps_its_own_snapshot(session: Session):
    fake = make_fake()
    service = make_service(session, fake)

    view = view_of(service, CLOSED_FILTERS)

    assert [ticket.issue_key for ticket in all_tickets(view)] == [OPEN_KEY, RESOLVED_KEY]
    assert len(fake.requests) == 1
    assert 'resolutiondate >= "2026-12-07" AND resolutiondate < "2026-12-14"' in fake.jqls()[0]
    assert [issue["issue_key"] for issue in stored(session, COMBINED_FRAGMENT)] == [
        OPEN_KEY,
        RESOLVED_KEY,
    ]


def test_the_open_view_ignores_the_dates_and_shares_one_snapshot(session: Session):
    fake = make_fake()
    service = make_service(session, fake)

    view_of(service, OPEN_FILTERS)
    service.get_incidents(JiraFilter.OPEN, dt.date(2025, 1, 1), dt.date(2025, 1, 31))

    assert len(fake.requests) == 1
    assert COMBINED_FRAGMENT not in fake.jqls()[0]


def test_a_resolved_ticket_can_be_prioritized_only_with_closed_included(session: Session):
    fake = make_fake()
    service = make_service(session, fake)

    refused = service.set_priority(RESOLVED_KEY, True, OPEN_FILTERS)
    assert refused.error_kind is PriorityErrorKind.NOT_IN_VIEW
    assert fake.label_requests == []

    accepted = service.set_priority(RESOLVED_KEY, True, CLOSED_FILTERS)

    assert accepted.ok is True
    assert len(fake.label_requests) == 1


def test_a_resolved_ticket_is_in_the_view_to_read_comments_only_with_closed_included(
    session: Session,
):
    fake = make_fake()
    service = make_service(session, fake)

    refused = service.get_ticket_comments(RESOLVED_KEY, OPEN_FILTERS)
    assert refused.error_kind is CommentsErrorKind.NOT_IN_VIEW
    assert fake.comment_list_requests == []

    accepted = service.get_ticket_comments(RESOLVED_KEY, CLOSED_FILTERS)

    assert accepted.error_kind is None
    assert len(fake.comment_list_requests) == 1


def test_a_resolved_ticket_can_be_commented_only_with_closed_included(session: Session):
    fake = make_fake()
    service = make_service(session, fake)

    refused = service.add_ticket_comment(RESOLVED_KEY, "Hola", [], OPEN_FILTERS)
    assert refused.error_kind is CommentErrorKind.NOT_IN_VIEW
    assert fake.comment_requests == []

    accepted = service.add_ticket_comment(RESOLVED_KEY, "Hola", [], CLOSED_FILTERS)

    assert accepted.ok is True
    assert len(fake.comment_requests) == 1


def test_a_resolved_ticket_is_found_by_close_ticket_only_with_closed_included(session: Session):
    fake = make_fake()
    service = make_service(session, fake)

    refused = service.close_ticket(RESOLVED_KEY, TicketAction.DISMISS, "x", OPEN_FILTERS)
    found = service.close_ticket(RESOLVED_KEY, TicketAction.DISMISS, "x", CLOSED_FILTERS)

    assert refused.error_kind is TicketActionErrorKind.NOT_IN_VIEW
    assert found.error_kind is TicketActionErrorKind.NOT_ALLOWED
    assert fake.transition_requests == []


def test_finishing_removes_the_ticket_from_the_open_snapshot_but_not_from_the_combined_one(
    session: Session,
):
    fake = make_fake()
    service = make_service(session, fake)
    view_of(service, OPEN_FILTERS)
    view_of(service, CLOSED_FILTERS)

    outcome = service.close_ticket(OPEN_KEY, TicketAction.FINISH, "", CLOSED_FILTERS)

    assert outcome.ok is True
    assert [issue["issue_key"] for issue in stored(session, OPEN_JQL_FRAGMENT)] == []
    combined = {issue["issue_key"]: issue for issue in stored(session, COMBINED_FRAGMENT)}
    assert combined[OPEN_KEY]["status"] == FINISHED
    assert combined[OPEN_KEY]["status_category"] == "done"
    assert RESOLVED_KEY in combined
