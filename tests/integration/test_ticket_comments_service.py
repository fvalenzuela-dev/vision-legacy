"""Integration tests of reading and writing ticket comments on a temporary SQLite and FakeJira."""

import datetime as dt
import json
from typing import Any

import httpx
import pytest
from sqlalchemy import event, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from jira_fakes import (
    ANA_ACCOUNT,
    LEAD_ACCOUNT,
    NOW,
    ZOE_ACCOUNT,
    FakeJira,
    comment_json,
    issue_json,
    jira_settings,
)
from person_sql import set_account
from radar_equipo.config import Settings
from radar_equipo.domain import catalog
from radar_equipo.jira import incidents, ticket_comments
from radar_equipo.jira.client import JiraClient
from radar_equipo.jira.comment_text import CommentMention
from radar_equipo.jira.incidents import IncidentService, IncidentsView
from radar_equipo.jira.jql import IssueFilters, cache_key
from radar_equipo.models import JiraSnapshot

TTL_MIN = 5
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


KEY = "OPS-1"
COMMENT_PATH = "/rest/api/3/issue/OPS-1/comment"
OLD_VERSION = 6
JIRA_DETAILS = "Comment is not valid"
NEW_COMMENT_DATE = "2026-12-02T10:15:00.000+0000"
OLD_COMMENT_DATE = "2026-11-30T10:00:00.000+0000"
TEXT = "hola equipo"
REPORTER_ACCOUNT = "acc-vicente"
REPORTER = {
    "accountId": REPORTER_ACCOUNT,
    "displayName": "Vicente Rojas",
    "accountType": "atlassian",
}
STALE_VERSION = 7
CONTROL_TEXT = "hola\x00"


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> dt.datetime:
        return self.now


def old_comment() -> dict[str, Any]:
    return {
        "comments": [
            {
                "author": {
                    "accountId": ANA_ACCOUNT,
                    "displayName": "Ana",
                    "accountType": "atlassian",
                },
                "created": OLD_COMMENT_DATE,
            }
        ],
        "total": 1,
    }


def make_fake(*issues: dict[str, Any]) -> FakeJira:
    fake = FakeJira()
    fake.search_body = {
        "issues": list(issues or (issue_json(KEY, comment=old_comment()), issue_json("OPS-2")))
    }
    fake.comment_post_body = comment_json("77", TEXT, created=NEW_COMMENT_DATE)
    return fake


def make_service(
    session: Session,
    fake: FakeJira | None,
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
    return IncidentService(session, settings, client, Clock())


def add_people(session: Session) -> tuple[int, int]:
    """Create Ana and Zoe with their Jira accounts and return their ids."""
    ana = catalog.create_person(session, "Ana")
    zoe = catalog.create_person(session, "Zoe")
    set_account(session, ana.id, ANA_ACCOUNT)
    set_account(session, zoe.id, ZOE_ACCOUNT)
    return ana.id, zoe.id


def snapshots(session: Session) -> dict[str, JiraSnapshot]:
    session.expire_all()
    return {row.final_jql: row for row in session.scalars(select(JiraSnapshot))}


def cache_state(session: Session) -> dict[str, tuple[str | None, dt.datetime]]:
    return {key: (row.issues_json, row.fetched_at) for key, row in snapshots(session).items()}


def stored_issue(session: Session, jql_fragment: str, issue_key: str) -> dict[str, Any]:
    for final_jql, row in snapshots(session).items():
        if jql_fragment in final_jql:
            assert row.issues_json is not None
            for issue in json.loads(row.issues_json)["issues"]:
                if issue["issue_key"] == issue_key:
                    return issue
    raise AssertionError((jql_fragment, issue_key))


def post_body(fake: FakeJira) -> dict[str, Any]:
    return json.loads(fake.comment_requests[0].content)


def mention_ids(fake: FakeJira) -> list[str]:
    nodes = post_body(fake)["body"]["content"][0]["content"]
    return [node["attrs"]["id"] for node in nodes if node["type"] == "mention"]


def insert_snapshot(
    session: Session, name: str, issues_json: str | None, *, success: bool = True
) -> None:
    session.add(
        JiraSnapshot(
            cache_key=cache_key(name),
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


def raw_issue_payload(version: int) -> str:
    return json.dumps(
        {
            "version": version,
            "viewer_account_id": LEAD_ACCOUNT,
            "truncated": False,
            "issues": [
                {
                    "issue_key": KEY,
                    "summary": "Stored",
                    "status": "Open",
                    "assignee_account_id": None,
                    "assignee_name": None,
                    "priority": None,
                    "created": None,
                    "updated": None,
                    "resolved": None,
                    "comments_incomplete": True,
                }
            ],
        }
    )


def break_snapshot_updates(session: Session) -> None:
    def refuse(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("UPDATE JIRA_SNAPSHOT"):
            raise OperationalError(statement, parameters, Exception("database is locked"))

    event.listen(session.get_bind(), "before_cursor_execute", refuse)


# ---- mention options -------------------------------------------------------------------------


def test_the_mention_options_are_the_active_people_with_an_account(session: Session):
    ana_id, zoe_id = add_people(session)
    catalog.create_person(session, "Sin cuenta")
    inactive = catalog.create_person(session, "Baja")
    set_account(session, inactive.id, "acc-baja")
    catalog.deactivate_person(session, inactive.id)
    service = make_service(session, make_fake())

    options = service.comment_mention_options()

    assert options == ticket_comments.MentionChoices(
        people=(
            ticket_comments.MentionOption(person_id=ana_id, name="Ana"),
            ticket_comments.MentionOption(person_id=zoe_id, name="Zoe"),
        ),
        reporter=None,
    )


def view_ticket(service: IncidentService, issue_key: str = KEY) -> incidents.IncidentTicket:
    ticket = incidents.find_in_view(view_of(service, OPEN_FILTERS), issue_key)
    assert ticket is not None
    return ticket


def test_the_mention_choices_add_the_reporter_of_the_ticket_outside_the_catalog(session: Session):
    ana_id, zoe_id = add_people(session)
    service = make_service(session, make_fake(issue_json(KEY, reporter=REPORTER)))

    choices = service.comment_mention_options(view_ticket(service))

    assert [option.person_id for option in choices.people] == [ana_id, zoe_id]
    assert choices.reporter == CommentMention(REPORTER_ACCOUNT, "Vicente Rojas")


def test_the_mention_choices_without_a_ticket_have_no_reporter(session: Session):
    add_people(session)
    service = make_service(session, make_fake(issue_json(KEY, reporter=REPORTER)))

    assert service.comment_mention_options(None).reporter is None
    assert service.comment_mention_options().reporter is None


# ---- reading ---------------------------------------------------------------------------------


def test_reading_without_jira_reports_not_configured(session: Session):
    service = make_service(session, None, settings=jira_settings(configured=False))

    result = service.get_ticket_comments(KEY, OPEN_FILTERS)

    assert result.error_kind == ticket_comments.CommentsErrorKind.NOT_CONFIGURED
    assert result.ticket is None
    assert result.comments == ()


def test_a_view_that_cannot_be_loaded_is_reported_without_reading_comments(session: Session):
    fake = make_fake()
    fake.search_status = 500
    service = make_service(session, fake)

    result = service.get_ticket_comments(KEY, OPEN_FILTERS)

    assert result.error_kind == ticket_comments.CommentsErrorKind.VIEW_ERROR
    assert result.view_error_kind == incidents.IncidentErrorKind.UNAVAILABLE
    assert result.view_error_message is not None
    assert fake.comment_list_requests == []


@pytest.mark.parametrize(
    "issue_key",
    [pytest.param("OPS-9", id="other-ticket"), pytest.param("OPS-3", id="dismissed")],
)
def test_a_ticket_outside_the_view_is_reported_without_reading_comments(
    session: Session, issue_key: str
):
    fake = make_fake(issue_json("OPS-1"), issue_json("OPS-3", status="Desestimado"))
    service = make_service(session, fake)

    result = service.get_ticket_comments(issue_key, OPEN_FILTERS)

    assert result.error_kind == ticket_comments.CommentsErrorKind.NOT_IN_VIEW
    assert result.ticket is None
    assert fake.comment_list_requests == []


def test_membership_is_checked_in_the_view_of_the_sent_filter_when_reading(session: Session):
    fake = make_fake()
    fake.search_by_jql = {OTHER_FRAGMENT: {"issues": [issue_json("OPS-9")]}}
    service = make_service(session, fake)

    result = service.get_ticket_comments(KEY, OTHER_CLOSED_FILTERS)

    assert result.error_kind == ticket_comments.CommentsErrorKind.NOT_IN_VIEW
    assert fake.comment_list_requests == []


def test_a_ticket_of_the_view_is_read_with_a_single_comments_request(session: Session):
    fake = make_fake()
    fake.comments_body = {
        "comments": [
            comment_json("12", "nuevo", created=NEW_COMMENT_DATE),
            comment_json("11", "bot", account_type="app", name="Bot"),
            comment_json("10", "antiguo", created=OLD_COMMENT_DATE),
        ],
        "total": 3,
    }
    service = make_service(session, fake)

    result = service.get_ticket_comments(KEY, OPEN_FILTERS)

    assert result.ok is True
    assert result.error_kind is None
    assert result.ticket is not None
    assert result.ticket.issue_key == KEY
    assert [item.comment_id for item in result.comments] == ["12", "11", "10"]
    assert [item.text for item in result.comments] == ["nuevo", "bot", "antiguo"]
    assert result.comments[1].author_is_app is True
    assert result.total == 3
    assert result.has_more is False
    assert len(fake.comment_list_requests) == 1
    assert fake.comment_list_requests[0].url.path == COMMENT_PATH


def test_more_comments_than_received_are_flagged(session: Session):
    fake = make_fake()
    fake.comments_body = {"comments": [comment_json("12", "nuevo")], "total": 25}
    service = make_service(session, fake)

    result = service.get_ticket_comments(KEY, OPEN_FILTERS)

    assert result.total == 25
    assert result.has_more is True


def test_reading_comments_never_searches_again_or_changes_the_cache(session: Session):
    fake = make_fake()
    service = make_service(session, fake)
    view_of(service, OPEN_FILTERS)
    before = cache_state(session)
    searches = len(fake.requests)

    service.get_ticket_comments(KEY, OPEN_FILTERS)

    assert len(fake.requests) == searches
    assert cache_state(session) == before


@pytest.mark.parametrize(
    ("status", "body", "kind"),
    [
        pytest.param(403, {}, incidents.IncidentErrorKind.AUTH, id="forbidden"),
        pytest.param(401, {}, incidents.IncidentErrorKind.AUTH, id="auth"),
        pytest.param(500, {}, incidents.IncidentErrorKind.UNAVAILABLE, id="unavailable"),
        pytest.param(404, {}, incidents.IncidentErrorKind.UNAVAILABLE, id="not-found"),
        pytest.param(
            400, {"errorMessages": [JIRA_DETAILS]}, incidents.IncidentErrorKind.QUERY, id="query"
        ),
    ],
)
def test_a_failed_comments_read_is_a_read_error_with_its_kind(
    session: Session, status: int, body: dict[str, Any], kind: incidents.IncidentErrorKind
):
    fake = make_fake()
    fake.comments_status = status
    fake.comments_body = body
    service = make_service(session, fake)

    result = service.get_ticket_comments(KEY, OPEN_FILTERS)

    assert result.error_kind == ticket_comments.CommentsErrorKind.READ_ERROR
    assert result.read_error_kind == kind
    assert result.error_message is not None
    assert result.ticket is not None
    assert result.comments == ()
    assert result.ok is False


def test_a_rejected_read_keeps_only_the_details_of_jira(session: Session):
    fake = make_fake()
    fake.comments_status = 400
    fake.comments_body = {"errorMessages": [JIRA_DETAILS]}
    service = make_service(session, fake)

    result = service.get_ticket_comments(KEY, OPEN_FILTERS)

    assert result.error_message == JIRA_DETAILS


# ---- writing: validation before any request --------------------------------------------------


@pytest.mark.parametrize("raw_id", ["x", "99", "-1", ""])
def test_an_invalid_mention_stops_before_any_request(session: Session, raw_id: str):
    add_people(session)
    fake = make_fake()
    service = make_service(session, fake)

    with pytest.raises(ticket_comments.InvalidMentionError):
        service.add_ticket_comment(KEY, TEXT, [raw_id], OPEN_FILTERS)

    assert fake.requests == []
    assert fake.myself_requests == []
    assert fake.comment_requests == []


def test_an_inactive_or_accountless_person_cannot_be_mentioned(session: Session):
    inactive = catalog.create_person(session, "Baja")
    set_account(session, inactive.id, "acc-baja")
    catalog.deactivate_person(session, inactive.id)
    accountless = catalog.create_person(session, "Sin cuenta")
    fake = make_fake()
    service = make_service(session, fake)

    for person_id in (inactive.id, accountless.id):
        with pytest.raises(ticket_comments.InvalidMentionError):
            service.add_ticket_comment(KEY, TEXT, [str(person_id)], OPEN_FILTERS)

    assert fake.requests == []
    assert fake.comment_requests == []


def test_the_mentions_are_checked_before_jira_is_known_to_be_configured(session: Session):
    service = make_service(session, None, settings=jira_settings(configured=False))

    with pytest.raises(ticket_comments.InvalidMentionError):
        service.add_ticket_comment(KEY, TEXT, ["99"], OPEN_FILTERS)


def test_writing_without_jira_reports_not_configured(session: Session):
    service = make_service(session, None, settings=jira_settings(configured=False))

    outcome = service.add_ticket_comment(KEY, TEXT, [], OPEN_FILTERS)

    assert outcome.error_kind == ticket_comments.CommentErrorKind.NOT_CONFIGURED
    assert outcome.ok is False


def test_a_view_that_cannot_be_loaded_is_reported_without_writing(session: Session):
    fake = make_fake()
    fake.search_status = 500
    service = make_service(session, fake)

    outcome = service.add_ticket_comment(KEY, TEXT, [], OPEN_FILTERS)

    assert outcome.error_kind == ticket_comments.CommentErrorKind.VIEW_ERROR
    assert outcome.view_error_kind == incidents.IncidentErrorKind.UNAVAILABLE
    assert outcome.view_error_message is not None
    assert fake.comment_requests == []


@pytest.mark.parametrize(
    "issue_key",
    [pytest.param("OPS-9", id="other-ticket"), pytest.param("OPS-3", id="dismissed")],
)
def test_a_ticket_outside_the_view_is_never_written(session: Session, issue_key: str):
    fake = make_fake(issue_json("OPS-1"), issue_json("OPS-3", status="Desestimado"))
    service = make_service(session, fake)

    outcome = service.add_ticket_comment(issue_key, TEXT, [], OPEN_FILTERS)

    assert outcome.error_kind == ticket_comments.CommentErrorKind.NOT_IN_VIEW
    assert fake.comment_requests == []


def test_membership_is_checked_in_the_view_of_the_sent_filter_when_writing(session: Session):
    fake = make_fake()
    fake.search_by_jql = {OTHER_FRAGMENT: {"issues": [issue_json("OPS-9")]}}
    service = make_service(session, fake)

    outcome = service.add_ticket_comment(KEY, TEXT, [], OTHER_CLOSED_FILTERS)

    assert outcome.error_kind == ticket_comments.CommentErrorKind.NOT_IN_VIEW
    assert fake.comment_requests == []


def test_a_text_the_client_rejects_is_not_sent(session: Session):
    fake = make_fake()
    service = make_service(session, fake)

    with pytest.raises(ValueError):
        service.add_ticket_comment(KEY, CONTROL_TEXT, [], OPEN_FILTERS)

    assert fake.comment_requests == []


# ---- writing: the reporter ---------------------------------------------------------------------


def test_the_reporter_marker_mentions_the_reporter_read_from_the_view(session: Session):
    fake = make_fake(issue_json(KEY, reporter=REPORTER))
    service = make_service(session, fake)

    outcome = service.add_ticket_comment(
        KEY, TEXT, [ticket_comments.REPORTER_MENTION_VALUE], OPEN_FILTERS
    )

    assert outcome.ok is True
    assert len(fake.comment_requests) == 1
    assert mention_ids(fake) == [REPORTER_ACCOUNT]
    nodes = post_body(fake)["body"]["content"][0]["content"]
    assert [n["attrs"]["text"] for n in nodes if n["type"] == "mention"] == ["@Vicente Rojas"]


def test_a_person_and_the_reporter_are_mentioned_with_the_person_first(session: Session):
    ana_id, _ = add_people(session)
    fake = make_fake(issue_json(KEY, reporter=REPORTER))
    service = make_service(session, fake)

    service.add_ticket_comment(KEY, TEXT, ["reporter", str(ana_id)], OPEN_FILTERS)

    assert mention_ids(fake) == [ANA_ACCOUNT, REPORTER_ACCOUNT]


@pytest.mark.parametrize(
    "reporter",
    [
        pytest.param(None, id="no-reporter"),
        pytest.param({**REPORTER, "accountType": "app"}, id="app"),
        pytest.param({**REPORTER, "accountId": "bad id/1"}, id="invalid-account-id"),
    ],
)
def test_the_reporter_marker_without_a_mentionable_reporter_is_invalid_and_writes_nothing(
    session: Session, reporter: dict[str, Any] | None
):
    fake = make_fake(issue_json(KEY, reporter=reporter))
    service = make_service(session, fake)

    with pytest.raises(ticket_comments.InvalidMentionError):
        service.add_ticket_comment(KEY, TEXT, ["reporter"], OPEN_FILTERS)

    assert fake.comment_requests == []


def test_the_reporter_marker_with_a_stale_v7_snapshot_is_invalid_and_writes_nothing(
    session: Session,
):
    fake = make_fake(issue_json(KEY, reporter=REPORTER))
    service = make_service(session, fake)
    view_of(service, OPEN_FILTERS)
    for row in snapshots(session).values():
        payload = json.loads(row.issues_json or "{}")
        payload["version"] = STALE_VERSION
        for issue in payload["issues"]:
            for field in ("reporter_account_id", "reporter_name", "reporter_account_type"):
                issue.pop(field, None)
        row.issues_json = json.dumps(payload)
    session.commit()
    fake.search_status = 500
    fake.requests.clear()

    with pytest.raises(ticket_comments.InvalidMentionError):
        service.add_ticket_comment(KEY, TEXT, ["reporter"], OPEN_FILTERS)

    assert fake.comment_requests == []


@pytest.mark.parametrize("raw", ["Reporter", " reporter", "reporter\x00"])
def test_a_marker_that_is_not_exact_stops_before_any_request(session: Session, raw: str):
    fake = make_fake(issue_json(KEY, reporter=REPORTER))
    service = make_service(session, fake)

    with pytest.raises(ticket_comments.InvalidMentionError):
        service.add_ticket_comment(KEY, TEXT, [raw], OPEN_FILTERS)

    assert fake.requests == []
    assert fake.myself_requests == []
    assert fake.comment_requests == []


def test_a_ticket_outside_the_view_wins_over_the_reporter_validation(session: Session):
    fake = make_fake(issue_json("OPS-1", reporter=None))
    service = make_service(session, fake)

    outcome = service.add_ticket_comment("OPS-9", TEXT, ["reporter"], OPEN_FILTERS)

    assert outcome.error_kind == ticket_comments.CommentErrorKind.NOT_IN_VIEW
    assert fake.comment_requests == []


def test_a_reporter_that_is_a_catalog_person_is_mentioned_once(session: Session):
    ana_id, _ = add_people(session)
    ana_reporter = {"accountId": ANA_ACCOUNT, "displayName": "Ana", "accountType": "atlassian"}
    fake = make_fake(issue_json(KEY, reporter=ana_reporter))
    service = make_service(session, fake)

    service.add_ticket_comment(KEY, TEXT, [str(ana_id), "reporter"], OPEN_FILTERS)

    assert mention_ids(fake) == [ANA_ACCOUNT]


# ---- writing: success ------------------------------------------------------------------------


def test_a_comment_is_sent_once_with_the_mentions_of_the_catalog_in_order(session: Session):
    ana_id, zoe_id = add_people(session)
    fake = make_fake()
    service = make_service(session, fake)

    outcome = service.add_ticket_comment(
        KEY, TEXT, [str(zoe_id), str(ana_id), str(zoe_id)], OPEN_FILTERS
    )

    assert outcome.ok is True
    assert outcome.cache_updated is True
    assert len(fake.comment_requests) == 1
    assert fake.comment_requests[0].method == "POST"
    assert fake.comment_requests[0].url.path == COMMENT_PATH
    assert mention_ids(fake) == [ZOE_ACCOUNT, ANA_ACCOUNT]
    assert LEAD_ACCOUNT not in fake.comment_requests[0].content.decode()


def test_the_mention_text_is_the_name_of_the_catalog(session: Session):
    ana_id, _ = add_people(session)
    fake = make_fake()
    service = make_service(session, fake)

    service.add_ticket_comment(KEY, TEXT, [str(ana_id)], OPEN_FILTERS)

    first = post_body(fake)["body"]["content"][0]["content"][0]
    assert first["attrs"] == {"id": ANA_ACCOUNT, "text": "@Ana"}


def test_a_comment_without_mentions_is_the_plain_text(session: Session):
    fake = make_fake()
    service = make_service(session, fake)

    service.add_ticket_comment(KEY, TEXT, [], OPEN_FILTERS)

    assert mention_ids(fake) == []
    assert TEXT in fake.comment_requests[0].content.decode()


def test_every_current_snapshot_with_the_ticket_gets_the_new_last_comment(session: Session):
    fake = make_fake()
    fake.search_by_jql = {
        OTHER_FRAGMENT: {"issues": [issue_json(KEY, comment=old_comment()), issue_json("OPS-5")]}
    }
    service = make_service(session, fake)
    view_of(service, OPEN_FILTERS)
    view_of(service, OTHER_CLOSED_FILTERS)
    insert_snapshot(session, "hand made", raw_issue_payload(incidents.PAYLOAD_VERSION))
    before = cache_state(session)
    searches = len(fake.requests)

    outcome = service.add_ticket_comment(KEY, TEXT, [], OPEN_FILTERS)

    assert outcome.cache_updated is True
    assert len(fake.requests) == searches
    after = cache_state(session)
    assert {jql: fetched for jql, (_, fetched) in after.items()} == {
        jql: fetched for jql, (_, fetched) in before.items()
    }
    for fragment in (OPEN_ONLY_FRAGMENT, OTHER_FRAGMENT, "hand made"):
        issue = stored_issue(session, fragment, KEY)
        assert issue["last_comment"] == {
            "author_account_id": LEAD_ACCOUNT,
            "author_name": "Lead",
            "created": NEW_COMMENT_DATE,
        }
        assert issue["comments_incomplete"] is False


def test_only_the_commented_ticket_changes_in_the_cache(session: Session):
    fake = make_fake()
    service = make_service(session, fake)
    view_of(service, OPEN_FILTERS)
    before = stored_issue(session, OPEN_ONLY_FRAGMENT, "OPS-2")

    service.add_ticket_comment(KEY, TEXT, [], OPEN_FILTERS)

    assert stored_issue(session, OPEN_ONLY_FRAGMENT, "OPS-2") == before
    patched = stored_issue(session, OPEN_ONLY_FRAGMENT, KEY)
    assert patched["summary"] == "Summary of OPS-1"
    assert patched["status"] == "Open"


def test_the_new_comment_is_not_unseen_when_the_view_is_built_again(session: Session):
    fake = make_fake()
    service = make_service(session, fake)
    first = view_of(service, OPEN_FILTERS)
    assert incidents.find_in_view(first, KEY).comment_unseen is True  # type: ignore[union-attr]

    service.add_ticket_comment(KEY, TEXT, [], OPEN_FILTERS)

    ticket = incidents.find_in_view(view_of(service, OPEN_FILTERS), KEY)
    assert ticket is not None
    assert ticket.comment_unseen is False
    assert ticket.last_comment is not None
    assert ticket.last_comment.author_name == "Lead"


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
    issues_json = raw or raw_issue_payload(version)
    insert_snapshot(session, "other jql", issues_json, success=success)

    service.add_ticket_comment(KEY, TEXT, [], OPEN_FILTERS)

    row = snapshots(session)["other jql"]
    assert row.issues_json == issues_json
    assert row.fetched_at == NOW


# ---- writing: failures -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "kind"),
    [
        pytest.param(403, "forbidden", id="forbidden"),
        pytest.param(401, "auth", id="auth"),
        pytest.param(404, "not_found", id="not-found"),
        pytest.param(500, "unavailable", id="unavailable"),
        pytest.param(429, "unavailable", id="rate-limited"),
    ],
)
def test_a_failed_write_is_classified_sent_once_and_leaves_the_cache_intact(
    session: Session, status: int, kind: str
):
    fake = make_fake()
    fake.comment_post_status = status
    fake.comment_post_body = {}
    service = make_service(session, fake)
    view_of(service, OPEN_FILTERS)
    before = cache_state(session)

    outcome = service.add_ticket_comment(KEY, TEXT, [], OPEN_FILTERS)

    assert outcome.error_kind == kind
    assert outcome.error_message is None
    assert outcome.ok is False
    assert len(fake.comment_requests) == 1
    assert cache_state(session) == before


def test_a_rejected_write_keeps_the_details_of_jira(session: Session):
    fake = make_fake()
    fake.comment_post_status = 400
    fake.comment_post_body = {"errorMessages": [JIRA_DETAILS]}
    service = make_service(session, fake)

    outcome = service.add_ticket_comment(KEY, TEXT, [], OPEN_FILTERS)

    assert outcome.error_kind == ticket_comments.CommentErrorKind.REJECTED
    assert outcome.error_message == JIRA_DETAILS
    assert len(fake.comment_requests) == 1


def test_a_network_failure_is_unavailable_with_a_single_request(session: Session):
    fake = make_fake()
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == COMMENT_PATH:
            seen.append(request)
            raise httpx.ConnectError("down", request=request)
        return fake(request)

    service = make_service(session, fake, transport=httpx.MockTransport(handler))
    view_of(service, OPEN_FILTERS)
    before = cache_state(session)

    outcome = service.add_ticket_comment(KEY, TEXT, [], OPEN_FILTERS)

    assert outcome.error_kind == ticket_comments.CommentErrorKind.UNAVAILABLE
    assert len(seen) == 1
    assert cache_state(session) == before


@pytest.mark.parametrize("body", [None, [], "text"], ids=["empty", "list", "string"])
def test_an_unreadable_response_is_ok_but_leaves_the_cache_untouched(session: Session, body: Any):
    fake = make_fake()
    fake.comment_post_body = body
    service = make_service(session, fake)
    view_of(service, OPEN_FILTERS)
    before = cache_state(session)

    outcome = service.add_ticket_comment(KEY, TEXT, [], OPEN_FILTERS)

    assert outcome.ok is True
    assert outcome.cache_updated is False
    assert len(fake.comment_requests) == 1
    assert cache_state(session) == before


def test_a_database_failure_after_jira_accepted_is_reported_as_a_stale_cache(session: Session):
    fake = make_fake()
    service = make_service(session, fake)
    view_of(service, OPEN_FILTERS)
    before = cache_state(session)
    break_snapshot_updates(session)

    outcome = service.add_ticket_comment(KEY, TEXT, [], OPEN_FILTERS)

    assert outcome.ok is True
    assert outcome.cache_updated is False
    assert len(fake.comment_requests) == 1
    assert cache_state(session) == before


def test_the_session_stays_usable_after_a_failed_patch(session: Session):
    fake = make_fake()
    service = make_service(session, fake)
    view_of(service, OPEN_FILTERS)
    break_snapshot_updates(session)
    service.add_ticket_comment(KEY, TEXT, [], OPEN_FILTERS)

    view = view_of(service, OPEN_FILTERS)

    assert view.status == "ok"


def test_the_mention_dataclass_of_the_client_is_what_the_resolver_builds(session: Session):
    ana_id, _ = add_people(session)
    people = catalog.list_people(session, active_only=True)

    assert ticket_comments.resolve_mentions(people, [str(ana_id)]) == (
        CommentMention(ANA_ACCOUNT, "Ana"),
    )
