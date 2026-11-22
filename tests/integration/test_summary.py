import datetime as dt

import httpx
import pytest
from sqlalchemy.orm import Session

from area_sql import insert_area, set_record_area
from issue_sql import insert_record_issue
from jira_fakes import ANA_ACCOUNT, NOW, FakeJira, issue_json, jira_settings
from person_sql import set_account
from radar_equipo.config import Settings
from radar_equipo.domain import catalog, records, stats, summary
from radar_equipo.domain.periods import PeriodOrderError
from radar_equipo.jira.client import JiraClient
from radar_equipo.jira.incidents import IncidentService
from radar_equipo.jira.jql import JiraFilter

DATE_FROM = dt.date(2026, 11, 1)
DATE_TO = dt.date(2026, 11, 30)
LATER = NOW + dt.timedelta(minutes=10)
SERVICE_UNAVAILABLE = 503
UNAUTHORIZED = 401
NEW_TICKET_FIELDS = {"links", "last_comment", "comment_unseen", "linked_total", "linked_open"}


def make_service(
    session: Session, fake: FakeJira, now: dt.datetime = NOW, configured: bool = True
) -> IncidentService:
    settings: Settings = jira_settings(configured)
    client = (
        JiraClient(settings, transport=httpx.MockTransport(fake), sleep=lambda seconds: None)
        if configured
        else None
    )
    return IncidentService(session, settings, client, lambda: now)


def add_record(session: Session, person_ids: list[int], **overrides: object) -> records.Record:
    values: dict[str, object] = {
        "kind": "meeting",
        "date": dt.date(2026, 11, 10),
        "duration_min": 60,
        "person_ids": person_ids,
        "description": "Weekly sync",
    }
    values.update(overrides)
    return records.create_record(session, records.RecordInput.model_validate(values), lambda: NOW)


@pytest.fixture
def fake_jira() -> FakeJira:
    return FakeJira()


@pytest.fixture
def team(session: Session) -> dict[str, int]:
    ana = catalog.create_person(session, "Ana")
    set_account(session, ana.id, ANA_ACCOUNT)
    luis = catalog.create_person(session, "Luis")
    with_area = add_record(
        session,
        [ana.id, luis.id],
        requester="Gerencia",
        impact="High",
    )
    insert_record_issue(session, with_area.id, "PROJ-1", "blocked")
    set_record_area(session, with_area.id, insert_area(session, "Support"))
    add_record(session, [luis.id], kind="emergency", duration_min=30, description="Outage")
    return {"ana": ana.id, "luis": luis.id}


def build(
    session: Session,
    service: IncidentService,
    jira_filter: JiraFilter = JiraFilter.OPEN,
    now: dt.datetime = NOW,
) -> summary.PeriodSummary:
    return summary.build_period_summary(
        session, DATE_FROM, DATE_TO, jira_filter, service, lambda: now
    )


def test_summary_gathers_stats_records_tickets_and_meta(
    session: Session, team: dict[str, int], fake_jira: FakeJira
):
    result = build(session, make_service(session, fake_jira))

    assert result.stats == stats.compute_stats(session, DATE_FROM, DATE_TO)
    assert len(result.records) == 2
    assert result.jira is not None
    assert [ticket.issue_key for ticket in result.jira.tickets] == ["OPS-1", "OPS-2", "OPS-3"]
    assert result.meta.record_count == 2
    assert result.meta.ticket_count == 3
    assert result.meta.date_from == DATE_FROM
    assert result.meta.date_to == DATE_TO
    assert result.meta.jira_filter == JiraFilter.OPEN
    assert result.meta.jira_status == "ok"
    assert result.meta.stale is False
    assert result.meta.snapshot_fetched_at == NOW
    assert result.meta.generated_at == NOW


def test_summary_record_carries_every_field(
    session: Session, team: dict[str, int], fake_jira: FakeJira
):
    result = build(session, make_service(session, fake_jira))

    meeting = next(item for item in result.records if item.kind == "meeting")
    assert meeting.date == dt.date(2026, 11, 10)
    assert meeting.duration_min == 60
    assert meeting.people == ["Ana", "Luis"]
    assert meeting.requester == "Gerencia"
    assert meeting.impact == "High"
    assert meeting.description == "Weekly sync"
    assert "issues" not in meeting.model_dump()


def test_summary_ticket_carries_the_issue_fields(
    session: Session, team: dict[str, int], fake_jira: FakeJira
):
    result = build(session, make_service(session, fake_jira))

    assert result.jira is not None
    first = result.jira.tickets[0]
    assert first.summary == "Summary of OPS-1"
    assert first.status == "Open"
    assert first.priority == "High"
    assert first.assignee == "Ana"
    assert first.created == "2026-11-01T10:00:00.000-0300"
    assert result.jira.tickets[1].assignee is None


def test_summary_without_jira_has_null_jira_and_everything_else(
    session: Session, team: dict[str, int], fake_jira: FakeJira
):
    service = make_service(session, fake_jira, configured=False)

    result = build(session, service)

    assert result.jira is None
    assert result.meta.jira_status == "not_configured"
    assert result.meta.ticket_count is None
    assert result.meta.snapshot_fetched_at is None
    assert len(result.records) == 2
    assert result.stats.team.record_count == 2
    assert fake_jira.requests == []


def test_summary_with_jira_down_and_no_snapshot_has_null_jira_and_error_status(
    session: Session, team: dict[str, int], fake_jira: FakeJira
):
    fake_jira.search_status = UNAUTHORIZED
    fake_jira.search_body = {}

    result = build(session, make_service(session, fake_jira))

    assert result.jira is None
    assert result.meta.jira_status == "error"
    assert len(result.records) == 2


def test_summary_with_jira_down_serves_the_old_snapshot_as_stale(
    session: Session, team: dict[str, int], fake_jira: FakeJira
):
    build(session, make_service(session, fake_jira, now=NOW), now=NOW)
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    result = build(session, make_service(session, fake_jira, now=LATER), now=LATER)

    assert result.jira is not None
    assert len(result.jira.tickets) == 3
    assert result.meta.stale is True
    assert result.meta.jira_status == "ok"
    assert result.meta.snapshot_fetched_at == NOW


def test_summary_does_not_force_a_refresh(
    session: Session, team: dict[str, int], fake_jira: FakeJira
):
    service = make_service(session, fake_jira)

    build(session, service)
    build(session, service)

    assert len(fake_jira.jqls()) == 1


def test_summary_with_range_filter_uses_the_period_dates(
    session: Session, team: dict[str, int], fake_jira: FakeJira
):
    build(session, make_service(session, fake_jira), JiraFilter.RANGE)

    assert 'created >= "2026-11-01" AND created < "2026-12-01"' in fake_jira.jqls()[0]
    assert fake_jira.jqls()[0].count("2026-11-30") == 0


def test_summary_leaves_out_deleted_records(
    session: Session, team: dict[str, int], fake_jira: FakeJira
):
    extra = add_record(session, [team["ana"]], description="Gone")
    records.soft_delete_record(session, extra.id, lambda: NOW)

    result = build(session, make_service(session, fake_jira))

    assert "Gone" not in [item.description for item in result.records]
    assert result.meta.record_count == 2


def test_summary_leaves_out_records_outside_the_period(
    session: Session, team: dict[str, int], fake_jira: FakeJira
):
    add_record(session, [team["ana"]], date=dt.date(2026, 12, 1), description="Next month")

    result = build(session, make_service(session, fake_jira))

    assert "Next month" not in [item.description for item in result.records]


def test_summary_json_round_trips_through_the_model(
    session: Session, team: dict[str, int], fake_jira: FakeJira
):
    result = build(session, make_service(session, fake_jira))

    again = summary.PeriodSummary.model_validate_json(result.model_dump_json())

    assert again == result


def test_summary_rejects_an_invalid_period(
    session: Session, team: dict[str, int], fake_jira: FakeJira
):
    with pytest.raises(PeriodOrderError):
        summary.build_period_summary(
            session, DATE_TO, DATE_FROM, JiraFilter.OPEN, make_service(session, fake_jira)
        )


def test_summary_record_has_no_area_field():
    assert "area" not in summary.SummaryRecord.model_fields


def test_summary_dump_has_no_areas_even_when_the_record_has_an_area_id(
    session: Session, team: dict[str, int], fake_jira: FakeJira
):
    result = build(session, make_service(session, fake_jira))

    dumped = result.model_dump()
    assert "areas" not in dumped["stats"]
    assert all("area" not in item for item in dumped["records"])
    assert dumped["stats"]["team"]["person_minutes"] == 150
    assert [item["name"] for item in dumped["stats"]["members"]] == ["Ana", "Luis"]
    assert dumped["stats"]["requesters"][0]["requester"] == "gerencia"
    assert len(dumped["stats"]["weekly"]) > 0


def test_summary_record_has_no_issues_field_nor_link_model():
    assert "issues" not in summary.SummaryRecord.model_fields
    assert not hasattr(summary, "SummaryIssueLink")


def test_summary_dump_has_no_issues_even_when_a_record_has_a_legacy_link(
    session: Session, team: dict[str, int], fake_jira: FakeJira
):
    result = build(session, make_service(session, fake_jira))

    dumped = result.model_dump()
    assert "issues" not in dumped["stats"]
    assert all("issues" not in item for item in dumped["records"])
    assert dumped["stats"]["team"]["person_minutes"] == 150
    assert [item["name"] for item in dumped["stats"]["members"]] == ["Ana", "Luis"]
    assert dumped["stats"]["requesters"][0]["requester"] == "gerencia"
    assert len(dumped["stats"]["weekly"]) > 0
    assert [ticket["issue_key"] for ticket in dumped["jira"]["tickets"]] == [
        "OPS-1",
        "OPS-2",
        "OPS-3",
    ]


def collect_keys(value: object) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {key for item in value.values() for key in collect_keys(item)}
    if isinstance(value, list | tuple):
        return {key for item in value for key in collect_keys(item)}
    return set()


def test_the_summary_does_not_expose_links_nor_comments_of_the_tickets(
    session: Session, team: dict[str, int], fake_jira: FakeJira
):
    link = {
        "type": {"name": "Blocks", "inward": "is blocked by", "outward": "blocks"},
        "outwardIssue": {
            "key": "OPS-9",
            "fields": {"summary": "Other", "status": {"name": "Open"}},
        },
    }
    comment = {
        "comments": [
            {"created": "2026-11-19T12:21:54.473-0300", "author": {"accountId": "acc-zoe"}}
        ],
        "total": 1,
        "startAt": 0,
    }
    fake_jira.search_body = {"issues": [issue_json("OPS-1", links=[link], comment=comment)]}

    result = build(session, make_service(session, fake_jira))

    assert result.jira is not None
    assert result.jira.tickets
    assert NEW_TICKET_FIELDS.isdisjoint(collect_keys(result.model_dump()))
