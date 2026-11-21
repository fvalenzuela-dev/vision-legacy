from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from radar_equipo.domain import catalog, records
from radar_equipo.models import Record, RecordIssue, RecordPerson

NOW = datetime(2026, 11, 20, 15, 0)
LATER = datetime(2026, 11, 22, 9, 30)
LATE_UTC_NIGHT = datetime(2026, 11, 21, 2, 30)
SANTIAGO_TODAY = date(2026, 11, 20)
RECORD_DATE = date(2026, 11, 10)
DESCRIPTION = "Production incident review"
MAX_DESCRIPTION = "d" * 2000
TOO_LONG_DESCRIPTION = "d" * 2001
MAX_REQUESTER = "r" * 200
TOO_LONG_REQUESTER = "r" * 201
MAX_IMPACT = "i" * 500
TOO_LONG_IMPACT = "i" * 501
MISSING_ID = 999
PAGE_SIZE = 50
MAX_ISSUES = 10
RELATION_RELATED = "related"
RELATION_BLOCKED = "blocked"


def fixed_clock(moment: datetime) -> Callable[[], datetime]:
    """Build a fake clock that always returns ``moment``."""
    return lambda: moment


def build_input(person_ids: list[int], **overrides: Any) -> records.RecordInput:
    """Build a valid ``RecordInput`` with optional field overrides."""
    values: dict[str, Any] = {
        "kind": "meeting",
        "date": RECORD_DATE,
        "duration_min": 30,
        "description": DESCRIPTION,
        "person_ids": person_ids,
    }
    values.update(overrides)
    return records.RecordInput(**values)


def issue(issue_key: str, relation: str = RELATION_RELATED) -> dict[str, str]:
    """Build the raw dict of an issue link."""
    return {"issue_key": issue_key, "relation": relation}


@pytest.fixture
def ana(session: Session) -> int:
    return catalog.create_person(session, "Ana").id


@pytest.fixture
def luis(session: Session) -> int:
    return catalog.create_person(session, "Luis").id


@pytest.fixture
def support(session: Session) -> int:
    return catalog.create_area(session, "Support").id


def test_create_record_persists_people_area_issues_and_clock(
    session: Session, ana: int, luis: int, support: int
):
    data = build_input(
        [ana, luis],
        area_id=support,
        requester="Carla",
        impact="Two hours lost",
        issues=[issue("PROJ-1"), issue("PROJ-2", RELATION_BLOCKED)],
    )

    record = records.create_record(session, data, clock=fixed_clock(NOW))

    stored = session.get(Record, record.id)
    assert stored is not None
    assert (stored.kind, stored.date, stored.duration_min) == ("meeting", RECORD_DATE, 30)
    assert (stored.requester, stored.impact, stored.area_id) == ("Carla", "Two hours lost", support)
    assert (stored.created_at, stored.updated_at, stored.deleted_at) == (NOW, NOW, None)
    people = session.scalars(select(RecordPerson.person_id).order_by(RecordPerson.person_id))
    assert list(people) == sorted([ana, luis])
    links = session.execute(
        select(RecordIssue.issue_key, RecordIssue.relation).order_by(RecordIssue.issue_key)
    ).all()
    assert [tuple(link) for link in links] == [
        ("PROJ-1", RELATION_RELATED),
        ("PROJ-2", RELATION_BLOCKED),
    ]


def test_create_record_without_date_uses_santiago_today(session: Session, ana: int):
    data = build_input([ana], date=None)

    record = records.create_record(session, data, clock=fixed_clock(LATE_UTC_NIGHT))

    assert record.date == SANTIAGO_TODAY


def test_create_record_uses_the_system_clock_by_default(session: Session, ana: int):
    before = datetime.now(UTC).replace(tzinfo=None)

    record = records.create_record(session, build_input([ana]))

    assert before <= record.created_at <= datetime.now(UTC).replace(tzinfo=None)


@pytest.mark.parametrize("duration", [0, 1441, "abc"])
def test_record_input_rejects_invalid_duration(ana: int, duration: object):
    with pytest.raises(ValidationError):
        build_input([ana], duration_min=duration)


@pytest.mark.parametrize("duration", [1, 1440])
def test_record_input_accepts_duration_limits(ana: int, duration: int):
    assert build_input([ana], duration_min=duration).duration_min == duration


def test_record_input_rejects_unknown_kind(ana: int):
    with pytest.raises(ValidationError):
        build_input([ana], kind="party")


def test_record_input_requires_at_least_one_person():
    with pytest.raises(ValidationError):
        build_input([])


@pytest.mark.parametrize("description", ["", "   ", TOO_LONG_DESCRIPTION])
def test_record_input_rejects_invalid_description(ana: int, description: str):
    with pytest.raises(ValidationError):
        build_input([ana], description=description)


def test_record_input_accepts_maximum_lengths(ana: int):
    data = build_input(
        [ana], description=MAX_DESCRIPTION, requester=MAX_REQUESTER, impact=MAX_IMPACT
    )

    assert (data.description, data.requester, data.impact) == (
        MAX_DESCRIPTION,
        MAX_REQUESTER,
        MAX_IMPACT,
    )


@pytest.mark.parametrize(
    "field,value",
    [("requester", TOO_LONG_REQUESTER), ("impact", TOO_LONG_IMPACT)],
)
def test_record_input_rejects_too_long_optional_texts(ana: int, field: str, value: str):
    with pytest.raises(ValidationError):
        build_input([ana], **{field: value})


@pytest.mark.parametrize("field", ["requester", "impact"])
@pytest.mark.parametrize("blank", ["", "   "])
def test_record_input_turns_blank_optional_texts_into_none(ana: int, field: str, blank: str):
    data = build_input([ana], **{field: blank})

    assert getattr(data, field) is None


def test_record_input_normalizes_issue_keys_to_uppercase(ana: int):
    data = build_input([ana], issues=[issue("proj-12")])

    assert data.issues[0].issue_key == "PROJ-12"


@pytest.mark.parametrize("raw", ["PROJ", "PROJ-0", "12-PROJ", "PROJ-12; DROP", "", "P-1"])
def test_record_input_rejects_malformed_issue_keys(ana: int, raw: str):
    with pytest.raises(ValidationError):
        build_input([ana], issues=[issue(raw)])


def test_record_input_rejects_repeated_issue_key(ana: int):
    with pytest.raises(ValidationError):
        build_input([ana], issues=[issue("PROJ-1"), issue("proj-1", RELATION_BLOCKED)])


def test_record_input_accepts_ten_issues_and_rejects_eleven(ana: int):
    ten = [issue(f"PROJ-{number}") for number in range(1, MAX_ISSUES + 1)]
    eleven = [*ten, issue(f"PROJ-{MAX_ISSUES + 1}")]

    assert len(build_input([ana], issues=ten).issues) == MAX_ISSUES
    with pytest.raises(ValidationError):
        build_input([ana], issues=eleven)


def test_record_input_rejects_unknown_relation(ana: int):
    with pytest.raises(ValidationError):
        build_input([ana], issues=[issue("PROJ-1", "other")])


def test_create_record_rejects_missing_person(session: Session, ana: int):
    with pytest.raises(records.InvalidPersonError):
        records.create_record(session, build_input([ana, MISSING_ID]), clock=fixed_clock(NOW))

    assert session.scalars(select(Record)).all() == []


def test_create_record_rejects_inactive_person(session: Session, ana: int):
    catalog.deactivate_person(session, ana)

    with pytest.raises(records.InvalidPersonError):
        records.create_record(session, build_input([ana]), clock=fixed_clock(NOW))


def test_create_record_rejects_missing_or_inactive_area(session: Session, ana: int, support: int):
    with pytest.raises(records.InvalidAreaError):
        records.create_record(
            session, build_input([ana], area_id=MISSING_ID), clock=fixed_clock(NOW)
        )
    catalog.deactivate_area(session, support)
    with pytest.raises(records.InvalidAreaError):
        records.create_record(session, build_input([ana], area_id=support), clock=fixed_clock(NOW))


def test_update_record_keeps_people_that_were_deactivated_later(
    session: Session, ana: int, luis: int
):
    record = records.create_record(session, build_input([ana, luis]), clock=fixed_clock(NOW))
    catalog.deactivate_person(session, ana)

    updated = records.update_record(
        session,
        record.id,
        build_input([ana, luis], description="Edited"),
        clock=fixed_clock(LATER),
    )

    assert updated.description == "Edited"
    assert (updated.created_at, updated.updated_at) == (NOW, LATER)


def test_update_record_rejects_adding_an_inactive_person(session: Session, ana: int, luis: int):
    record = records.create_record(session, build_input([ana]), clock=fixed_clock(NOW))
    catalog.deactivate_person(session, luis)

    with pytest.raises(records.InvalidPersonError):
        records.update_record(
            session, record.id, build_input([ana, luis]), clock=fixed_clock(LATER)
        )


def test_update_record_replaces_people_issues_and_area(
    session: Session, ana: int, luis: int, support: int
):
    record = records.create_record(
        session, build_input([ana], issues=[issue("PROJ-1")]), clock=fixed_clock(NOW)
    )

    records.update_record(
        session,
        record.id,
        build_input([luis], area_id=support, issues=[issue("PROJ-2")], date=None),
        clock=fixed_clock(LATER),
    )

    stored = session.get(Record, record.id)
    assert stored is not None
    assert (stored.area_id, stored.date) == (support, RECORD_DATE)
    assert list(session.scalars(select(RecordPerson.person_id))) == [luis]
    assert list(session.scalars(select(RecordIssue.issue_key))) == ["PROJ-2"]


def test_update_record_keeps_an_area_deactivated_later(session: Session, ana: int, support: int):
    record = records.create_record(
        session, build_input([ana], area_id=support), clock=fixed_clock(NOW)
    )
    catalog.deactivate_area(session, support)

    updated = records.update_record(
        session, record.id, build_input([ana], area_id=support), clock=fixed_clock(LATER)
    )

    assert updated.area_id == support


def test_update_record_raises_not_found_for_missing_or_deleted(session: Session, ana: int):
    with pytest.raises(catalog.NotFoundError):
        records.update_record(session, MISSING_ID, build_input([ana]), clock=fixed_clock(NOW))
    record = records.create_record(session, build_input([ana]), clock=fixed_clock(NOW))
    records.soft_delete_record(session, record.id, clock=fixed_clock(NOW))

    with pytest.raises(catalog.NotFoundError):
        records.update_record(session, record.id, build_input([ana]), clock=fixed_clock(LATER))


def test_soft_delete_sets_deleted_at_and_hides_the_record(session: Session, ana: int):
    record = records.create_record(session, build_input([ana]), clock=fixed_clock(NOW))

    records.soft_delete_record(session, record.id, clock=fixed_clock(LATER))

    stored = session.get(Record, record.id)
    assert stored is not None
    assert stored.deleted_at == LATER
    assert records.list_records(session) == []
    with pytest.raises(catalog.NotFoundError):
        records.get_record(session, record.id)


def test_soft_delete_of_a_missing_record_raises_not_found(session: Session):
    with pytest.raises(catalog.NotFoundError):
        records.soft_delete_record(session, MISSING_ID, clock=fixed_clock(NOW))


def test_get_record_returns_the_record(session: Session, ana: int):
    record = records.create_record(session, build_input([ana]), clock=fixed_clock(NOW))

    assert records.get_record(session, record.id).id == record.id


def test_list_records_combines_filters_and_includes_both_range_ends(
    session: Session, ana: int, luis: int
):
    def add(person: int, day: int, kind: str = "meeting") -> int:
        data = build_input([person], kind=kind, date=date(2026, 11, day))
        return records.create_record(session, data, clock=fixed_clock(NOW)).id

    add(ana, 4)
    start = add(ana, 5)
    add(luis, 6)
    end = add(ana, 7)
    add(ana, 6, kind="emergency")
    add(ana, 8)

    found = records.list_records(
        session,
        date_from=date(2026, 11, 5),
        date_to=date(2026, 11, 7),
        kind="meeting",
        person_id=ana,
    )

    assert [record.id for record in found] == [end, start]


def test_list_records_filters_by_issue_key(session: Session, ana: int):
    records.create_record(session, build_input([ana]), clock=fixed_clock(NOW))
    with_issue = records.create_record(
        session, build_input([ana], issues=[issue("PROJ-9")]), clock=fixed_clock(NOW)
    ).id

    by_issue = records.list_records(session, issue_key="proj-9")

    assert [record.id for record in by_issue] == [with_issue]


def test_list_records_rejects_the_removed_area_filter(session: Session):
    with pytest.raises(TypeError, match="area_id"):
        records.list_records(session, area_id=1)  # type: ignore[call-arg]


def test_area_names_helper_was_removed():
    assert not hasattr(records, "area_names")


def test_list_records_pages_of_fifty(session: Session, ana: int):
    for _ in range(PAGE_SIZE + 1):
        records.create_record(session, build_input([ana]), clock=fixed_clock(NOW))

    first = records.list_records(session)
    second = records.list_records(session, page=2)

    assert (len(first), len(second)) == (PAGE_SIZE, 1)
    assert {record.id for record in first}.isdisjoint(record.id for record in second)


@pytest.mark.parametrize("page", [0, -1])
def test_list_records_rejects_a_page_below_the_first(session: Session, page: int):
    with pytest.raises(ValueError, match="Page"):
        records.list_records(session, page=page)


def test_list_records_filters_by_kind_enum(session: Session, ana: int):
    emergency = records.create_record(
        session, build_input([ana], kind="emergency"), clock=fixed_clock(NOW)
    ).id
    records.create_record(session, build_input([ana], kind="meeting"), clock=fixed_clock(NOW))

    found = records.list_records(session, kind=records.RecordKind.EMERGENCY)

    assert [record.id for record in found] == [emergency]
