import datetime as dt
import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from person_sql import set_account
from radar_equipo.config import Settings
from radar_equipo.domain import catalog
from radar_equipo.domain.periods import InvalidPeriodError
from radar_equipo.jira import incidents
from radar_equipo.jira.client import JiraClient
from radar_equipo.jira.incidents import IncidentErrorKind, IncidentService, IncidentsStatus
from radar_equipo.jira.jql import JiraFilter
from radar_equipo.models import JiraSnapshot

BASE_URL = "https://acme.atlassian.net"
BASE_JQL = "project = OPS"
OTHER_BASE_JQL = "project = SUP"
NOW = dt.datetime(2026, 11, 20, 15, 0)
SANTIAGO_TIME_TEXT = "20-11-2026 12:00"
TTL_MIN = 5
MAX_KEYS = 20
SEARCH_PATH = "/rest/api/3/search/jql"
MYSELF_PATH = "/rest/api/3/myself"
LEAD_ACCOUNT = "acc-lead"
OPEN = JiraFilter.OPEN
WEEK = JiraFilter.WEEK
RANGE = JiraFilter.RANGE
FIRST_DAY = dt.date(2026, 1, 1)
OLD_PAYLOAD_AGE_MIN = 1

type Reply = httpx.Response | Exception


def link_json(
    issue_key: str,
    category: str = "indeterminate",
    type_name: str = "Relates",
    side: str = "outwardIssue",
    status_name: str = "Some state",
) -> dict[str, Any]:
    return {
        "type": {"name": type_name, "inward": "is blocked by", "outward": "blocks"},
        side: {
            "key": issue_key,
            "fields": {
                "summary": f"Summary of {issue_key}",
                "status": {"name": status_name, "statusCategory": {"key": category}},
            },
        },
    }


def issue_json(
    issue_key: str,
    account_id: str | None = "acc-1",
    name: str = "Ana",
    links: list[dict[str, Any]] | None = None,
    comment: dict[str, Any] | None = None,
    labels: list[str] | None = None,
    status: str = "Open",
    status_category: str | None = None,
    reporter: dict[str, Any] | None = None,
) -> dict[str, Any]:
    assignee = None if account_id is None else {"accountId": account_id, "displayName": name}
    fields: dict[str, Any] = {
        "summary": f"Summary of {issue_key}",
        "status": {"name": status},
        "assignee": assignee,
        "priority": {"name": "High"},
        "created": "2026-11-01T10:00:00.000-0300",
        "updated": "2026-11-02T10:00:00.000-0300",
        "resolutiondate": None,
    }
    if status_category is not None:
        fields["status"]["statusCategory"] = {"key": status_category}
    if links is not None:
        fields["issuelinks"] = links
    if comment is not None:
        fields["comment"] = comment
    if labels is not None:
        fields["labels"] = labels
    if reporter is not None:
        fields["reporter"] = reporter
    return {
        "key": issue_key,
        "fields": fields,
    }


def ok(*issues: dict[str, Any], token: str | None = None) -> httpx.Response:
    body: dict[str, Any] = {"issues": list(issues)}
    if token is not None:
        body["nextPageToken"] = token
    return httpx.Response(200, json=body)


class FakeClock:
    def __init__(self, now: dt.datetime = NOW) -> None:
        self.now = now

    def __call__(self) -> dt.datetime:
        return self.now

    def advance(self, minutes: float) -> None:
        self.now += dt.timedelta(minutes=minutes)


class FakeJira:
    """HTTP double of the search endpoint and ``GET /myself``: scripted replies or a callable.

    ``requests`` only holds the searches. ``myself_calls`` counts the ``/myself`` reads and
    ``calls`` keeps the order of both; ``myself_replies`` scripts the first ``/myself`` answers.
    """

    def __init__(self, replies: list[Reply] | Callable[[httpx.Request], Reply] | None = None):
        self.replies = replies if replies is not None else []
        self.requests: list[httpx.Request] = []
        self.myself_calls = 0
        self.myself_replies: list[Reply] = []
        self.calls: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if (request.method, request.url.path) == ("GET", MYSELF_PATH):
            self.myself_calls += 1
            self.calls.append("myself")
            if self.myself_replies:
                myself_reply = self.myself_replies.pop(0)
                if isinstance(myself_reply, Exception):
                    raise myself_reply
                return myself_reply
            return httpx.Response(200, json={"accountId": LEAD_ACCOUNT})
        assert (request.method, request.url.path) == ("POST", SEARCH_PATH)
        self.calls.append("search")
        self.requests.append(request)
        reply = self.replies(request) if callable(self.replies) else self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def jql(self, index: int) -> str:
        return json.loads(self.requests[index].content)["jql"]


def make_settings(base_jql: str = BASE_JQL, **overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "JIRA_BASE_URL": BASE_URL,
        "JIRA_EMAIL": "lead@acme.com",
        "JIRA_API_TOKEN": "secret-token",
        "JIRA_JQL": base_jql,
        "JIRA_CACHE_TTL_MIN": TTL_MIN,
        **overrides,
    }
    return Settings(_env_file=None, **values)


def make_service(
    session: Session,
    fake: FakeJira,
    clock: FakeClock | None = None,
    settings: Settings | None = None,
) -> IncidentService:
    settings = settings or make_settings()
    client = JiraClient(settings, transport=httpx.MockTransport(fake), sleep=lambda seconds: None)
    return IncidentService(session, settings, client, clock or FakeClock())


def snapshots(session: Session) -> list[JiraSnapshot]:
    return list(session.scalars(select(JiraSnapshot).order_by(JiraSnapshot.cache_key)))


def only_snapshot(session: Session) -> JiraSnapshot:
    rows = snapshots(session)
    assert len(rows) == 1
    return rows[0]


def test_first_query_calls_jira_once_and_stores_a_successful_snapshot(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1"), issue_json("OPS-2"))])
    service = make_service(session, fake)

    view = service.get_incidents(OPEN, None, None)

    assert len(fake.requests) == 1
    assert fake.jql(0) == (
        "(project = OPS) AND statusCategory != Done ORDER BY priority DESC, created DESC"
    )
    row = only_snapshot(session)
    assert row.success is True
    assert row.error is None
    assert row.fetched_at == NOW
    assert row.used_at == NOW
    assert row.filter_label == "Incidencias abiertas"
    assert row.final_jql == fake.jql(0)
    assert view.status is IncidentsStatus.OK
    assert view.label == "Incidencias abiertas"
    assert view.fetched_at == NOW
    assert view.stale is False
    assert view.error_kind is None
    assert view.error_message is None
    assert view.warnings == []


def test_cache_within_ttl_makes_no_call_and_updates_used_at(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1"))])
    clock = FakeClock()
    service = make_service(session, fake, clock)
    service.get_incidents(OPEN, None, None)

    clock.advance(TTL_MIN - 1)
    view = service.get_incidents(OPEN, None, None)

    assert len(fake.requests) == 1
    row = only_snapshot(session)
    assert row.used_at == clock.now
    assert row.fetched_at == NOW
    assert view.fetched_at == NOW
    assert view.stale is False
    assert [t.issue_key for group in view.outside for t in group.tickets] == ["OPS-1"]


@pytest.mark.parametrize("minutes", [TTL_MIN, TTL_MIN + 1])
def test_cache_at_or_past_ttl_queries_jira_again(session: Session, minutes: int):
    fake = FakeJira([ok(issue_json("OPS-1")), ok(issue_json("OPS-2"))])
    clock = FakeClock()
    service = make_service(session, fake, clock)
    service.get_incidents(OPEN, None, None)

    clock.advance(minutes)
    view = service.get_incidents(OPEN, None, None)

    assert len(fake.requests) == 2
    assert only_snapshot(session).fetched_at == clock.now
    assert [t.issue_key for group in view.outside for t in group.tickets] == ["OPS-2"]


def test_get_incidents_no_longer_accepts_force_refresh(session: Session):
    service = make_service(session, FakeJira([ok(issue_json("OPS-1"))]))

    with pytest.raises(TypeError, match="force_refresh"):
        service.get_incidents(OPEN, None, None, force_refresh=True)  # type: ignore[call-arg]


def test_failure_with_a_previous_success_serves_the_snapshot_as_stale(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1")), httpx.Response(503), httpx.Response(503)])
    clock = FakeClock()
    service = make_service(session, fake, clock)
    service.get_incidents(OPEN, None, None)
    clock.advance(TTL_MIN + 1)

    view = service.get_incidents(OPEN, None, None)

    assert view.status is IncidentsStatus.OK
    assert view.stale is True
    assert view.error_kind is IncidentErrorKind.UNAVAILABLE
    assert any(SANTIAGO_TIME_TEXT in warning for warning in view.warnings)
    assert [t.issue_key for group in view.outside for t in group.tickets] == ["OPS-1"]
    row = only_snapshot(session)
    assert row.success is True
    assert row.fetched_at == NOW
    assert row.error is None
    assert row.issues_json is not None


@pytest.mark.parametrize(
    ("reply", "kind"),
    [
        (httpx.Response(401), IncidentErrorKind.AUTH),
        (httpx.Response(403), IncidentErrorKind.AUTH),
        (httpx.Response(400, json={"errorMessages": ["bad"]}), IncidentErrorKind.QUERY),
    ],
)
def test_errors_with_a_previous_success_never_overwrite_it(
    session: Session, reply: httpx.Response, kind: IncidentErrorKind
):
    fake = FakeJira([ok(issue_json("OPS-1")), reply])
    clock = FakeClock()
    service = make_service(session, fake, clock)
    service.get_incidents(OPEN, None, None)
    clock.advance(TTL_MIN + 1)

    view = service.get_incidents(OPEN, None, None)

    assert view.stale is True
    assert view.error_kind is kind
    assert only_snapshot(session).success is True


def test_auth_failure_without_a_snapshot_returns_an_error_and_stores_it(session: Session):
    fake = FakeJira([httpx.Response(401)])
    service = make_service(session, fake)

    view = service.get_incidents(OPEN, None, None)

    assert view.status is IncidentsStatus.ERROR
    assert view.error_kind is IncidentErrorKind.AUTH
    assert view.error_message
    assert view.stale is False
    assert view.unassigned == []
    assert view.people == []
    assert view.outside == []
    row = only_snapshot(session)
    assert row.success is False
    assert row.error == view.error_message
    assert row.issues_json is None


def test_query_error_without_a_snapshot_is_reported_as_query_error(session: Session):
    fake = FakeJira([httpx.Response(400, json={"errorMessages": ["Field 'x' is unknown"]})])

    view = make_service(session, fake).get_incidents(OPEN, None, None)

    assert view.error_kind is IncidentErrorKind.QUERY
    assert view.error_message is not None
    assert "Field 'x' is unknown" in view.error_message


def test_unavailable_without_a_snapshot_is_reported_as_unavailable(session: Session):
    fake = FakeJira([httpx.ConnectError("boom"), httpx.ConnectError("boom")])

    view = make_service(session, fake).get_incidents(OPEN, None, None)

    assert view.status is IncidentsStatus.ERROR
    assert view.error_kind is IncidentErrorKind.UNAVAILABLE


def test_a_success_after_an_error_row_replaces_it(session: Session):
    fake = FakeJira([httpx.Response(401), ok(issue_json("OPS-1"))])
    clock = FakeClock()
    service = make_service(session, fake, clock)
    service.get_incidents(OPEN, None, None)
    clock.advance(1)

    view = service.get_incidents(OPEN, None, None)

    assert view.status is IncidentsStatus.OK
    row = only_snapshot(session)
    assert row.success is True
    assert row.error is None
    assert row.fetched_at == clock.now
    assert row.issues_json is not None


def test_an_error_row_is_never_served_from_cache(session: Session):
    fake = FakeJira([httpx.Response(401), httpx.Response(401)])
    service = make_service(session, fake)

    service.get_incidents(OPEN, None, None)
    service.get_incidents(OPEN, None, None)

    assert len(fake.requests) == 2


def test_a_corrupt_stored_snapshot_is_ignored_and_replaced(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1")), ok(issue_json("OPS-2"))])
    service = make_service(session, fake)
    service.get_incidents(OPEN, None, None)
    only_snapshot(session).issues_json = "not json"
    session.commit()

    view = service.get_incidents(OPEN, None, None)

    assert len(fake.requests) == 2
    assert [t.issue_key for group in view.outside for t in group.tickets] == ["OPS-2"]


def range_call(service: IncidentService, offset: int) -> None:
    start = FIRST_DAY + dt.timedelta(days=offset)
    service.get_incidents(RANGE, start, start)


def test_retention_keeps_twenty_keys_and_drops_the_least_recently_used(session: Session):
    fake = FakeJira(lambda request: ok())
    clock = FakeClock()
    service = make_service(session, fake, clock)

    for offset in range(MAX_KEYS + 1):
        range_call(service, offset)
        clock.advance(1)

    rows = snapshots(session)
    assert len(rows) == MAX_KEYS
    labels = {row.filter_label for row in rows}
    assert "Del 2026-01-01 al 2026-01-01" not in labels
    assert "Del 2026-01-02 al 2026-01-02" in labels
    assert "Del 2026-01-21 al 2026-01-21" in labels


def test_using_a_key_protects_it_from_retention(session: Session):
    fake = FakeJira(lambda request: ok())
    clock = FakeClock()
    service = make_service(session, fake, clock)
    for offset in range(MAX_KEYS):
        range_call(service, offset)
        clock.advance(1)
    range_call(service, 0)
    clock.advance(1)

    range_call(service, MAX_KEYS)

    labels = {row.filter_label for row in snapshots(session)}
    assert len(labels) == MAX_KEYS
    assert "Del 2026-01-01 al 2026-01-01" in labels
    assert "Del 2026-01-02 al 2026-01-02" not in labels


def test_retention_never_drops_the_key_just_written_even_with_equal_timestamps(session: Session):
    fake = FakeJira(lambda request: ok())
    service = make_service(session, fake, FakeClock())

    for offset in range(MAX_KEYS + 1):
        range_call(service, offset)

    labels = {row.filter_label for row in snapshots(session)}
    assert len(labels) == MAX_KEYS
    assert "Del 2026-01-21 al 2026-01-21" in labels


def test_distribution_splits_tickets_into_the_three_sections(session: Session):
    ana = catalog.create_person(session, "Ana Pérez")
    set_account(session, ana.id, "acc-ana")
    luis = catalog.create_person(session, "Luis Soto")
    set_account(session, luis.id, "acc-luis")
    inactive = catalog.create_person(session, "Beto Vega")
    set_account(session, inactive.id, "acc-beto")
    catalog.deactivate_person(session, inactive.id)
    unmapped = catalog.create_person(session, "Sin Cuenta")
    fake = FakeJira(
        [
            ok(
                issue_json("OPS-1", None),
                issue_json("OPS-2", "acc-ana", "Ana P."),
                issue_json("OPS-3", "acc-ana", "Ana P."),
                issue_json("OPS-4", "acc-zoe", "Zoe Ríos"),
                issue_json("OPS-5", "acc-zoe", "Zoe Ríos"),
                issue_json("OPS-6", "acc-ugo", "Ugo Paz"),
                issue_json("OPS-7", "acc-beto", "Beto V."),
            )
        ]
    )

    view = make_service(session, fake).get_incidents(OPEN, None, None)

    assert [t.issue_key for t in view.unassigned] == ["OPS-1"]
    sections = {section.name: section for section in view.people}
    assert list(sections) == ["Ana Pérez", "Beto Vega", "Luis Soto"]
    assert [t.issue_key for t in sections["Ana Pérez"].tickets] == ["OPS-2", "OPS-3"]
    assert sections["Ana Pérez"].person_id == ana.id
    assert sections["Ana Pérez"].active is True
    assert sections["Luis Soto"].tickets == []
    assert sections["Luis Soto"].person_id == luis.id
    assert sections["Beto Vega"].active is False
    assert [t.issue_key for t in sections["Beto Vega"].tickets] == ["OPS-7"]
    assert unmapped.name not in sections
    assert [(group.name, [t.issue_key for t in group.tickets]) for group in view.outside] == [
        ("Ugo Paz", ["OPS-6"]),
        ("Zoe Ríos", ["OPS-4", "OPS-5"]),
    ]


def test_inactive_mapped_person_without_tickets_does_not_appear(session: Session):
    person = catalog.create_person(session, "Beto Vega")
    set_account(session, person.id, "acc-beto")
    catalog.deactivate_person(session, person.id)
    fake = FakeJira([ok(issue_json("OPS-1", None))])

    view = make_service(session, fake).get_incidents(OPEN, None, None)

    assert view.people == []


def test_each_ticket_carries_its_browse_link(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1", None))])

    view = make_service(session, fake).get_incidents(OPEN, None, None)

    ticket = view.unassigned[0]
    assert ticket.url == "https://acme.atlassian.net/browse/OPS-1"
    assert ticket.summary == "Summary of OPS-1"
    assert ticket.status == "Open"


def test_link_ignores_a_trailing_slash_of_the_base_url(session: Session):
    settings = make_settings(JIRA_BASE_URL=f"{BASE_URL}/")
    fake = FakeJira([ok(issue_json("OPS-1", None))])

    view = make_service(session, fake, settings=settings).get_incidents(OPEN, None, None)

    assert view.unassigned[0].url == "https://acme.atlassian.net/browse/OPS-1"


def test_truncated_search_adds_the_cap_warning_and_survives_the_cache(session: Session):
    fake = FakeJira(lambda request: ok(issue_json("OPS-1"), token="same"))
    service = make_service(session, fake)

    first = service.get_incidents(OPEN, None, None)
    cached = service.get_incidents(OPEN, None, None)

    assert first.truncated is True
    assert len(first.warnings) == 1
    assert cached.truncated is True
    assert cached.warnings == first.warnings
    assert len(fake.requests) == 2


def test_complete_search_has_no_truncation_warning(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1"))])

    view = make_service(session, fake).get_incidents(OPEN, None, None)

    assert view.truncated is False
    assert view.warnings == []


def test_unconfigured_jira_returns_not_configured_without_requests(session: Session):
    settings = Settings(_env_file=None)
    service = IncidentService(session, settings, None, FakeClock())

    view = service.get_incidents(OPEN, None, None)

    assert view.status is IncidentsStatus.NOT_CONFIGURED
    assert view.unassigned == []
    assert view.people == []
    assert view.outside == []
    assert snapshots(session) == []


def test_unconfigured_jira_does_not_validate_the_filter_arguments(session: Session):
    service = IncidentService(session, Settings(_env_file=None), None, FakeClock())

    view = service.get_incidents(RANGE, None, None)

    assert view.status is IncidentsStatus.NOT_CONFIGURED


def test_configured_jira_requires_a_client(session: Session):
    with pytest.raises(ValueError):
        IncidentService(session, make_settings(), None, FakeClock())


def test_a_different_base_jql_with_the_same_filter_uses_another_cache_key(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1")), ok(issue_json("SUP-1"))])
    first = make_service(session, fake, settings=make_settings(BASE_JQL))
    second = make_service(session, fake, settings=make_settings(OTHER_BASE_JQL))

    first.get_incidents(OPEN, None, None)
    view = second.get_incidents(OPEN, None, None)

    assert len(fake.requests) == 2
    assert len(snapshots(session)) == 2
    assert [t.issue_key for group in view.outside for t in group.tickets] == ["SUP-1"]


def test_relative_filter_reuses_the_same_key_on_different_days(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1"))])
    clock = FakeClock()
    service = make_service(session, fake, clock)
    service.get_incidents(WEEK, None, None)

    clock.advance(1)
    service.get_incidents(WEEK, None, None)

    assert len(snapshots(session)) == 1
    assert len(fake.requests) == 1


def test_configured_date_field_is_used_in_the_jql(session: Session):
    settings = make_settings(JIRA_CAMPO_FECHA="updated")
    fake = FakeJira([ok()])

    make_service(session, fake, settings=settings).get_incidents(WEEK, None, None)

    assert fake.jql(0) == "(project = OPS) AND updated >= -7d ORDER BY priority DESC, updated DESC"


def test_an_invalid_range_raises_before_calling_jira(session: Session):
    fake = FakeJira()
    service = make_service(session, fake)

    with pytest.raises(InvalidPeriodError):
        service.get_incidents(RANGE, dt.date(2026, 2, 1), dt.date(2026, 1, 1))

    assert fake.requests == []
    assert snapshots(session) == []


def test_default_clock_is_the_utc_clock(session: Session):
    settings = make_settings()
    client = JiraClient(
        settings, transport=httpx.MockTransport(FakeJira([ok()])), sleep=lambda seconds: None
    )

    service = IncidentService(session, settings, client)
    service.get_incidents(OPEN, None, None)

    assert abs(only_snapshot(session).fetched_at - dt.datetime.now(dt.UTC).replace(tzinfo=None)) < (
        dt.timedelta(minutes=1)
    )


def make_ticket(issue_key: str) -> incidents.IncidentTicket:
    return incidents.IncidentTicket(
        issue_key=issue_key,
        summary="Summary",
        status="Open",
        assignee_account_id=None,
        assignee_name=None,
        priority=None,
        created=None,
        updated=None,
        resolved=None,
        url=f"{BASE_URL}/browse/{issue_key}",
    )


def make_view(status: IncidentsStatus = IncidentsStatus.OK) -> incidents.IncidentsView:
    return incidents.IncidentsView(
        status=status,
        unassigned=[make_ticket("OPS-1"), make_ticket("OPS-2")],
        people=[
            incidents.PersonIncidents(
                person_id=1,
                name="Ana",
                active=True,
                tickets=[make_ticket("OPS-3"), make_ticket("OPS-4")],
            ),
            incidents.PersonIncidents(
                person_id=2, name="Luis", active=True, tickets=[make_ticket("OPS-5")]
            ),
        ],
        outside=[incidents.OutsideAssignee(name="Zoe", tickets=[make_ticket("OPS-6")])],
    )


def test_all_tickets_flattens_every_section_of_the_view():
    view = make_view()

    keys = [ticket.issue_key for ticket in incidents.all_tickets(view)]

    assert sorted(keys) == ["OPS-1", "OPS-2", "OPS-3", "OPS-4", "OPS-5", "OPS-6"]


def test_ticket_total_counts_every_ticket_of_an_ok_view():
    assert incidents.ticket_total(make_view()) == 6


def test_ticket_total_is_zero_for_an_ok_view_without_tickets():
    view = incidents.IncidentsView(status=IncidentsStatus.OK)

    assert incidents.ticket_total(view) == 0


@pytest.mark.parametrize("status", [IncidentsStatus.NOT_CONFIGURED, IncidentsStatus.ERROR])
def test_ticket_total_is_none_without_a_usable_snapshot(status: IncidentsStatus):
    view = incidents.IncidentsView(status=status)

    assert incidents.ticket_total(view) is None


def first_ticket(view: incidents.IncidentsView) -> incidents.IncidentTicket:
    return view.unassigned[0]


def test_tickets_carry_their_links_with_urls_and_open_ones_first(session: Session):
    links = [link_json("OPS-10"), link_json("OPS-11", "done"), link_json("OPS-12", "new")]
    fake = FakeJira([ok(issue_json("OPS-1", None, links=links))])

    view = make_service(session, fake).get_incidents(OPEN, None, None)

    ticket = first_ticket(view)
    assert [link.issue_key for link in ticket.links] == ["OPS-10", "OPS-12", "OPS-11"]
    assert [link.url for link in ticket.links] == [
        "https://acme.atlassian.net/browse/OPS-10",
        "https://acme.atlassian.net/browse/OPS-12",
        "https://acme.atlassian.net/browse/OPS-11",
    ]
    assert [link.relation for link in ticket.links] == ["blocks"] * 3
    assert [link.done for link in ticket.links] == [False, False, True]


def test_links_and_origins_carry_their_state_also_from_the_cache(session: Session):
    links = [
        link_json("OPS-10", "done", status_name="Finalizado"),
        link_json("OPS-11", "done", status_name="Rechazado"),
        link_json("OPS-12", "indeterminate", status_name="En curso"),
        link_json("COP-1", "done", BLOCKS, status_name="Rechazado"),
    ]
    fake = FakeJira([ok(issue_json("OPS-1", None, links=links))])
    service = make_service(session, fake)

    fresh = first_ticket(service.get_incidents(OPEN, None, None))
    cached = first_ticket(service.get_incidents(OPEN, None, None))

    expected = [incidents.LinkState.OTHER, incidents.LinkState.DONE, incidents.LinkState.REJECTED]
    for ticket in (fresh, cached):
        assert [link.state for link in ticket.links] == expected
        assert [origin.state for origin in ticket.origins] == [incidents.LinkState.REJECTED]
    assert len(fake.requests) == 1


def test_a_ticket_without_links_has_an_empty_links_tuple(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1", None))])

    ticket = first_ticket(make_service(session, fake).get_incidents(OPEN, None, None))

    assert ticket.links == ()


def test_links_survive_the_cache(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1", None, links=[link_json("OPS-10")]))])
    service = make_service(session, fake)

    first = first_ticket(service.get_incidents(OPEN, None, None))
    cached = first_ticket(service.get_incidents(OPEN, None, None))

    assert len(fake.requests) == 1
    assert cached.links == first.links


def test_a_snapshot_of_the_old_format_is_not_reused_inside_the_ttl(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1", None)), ok(issue_json("OPS-2", None))])
    clock = FakeClock()
    service = make_service(session, fake, clock)
    service.get_incidents(OPEN, None, None)
    row = only_snapshot(session)
    old = json.loads(row.issues_json or "")
    old.pop("version", None)
    row.issues_json = json.dumps(old)
    session.commit()
    clock.advance(OLD_PAYLOAD_AGE_MIN)

    view = service.get_incidents(OPEN, None, None)

    assert len(fake.requests) == 2
    assert [t.issue_key for t in view.unassigned] == ["OPS-2"]
    assert (
        json.loads(only_snapshot(session).issues_json or "")["version"] == incidents.PAYLOAD_VERSION
    )


def test_a_snapshot_of_the_old_format_is_served_as_stale_when_jira_fails(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1", None)), httpx.Response(503), httpx.Response(503)])
    clock = FakeClock()
    service = make_service(session, fake, clock)
    service.get_incidents(OPEN, None, None)
    row = only_snapshot(session)
    old = json.loads(row.issues_json or "")
    old.pop("version", None)
    for issue in old["issues"]:
        issue.pop("links", None)
    row.issues_json = json.dumps(old)
    session.commit()
    clock.advance(OLD_PAYLOAD_AGE_MIN)

    view = service.get_incidents(OPEN, None, None)

    assert view.status is IncidentsStatus.OK
    assert view.stale is True
    assert any(SANTIAGO_TIME_TEXT in warning for warning in view.warnings)
    assert first_ticket(view).links == ()


def test_the_payload_version_is_stored_in_the_snapshot(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1", None))])

    make_service(session, fake).get_incidents(OPEN, None, None)

    assert json.loads(only_snapshot(session).issues_json or "").get("version") == 8


BLOCKS = "Blocks"
INWARD = "inwardIssue"


def blocks_origin(issue_key: str, category: str = "indeterminate") -> dict[str, Any]:
    return link_json(issue_key, category, BLOCKS)


def test_a_blocks_outward_link_is_an_origin_with_url_and_leaves_the_links(session: Session):
    links = [link_json("OPS-10"), blocks_origin("COP-1", "done")]
    fake = FakeJira([ok(issue_json("OPS-1", None, links=links))])

    ticket = first_ticket(make_service(session, fake).get_incidents(OPEN, None, None))

    assert [origin.issue_key for origin in ticket.origins] == ["COP-1"]
    assert [origin.url for origin in ticket.origins] == ["https://acme.atlassian.net/browse/COP-1"]
    assert [link.issue_key for link in ticket.links] == ["OPS-10"]


def test_a_blocks_inward_link_is_not_an_origin(session: Session):
    links = [link_json("OPS-10", "indeterminate", BLOCKS, INWARD)]
    fake = FakeJira([ok(issue_json("OPS-1", None, links=links))])

    ticket = first_ticket(make_service(session, fake).get_incidents(OPEN, None, None))

    assert ticket.origins == ()
    assert [link.issue_key for link in ticket.links] == ["OPS-10"]


def test_another_type_is_not_an_origin_even_with_the_blocks_outward_text(session: Session):
    links = [link_json("OPS-10", "indeterminate", "Duplicate")]
    fake = FakeJira([ok(issue_json("OPS-1", None, links=links))])

    ticket = first_ticket(make_service(session, fake).get_incidents(OPEN, None, None))

    assert ticket.links[0].relation == "blocks"
    assert ticket.origins == ()
    assert [link.issue_key for link in ticket.links] == ["OPS-10"]


def test_several_origins_keep_jiras_order(session: Session):
    links = [blocks_origin("COP-2"), link_json("OPS-10"), blocks_origin("COP-1", "done")]
    fake = FakeJira([ok(issue_json("OPS-1", None, links=links))])

    ticket = first_ticket(make_service(session, fake).get_incidents(OPEN, None, None))

    assert [origin.issue_key for origin in ticket.origins] == ["COP-2", "COP-1"]


def test_a_ticket_without_origins_has_an_empty_tuple(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1", None, links=[link_json("OPS-10")]))])

    ticket = first_ticket(make_service(session, fake).get_incidents(OPEN, None, None))

    assert ticket.origins == ()


def test_links_leave_out_the_origins(session: Session):
    links = [
        blocks_origin("COP-1"),
        blocks_origin("COP-2", "done"),
        link_json("OPS-10"),
        link_json("OPS-11", "done"),
        link_json("OPS-12", "new"),
    ]
    fake = FakeJira([ok(issue_json("OPS-1", None, links=links))])

    ticket = first_ticket(make_service(session, fake).get_incidents(OPEN, None, None))

    assert [link.issue_key for link in ticket.links] == ["OPS-10", "OPS-12", "OPS-11"]


def test_a_ticket_with_only_an_origin_has_no_linked_issues(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1", None, links=[blocks_origin("COP-1")]))])

    ticket = first_ticket(make_service(session, fake).get_incidents(OPEN, None, None))

    assert ticket.links == ()
    assert len(ticket.origins) == 1


def test_origins_survive_the_cache(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1", None, links=[blocks_origin("COP-1")]))])
    service = make_service(session, fake)

    service.get_incidents(OPEN, None, None)
    cached = first_ticket(service.get_incidents(OPEN, None, None))

    assert len(fake.requests) == 1
    assert [origin.issue_key for origin in cached.origins] == ["COP-1"]


def downgrade_to_version_four(session: Session) -> None:
    row = only_snapshot(session)
    payload = json.loads(row.issues_json or "")
    payload["version"] = 4
    for issue in payload["issues"]:
        for link in issue.get("links", []):
            link.pop("link_type", None)
            link.pop("side", None)
    row.issues_json = json.dumps(payload)
    session.commit()


def test_a_version_four_snapshot_inside_the_ttl_is_fetched_again(session: Session):
    links = [blocks_origin("COP-1")]
    fake = FakeJira(
        [
            ok(issue_json("OPS-1", None, links=links)),
            ok(issue_json("OPS-2", None, links=links)),
        ]
    )
    clock = FakeClock()
    service = make_service(session, fake, clock)
    service.get_incidents(OPEN, None, None)
    downgrade_to_version_four(session)
    clock.advance(1)

    view = service.get_incidents(OPEN, None, None)

    assert len(fake.requests) == 2
    assert [t.issue_key for t in view.unassigned] == ["OPS-2"]
    assert [origin.issue_key for origin in first_ticket(view).origins] == ["COP-1"]
    assert stored_payload(session).get("version") == incidents.PAYLOAD_VERSION


def test_a_version_four_snapshot_served_as_stale_has_no_origins(session: Session):
    fake = FakeJira(
        [
            ok(issue_json("OPS-1", None, links=[blocks_origin("COP-1")])),
            httpx.Response(503),
            httpx.Response(503),
        ]
    )
    clock = FakeClock()
    service = make_service(session, fake, clock)
    service.get_incidents(OPEN, None, None)
    downgrade_to_version_four(session)
    clock.advance(1)

    view = service.get_incidents(OPEN, None, None)

    assert view.stale is True
    ticket = first_ticket(view)
    assert ticket.origins == ()
    assert [link.issue_key for link in ticket.links] == ["COP-1"]


def test_links_do_not_change_the_ticket_counts(session: Session):
    plain = FakeJira([ok(issue_json("OPS-1", None), issue_json("OPS-2", "acc-zoe", "Zoe"))])
    linked_issues = [
        issue_json("OPS-1", None, links=[link_json("OPS-10")]),
        issue_json("OPS-2", "acc-zoe", "Zoe", links=[link_json("OPS-11"), link_json("OPS-12")]),
    ]
    with_links = FakeJira([ok(*linked_issues)])

    plain_view = make_service(session, plain).get_incidents(OPEN, None, None)
    later = FakeClock(NOW + dt.timedelta(minutes=TTL_MIN + 1))
    linked_view = make_service(session, with_links, later).get_incidents(OPEN, None, None)

    assert len(with_links.requests) == 1
    assert incidents.ticket_total(linked_view) == incidents.ticket_total(plain_view) == 2
    assert len(incidents.all_tickets(linked_view)) == len(incidents.all_tickets(plain_view))


def adf_body(*paragraph_texts: str) -> dict[str, Any]:
    return {
        "type": "doc",
        "version": 1,
        "content": [
            {"type": "paragraph", "content": [{"type": "text", "text": text}]}
            for text in paragraph_texts
        ],
    }


def comment_field(
    account_id: str | None, total: int | None = None, body: Any = None
) -> dict[str, Any]:
    comment: dict[str, Any] = {"created": "2026-11-19T12:21:54.473-0300"}
    if body is not None:
        comment["body"] = body
    if account_id is not None:
        comment["author"] = {
            "accountId": account_id,
            "displayName": account_id,
            "accountType": "atlassian",
        }
    return {
        "comments": [comment],
        "total": 1 if total is None else total,
        "startAt": 0,
        "maxResults": 20,
    }


def stored_payload(session: Session) -> dict[str, Any]:
    return json.loads(only_snapshot(session).issues_json or "")


def test_fresh_data_reads_myself_first_and_stores_the_viewer_with_version_eight(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1", None))])

    make_service(session, fake).get_incidents(OPEN, None, None)

    assert fake.calls == ["myself", "search"]
    payload = stored_payload(session)
    assert payload.get("version") == 8
    assert payload.get("viewer_account_id") == LEAD_ACCOUNT


@pytest.mark.parametrize(
    ("comment", "unseen"),
    [
        (comment_field("acc-zoe"), True),
        (comment_field(LEAD_ACCOUNT), False),
        (None, False),
        (comment_field(None), True),
        (comment_field("acc-zoe", total=25), False),
    ],
    ids=["other-person", "own-comment", "no-comments", "no-author", "incomplete"],
)
def test_comment_unseen_follows_the_last_comment_author(
    session: Session, comment: dict[str, Any] | None, unseen: bool
):
    fake = FakeJira([ok(issue_json("OPS-1", None, comment=comment))])

    view = make_service(session, fake).get_incidents(OPEN, None, None)

    assert first_ticket(view).comment_unseen is unseen


def test_the_snapshot_keeps_only_author_and_date_of_the_last_comment(session: Session):
    comment = comment_field("acc-zoe", body=adf_body("visible text"))
    comment["comments"].insert(
        0, comment_field("acc-ana", body=adf_body("older secret"))["comments"][0]
    )
    comment["total"] = 2
    fake = FakeJira([ok(issue_json("OPS-1", None, comment=comment))])

    view = make_service(session, fake).get_incidents(OPEN, None, None)

    stored = only_snapshot(session).issues_json or ""
    assert first_ticket(view).last_comment is not None
    assert first_ticket(view).last_comment.author_name == "acc-zoe"
    assert set(stored_payload(session)["issues"][0]["last_comment"]) == {
        "author_account_id",
        "author_name",
        "created",
    }
    assert "visible text" not in stored
    assert "older secret" not in stored
    assert '"doc"' not in stored
    assert '"body"' not in stored


def test_a_version_five_snapshot_stored_with_comment_text_is_reused_inside_the_ttl(
    session: Session,
):
    comment = comment_field("acc-zoe", body=adf_body("fresh text"))
    fake = FakeJira([ok(issue_json("OPS-1", None, comment=comment))])
    clock = FakeClock()
    service = make_service(session, fake, clock)
    service.get_incidents(OPEN, None, None)
    row = only_snapshot(session)
    payload = json.loads(row.issues_json or "")
    payload["issues"][0]["last_comment"]["text"] = "old stored text"
    row.issues_json = json.dumps(payload)
    session.commit()
    clock.advance(1)

    view = service.get_incidents(OPEN, None, None)

    assert len(fake.requests) == 1
    assert first_ticket(view).last_comment is not None
    assert first_ticket(view).last_comment.author_name == "acc-zoe"


def downgrade_to_version_three(session: Session) -> None:
    row = only_snapshot(session)
    payload = json.loads(row.issues_json or "")
    payload["version"] = 3
    for issue in payload["issues"]:
        if issue.get("last_comment"):
            issue["last_comment"].pop("text", None)
    row.issues_json = json.dumps(payload)
    session.commit()


def test_a_version_three_snapshot_inside_the_ttl_is_fetched_again(session: Session):
    comment = comment_field("acc-zoe", body=adf_body("fresh text"))
    fake = FakeJira(
        [
            ok(issue_json("OPS-1", None, comment=comment)),
            ok(issue_json("OPS-2", None, comment=comment)),
        ]
    )
    clock = FakeClock()
    service = make_service(session, fake, clock)
    service.get_incidents(OPEN, None, None)
    downgrade_to_version_three(session)
    clock.advance(1)

    view = service.get_incidents(OPEN, None, None)

    assert len(fake.requests) == 2
    assert [t.issue_key for t in view.unassigned] == ["OPS-2"]
    assert stored_payload(session).get("version") == incidents.PAYLOAD_VERSION


def test_a_version_three_snapshot_served_as_stale_keeps_the_comment_author(session: Session):
    comment = comment_field("acc-zoe", body=adf_body("fresh text"))
    fake = FakeJira(
        [ok(issue_json("OPS-1", None, comment=comment)), httpx.Response(503), httpx.Response(503)]
    )
    clock = FakeClock()
    service = make_service(session, fake, clock)
    service.get_incidents(OPEN, None, None)
    downgrade_to_version_three(session)
    clock.advance(1)

    view = service.get_incidents(OPEN, None, None)

    assert view.stale is True
    last_comment = first_ticket(view).last_comment
    assert last_comment is not None
    assert last_comment.author_name == "acc-zoe"


def test_two_services_sharing_a_client_read_myself_once_across_refreshes(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1", None)), ok(issue_json("OPS-1", None))])
    settings = make_settings()
    client = JiraClient(settings, transport=httpx.MockTransport(fake), sleep=lambda seconds: None)
    first = IncidentService(session, settings, client, FakeClock())
    second = IncidentService(
        session, settings, client, FakeClock(NOW + dt.timedelta(minutes=TTL_MIN + 1))
    )

    first.get_incidents(OPEN, None, None)
    second.get_incidents(OPEN, None, None)

    assert len(fake.requests) == 2
    assert fake.myself_calls == 1


def test_the_cache_inside_the_ttl_makes_no_myself_nor_search_request(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1", None, comment=comment_field("acc-zoe")))])
    clock = FakeClock()
    service = make_service(session, fake, clock)
    service.get_incidents(OPEN, None, None)
    clock.advance(1)

    view = service.get_incidents(OPEN, None, None)

    assert fake.calls == ["myself", "search"]
    assert first_ticket(view).comment_unseen is True


def test_a_rejected_myself_without_a_snapshot_is_an_auth_error_and_skips_the_search(
    session: Session,
):
    fake = FakeJira([ok(issue_json("OPS-1", None))])
    fake.myself_replies = [httpx.Response(401)]

    view = make_service(session, fake).get_incidents(OPEN, None, None)

    assert view.status is IncidentsStatus.ERROR
    assert view.error_kind is IncidentErrorKind.AUTH
    assert fake.requests == []


def test_a_rejected_myself_with_a_snapshot_serves_it_as_stale(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1", None)), ok(issue_json("OPS-2", None))])
    clock = FakeClock()
    service = make_service(session, fake, clock)
    service.get_incidents(OPEN, None, None)
    clock.advance(TTL_MIN + 1)
    fake.myself_replies = [httpx.Response(401)]
    other = make_service(session, fake, clock)

    view = other.get_incidents(OPEN, None, None)

    assert view.status is IncidentsStatus.OK
    assert view.stale is True
    assert view.error_kind is IncidentErrorKind.AUTH
    assert len(fake.requests) == 1


def downgrade_to_version_two(session: Session) -> None:
    row = only_snapshot(session)
    payload = json.loads(row.issues_json or "")
    payload["version"] = 2
    payload.pop("viewer_account_id", None)
    row.issues_json = json.dumps(payload)
    session.commit()


def test_a_version_two_snapshot_inside_the_ttl_is_fetched_again(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1", None)), ok(issue_json("OPS-2", None))])
    clock = FakeClock()
    service = make_service(session, fake, clock)
    service.get_incidents(OPEN, None, None)
    downgrade_to_version_two(session)
    clock.advance(1)

    view = service.get_incidents(OPEN, None, None)

    assert len(fake.requests) == 2
    assert [t.issue_key for t in view.unassigned] == ["OPS-2"]
    assert stored_payload(session).get("viewer_account_id") == LEAD_ACCOUNT


def test_a_version_two_snapshot_served_as_stale_has_no_unseen_comments(session: Session):
    comment = comment_field("acc-zoe")
    fake = FakeJira(
        [
            ok(issue_json("OPS-1", None, comment=comment)),
            httpx.Response(503),
            httpx.Response(503),
        ]
    )
    clock = FakeClock()
    service = make_service(session, fake, clock)
    service.get_incidents(OPEN, None, None)
    downgrade_to_version_two(session)
    clock.advance(1)

    view = service.get_incidents(OPEN, None, None)

    assert view.stale is True
    assert first_ticket(view).comment_unseen is False


@pytest.mark.parametrize("name", ["linked_total", "linked_open"])
def test_incident_ticket_has_no_link_count_fields(name: str):
    assert name not in incidents.IncidentTicket.model_fields


def downgrade_to_version_five(session: Session) -> None:
    row = only_snapshot(session)
    payload = json.loads(row.issues_json or "")
    payload["version"] = 5
    for issue in payload["issues"]:
        for field in ("status_category", "epic_key", "epic_summary"):
            issue.pop(field, None)
    row.issues_json = json.dumps(payload)
    session.commit()


def test_a_version_five_snapshot_inside_the_ttl_is_fetched_again(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1", None)), ok(issue_json("OPS-2", None))])
    clock = FakeClock()
    service = make_service(session, fake, clock)
    service.get_incidents(OPEN, None, None)
    downgrade_to_version_five(session)
    clock.advance(1)

    view = service.get_incidents(OPEN, None, None)

    assert len(fake.requests) == 2
    assert [t.issue_key for t in view.unassigned] == ["OPS-2"]
    assert stored_payload(session).get("version") == incidents.PAYLOAD_VERSION


def test_a_version_five_snapshot_served_as_stale_has_empty_new_fields(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1", None)), httpx.Response(503), httpx.Response(503)])
    clock = FakeClock()
    service = make_service(session, fake, clock)
    service.get_incidents(OPEN, None, None)
    downgrade_to_version_five(session)
    clock.advance(1)

    view = service.get_incidents(OPEN, None, None)

    assert view.stale is True
    ticket = first_ticket(view)
    assert ticket.status_category == ""
    assert ticket.epic_key is None
    assert ticket.epic_summary is None


def downgrade_to_version_six(session: Session) -> None:
    row = only_snapshot(session)
    payload = json.loads(row.issues_json or "")
    payload["version"] = 6
    for issue in payload["issues"]:
        issue.pop("labels", None)
    row.issues_json = json.dumps(payload)
    session.commit()


def test_the_payload_version_is_eight():
    assert incidents.PAYLOAD_VERSION == 8


REPORTER = {"accountId": "acc-9", "displayName": "Vicente Rojas", "accountType": "atlassian"}


def downgrade_to_version_seven(session: Session) -> None:
    row = only_snapshot(session)
    payload = json.loads(row.issues_json or "")
    payload["version"] = 7
    for issue in payload["issues"]:
        for field in ("reporter_account_id", "reporter_name", "reporter_account_type"):
            issue.pop(field, None)
    row.issues_json = json.dumps(payload)
    session.commit()


def test_a_version_seven_snapshot_inside_the_ttl_is_fetched_again_with_the_reporter(
    session: Session,
):
    fake = FakeJira(
        [ok(issue_json("OPS-1", None)), ok(issue_json("OPS-2", None, reporter=REPORTER))]
    )
    clock = FakeClock()
    service = make_service(session, fake, clock)
    service.get_incidents(OPEN, None, None)
    downgrade_to_version_seven(session)
    clock.advance(1)

    view = service.get_incidents(OPEN, None, None)

    assert len(fake.requests) == 2
    assert first_ticket(view).issue_key == "OPS-2"
    assert stored_payload(session)["issues"][0]["reporter_account_id"] == "acc-9"


def test_a_version_seven_snapshot_served_as_stale_has_no_reporter(session: Session):
    fake = FakeJira(
        [
            ok(issue_json("OPS-1", None, reporter=REPORTER)),
            httpx.Response(503),
            httpx.Response(503),
        ]
    )
    clock = FakeClock()
    service = make_service(session, fake, clock)
    service.get_incidents(OPEN, None, None)
    downgrade_to_version_seven(session)
    clock.advance(1)

    view = service.get_incidents(OPEN, None, None)

    assert view.stale is True
    stored = stored_payload(session)["issues"][0]
    assert stored.get("reporter_account_id") is None


def test_a_version_six_snapshot_inside_the_ttl_is_fetched_again_with_labels(session: Session):
    fake = FakeJira(
        [ok(issue_json("OPS-1", None)), ok(issue_json("OPS-2", None, labels=["LLT_Priorizado"]))]
    )
    clock = FakeClock()
    service = make_service(session, fake, clock)
    service.get_incidents(OPEN, None, None)
    downgrade_to_version_six(session)
    clock.advance(1)

    view = service.get_incidents(OPEN, None, None)

    assert len(fake.requests) == 2
    assert first_ticket(view).issue_key == "OPS-2"
    assert first_ticket(view).labels == ("LLT_Priorizado",)


def test_a_version_six_snapshot_served_as_stale_has_empty_labels(session: Session):
    fake = FakeJira(
        [
            ok(issue_json("OPS-1", None, labels=["LLT_Priorizado"])),
            httpx.Response(503),
            httpx.Response(503),
        ]
    )
    clock = FakeClock()
    service = make_service(session, fake, clock)
    service.get_incidents(OPEN, None, None)
    downgrade_to_version_six(session)
    clock.advance(1)

    view = service.get_incidents(OPEN, None, None)

    assert view.stale is True
    assert first_ticket(view).labels == ()


def test_a_version_seven_snapshot_keeps_the_labels_when_read_again(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1", None, labels=["LLT_Priorizado", "otra"]))])
    service = make_service(session, fake)
    service.get_incidents(OPEN, None, None)

    view = service.get_incidents(OPEN, None, None)

    assert len(fake.requests) == 1
    assert first_ticket(view).labels == ("LLT_Priorizado", "otra")
    assert stored_payload(session)["issues"][0]["labels"] == ["LLT_Priorizado", "otra"]


PRIORITY_LABEL = "LLT_Priorizado"


def priority_settings() -> Settings:
    return make_settings(JIRA_PRIORITY_LABEL=PRIORITY_LABEL)


def all_view_tickets(view: incidents.IncidentsView) -> dict[str, incidents.IncidentTicket]:
    tickets = [*view.unassigned]
    tickets += [ticket for person in view.people for ticket in person.tickets]
    tickets += [ticket for group in view.outside for ticket in group.tickets]
    return {ticket.issue_key: ticket for ticket in tickets}


def test_a_ticket_with_the_priority_label_is_prioritized_and_one_without_is_not(session: Session):
    fake = FakeJira(
        [
            ok(
                issue_json("OPS-1", None, labels=[PRIORITY_LABEL]),
                issue_json("OPS-2", None, labels=["other"]),
                issue_json("OPS-3", None),
            )
        ]
    )
    service = make_service(session, fake, settings=priority_settings())

    tickets = all_view_tickets(service.get_incidents(OPEN, None, None))

    assert tickets["OPS-1"].prioritized is True
    assert tickets["OPS-2"].prioritized is False
    assert tickets["OPS-3"].prioritized is False


@pytest.mark.parametrize(
    ("stored", "expected"),
    [
        (" llt_priorizado ", True),
        ("LLT_PRIORIZADO", True),
        ("LLT_Priorizado_viejo", False),
    ],
)
def test_the_priority_label_is_compared_after_strip_and_casefold_and_never_as_a_substring(
    session: Session, stored: str, expected: bool
):
    fake = FakeJira([ok(issue_json("OPS-1", None, labels=[stored]))])
    service = make_service(session, fake, settings=priority_settings())

    tickets = all_view_tickets(service.get_incidents(OPEN, None, None))

    assert tickets["OPS-1"].prioritized is expected


def test_without_a_configured_priority_label_no_ticket_is_prioritized(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1", None, labels=[PRIORITY_LABEL]))])
    service = make_service(session, fake)

    tickets = all_view_tickets(service.get_incidents(OPEN, None, None))

    assert tickets["OPS-1"].labels == (PRIORITY_LABEL,)
    assert tickets["OPS-1"].prioritized is False


def test_a_prioritized_ticket_assigned_outside_the_catalog_is_prioritized(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1", "acc-out", "Out", labels=[PRIORITY_LABEL]))])
    service = make_service(session, fake, settings=priority_settings())

    view = service.get_incidents(OPEN, None, None)

    assert [t.issue_key for group in view.outside for t in group.tickets] == ["OPS-1"]
    assert view.outside[0].tickets[0].prioritized is True


def test_a_prioritized_ticket_of_a_catalog_person_is_prioritized(session: Session):
    person = catalog.create_person(session, "Ana Gómez")
    set_account(session, person.id, "acc-1")
    fake = FakeJira([ok(issue_json("OPS-1", "acc-1", labels=[PRIORITY_LABEL]))])
    service = make_service(session, fake, settings=priority_settings())

    view = service.get_incidents(OPEN, None, None)

    assert view.people[0].tickets[0].prioritized is True


def test_a_stale_snapshot_keeps_the_prioritized_flag_when_jira_fails(session: Session):
    fake = FakeJira(
        [
            ok(issue_json("OPS-1", None, labels=[PRIORITY_LABEL])),
            httpx.Response(503),
            httpx.Response(503),
        ]
    )
    clock = FakeClock()
    service = make_service(session, fake, clock, settings=priority_settings())
    service.get_incidents(OPEN, None, None)
    clock.advance(TTL_MIN + 1)

    view = service.get_incidents(OPEN, None, None)

    assert view.stale is True
    assert all_view_tickets(view)["OPS-1"].prioritized is True


def test_the_prioritized_flag_is_not_stored_in_the_snapshot(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1", None, labels=[PRIORITY_LABEL]))])
    service = make_service(session, fake, settings=priority_settings())
    service.get_incidents(OPEN, None, None)

    assert "prioritized" not in stored_payload(session)["issues"][0]
    assert stored_payload(session)["version"] == incidents.PAYLOAD_VERSION


def test_a_ticket_in_en_deploy_can_be_finished_and_dismissed(session: Session):
    fake = FakeJira(
        [ok(issue_json("OPS-1", None, status="En Deploy", status_category="indeterminate"))]
    )

    view = make_service(session, fake).get_incidents(OPEN, None, None)

    ticket = all_view_tickets(view)["OPS-1"]
    assert ticket.can_finish is True
    assert ticket.can_dismiss is True


def test_a_ticket_in_en_curso_can_be_dismissed_but_not_finished(session: Session):
    fake = FakeJira(
        [ok(issue_json("OPS-1", None, status="En curso", status_category="indeterminate"))]
    )

    view = make_service(session, fake).get_incidents(OPEN, None, None)

    ticket = all_view_tickets(view)["OPS-1"]
    assert ticket.can_finish is False
    assert ticket.can_dismiss is True


def test_a_ticket_without_status_category_counts_as_open_for_dismissing(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1", None))])

    view = make_service(session, fake).get_incidents(OPEN, None, None)

    assert all_view_tickets(view)["OPS-1"].can_dismiss is True


def test_a_finished_ticket_of_the_month_can_neither_be_finished_nor_dismissed(session: Session):
    fake = FakeJira([ok(issue_json("OPS-1", None, status="Finalizado", status_category="done"))])

    view = make_service(session, fake).get_incidents(JiraFilter.CURRENT_MONTH, None, None)

    ticket = all_view_tickets(view)["OPS-1"]
    assert ticket.can_finish is False
    assert ticket.can_dismiss is False


def test_the_action_flags_are_computed_for_tickets_outside_the_catalog(session: Session):
    fake = FakeJira(
        [
            ok(
                issue_json(
                    "OPS-1", "acc-out", "Out", status="en deploy", status_category="indeterminate"
                )
            )
        ]
    )

    view = make_service(session, fake).get_incidents(OPEN, None, None)

    ticket = view.outside[0].tickets[0]
    assert ticket.can_finish is True
    assert ticket.can_dismiss is True


def test_the_action_flags_are_not_stored_in_the_snapshot(session: Session):
    fake = FakeJira(
        [ok(issue_json("OPS-1", None, status="En Deploy", status_category="indeterminate"))]
    )

    make_service(session, fake).get_incidents(OPEN, None, None)

    stored = stored_payload(session)["issues"][0]
    assert "can_finish" not in stored
    assert "can_dismiss" not in stored
    assert stored_payload(session)["version"] == incidents.PAYLOAD_VERSION


def test_the_flags_survive_a_stale_snapshot_served_when_jira_fails(session: Session):
    fake = FakeJira(
        [
            ok(issue_json("OPS-1", None, status="En Deploy", status_category="indeterminate")),
            httpx.Response(503),
            httpx.Response(503),
        ]
    )
    clock = FakeClock()
    service = make_service(session, fake, clock)
    service.get_incidents(OPEN, None, None)
    clock.advance(TTL_MIN + 1)

    view = service.get_incidents(OPEN, None, None)

    assert view.stale is True
    assert all_view_tickets(view)["OPS-1"].can_finish is True
