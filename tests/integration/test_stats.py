from datetime import date, datetime

import pytest
from sqlalchemy.orm import Session

from radar_equipo.domain import catalog, periods, records, stats
from radar_equipo.models import Record, RecordPerson

NOW = datetime(2026, 11, 20, 15, 0)
DATE_FROM = date(2026, 11, 1)
DATE_TO = date(2026, 11, 30)
MEETING = records.RecordKind.MEETING
EMERGENCY = records.RecordKind.EMERGENCY
UNOFFICIAL = records.RecordKind.UNOFFICIAL
BLOCKED = "blocked"
RELATED = "related"
TOP_AREAS = 5
TOP_REQUESTERS = 5
TOP_ISSUES = 10
MEETING_PERSON_MINUTES = 180
EMERGENCY_PERSON_MINUTES = 30
TOTAL_PERSON_MINUTES = 210


def day(number: int) -> date:
    """Return a day of November 2026."""
    return date(2026, 11, number)


DEFAULT_DAY = day(10)


def add(
    session: Session,
    people: list[int],
    *,
    kind: records.RecordKind = MEETING,
    on: date = DEFAULT_DAY,
    minutes: int = 60,
    **extra: object,
) -> int:
    """Create a record and return its id."""
    data = records.RecordInput.model_validate(
        {
            "kind": kind,
            "date": on,
            "duration_min": minutes,
            "description": "Work item",
            "person_ids": people,
            **extra,
        }
    )
    return records.create_record(session, data, clock=lambda: NOW).id


def report(session: Session) -> stats.StatsReport:
    return stats.compute_stats(session, DATE_FROM, DATE_TO)


def kind_figures(kinds: list[stats.KindStats]) -> dict[str, tuple[int, int, float]]:
    return {item.kind: (item.count, item.person_minutes, item.percent) for item in kinds}


@pytest.fixture
def ana(session: Session) -> int:
    return catalog.create_person(session, "Ana").id


@pytest.fixture
def luis(session: Session) -> int:
    return catalog.create_person(session, "Luis").id


@pytest.fixture
def eva(session: Session) -> int:
    return catalog.create_person(session, "Eva").id


def test_team_totals_split_person_minutes_by_kind(session: Session, ana: int, luis: int, eva: int):
    add(session, [ana, luis, eva], kind=MEETING, minutes=60)
    add(session, [eva], kind=EMERGENCY, minutes=30)

    result = report(session)

    assert result.date_from == DATE_FROM
    assert result.date_to == DATE_TO
    assert result.team.record_count == 2
    assert result.team.minutes == 90
    assert result.team.person_minutes == TOTAL_PERSON_MINUTES
    assert [item.kind for item in result.team.by_kind] == [MEETING, EMERGENCY, UNOFFICIAL]
    assert kind_figures(result.team.by_kind) == {
        MEETING: (1, MEETING_PERSON_MINUTES, 85.7),
        EMERGENCY: (1, EMERGENCY_PERSON_MINUTES, 14.3),
        UNOFFICIAL: (0, 0, 0.0),
    }


def test_each_member_sums_the_plain_minutes_of_their_records(
    session: Session, ana: int, luis: int, eva: int
):
    add(session, [ana, luis, eva], kind=MEETING, minutes=60)
    add(session, [eva], kind=EMERGENCY, minutes=30)

    members = {item.name: item for item in report(session).members}

    assert list(members) == ["Ana", "Eva", "Luis"]
    assert members["Ana"].person_id == ana
    assert members["Ana"].active is True
    assert (members["Ana"].record_count, members["Ana"].minutes) == (1, 60)
    assert (members["Luis"].record_count, members["Luis"].minutes) == (1, 60)
    assert (members["Eva"].record_count, members["Eva"].minutes) == (2, 90)
    assert kind_figures(members["Eva"].by_kind) == {
        MEETING: (1, 60, 66.7),
        EMERGENCY: (1, 30, 33.3),
        UNOFFICIAL: (0, 0, 0.0),
    }
    assert kind_figures(members["Ana"].by_kind) == {
        MEETING: (1, 60, 100.0),
        EMERGENCY: (0, 0, 0.0),
        UNOFFICIAL: (0, 0, 0.0),
    }


def test_empty_period_has_zero_totals_and_lists_active_people(
    session: Session, ana: int, luis: int
):
    result = report(session)

    assert result.team.record_count == 0
    assert result.team.minutes == 0
    assert result.team.person_minutes == 0
    assert kind_figures(result.team.by_kind) == {
        MEETING: (0, 0, 0.0),
        EMERGENCY: (0, 0, 0.0),
        UNOFFICIAL: (0, 0, 0.0),
    }
    assert [(item.name, item.record_count, item.minutes) for item in result.members] == [
        ("Ana", 0, 0),
        ("Luis", 0, 0),
    ]
    assert kind_figures(result.members[0].by_kind)[MEETING] == (0, 0, 0.0)
    assert result.areas == []
    assert result.requesters == []
    assert result.issues == []
    assert [week.week_start for week in result.weekly] == [
        date(2026, 10, 26),
        date(2026, 11, 2),
        date(2026, 11, 9),
        date(2026, 11, 16),
        date(2026, 11, 23),
        date(2026, 11, 30),
    ]
    assert all(sum(week.by_kind.values()) == 0 for week in result.weekly)


def test_deleted_records_do_not_count(session: Session, ana: int, support: int):
    add(session, [ana], minutes=20, area_id=support, requester="Carla")
    deleted_id = add(
        session,
        [ana],
        minutes=45,
        area_id=support,
        requester="Carla",
        issues=[{"issue_key": "PROJ-1", "relation": BLOCKED}],
    )
    records.soft_delete_record(session, deleted_id, clock=lambda: NOW)

    result = report(session)

    assert result.team.record_count == 1
    assert result.team.person_minutes == 20
    assert result.members[0].minutes == 20
    assert result.areas[0].person_minutes == 20
    assert result.requesters[0].person_minutes == 20
    assert result.issues == []


def test_range_includes_both_ends_and_excludes_neighbour_days(session: Session, ana: int):
    add(session, [ana], on=day(10), minutes=10)
    add(session, [ana], on=day(11), minutes=20)
    add(session, [ana], on=day(12), minutes=40)
    add(session, [ana], on=day(13), minutes=80)

    result = stats.compute_stats(session, day(11), day(12))

    assert result.team.record_count == 2
    assert result.team.person_minutes == 60
    assert result.members[0].minutes == 60
    assert [week.by_kind[MEETING] for week in result.weekly] == [60]


def test_requesters_are_grouped_ignoring_case_and_spaces_and_blanks_are_dropped(
    session: Session, ana: int, luis: int
):
    add(session, [ana, luis], minutes=10, requester="Gerencia ")
    add(session, [ana], minutes=5, requester="gerencia")
    add(session, [ana], minutes=99, requester="")
    add(session, [ana], minutes=99)
    add(session, [ana], minutes=1, requester="Ventas")

    result = report(session).requesters

    assert [(item.requester, item.record_count, item.person_minutes) for item in result] == [
        ("gerencia", 2, 25),
        ("ventas", 1, 1),
    ]


def test_requesters_order_by_count_then_minutes_then_name_and_keep_the_top_five(
    session: Session, ana: int
):
    add(session, [ana], minutes=10, requester="few-long")
    add(session, [ana], minutes=300, requester="few-long")
    add(session, [ana], minutes=5, requester="many")
    add(session, [ana], minutes=5, requester="many")
    add(session, [ana], minutes=5, requester="many")
    add(session, [ana], minutes=20, requester="b-tie")
    add(session, [ana], minutes=20, requester="a-tie")
    add(session, [ana], minutes=19, requester="c-small")
    add(session, [ana], minutes=18, requester="d-smaller")
    add(session, [ana], minutes=17, requester="e-smallest")

    result = report(session).requesters

    assert [item.requester for item in result] == [
        "many",
        "few-long",
        "a-tie",
        "b-tie",
        "c-small",
    ]
    assert len(result) == TOP_REQUESTERS


@pytest.fixture
def support(session: Session) -> int:
    return catalog.create_area(session, "Support").id


def test_areas_keep_the_top_five_by_person_minutes_with_ties_by_name(
    session: Session, ana: int, luis: int
):
    names = ["Zeta", "Alfa", "Beta", "Gamma", "Delta", "Epsilon", "Omega"]
    minutes = [100, 10, 10, 70, 60, 50, 5]
    for name, amount in zip(names, minutes, strict=True):
        area_id = catalog.create_area(session, name).id
        add(session, [ana, luis], minutes=amount, area_id=area_id)

    result = report(session).areas

    assert [item.name for item in result] == ["Zeta", "Gamma", "Delta", "Epsilon", "Alfa"]
    assert [item.person_minutes for item in result] == [200, 140, 120, 100, 20]
    assert [item.record_count for item in result] == [1, 1, 1, 1, 1]
    assert len(result) == TOP_AREAS


def test_records_without_area_form_a_row_with_no_id(session: Session, ana: int, support: int):
    add(session, [ana], minutes=10, area_id=support)
    add(session, [ana], minutes=30)
    add(session, [ana], minutes=40)

    result = report(session).areas

    assert [
        (item.area_id, item.name, item.record_count, item.person_minutes) for item in result
    ] == [
        (None, None, 2, 70),
        (support, "Support", 1, 10),
    ]


def test_issue_counts_records_blocked_ones_and_person_minutes(
    session: Session, ana: int, luis: int
):
    add(session, [ana], minutes=10, issues=[{"issue_key": "PROJ-1", "relation": BLOCKED}])
    add(
        session,
        [ana, luis],
        minutes=20,
        issues=[
            {"issue_key": "PROJ-1", "relation": BLOCKED},
            {"issue_key": "PROJ-2", "relation": RELATED},
        ],
    )
    add(session, [luis], minutes=30, issues=[{"issue_key": "proj-1", "relation": RELATED}])

    result = {item.issue_key: item for item in report(session).issues}

    assert (result["PROJ-1"].record_count, result["PROJ-1"].blocked_count) == (3, 2)
    assert result["PROJ-1"].person_minutes == 80
    assert (result["PROJ-2"].record_count, result["PROJ-2"].blocked_count) == (1, 0)
    assert result["PROJ-2"].person_minutes == 40


def test_issues_keep_the_top_ten_ordered_by_count_minutes_and_key(session: Session, ana: int):
    for number in range(1, 12):
        add(
            session,
            [ana],
            minutes=number,
            issues=[{"issue_key": f"PROJ-{number}", "relation": RELATED}],
        )
    add(session, [ana], minutes=1, issues=[{"issue_key": "PROJ-11", "relation": RELATED}])
    add(session, [ana], minutes=1, issues=[{"issue_key": "PROJ-1", "relation": RELATED}])

    result = report(session).issues

    assert [item.issue_key for item in result[:4]] == ["PROJ-11", "PROJ-1", "PROJ-10", "PROJ-9"]
    assert len(result) == TOP_ISSUES
    assert "PROJ-2" not in [item.issue_key for item in result]


def test_issues_with_equal_figures_are_ordered_by_key(session: Session, ana: int):
    add(session, [ana], minutes=10, issues=[{"issue_key": "PROJ-2", "relation": RELATED}])
    add(session, [ana], minutes=10, issues=[{"issue_key": "PROJ-1", "relation": RELATED}])

    result = report(session).issues

    assert [item.issue_key for item in result] == ["PROJ-1", "PROJ-2"]


def test_weekly_series_uses_iso_weeks_starting_on_monday_and_fills_empty_weeks(
    session: Session, ana: int, luis: int
):
    add(session, [ana, luis], kind=MEETING, on=date(2026, 11, 4), minutes=10)
    add(session, [ana], kind=EMERGENCY, on=date(2026, 11, 8), minutes=5)
    add(session, [ana], kind=UNOFFICIAL, on=date(2026, 11, 17), minutes=7)
    add(session, [ana], kind=MEETING, on=date(2026, 11, 17), minutes=3)

    result = stats.compute_stats(session, date(2026, 11, 4), date(2026, 11, 17)).weekly

    assert [week.week_start for week in result] == [
        date(2026, 11, 2),
        date(2026, 11, 9),
        date(2026, 11, 16),
    ]
    assert result[0].by_kind == {MEETING: 20, EMERGENCY: 5, UNOFFICIAL: 0}
    assert result[1].by_kind == {MEETING: 0, EMERGENCY: 0, UNOFFICIAL: 0}
    assert result[2].by_kind == {MEETING: 3, EMERGENCY: 0, UNOFFICIAL: 7}


def test_inactive_person_appears_only_when_they_have_records_in_the_period(
    session: Session, ana: int, luis: int, eva: int
):
    add(session, [luis], on=day(10), minutes=15)
    add(session, [eva], on=date(2026, 10, 1), minutes=15)
    catalog.deactivate_person(session, luis)
    catalog.deactivate_person(session, eva)

    result = report(session).members

    assert [(item.name, item.active, item.minutes) for item in result] == [
        ("Ana", True, 0),
        ("Luis", False, 15),
    ]


def test_compute_stats_rejects_an_invalid_period(session: Session):
    with pytest.raises(periods.InvalidPeriodError):
        stats.compute_stats(session, DATE_TO, DATE_FROM)


def test_record_without_participants_counts_minutes_but_adds_no_person_minutes(
    session: Session, ana: int
):
    add(session, [ana], minutes=10)
    session.add(
        Record(kind=MEETING.value, date=DEFAULT_DAY, duration_min=25, description="Orphan record")
    )
    session.commit()

    result = report(session)

    assert result.team.record_count == 2
    assert result.team.minutes == 35
    assert result.team.person_minutes == 10
    assert result.areas[0].person_minutes == 10
    assert result.weekly[2].by_kind[MEETING] == 10


def test_period_at_the_end_of_the_calendar_builds_its_weeks_without_overflowing(
    session: Session, ana: int
):
    last_day = date.max
    add(session, [ana], on=last_day, minutes=15)

    try:
        result = stats.compute_stats(session, date(9999, 12, 28), last_day)
    except OverflowError as error:
        pytest.fail(f"weekly series overflowed: {error}")

    assert [week.week_start for week in result.weekly] == [date(9999, 12, 27)]
    assert result.weekly[0].by_kind[MEETING] == 15
    assert result.team.person_minutes == 15


def test_requesters_that_are_empty_or_only_spaces_are_ignored_even_when_stored_that_way(
    session: Session, ana: int
):
    add(session, [ana], requester="Ventas")
    for stored_text in ("", "   "):
        orphan = Record(
            kind=MEETING.value,
            date=DEFAULT_DAY,
            duration_min=5,
            requester=stored_text,
            description="Blank requester",
        )
        session.add(orphan)
        session.flush()
        session.add(RecordPerson(record_id=orphan.id, person_id=ana))
    session.commit()

    result = report(session).requesters

    assert [item.requester for item in result] == ["ventas"]


def test_period_totals_sum_records_minutes_and_people_with_records(
    session: Session, ana: int, luis: int, eva: int
):
    add(session, [ana, luis], minutes=60)
    add(session, [ana], minutes=30)
    add(session, [eva], minutes=15)
    catalog.deactivate_person(session, eva)

    totals = stats.period_totals(report(session))

    assert totals.record_count == 3
    assert totals.minutes == 105
    assert totals.person_minutes == 165
    assert totals.people_with_records == 3


def test_period_totals_ignore_active_people_without_records(session: Session, ana: int, luis: int):
    add(session, [ana], minutes=60)

    totals = stats.period_totals(report(session))

    assert totals.people_with_records == 1


def test_period_totals_ignore_deleted_records_and_their_only_participant(
    session: Session, ana: int, luis: int
):
    add(session, [ana], minutes=60)
    deleted_id = add(session, [luis], minutes=45)
    records.soft_delete_record(session, deleted_id, clock=lambda: NOW)
    session.commit()

    totals = stats.period_totals(report(session))

    assert (totals.record_count, totals.minutes, totals.person_minutes) == (1, 60, 60)
    assert totals.people_with_records == 1


def test_period_totals_of_an_empty_period_are_zero(session: Session, ana: int):
    totals = stats.period_totals(report(session))

    assert totals == stats.PeriodTotals(
        record_count=0, minutes=0, person_minutes=0, people_with_records=0
    )


def test_period_totals_match_the_team_figures_of_the_report(session: Session, ana: int, luis: int):
    add(session, [ana, luis], minutes=60)
    result = report(session)

    totals = stats.period_totals(result)

    assert totals.record_count == result.team.record_count
    assert totals.minutes == result.team.minutes
    assert totals.person_minutes == result.team.person_minutes
