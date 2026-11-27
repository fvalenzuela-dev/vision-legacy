"""Integration tests of ``IncidentService.close_ticket`` on a temporary SQLite and ``FakeJira``."""

import dataclasses
import datetime as dt
import json
from typing import Any

import httpx
import pytest
from sqlalchemy import event, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from jira_fakes import NOW, FakeJira, issue_json, jira_settings
from radar_equipo.config import Settings
from radar_equipo.jira import incidents
from radar_equipo.jira.client import (
    JiraAuthError,
    JiraClient,
    JiraForbiddenError,
    JiraNotFoundError,
    JiraQueryError,
    JiraUnavailableError,
)
from radar_equipo.jira.comment_text import CommentProblem, InvalidCommentError
from radar_equipo.jira.connection import action_error_text
from radar_equipo.jira.incidents import IncidentService
from radar_equipo.jira.jql import JiraFilter
from radar_equipo.jira.team_summary import build_team_summary
from radar_equipo.jira.ticket_actions import TicketAction
from radar_equipo.models import JiraSnapshot

FINISH = TicketAction.FINISH
DISMISS = TicketAction.DISMISS
OPEN = JiraFilter.OPEN
CURRENT_MONTH = JiraFilter.CURRENT_MONTH
CURRENT_YEAR = JiraFilter.CURRENT_YEAR
TTL_MIN = 5
YEAR_FRAGMENT = "startOfYear()"
MONTH_FRAGMENT = "startOfMonth()"
OPEN_FRAGMENT = "statusCategory"
TICKETS_OPEN_FRAGMENT = "(project = OPS) AND statusCategory"
TICKETS_RESOLVED_FRAGMENT = "(project = OPS) AND resolutiondate"
DATE_FROM = dt.date(2026, 11, 9)
DATE_TO = dt.date(2026, 11, 13)
TODAY = dt.date(2026, 11, 12)
OLD_VERSION = 6
EN_DEPLOY = "En Deploy"
FINISHED_STATUS = "Finalizado"
DISMISSED_STATUS = "Desestimado"
OBSERVATION = "Cerrado tras la revisión"
JIRA_DETAILS = "Transition is not valid"
FINISH_ID = "31"
DISMISS_ID = "41"
REQUIRED_FIELD = "Resolución"
LONG_OBSERVATION = "x" * 2001
KEY = "OPS-1"
FORBIDDEN = "forbidden"
AUTH = "auth"
NOT_FOUND = "not_found"
REJECTED = "rejected"
UNAVAILABLE = "unavailable"
NOT_CONFIGURED = "not_configured"
NOT_IN_VIEW = "not_in_view"
VIEW_ERROR = "view_error"
NOT_ALLOWED = "not_allowed"
TRANSITION_UNAVAILABLE = "transition_unavailable"
NEEDS_FIELDS = "needs_fields"
STEP_TRANSITIONS = "transitions"
STEP_COMMENT = "comment"
STEP_TRANSITION = "transition"


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> dt.datetime:
        return self.now


def transition_json(
    transition_id: str,
    to_name: str,
    category: str,
    fields: dict[str, Any] | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "id": transition_id,
        "name": f"Go to {to_name}",
        "to": {"name": to_name, "statusCategory": {"key": category}},
    }
    if fields is not None:
        body["fields"] = fields
    return body


def standard_transitions() -> dict[str, Any]:
    return {
        "transitions": [
            transition_json("21", "En QA", "indeterminate"),
            transition_json(FINISH_ID, FINISHED_STATUS, "done"),
            transition_json(DISMISS_ID, DISMISSED_STATUS, "done"),
        ]
    }


def deploy_issue(issue_key: str = KEY) -> dict[str, Any]:
    return issue_json(issue_key, status=EN_DEPLOY, status_category="indeterminate")


def make_fake(*issues: dict[str, Any]) -> FakeJira:
    fake = FakeJira()
    fake.search_body = {"issues": list(issues or (deploy_issue(), issue_json("OPS-2")))}
    fake.transitions_body = standard_transitions()
    return fake


def make_service(
    session: Session,
    fake: FakeJira | None,
    clock: Clock | None = None,
    settings: Settings | None = None,
    transport: httpx.MockTransport | None = None,
) -> IncidentService:
    settings = settings or jira_settings(JIRA_CACHE_TTL_MIN=TTL_MIN)
    client = None
    if fake is not None:
        client = JiraClient(
            settings,
            transport=transport or httpx.MockTransport(fake),
            sleep=lambda seconds: None,
        )
    return IncidentService(session, settings, client, clock or Clock())


def snapshots(session: Session) -> dict[str, JiraSnapshot]:
    session.expire_all()
    return {row.final_jql: row for row in session.scalars(select(JiraSnapshot))}


def stored_issues(session: Session, jql_fragment: str) -> list[dict[str, Any]]:
    for final_jql, row in snapshots(session).items():
        if jql_fragment in final_jql:
            assert row.issues_json is not None
            return json.loads(row.issues_json)["issues"]
    raise AssertionError(jql_fragment)


def stored_issue_of(session: Session, jql_fragment: str, issue_key: str) -> dict[str, Any]:
    for issue in stored_issues(session, jql_fragment):
        if issue["issue_key"] == issue_key:
            return issue
    raise AssertionError(issue_key)


def stored_keys(session: Session, jql_fragment: str) -> list[str]:
    return [issue["issue_key"] for issue in stored_issues(session, jql_fragment)]


def cache_state(session: Session) -> dict[str, tuple[str | None, dt.datetime]]:
    return {key: (row.issues_json, row.fetched_at) for key, row in snapshots(session).items()}


def write_count(fake: FakeJira) -> int:
    return len(fake.comment_requests) + len(fake.transition_requests)


def warm(service: IncidentService, *filters: JiraFilter) -> None:
    for jira_filter in filters:
        service.get_incidents(jira_filter, None, None)


def comment_texts(fake: FakeJira) -> list[str]:
    texts = []
    for request in fake.comment_requests:
        paragraphs = json.loads(request.content)["body"]["content"]
        texts.append("\n".join(item["content"][0]["text"] for item in paragraphs))
    return texts


def test_finishing_with_an_observation_reads_comments_and_transitions_in_that_order(
    session: Session,
):
    fake = make_fake()
    order: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.startswith("/rest/api/3/issue/"):
            order.append((request.method, request.url.path))
        return fake(request)

    service = make_service(session, fake, transport=httpx.MockTransport(handler))

    outcome = service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    assert order == [
        ("GET", "/rest/api/3/issue/OPS-1/transitions"),
        ("POST", "/rest/api/3/issue/OPS-1/comment"),
        ("POST", "/rest/api/3/issue/OPS-1/transitions"),
    ]
    assert json.loads(fake.transition_requests[0].content) == {"transition": {"id": FINISH_ID}}
    assert comment_texts(fake) == [OBSERVATION]
    assert outcome.error_kind is None
    assert outcome.ok is True
    assert outcome.comment_added is True
    assert outcome.target_status == FINISHED_STATUS
    assert outcome.failed_step is None
    assert outcome.cache_updated is True
    assert outcome.required_fields == ()


def test_finishing_without_an_observation_sends_no_comment(session: Session):
    fake = make_fake()
    service = make_service(session, fake)

    outcome = service.close_ticket(KEY, FINISH, "  \n ", OPEN)

    assert fake.comment_requests == []
    assert len(fake.transition_requests) == 1
    assert outcome.ok is True
    assert outcome.comment_added is False


def test_the_observation_is_cleaned_before_it_is_sent(session: Session):
    fake = make_fake()
    service = make_service(session, fake)

    service.close_ticket(KEY, FINISH, f"  {OBSERVATION}\r\n", OPEN)

    assert comment_texts(fake) == [OBSERVATION]


def test_dismissing_with_an_observation_comments_and_moves_to_dismissed(session: Session):
    fake = make_fake()
    service = make_service(session, fake)

    outcome = service.close_ticket(KEY, DISMISS, OBSERVATION, OPEN)

    assert comment_texts(fake) == [OBSERVATION]
    assert json.loads(fake.transition_requests[0].content) == {"transition": {"id": DISMISS_ID}}
    assert outcome.ok is True
    assert outcome.comment_added is True
    assert outcome.target_status == DISMISSED_STATUS


def test_dismissing_ignores_the_ticket_status_name(session: Session):
    fake = make_fake(issue_json(KEY, status="Open", status_category="new"))
    service = make_service(session, fake)

    outcome = service.close_ticket(KEY, DISMISS, OBSERVATION, OPEN)

    assert outcome.ok is True


@pytest.mark.parametrize(
    ("action", "observation", "problem"),
    [
        pytest.param(DISMISS, "", CommentProblem.EMPTY, id="dismiss-empty"),
        pytest.param(DISMISS, "   \n", CommentProblem.EMPTY, id="dismiss-blank"),
        pytest.param(DISMISS, LONG_OBSERVATION, CommentProblem.TOO_LONG, id="dismiss-too-long"),
        pytest.param(FINISH, LONG_OBSERVATION, CommentProblem.TOO_LONG, id="finish-too-long"),
        pytest.param(FINISH, "a\x00b", CommentProblem.CONTROL_CHARACTER, id="finish-control"),
    ],
)
def test_an_invalid_observation_raises_and_makes_no_request_at_all(
    session: Session, action: TicketAction, observation: str, problem: CommentProblem
):
    fake = make_fake()
    service = make_service(session, fake)

    with pytest.raises(InvalidCommentError) as raised:
        service.close_ticket(KEY, action, observation, OPEN)

    assert raised.value.reason == problem
    assert fake.requests == []
    assert fake.myself_requests == []
    assert fake.transition_list_requests == []
    assert write_count(fake) == 0


def test_after_finishing_the_open_snapshot_no_longer_has_the_key_and_no_search_is_made(
    session: Session,
):
    fake = make_fake()
    service = make_service(session, fake)
    warm(service, OPEN)
    searches = len(fake.requests)

    service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)
    view = service.get_incidents(OPEN, None, None)

    keys = [ticket.issue_key for person in view.people for ticket in person.tickets]
    keys += [ticket.issue_key for ticket in view.unassigned]
    keys += [ticket.issue_key for group in view.outside for ticket in group.tickets]
    assert KEY not in keys
    assert "OPS-2" in keys
    assert len(fake.requests) == searches
    assert stored_keys(session, OPEN_FRAGMENT) == ["OPS-2"]


def test_after_finishing_a_period_snapshot_keeps_the_ticket_with_the_new_status_and_fetched_at(
    session: Session,
):
    fake = make_fake()
    service = make_service(session, fake)
    warm(service, OPEN, CURRENT_MONTH)
    before = cache_state(session)
    month_key = next(jql for jql in before if MONTH_FRAGMENT in jql)

    service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    stored = stored_issue_of(session, MONTH_FRAGMENT, KEY)
    assert stored["status"] == FINISHED_STATUS
    assert stored["status_category"] == "done"
    assert stored_issue_of(session, MONTH_FRAGMENT, "OPS-2")["status"] == "Open"
    assert cache_state(session)[month_key][1] == before[month_key][1]


def test_a_snapshot_without_the_key_stays_identical_byte_for_byte(session: Session):
    fake = make_fake()
    fake.search_by_jql = {YEAR_FRAGMENT: {"issues": [issue_json("OPS-9")]}}
    service = make_service(session, fake)
    warm(service, OPEN, CURRENT_YEAR)
    before = cache_state(session)
    year_key = next(jql for jql in before if YEAR_FRAGMENT in jql)

    service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    assert cache_state(session)[year_key] == before[year_key]


@pytest.mark.parametrize(
    ("success", "version"),
    [
        pytest.param(False, incidents.PAYLOAD_VERSION, id="failed-snapshot"),
        pytest.param(True, OLD_VERSION, id="other-version"),
    ],
)
def test_failed_snapshots_and_other_versions_are_left_untouched(
    session: Session, success: bool, version: int
):
    service = make_service(session, make_fake())
    stored = {
        "version": version,
        "viewer_account_id": None,
        "truncated": False,
        "issues": [
            {
                "issue_key": KEY,
                "summary": "Stored",
                "status": EN_DEPLOY,
                "assignee_account_id": None,
                "assignee_name": None,
                "priority": None,
                "created": None,
                "updated": None,
                "resolved": None,
            }
        ],
    }
    other = "other jql"
    session.add(
        JiraSnapshot(
            cache_key="other-key",
            filter_label=other,
            final_jql=other,
            fetched_at=NOW,
            used_at=NOW,
            success=success,
            error=None if success else "boom",
            issues_json=json.dumps(stored),
        )
    )
    session.commit()
    warm(service, OPEN)

    service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    row = snapshots(session)[other]
    assert json.loads(row.issues_json or "")["issues"][0]["status"] == EN_DEPLOY
    assert stored_keys(session, OPEN_FRAGMENT) == ["OPS-2"]


def test_dismissing_to_an_open_category_changes_the_status_in_the_open_snapshot(
    session: Session,
):
    fake = make_fake()
    fake.transitions_body = {
        "transitions": [transition_json(DISMISS_ID, DISMISSED_STATUS, "indeterminate")]
    }
    service = make_service(session, fake)
    warm(service, OPEN)

    service.close_ticket(KEY, DISMISS, OBSERVATION, OPEN)

    stored = stored_issue_of(session, OPEN_FRAGMENT, KEY)
    assert stored["status"] == DISMISSED_STATUS
    assert stored["status_category"] == "indeterminate"
    view = service.get_incidents(OPEN, None, None, hide_dismissed=True)
    keys = [ticket.issue_key for group in view.outside for ticket in group.tickets]
    assert KEY not in keys
    assert "OPS-2" in keys


def test_the_stats_summary_loses_the_ticket_without_searching(session: Session):
    fake = FakeJira()
    fake.search_by_jql = {
        TICKETS_OPEN_FRAGMENT: {"issues": [deploy_issue("OPS-3"), deploy_issue("OPS-4")]},
        TICKETS_RESOLVED_FRAGMENT: {"issues": []},
    }
    fake.transitions_body = standard_transitions()
    service = make_service(session, fake)
    first = service.get_summary_issues(DATE_FROM, DATE_TO)
    searches = len(fake.requests)
    open_key = next(jql for jql in fake.jqls() if OPEN_FRAGMENT in jql)
    fetched_at = cache_state(session)[open_key][1]

    outcome = service.close_ticket("OPS-3", FINISH, OBSERVATION, OPEN)
    summary = service.get_summary_issues(DATE_FROM, DATE_TO)

    team = build_team_summary(summary, DATE_FROM, DATE_TO, TODAY, {})
    assert [issue.issue_key for issue in first.tickets_open.issues] == ["OPS-3", "OPS-4"]
    assert outcome.ok is True
    assert [issue.issue_key for issue in summary.tickets_open.issues] == ["OPS-4"]
    assert team.pending is not None
    assert team.pending.deploy == 1
    assert len(fake.requests) == searches
    assert cache_state(session)[open_key][1] == fetched_at


def test_without_jira_nothing_is_called_and_the_outcome_is_not_configured(session: Session):
    service = make_service(session, None, settings=jira_settings(configured=False))

    outcome = service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    assert outcome.error_kind == NOT_CONFIGURED
    assert outcome.ok is False


def test_without_the_base_jql_the_outcome_is_not_configured_and_nothing_is_called(
    session: Session,
):
    fake = make_fake()
    service = make_service(session, fake)
    object.__setattr__(service._settings, "jira_jql", None)

    outcome = service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    assert outcome.error_kind == NOT_CONFIGURED
    assert fake.requests == []
    assert fake.transition_list_requests == []
    assert write_count(fake) == 0


def test_a_key_that_is_not_in_the_view_is_not_written(session: Session):
    fake = make_fake()
    service = make_service(session, fake)

    outcome = service.close_ticket("OTHER-9", FINISH, OBSERVATION, OPEN)

    assert outcome.error_kind == NOT_IN_VIEW
    assert fake.transition_list_requests == []
    assert write_count(fake) == 0


def test_a_dismissed_ticket_is_not_in_the_view_and_is_not_written(session: Session):
    fake = make_fake(issue_json(KEY, status=DISMISSED_STATUS, status_category="indeterminate"))
    service = make_service(session, fake)

    outcome = service.close_ticket(KEY, DISMISS, OBSERVATION, OPEN)

    assert outcome.error_kind == NOT_IN_VIEW
    assert fake.transition_list_requests == []
    assert write_count(fake) == 0


def test_membership_is_checked_in_the_view_of_the_sent_filter(session: Session):
    fake = make_fake()
    fake.search_by_jql = {YEAR_FRAGMENT: {"issues": [issue_json("OPS-9")]}}
    service = make_service(session, fake)

    outcome = service.close_ticket(KEY, FINISH, OBSERVATION, CURRENT_YEAR)

    assert outcome.error_kind == NOT_IN_VIEW
    assert write_count(fake) == 0


def test_when_the_view_cannot_be_loaded_nothing_is_written(session: Session):
    fake = make_fake()
    fake.search_status = 500
    service = make_service(session, fake)

    outcome = service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    assert outcome.error_kind == VIEW_ERROR
    assert outcome.view_error_kind == incidents.IncidentErrorKind.UNAVAILABLE
    assert outcome.view_error_message is not None
    assert fake.transition_list_requests == []
    assert write_count(fake) == 0


def test_a_stale_view_still_allows_the_action(session: Session):
    fake = make_fake()
    clock = Clock()
    service = make_service(session, fake, clock)
    warm(service, OPEN)
    clock.now += dt.timedelta(minutes=TTL_MIN + 1)
    fake.search_status = 500

    outcome = service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    assert outcome.ok is True


def test_finishing_a_ticket_that_is_not_in_deploy_is_not_allowed(session: Session):
    fake = make_fake(issue_json(KEY, status="En curso", status_category="indeterminate"))
    service = make_service(session, fake)

    outcome = service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    assert outcome.error_kind == NOT_ALLOWED
    assert fake.transition_list_requests == []
    assert write_count(fake) == 0


def test_dismissing_a_done_ticket_is_not_allowed(session: Session):
    fake = make_fake(issue_json(KEY, status="Hecho", status_category="done"))
    service = make_service(session, fake)

    outcome = service.close_ticket(KEY, DISMISS, OBSERVATION, CURRENT_MONTH)

    assert outcome.error_kind == NOT_ALLOWED
    assert fake.transition_list_requests == []
    assert write_count(fake) == 0


def test_without_a_transition_to_the_target_only_the_listing_is_requested(session: Session):
    fake = make_fake()
    fake.transitions_body = {"transitions": [transition_json("21", "En QA", "indeterminate")]}
    service = make_service(session, fake)

    outcome = service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    assert outcome.error_kind == TRANSITION_UNAVAILABLE
    assert outcome.target_status == FINISHED_STATUS
    assert len(fake.transition_list_requests) == 1
    assert write_count(fake) == 0


def test_a_transition_with_required_fields_is_reported_and_nothing_is_written(
    session: Session,
):
    fake = make_fake()
    fake.transitions_body = {
        "transitions": [
            transition_json(
                FINISH_ID,
                FINISHED_STATUS,
                "done",
                fields={"resolution": {"required": True, "name": REQUIRED_FIELD}},
            )
        ]
    }
    service = make_service(session, fake)
    warm(service, OPEN)
    before = cache_state(session)

    outcome = service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    assert outcome.error_kind == NEEDS_FIELDS
    assert outcome.required_fields == (REQUIRED_FIELD,)
    assert outcome.target_status == FINISHED_STATUS
    assert write_count(fake) == 0
    assert cache_state(session) == before


@pytest.mark.parametrize(
    ("status", "kind"),
    [
        pytest.param(404, NOT_FOUND, id="not-found"),
        pytest.param(401, AUTH, id="auth"),
        pytest.param(403, FORBIDDEN, id="forbidden"),
        pytest.param(400, REJECTED, id="rejected"),
        pytest.param(500, UNAVAILABLE, id="server-error"),
    ],
)
def test_a_failure_reading_the_transitions_writes_nothing(session: Session, status: int, kind: str):
    fake = make_fake()
    service = make_service(session, fake)
    warm(service, OPEN)
    before = cache_state(session)
    fake.transitions_status = status
    fake.transitions_body = {"errorMessages": [JIRA_DETAILS]}

    outcome = service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    assert outcome.error_kind == kind
    assert outcome.failed_step == STEP_TRANSITIONS
    assert outcome.comment_added is False
    assert write_count(fake) == 0
    assert cache_state(session) == before


def test_a_network_failure_reading_the_transitions_writes_nothing(session: Session):
    fake = make_fake()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path.endswith("/transitions"):
            raise httpx.ConnectError("down", request=request)
        return fake(request)

    service = make_service(session, fake, transport=httpx.MockTransport(handler))

    outcome = service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    assert outcome.error_kind == UNAVAILABLE
    assert outcome.failed_step == STEP_TRANSITIONS
    assert write_count(fake) == 0


@pytest.mark.parametrize(
    ("status", "kind"),
    [
        pytest.param(404, NOT_FOUND, id="not-found"),
        pytest.param(401, AUTH, id="auth"),
        pytest.param(403, FORBIDDEN, id="forbidden"),
        pytest.param(400, REJECTED, id="rejected"),
        pytest.param(503, UNAVAILABLE, id="unavailable"),
    ],
)
def test_a_failed_comment_stops_before_the_transition_and_leaves_the_cache(
    session: Session, status: int, kind: str
):
    fake = make_fake()
    service = make_service(session, fake)
    warm(service, OPEN)
    before = cache_state(session)
    fake.comment_status = status
    fake.comment_body = {"errorMessages": [JIRA_DETAILS]}

    outcome = service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    assert outcome.error_kind == kind
    assert outcome.failed_step == STEP_COMMENT
    assert outcome.comment_added is False
    assert len(fake.comment_requests) == 1
    assert fake.transition_requests == []
    assert cache_state(session) == before


def test_a_rejected_comment_carries_jiras_details_and_other_kinds_do_not(session: Session):
    fake = make_fake()
    service = make_service(session, fake)
    fake.comment_status = 400
    fake.comment_body = {"errorMessages": [JIRA_DETAILS]}

    rejected = service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)
    fake.comment_status = 403
    forbidden = service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    assert rejected.error_message == JIRA_DETAILS
    assert forbidden.error_message is None


def test_a_network_failure_on_the_comment_does_not_retry_and_does_not_transition(
    session: Session,
):
    fake = make_fake()
    attempts: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/comment"):
            attempts.append(request)
            raise httpx.ConnectError("down", request=request)
        return fake(request)

    service = make_service(session, fake, transport=httpx.MockTransport(handler))

    outcome = service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    assert outcome.error_kind == UNAVAILABLE
    assert outcome.failed_step == STEP_COMMENT
    assert len(attempts) == 1
    assert fake.transition_requests == []


@pytest.mark.parametrize(
    ("status", "kind"),
    [
        pytest.param(404, NOT_FOUND, id="not-found"),
        pytest.param(401, AUTH, id="auth"),
        pytest.param(403, FORBIDDEN, id="forbidden"),
        pytest.param(400, REJECTED, id="rejected"),
        pytest.param(503, UNAVAILABLE, id="unavailable"),
    ],
)
def test_a_failed_transition_after_the_comment_reports_the_comment_and_leaves_the_cache(
    session: Session, status: int, kind: str
):
    fake = make_fake()
    service = make_service(session, fake)
    warm(service, OPEN, CURRENT_MONTH)
    before = cache_state(session)
    fake.transition_post_status = status
    fake.transition_post_body = {"errorMessages": [JIRA_DETAILS]}

    outcome = service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    assert outcome.error_kind == kind
    assert outcome.failed_step == STEP_TRANSITION
    assert outcome.comment_added is True
    assert len(fake.comment_requests) == 1
    assert len(fake.transition_requests) == 1
    assert cache_state(session) == before


def test_a_failed_transition_without_an_observation_reports_no_comment(session: Session):
    fake = make_fake()
    fake.transition_post_status = 400
    fake.transition_post_body = {"errorMessages": [JIRA_DETAILS]}
    service = make_service(session, fake)

    outcome = service.close_ticket(KEY, FINISH, "", OPEN)

    assert outcome.error_kind == REJECTED
    assert outcome.error_message == JIRA_DETAILS
    assert outcome.failed_step == STEP_TRANSITION
    assert outcome.comment_added is False


def test_a_network_failure_on_the_transition_does_not_retry(session: Session):
    fake = make_fake()
    attempts: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path.endswith("/transitions"):
            attempts.append(request)
            raise httpx.ConnectError("down", request=request)
        return fake(request)

    service = make_service(session, fake, transport=httpx.MockTransport(handler))

    outcome = service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    assert outcome.error_kind == UNAVAILABLE
    assert outcome.failed_step == STEP_TRANSITION
    assert outcome.comment_added is True
    assert len(attempts) == 1


def break_snapshot_updates(session: Session) -> None:
    """Make every ``UPDATE`` of the snapshot table fail like a locked database would."""

    def refuse(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("UPDATE JIRA_SNAPSHOT"):
            raise OperationalError(statement, parameters, Exception("database is locked"))

    event.listen(session.get_bind(), "before_cursor_execute", refuse)


def test_a_database_failure_after_jira_accepted_is_reported_as_a_stale_cache(session: Session):
    fake = make_fake()
    service = make_service(session, fake)
    warm(service, OPEN)
    before = cache_state(session)
    break_snapshot_updates(session)

    outcome = service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    assert len(fake.transition_requests) == 1
    assert outcome.ok is True
    assert outcome.cache_updated is False
    assert outcome.comment_added is True
    assert outcome.target_status == FINISHED_STATUS
    assert cache_state(session) == before


def test_the_session_stays_usable_after_a_failed_patch(session: Session):
    fake = make_fake()
    service = make_service(session, fake)
    warm(service, OPEN)
    break_snapshot_updates(session)
    service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    view = service.get_incidents(OPEN, None, None)

    assert view.status == "ok"


def test_a_successful_patch_reports_the_cache_as_updated(session: Session):
    outcome = make_service(session, make_fake()).close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    assert outcome.cache_updated is True


def test_the_failure_classifier_maps_each_jira_error_to_its_kind():
    cases = [
        (JiraForbiddenError("x"), FORBIDDEN),
        (JiraAuthError("x"), AUTH),
        (JiraNotFoundError("x"), NOT_FOUND),
        (JiraQueryError((JIRA_DETAILS,)), REJECTED),
        (JiraUnavailableError("x"), UNAVAILABLE),
    ]

    for error, kind in cases:
        assert incidents.jira_write_error_kind(error) == kind


def test_an_outcome_without_a_result_has_every_optional_field_empty():
    outcome = make_service_outcome()

    assert outcome.error_kind == NOT_IN_VIEW
    assert outcome.error_message is None
    assert outcome.view_error_kind is None
    assert outcome.view_error_message is None
    assert outcome.failed_step is None
    assert outcome.comment_added is False
    assert outcome.target_status is None
    assert outcome.required_fields == ()
    assert outcome.cache_updated is True


def make_service_outcome() -> incidents.TicketActionOutcome:
    return incidents.TicketActionOutcome(error_kind=incidents.TicketActionErrorKind.NOT_IN_VIEW)


def test_an_outcome_cannot_be_modified():
    outcome = make_service_outcome()

    with pytest.raises(dataclasses.FrozenInstanceError):
        outcome.comment_added = True  # type: ignore[misc]


SUMMARY_NAME = "Resumen"
FIELDS_UNAVAILABLE_TEXT = "No se hizo ningún cambio en Jira."


def required_transitions(**fields: str) -> dict[str, Any]:
    """Transitions where finishing asks for ``fields`` (key to display name)."""
    required = {key: {"required": True, "name": name} for key, name in fields.items()}
    return {
        "transitions": [
            transition_json(FINISH_ID, FINISHED_STATUS, "done", fields=required),
        ]
    }


def requested_fields(fake: FakeJira) -> list[str]:
    return [request.url.params["fields"] for request in fake.issue_requests]


def test_a_filled_required_field_does_not_block_finishing(session: Session):
    fake = make_fake()
    fake.transitions_body = required_transitions(summary=SUMMARY_NAME)
    fake.issue_body = {"fields": {"summary": "Algo"}}
    order: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        order.append((request.method, request.url.path))
        return fake(request)

    service = make_service(session, fake, transport=httpx.MockTransport(handler))
    warm(service, OPEN)
    order.clear()

    outcome = service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    assert outcome.ok is True
    assert outcome.required_fields == ()
    assert [step for step in order if step[1].startswith("/rest/api/3/issue/")] == [
        ("GET", "/rest/api/3/issue/OPS-1/transitions"),
        ("GET", "/rest/api/3/issue/OPS-1"),
        ("POST", "/rest/api/3/issue/OPS-1/comment"),
        ("POST", "/rest/api/3/issue/OPS-1/transitions"),
    ]
    assert requested_fields(fake) == ["summary"]
    assert comment_texts(fake) == [OBSERVATION]
    assert outcome.cache_updated is True
    assert KEY not in stored_keys(session, OPEN_FRAGMENT)


def test_an_empty_required_field_blocks_and_nothing_is_written(session: Session):
    fake = make_fake()
    fake.transitions_body = required_transitions(resolution=REQUIRED_FIELD)
    fake.issue_body = {"fields": {"resolution": None}}
    service = make_service(session, fake)
    warm(service, OPEN)
    before = cache_state(session)

    outcome = service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    assert outcome.error_kind == NEEDS_FIELDS
    assert outcome.required_fields == (REQUIRED_FIELD,)
    assert outcome.target_status == FINISHED_STATUS
    assert write_count(fake) == 0
    assert cache_state(session) == before


def test_only_the_empty_fields_are_reported_after_one_read_of_all_of_them(session: Session):
    fake = make_fake()
    fake.transitions_body = required_transitions(summary=SUMMARY_NAME, resolution=REQUIRED_FIELD)
    fake.issue_body = {"fields": {"summary": "Algo", "resolution": None}}
    service = make_service(session, fake)

    outcome = service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    assert outcome.error_kind == NEEDS_FIELDS
    assert outcome.required_fields == (REQUIRED_FIELD,)
    assert requested_fields(fake) == ["summary,resolution"]
    assert write_count(fake) == 0


def test_without_required_fields_the_ticket_fields_are_not_read(session: Session):
    fake = make_fake()
    service = make_service(session, fake)

    outcome = service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    assert outcome.ok is True
    assert fake.issue_requests == []


@pytest.mark.parametrize(
    ("status", "body", "kind"),
    [
        pytest.param(503, None, UNAVAILABLE, id="unavailable"),
        pytest.param(403, None, FORBIDDEN, id="forbidden"),
        pytest.param(404, None, NOT_FOUND, id="not-found"),
        pytest.param(200, {}, UNAVAILABLE, id="no-fields"),
    ],
)
def test_a_failure_reading_the_ticket_fields_writes_nothing(
    session: Session, status: int, body: Any, kind: str
):
    fake = make_fake()
    fake.transitions_body = required_transitions(summary=SUMMARY_NAME)
    fake.issue_status = status
    fake.issue_body = body if body is not None else {"errorMessages": [JIRA_DETAILS]}
    service = make_service(session, fake)
    warm(service, OPEN)
    before = cache_state(session)

    outcome = service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    assert outcome.error_kind == kind
    assert outcome.failed_step == STEP_TRANSITIONS
    assert outcome.comment_added is False
    assert write_count(fake) == 0
    assert cache_state(session) == before
    assert action_error_text(outcome, FINISH).endswith(FIELDS_UNAVAILABLE_TEXT)


def test_an_unreadable_field_key_is_never_requested_and_blocks(session: Session):
    fake = make_fake()
    fake.transitions_body = required_transitions(summary=SUMMARY_NAME, **{"a b": "Raro"})
    fake.issue_body = {"fields": {"summary": "Algo"}}
    service = make_service(session, fake)

    outcome = service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    assert outcome.error_kind == NEEDS_FIELDS
    assert outcome.required_fields == ("Raro",)
    assert requested_fields(fake) == ["summary"]
    assert write_count(fake) == 0


def test_when_no_required_key_is_readable_the_ticket_fields_are_not_read(session: Session):
    fake = make_fake()
    fake.transitions_body = required_transitions(**{"a b": "Raro"})
    service = make_service(session, fake)

    outcome = service.close_ticket(KEY, FINISH, OBSERVATION, OPEN)

    assert outcome.error_kind == NEEDS_FIELDS
    assert outcome.required_fields == ("Raro",)
    assert fake.issue_requests == []
    assert write_count(fake) == 0
