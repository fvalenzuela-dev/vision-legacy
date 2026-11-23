import datetime as dt

import pytest
from sqlalchemy.orm import Session

from radar_equipo.domain import catalog, records, stats
from radar_equipo.web import stats_jira_view

NOW = dt.datetime(2026, 11, 20, 15, 0)
DATE_FROM = dt.date(2026, 11, 1)
DATE_TO = dt.date(2026, 11, 30)
INSIDE = dt.date(2026, 11, 10)
OUTSIDE = dt.date(2026, 10, 10)
MEETING = records.RecordKind.MEETING
EMERGENCY = records.RecordKind.EMERGENCY
UNOFFICIAL = records.RecordKind.UNOFFICIAL
MEETING_COUNT = 2
UNOFFICIAL_COUNT = 3
EXTRA_MEETINGS = 2


def add(
    session: Session,
    people: list[int],
    kind: records.RecordKind,
    description: str,
    *,
    on: dt.date = INSIDE,
    minutes: int = 45,
) -> int:
    """Create a record and return its id."""
    data = records.RecordInput.model_validate(
        {
            "kind": kind,
            "date": on,
            "duration_min": minutes,
            "description": description,
            "person_ids": people,
        }
    )
    return records.create_record(session, data, clock=lambda: NOW).id


def build(session: Session, kind: records.RecordKind) -> stats_jira_view.KindRecords:
    report = stats.compute_stats(session, DATE_FROM, DATE_TO)
    return stats_jira_view.build_kind_records(session, report, kind)


@pytest.fixture
def people(session: Session) -> list[int]:
    return [catalog.create_person(session, name).id for name in ("Luis", "Ana")]


@pytest.fixture
def populated(session: Session, people: list[int]) -> None:
    add(session, people, EMERGENCY, "emergency 1")
    add(session, people, MEETING, "meeting 1")
    add(session, people, MEETING, "meeting 2")
    for number in range(UNOFFICIAL_COUNT):
        add(session, people, UNOFFICIAL, f"unofficial {number}")
    add(session, people, MEETING, "meeting outside", on=OUTSIDE)
    deleted = add(session, people, MEETING, "meeting deleted")
    records.soft_delete_record(session, deleted, clock=lambda: NOW)


def test_meeting_card_counts_only_live_meetings_of_the_period(session: Session, populated: None):
    card = build(session, MEETING)

    assert card.total == MEETING_COUNT
    assert sorted(row.description for row in card.rows) == ["meeting 1", "meeting 2"]
    assert card.more is None
    assert card.heading == "Reunión"
    assert card.heading_id == "stats-meeting-heading"


def test_unofficial_card_lists_its_own_records(session: Session, populated: None):
    card = build(session, UNOFFICIAL)

    assert card.total == UNOFFICIAL_COUNT
    assert len(card.rows) == UNOFFICIAL_COUNT
    assert all(row.description.startswith("unofficial") for row in card.rows)
    assert card.heading == "Tarea no oficial"
    assert card.heading_id == "stats-unofficial-heading"


def test_emergency_card_keeps_the_warroom_heading_and_id(session: Session, populated: None):
    card = build(session, EMERGENCY)

    assert card.total == 1
    assert [row.description for row in card.rows] == ["emergency 1"]
    assert card.heading == "Warroom"
    assert card.heading_id == "stats-warroom-heading"


def test_row_has_formatted_date_duration_sorted_people_and_description(
    session: Session, people: list[int]
):
    add(session, people, MEETING, "Plan <b>x</b>", minutes=75)

    row = build(session, MEETING).rows[0]

    assert row.date == "10/11/2026"
    assert row.duration == "75 min"
    assert row.people == ["Ana", "Luis"]
    assert row.description == "Plan <b>x</b>"


def test_kind_without_records_is_empty(session: Session, people: list[int]):
    add(session, people, MEETING, "meeting 1")

    card = build(session, UNOFFICIAL)

    assert card.total == 0
    assert card.rows == []
    assert card.more is None


def test_more_than_one_page_lists_a_page_and_counts_the_rest(session: Session, people: list[int]):
    for number in range(records.PAGE_SIZE + EXTRA_MEETINGS):
        add(session, people, MEETING, f"meeting {number}")

    card = build(session, MEETING)

    assert len(card.rows) == records.PAGE_SIZE
    assert card.total == records.PAGE_SIZE + EXTRA_MEETINGS
    assert card.more == "y 2 más"


def test_exactly_one_page_has_no_more_text(session: Session, people: list[int]):
    """Characterization: the page boundary shows no "more" text."""
    for number in range(records.PAGE_SIZE):
        add(session, people, MEETING, f"meeting {number}")

    card = build(session, MEETING)

    assert len(card.rows) == records.PAGE_SIZE
    assert card.more is None


def test_one_record_beyond_a_page_counts_one_more(session: Session, people: list[int]):
    """Characterization: one record over the page boundary says "y 1 más"."""
    for number in range(records.PAGE_SIZE + 1):
        add(session, people, MEETING, f"meeting {number}")

    card = build(session, MEETING)

    assert len(card.rows) == records.PAGE_SIZE
    assert card.more == "y 1 más"


def test_kind_records_tone_defaults_to_primary():
    view = stats_jira_view.KindRecords("heading-id", "Heading", 0, [], None)

    assert view.tone is stats_jira_view.CardTone.PRIMARY
