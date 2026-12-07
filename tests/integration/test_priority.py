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
from radar_equipo.jira.client import JiraClient
from radar_equipo.jira.incidents import IncidentService, IncidentsView
from radar_equipo.jira.jql import IssueFilters, cache_key
from radar_equipo.jira.team_summary import build_team_summary
from radar_equipo.models import JiraSnapshot

LABEL = "LLT_Priorizado"
OTHER_LABEL = "otra"
TTL_MIN = 5
ISSUE_PATH = "/rest/api/3/issue/OPS-1"
RANGE_FROM = dt.date(2026, 12, 7)
RANGE_TO = dt.date(2026, 12, 13)
OTHER_FROM = dt.date(2025, 1, 1)
OTHER_TO = dt.date(2025, 12, 31)
OPEN_FILTERS = IssueFilters(False, RANGE_FROM, RANGE_TO)
CLOSED_FILTERS = IssueFilters(True, RANGE_FROM, RANGE_TO)
OTHER_CLOSED_FILTERS = IssueFilters(True, OTHER_FROM, OTHER_TO)
RANGE_FRAGMENT = '"2026-12-07"'
OTHER_FRAGMENT = '"2025-01-01"'
OPEN_ONLY_FRAGMENT = ") AND statusCategory"


def view_of(service: IncidentService, filters: IssueFilters) -> IncidentsView:
    return service.get_incidents(filters.jira_filter, filters.date_from, filters.date_to)


TICKETS_OPEN_FRAGMENT = "(project = OPS) AND statusCategory"
TICKETS_RESOLVED_FRAGMENT = "(project = OPS) AND resolutiondate"
DATE_FROM = dt.date(2026, 11, 9)
DATE_TO = dt.date(2026, 11, 13)
TODAY = dt.date(2026, 11, 12)
OLD_VERSION = 6
JIRA_DETAILS = "Field 'labels' cannot be set"
FORBIDDEN = "forbidden"
AUTH = "auth"
NOT_FOUND = "not_found"
REJECTED = "rejected"
UNAVAILABLE = "unavailable"
NOT_CONFIGURED = "not_configured"
NOT_IN_VIEW = "not_in_view"
VIEW_ERROR = "view_error"


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> dt.datetime:
        return self.now


def issues_body(*issues: dict[str, Any]) -> dict[str, Any]:
    return {"issues": list(issues)}


def make_fake(*issues: dict[str, Any]) -> FakeJira:
    fake = FakeJira()
    fake.search_body = issues_body(*(issues or (issue_json("OPS-1"), issue_json("OPS-2"))))
    return fake


def make_service(
    session: Session,
    fake: FakeJira | None,
    clock: Clock | None = None,
    settings: Settings | None = None,
    transport: httpx.MockTransport | None = None,
) -> IncidentService:
    settings = settings or jira_settings(JIRA_PRIORITY_LABEL=LABEL, JIRA_CACHE_TTL_MIN=TTL_MIN)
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


def labels_of(session: Session, jql_fragment: str, issue_key: str) -> list[str]:
    for issue in stored_issues(session, jql_fragment):
        if issue["issue_key"] == issue_key:
            return issue["labels"]
    raise AssertionError(issue_key)


def cache_state(session: Session) -> dict[str, tuple[str | None, dt.datetime]]:
    return {key: (row.issues_json, row.fetched_at) for key, row in snapshots(session).items()}


def put_body(fake: FakeJira) -> dict[str, Any]:
    return json.loads(fake.label_requests[0].content)


def test_marking_sends_one_put_with_the_add_operation_on_the_configured_label(session: Session):
    fake = make_fake()
    service = make_service(session, fake)

    service.set_priority("OPS-1", True, OPEN_FILTERS)

    assert len(fake.label_requests) == 1
    assert fake.label_requests[0].method == "PUT"
    assert fake.label_requests[0].url.path == ISSUE_PATH
    assert put_body(fake) == {"update": {"labels": [{"add": LABEL}]}}


def test_unmarking_sends_the_remove_operation(session: Session):
    fake = make_fake(issue_json("OPS-1", labels=[LABEL]))
    service = make_service(session, fake)

    service.set_priority("OPS-1", False, OPEN_FILTERS)

    assert put_body(fake) == {"update": {"labels": [{"remove": LABEL}]}}


def test_a_successful_mark_returns_an_outcome_without_error(session: Session):
    outcome = make_service(session, make_fake()).set_priority("OPS-1", True, OPEN_FILTERS)

    assert outcome.error_kind is None
    assert outcome.error_message is None
    assert outcome.ok is True


def test_after_marking_the_cached_view_shows_it_without_new_searches_or_new_fetched_at(
    session: Session,
):
    fake = make_fake()
    clock = Clock()
    service = make_service(session, fake, clock)
    view_of(service, OPEN_FILTERS)
    searches = len(fake.requests)
    myself = len(fake.myself_requests)
    clock.now += dt.timedelta(minutes=1)

    service.set_priority("OPS-1", True, OPEN_FILTERS)
    view = view_of(service, OPEN_FILTERS)

    ticket = next(item for item in incidents.all_tickets(view) if item.issue_key == "OPS-1")
    assert ticket.prioritized is True
    assert view.fetched_at == NOW
    assert len(fake.requests) == searches
    assert len(fake.myself_requests) == myself


def test_the_other_tickets_of_the_snapshot_stay_unmarked(session: Session):
    service = make_service(session, make_fake())

    service.set_priority("OPS-1", True, OPEN_FILTERS)
    view = view_of(service, OPEN_FILTERS)

    other = next(item for item in incidents.all_tickets(view) if item.issue_key == "OPS-2")
    assert other.prioritized is False


def test_the_patch_keeps_every_other_field_of_the_issue(session: Session):
    service = make_service(session, make_fake())
    view_of(service, OPEN_FILTERS)
    before = stored_issues(session, OPEN_ONLY_FRAGMENT)

    service.set_priority("OPS-1", True, OPEN_FILTERS)

    after = stored_issues(session, OPEN_ONLY_FRAGMENT)
    changed = {**before[0], "labels": [LABEL]}
    assert after[0] == changed
    assert after[1] == before[1]


def test_the_patch_is_committed(session: Session):
    service = make_service(session, make_fake())

    service.set_priority("OPS-1", True, OPEN_FILTERS)
    session.rollback()

    assert labels_of(session, OPEN_ONLY_FRAGMENT, "OPS-1") == [LABEL]


def test_unmarking_removes_the_normalized_variant_and_keeps_the_rest_in_order(session: Session):
    fake = make_fake(issue_json("OPS-1", labels=["alfa", "llt_priorizado", OTHER_LABEL]))
    service = make_service(session, fake)

    service.set_priority("OPS-1", False, OPEN_FILTERS)

    assert labels_of(session, OPEN_ONLY_FRAGMENT, "OPS-1") == ["alfa", OTHER_LABEL]


def test_unmarking_removes_every_normalized_variant(session: Session):
    fake = make_fake(issue_json("OPS-1", labels=[LABEL, f" {LABEL.upper()} ", OTHER_LABEL]))
    service = make_service(session, fake)

    service.set_priority("OPS-1", False, OPEN_FILTERS)

    assert labels_of(session, OPEN_ONLY_FRAGMENT, "OPS-1") == [OTHER_LABEL]


def test_marking_appends_after_the_existing_labels(session: Session):
    fake = make_fake(issue_json("OPS-1", labels=[OTHER_LABEL]))
    service = make_service(session, fake)

    service.set_priority("OPS-1", True, OPEN_FILTERS)

    assert labels_of(session, OPEN_ONLY_FRAGMENT, "OPS-1") == [OTHER_LABEL, LABEL]


def test_marking_when_already_marked_does_not_duplicate_the_label(session: Session):
    fake = make_fake(issue_json("OPS-1", labels=["llt_priorizado"]))
    service = make_service(session, fake)

    service.set_priority("OPS-1", True, OPEN_FILTERS)

    assert labels_of(session, OPEN_ONLY_FRAGMENT, "OPS-1") == ["llt_priorizado"]


def test_unmarking_when_not_marked_leaves_the_labels_as_they_are(session: Session):
    fake = make_fake(issue_json("OPS-1", labels=[OTHER_LABEL]))
    service = make_service(session, fake)

    service.set_priority("OPS-1", False, OPEN_FILTERS)

    assert labels_of(session, OPEN_ONLY_FRAGMENT, "OPS-1") == [OTHER_LABEL]


def test_every_snapshot_with_the_key_is_patched_and_the_others_stay_byte_identical(
    session: Session,
):
    fake = make_fake()
    fake.search_by_jql = {OTHER_FRAGMENT: issues_body(issue_json("OPS-9"))}
    service = make_service(session, fake)
    view_of(service, OPEN_FILTERS)
    view_of(service, CLOSED_FILTERS)
    view_of(service, OTHER_CLOSED_FILTERS)
    before = cache_state(session)

    service.set_priority("OPS-1", True, OPEN_FILTERS)

    after = cache_state(session)
    open_key = next(jql for jql in after if OPEN_ONLY_FRAGMENT in jql)
    month_key = next(jql for jql in after if RANGE_FRAGMENT in jql)
    year_key = next(jql for jql in after if OTHER_FRAGMENT in jql)
    assert labels_of(session, OPEN_ONLY_FRAGMENT, "OPS-1") == [LABEL]
    assert labels_of(session, RANGE_FRAGMENT, "OPS-1") == [LABEL]
    assert after[year_key] == before[year_key]
    assert after[open_key][1] == before[open_key][1]
    assert after[month_key][1] == before[month_key][1]


def test_the_stats_summary_shares_the_open_snapshot_and_counts_the_ticket_without_searching(
    session: Session,
):
    fake = FakeJira()
    fake.search_by_jql = {
        TICKETS_OPEN_FRAGMENT: issues_body(issue_json("OPS-3")),
        TICKETS_RESOLVED_FRAGMENT: issues_body(),
    }
    service = make_service(session, fake)
    first = service.get_summary_issues(DATE_FROM, DATE_TO)
    searches = len(fake.requests)
    open_key = next(jql for jql in fake.jqls() if OPEN_ONLY_FRAGMENT in jql)
    before = cache_state(session)[open_key]

    outcome = service.set_priority("OPS-3", True, OPEN_FILTERS)
    summary = service.get_summary_issues(DATE_FROM, DATE_TO)

    team = build_team_summary(summary, DATE_FROM, DATE_TO, TODAY, {}, priority_label=LABEL)
    assert first.tickets_open.issues[0].labels == ()
    assert outcome.ok is True
    assert team.prioritized_count == 1
    assert len(fake.requests) == searches
    assert cache_state(session)[open_key][1] == before[1]


def stored_issue(issue_key: str) -> dict[str, Any]:
    return {
        "issue_key": issue_key,
        "summary": "Stored",
        "status": "Open",
        "assignee_account_id": None,
        "assignee_name": None,
        "priority": None,
        "created": None,
        "updated": None,
        "resolved": None,
        "labels": [],
    }


def insert_snapshot(
    session: Session, name: str, issues_json: str | None, *, success: bool = True
) -> str:
    key = cache_key(name)
    session.add(
        JiraSnapshot(
            cache_key=key,
            filter_label=name,
            final_jql=name,
            fetched_at=NOW,
            used_at=NOW,
            success=success,
            error=None if success else "boom",
            issues_json=issues_json,
        )
    )
    session.commit()
    return key


@pytest.mark.parametrize(
    ("success", "version", "raw"),
    [
        pytest.param(False, incidents.PAYLOAD_VERSION, None, id="failed-snapshot"),
        pytest.param(True, OLD_VERSION, None, id="other-version"),
        pytest.param(True, incidents.PAYLOAD_VERSION, "not json", id="corrupt-payload"),
    ],
)
def test_snapshots_that_are_not_current_successes_are_left_untouched(
    session: Session, success: bool, version: int, raw: str | None
):
    service = make_service(session, make_fake())
    view_of(service, OPEN_FILTERS)
    issues_json = raw or json.dumps(
        {
            "version": version,
            "viewer_account_id": None,
            "truncated": False,
            "issues": [stored_issue("OPS-1")],
        }
    )
    key = insert_snapshot(session, "other jql", issues_json, success=success)

    service.set_priority("OPS-1", True, OPEN_FILTERS)

    row = snapshots(session)["other jql"]
    assert row.cache_key == key
    assert row.issues_json == issues_json
    assert row.fetched_at == NOW


def test_a_current_snapshot_inserted_by_hand_is_patched(session: Session):
    service = make_service(session, make_fake())
    view_of(service, OPEN_FILTERS)
    issues_json = json.dumps(
        {
            "version": incidents.PAYLOAD_VERSION,
            "viewer_account_id": None,
            "truncated": False,
            "issues": [stored_issue("OPS-1")],
        }
    )
    insert_snapshot(session, "other jql", issues_json)

    service.set_priority("OPS-1", True, OPEN_FILTERS)

    assert labels_of(session, "other jql", "OPS-1") == [LABEL]


def test_a_current_snapshot_without_the_key_is_not_rewritten(session: Session):
    service = make_service(session, make_fake())
    view_of(service, OPEN_FILTERS)
    issues_json = json.dumps(
        {
            "version": incidents.PAYLOAD_VERSION,
            "viewer_account_id": None,
            "truncated": False,
            "issues": [stored_issue("OPS-9")],
        },
        indent=2,
    )
    insert_snapshot(session, "other jql", issues_json)

    service.set_priority("OPS-1", True, OPEN_FILTERS)

    assert snapshots(session)["other jql"].issues_json == issues_json


def test_without_jira_nothing_is_called_and_the_outcome_is_not_configured(session: Session):
    service = make_service(session, None, settings=jira_settings(configured=False))

    outcome = service.set_priority("OPS-1", True, OPEN_FILTERS)

    assert outcome.error_kind == NOT_CONFIGURED
    assert outcome.ok is False


def test_without_the_priority_label_nothing_is_called(session: Session):
    fake = make_fake()
    service = make_service(session, fake, settings=jira_settings(JIRA_CACHE_TTL_MIN=TTL_MIN))

    outcome = service.set_priority("OPS-1", True, OPEN_FILTERS)

    assert outcome.error_kind == NOT_CONFIGURED
    assert fake.requests == []
    assert fake.myself_requests == []
    assert fake.label_requests == []


@pytest.mark.parametrize(
    "issue_key",
    [
        pytest.param("OPS-99", id="not-in-the-view"),
        pytest.param("ops-1; DROP", id="invalid-key"),
    ],
)
def test_a_key_outside_the_view_is_not_written(session: Session, issue_key: str):
    fake = make_fake()
    service = make_service(session, fake)

    outcome = service.set_priority(issue_key, True, OPEN_FILTERS)

    assert outcome.error_kind == NOT_IN_VIEW
    assert fake.label_requests == []


def test_a_dismissed_ticket_is_not_in_the_view_and_is_not_written(session: Session):
    fake = make_fake(issue_json("OPS-1", status="Desestimado"))
    service = make_service(session, fake)

    outcome = service.set_priority("OPS-1", True, OPEN_FILTERS)

    assert outcome.error_kind == NOT_IN_VIEW
    assert fake.label_requests == []


def test_membership_is_checked_in_the_view_of_the_sent_filter(session: Session):
    fake = make_fake()
    fake.search_by_jql = {OTHER_FRAGMENT: issues_body(issue_json("OPS-9"))}
    service = make_service(session, fake)

    outcome = service.set_priority("OPS-1", True, OTHER_CLOSED_FILTERS)

    assert outcome.error_kind == NOT_IN_VIEW
    assert fake.label_requests == []


def test_when_the_view_cannot_be_loaded_nothing_is_written(session: Session):
    fake = make_fake()
    fake.search_status = 500
    service = make_service(session, fake)

    outcome = service.set_priority("OPS-1", True, OPEN_FILTERS)

    assert outcome.error_kind == VIEW_ERROR
    assert outcome.view_error_kind == incidents.IncidentErrorKind.UNAVAILABLE
    assert outcome.view_error_message is not None
    assert fake.label_requests == []


def test_a_stale_view_still_allows_the_write(session: Session):
    fake = make_fake()
    clock = Clock()
    service = make_service(session, fake, clock)
    view_of(service, OPEN_FILTERS)
    clock.now += dt.timedelta(minutes=TTL_MIN + 1)
    fake.search_status = 500

    outcome = service.set_priority("OPS-1", True, OPEN_FILTERS)

    assert outcome.ok is True
    assert len(fake.label_requests) == 1


@pytest.mark.parametrize(
    ("status", "kind"),
    [
        pytest.param(403, FORBIDDEN, id="forbidden"),
        pytest.param(401, AUTH, id="auth"),
        pytest.param(404, NOT_FOUND, id="not-found"),
        pytest.param(500, UNAVAILABLE, id="server-error"),
    ],
)
def test_a_jira_failure_returns_its_kind_and_leaves_the_cache_untouched(
    session: Session, status: int, kind: str
):
    fake = make_fake()
    service = make_service(session, fake)
    view_of(service, OPEN_FILTERS)
    before = cache_state(session)
    fake.label_status = status

    outcome = service.set_priority("OPS-1", True, OPEN_FILTERS)

    assert outcome.error_kind == kind
    assert outcome.error_message is None
    assert outcome.ok is False
    assert cache_state(session) == before


def test_a_rejected_update_returns_rejected_with_the_jira_details(session: Session):
    fake = make_fake()
    service = make_service(session, fake)
    view_of(service, OPEN_FILTERS)
    before = cache_state(session)
    fake.label_status = 400
    fake.label_body = {"errorMessages": [JIRA_DETAILS]}

    outcome = service.set_priority("OPS-1", True, OPEN_FILTERS)

    assert outcome.error_kind == REJECTED
    assert outcome.error_message == JIRA_DETAILS
    assert cache_state(session) == before


def test_a_network_failure_returns_unavailable_and_leaves_the_cache_untouched(session: Session):
    fake = make_fake()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "PUT":
            raise httpx.ConnectError("down", request=request)
        return fake(request)

    service = make_service(session, fake, transport=httpx.MockTransport(handler))
    view_of(service, OPEN_FILTERS)
    before = cache_state(session)

    outcome = service.set_priority("OPS-1", True, OPEN_FILTERS)

    assert outcome.error_kind == UNAVAILABLE
    assert cache_state(session) == before


def put_bodies(fake: FakeJira) -> list[dict[str, Any]]:
    return [json.loads(request.content) for request in fake.label_requests]


def test_unmarking_removes_in_jira_the_variant_the_ticket_has(session: Session):
    fake = make_fake(issue_json("OPS-1", labels=["llt_priorizado", OTHER_LABEL]))
    service = make_service(session, fake)

    outcome = service.set_priority("OPS-1", False, OPEN_FILTERS)

    assert outcome.ok is True
    assert put_bodies(fake) == [{"update": {"labels": [{"remove": "llt_priorizado"}]}}]
    assert labels_of(session, OPEN_ONLY_FRAGMENT, "OPS-1") == [OTHER_LABEL]


def test_unmarking_removes_in_jira_every_variant_in_the_order_of_the_ticket(session: Session):
    fake = make_fake(issue_json("OPS-1", labels=["llt_priorizado", OTHER_LABEL, LABEL.upper()]))
    service = make_service(session, fake)

    service.set_priority("OPS-1", False, OPEN_FILTERS)

    assert put_bodies(fake) == [
        {"update": {"labels": [{"remove": "llt_priorizado"}]}},
        {"update": {"labels": [{"remove": LABEL.upper()}]}},
    ]
    assert labels_of(session, OPEN_ONLY_FRAGMENT, "OPS-1") == [OTHER_LABEL]


def test_unmarking_sends_each_repeated_variant_once(session: Session):
    fake = make_fake(issue_json("OPS-1", labels=[LABEL, LABEL]))
    service = make_service(session, fake)

    service.set_priority("OPS-1", False, OPEN_FILTERS)

    assert put_bodies(fake) == [{"update": {"labels": [{"remove": LABEL}]}}]


def test_unmarking_a_ticket_without_the_label_still_removes_the_configured_one(session: Session):
    fake = make_fake(issue_json("OPS-1", labels=[OTHER_LABEL]))
    service = make_service(session, fake)

    service.set_priority("OPS-1", False, OPEN_FILTERS)

    assert put_bodies(fake) == [{"update": {"labels": [{"remove": LABEL}]}}]


def test_unmarking_skips_a_variant_that_cannot_exist_in_jira_and_keeps_the_cache_coherent(
    session: Session,
):
    fake = make_fake(issue_json("OPS-1", labels=[f" {LABEL.upper()} ", OTHER_LABEL]))
    service = make_service(session, fake)

    service.set_priority("OPS-1", False, OPEN_FILTERS)

    assert put_bodies(fake) == [{"update": {"labels": [{"remove": LABEL}]}}]
    assert labels_of(session, OPEN_ONLY_FRAGMENT, "OPS-1") == [OTHER_LABEL]


def test_a_failure_removing_the_second_variant_returns_its_kind_and_leaves_the_cache(
    session: Session,
):
    fake = make_fake(issue_json("OPS-1", labels=["llt_priorizado", LABEL]))
    service = make_service(session, fake)
    view_of(service, OPEN_FILTERS)
    before = cache_state(session)
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "PUT":
            seen.append(request.content.decode())
            return httpx.Response(200 if len(seen) == 1 else 403)
        return fake(request)

    failing = make_service(session, fake, transport=httpx.MockTransport(handler))

    outcome = failing.set_priority("OPS-1", False, OPEN_FILTERS)

    assert outcome.error_kind == FORBIDDEN
    assert len(seen) == 2
    assert cache_state(session) == before


def test_without_jira_but_with_the_label_nothing_is_called(session: Session):
    settings = jira_settings(configured=False, JIRA_PRIORITY_LABEL=LABEL)
    service = make_service(session, None, settings=settings)

    outcome = service.set_priority("OPS-1", True, OPEN_FILTERS)

    assert outcome.error_kind == NOT_CONFIGURED


def test_without_the_base_jql_the_outcome_is_not_configured_and_nothing_is_called(
    session: Session,
):
    fake = make_fake()
    settings = jira_settings(JIRA_PRIORITY_LABEL=LABEL)
    service = make_service(session, fake, settings=settings)
    object.__setattr__(service._settings, "jira_jql", None)

    outcome = service.set_priority("OPS-1", True, OPEN_FILTERS)

    assert outcome.error_kind == NOT_CONFIGURED
    assert fake.label_requests == []
    assert fake.requests == []


def break_snapshot_updates(session: Session) -> None:
    """Make every ``UPDATE`` of the snapshot table fail like a locked database would."""

    def refuse(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("UPDATE JIRA_SNAPSHOT"):
            raise OperationalError(statement, parameters, Exception("database is locked"))

    event.listen(session.get_bind(), "before_cursor_execute", refuse)


def test_a_database_failure_after_jira_accepted_is_reported_as_a_stale_cache(session: Session):
    fake = make_fake()
    service = make_service(session, fake)
    view_of(service, OPEN_FILTERS)
    before = cache_state(session)
    break_snapshot_updates(session)

    outcome = service.set_priority("OPS-1", True, OPEN_FILTERS)

    assert len(fake.label_requests) == 1
    assert outcome.ok is True
    assert outcome.cache_updated is False
    assert cache_state(session) == before


def test_the_session_stays_usable_after_a_failed_patch(session: Session):
    fake = make_fake()
    service = make_service(session, fake)
    view_of(service, OPEN_FILTERS)
    break_snapshot_updates(session)
    service.set_priority("OPS-1", True, OPEN_FILTERS)

    view = view_of(service, OPEN_FILTERS)

    assert view.status == "ok"


def test_a_successful_patch_reports_the_cache_as_updated(session: Session):
    fake = make_fake()
    service = make_service(session, fake)

    outcome = service.set_priority("OPS-1", True, OPEN_FILTERS)

    assert outcome.cache_updated is True
