from datetime import date

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from radar_equipo.domain import catalog, people_sync, records
from radar_equipo.jira.client import JiraUser
from radar_equipo.models import Person, RecordPerson

NAME_MAX_LENGTH = 100
SUFFIX_LENGTH = len(" (abc123)")
SHORT_ID_LENGTH = 6
FULL_SUFFIX_FITS_ID_LENGTH = NAME_MAX_LENGTH - len(" ()") - 1
FAILING_ACCOUNT_ID = "zzz-fails"
FAIL_TRIGGER_SQL = (
    "CREATE TRIGGER fail_person_insert BEFORE INSERT ON person "
    f"WHEN NEW.jira_account_id = '{FAILING_ACCOUNT_ID}' "
    "BEGIN SELECT RAISE(ABORT, 'forced failure'); END"
)


def jira_user(account_id: str, display_name: str, email: str | None = None) -> JiraUser:
    """Build a Jira user."""
    return JiraUser(account_id=account_id, display_name=display_name, email=email)


def add_person(
    session: Session,
    name: str,
    account_id: str | None = None,
    *,
    active: bool = True,
    email: str | None = None,
) -> Person:
    """Persist a person with the given fields."""
    person = Person(name=name, jira_account_id=account_id, active=active, email=email)
    session.add(person)
    session.commit()
    return person


def find(session: Session, account_id: str) -> Person:
    """Return the person with the given Jira account id."""
    return session.scalars(select(Person).where(Person.jira_account_id == account_id)).one()


def snapshot(session: Session) -> list[tuple[str, str | None, str | None, bool]]:
    """Return every person as a comparable tuple, ordered by id."""
    people = session.scalars(select(Person).order_by(Person.id))
    return [(p.name, p.email, p.jira_account_id, p.active) for p in people]


def test_new_user_is_created_inactive_with_account_and_email(session: Session) -> None:
    result = people_sync.sync_people(session, [jira_user("acc-1", "Ana Gómez", "ana@acme.com")])

    person = find(session, "acc-1")
    assert (person.name, person.email, person.active) == ("Ana Gómez", "ana@acme.com", False)
    assert result == people_sync.SyncResult(created=1, updated=0, unchanged=0, skipped=0)


def test_new_user_without_email_has_no_email(session: Session) -> None:
    people_sync.sync_people(session, [jira_user("acc-1", "Ana Gómez")])

    assert find(session, "acc-1").email is None


@pytest.mark.parametrize("active", [True, False])
def test_existing_user_gets_the_new_name_and_keeps_its_status(
    session: Session, active: bool
) -> None:
    add_person(session, "Old Name", "acc-1", active=active)

    result = people_sync.sync_people(session, [jira_user("acc-1", "New Name")])

    person = find(session, "acc-1")
    assert (person.name, person.active) == ("New Name", active)
    assert result == people_sync.SyncResult(created=0, updated=1, unchanged=0, skipped=0)


def test_identical_user_is_unchanged(session: Session) -> None:
    add_person(session, "Ana Gómez", "acc-1", email="ana@acme.com")
    before = snapshot(session)

    result = people_sync.sync_people(session, [jira_user("acc-1", "Ana Gómez", "ana@acme.com")])

    assert result == people_sync.SyncResult(created=0, updated=0, unchanged=1, skipped=0)
    assert snapshot(session) == before


def test_email_from_jira_is_saved_or_updated(session: Session) -> None:
    add_person(session, "Ana", "acc-1", email="old@acme.com")
    add_person(session, "Luis", "acc-2")

    result = people_sync.sync_people(
        session, [jira_user("acc-1", "Ana", "new@acme.com"), jira_user("acc-2", "Luis", "l@a.com")]
    )

    assert find(session, "acc-1").email == "new@acme.com"
    assert find(session, "acc-2").email == "l@a.com"
    assert result.updated == 2


def test_missing_email_in_jira_keeps_the_previous_one(session: Session) -> None:
    add_person(session, "Ana", "acc-1", email="old@acme.com")

    result = people_sync.sync_people(session, [jira_user("acc-1", "Ana", None)])

    assert find(session, "acc-1").email == "old@acme.com"
    assert result.unchanged == 1


def test_people_missing_from_jira_are_left_untouched(session: Session) -> None:
    add_person(session, "Gone Active", "acc-gone", active=True, email="g@acme.com")
    add_person(session, "Gone Inactive", "acc-gone-2", active=False)
    before = snapshot(session)

    result = people_sync.sync_people(session, [jira_user("acc-new", "Newcomer")])

    assert snapshot(session)[: len(before)] == before
    assert result.created == 1


def test_people_with_records_are_never_removed_or_broken(session: Session) -> None:
    keeper = add_person(session, "Keeper", "acc-keep")
    record = records.create_record(
        session,
        records.RecordInput(
            kind="meeting",
            date=date(2026, 11, 10),
            duration_min=30,
            description="Review",
            person_ids=[keeper.id],
        ),
    )

    people_sync.sync_people(session, [jira_user("acc-keep", "Keeper Renamed")])

    assert find(session, "acc-keep").name == "Keeper Renamed"
    links = session.scalars(select(RecordPerson).where(RecordPerson.record_id == record.id)).all()
    assert [link.person_id for link in links] == [keeper.id]


def test_name_taken_by_another_account_gets_the_last_six_characters_suffix(
    session: Session,
) -> None:
    add_person(session, "Ana Gómez", "other-1")

    people_sync.sync_people(session, [jira_user("xyzabc123", "Ana Gómez")])

    assert find(session, "xyzabc123").name == "Ana Gómez (abc123)"


def test_name_and_short_suffix_taken_falls_back_to_the_full_account_id(session: Session) -> None:
    add_person(session, "Ana Gómez", "other-1")
    add_person(session, "Ana Gómez (abc123)", "other-2")

    people_sync.sync_people(session, [jira_user("xyzabc123", "Ana Gómez")])

    assert find(session, "xyzabc123").name == "Ana Gómez (xyzabc123)"


def test_user_is_skipped_when_every_candidate_name_is_taken(session: Session) -> None:
    add_person(session, "Ana Gómez", "other-1")
    add_person(session, "Ana Gómez (abc123)", "other-2")
    add_person(session, "Ana Gómez (xyzabc123)", "other-3")

    result = people_sync.sync_people(session, [jira_user("xyzabc123", "Ana Gómez")])

    assert result == people_sync.SyncResult(created=0, updated=0, unchanged=0, skipped=1)
    assert session.scalars(select(Person).where(Person.jira_account_id == "xyzabc123")).all() == []


def test_full_account_id_suffix_that_just_fits_cuts_the_base_to_one_character(
    session: Session,
) -> None:
    account_id = "k" * (FULL_SUFFIX_FITS_ID_LENGTH - SHORT_ID_LENGTH) + "abc123"
    add_person(session, "Ana", "other-1")
    add_person(session, "Ana (abc123)", "other-2")

    people_sync.sync_people(session, [jira_user(account_id, "Ana")])

    name = find(session, account_id).name
    assert name == f"A ({account_id})"
    assert len(name) == NAME_MAX_LENGTH


def test_full_account_id_suffix_that_does_not_fit_is_discarded_and_the_user_skipped(
    session: Session,
) -> None:
    account_id = "k" * (FULL_SUFFIX_FITS_ID_LENGTH + 1 - SHORT_ID_LENGTH) + "abc123"
    add_person(session, "Ana", "other-1")
    add_person(session, "Ana (abc123)", "other-2")

    result = people_sync.sync_people(session, [jira_user(account_id, "Ana")])

    assert result == people_sync.SyncResult(created=0, updated=0, unchanged=0, skipped=1)
    assert session.scalars(select(Person).where(Person.jira_account_id == account_id)).all() == []


def test_name_clash_ignores_case(session: Session) -> None:
    add_person(session, "ana gómez", "other-1")

    people_sync.sync_people(session, [jira_user("xyzabc123", "ANA GÓMEZ")])

    assert find(session, "xyzabc123").name == "ANA GÓMEZ (abc123)"


@pytest.mark.parametrize("reverse_input", [False, True])
def test_two_users_with_the_same_name_are_ordered_by_account_id_and_stable(
    session: Session, reverse_input: bool
) -> None:
    users = [jira_user("acc-a-654321", "Ana Gómez"), jira_user("acc-b-123456", "Ana Gómez")]
    if reverse_input:
        users.reverse()

    first = people_sync.sync_people(session, users)
    second = people_sync.sync_people(session, users)

    assert find(session, "acc-a-654321").name == "Ana Gómez"
    assert find(session, "acc-b-123456").name == "Ana Gómez (123456)"
    assert first.created == 2
    assert second == people_sync.SyncResult(created=0, updated=0, unchanged=2, skipped=0)


def test_long_display_name_is_cut_to_the_column_length(session: Session) -> None:
    people_sync.sync_people(session, [jira_user("acc-1", "x" * 150)])

    assert find(session, "acc-1").name == "x" * NAME_MAX_LENGTH


def test_long_display_name_with_suffix_stays_within_the_limit(session: Session) -> None:
    add_person(session, "x" * NAME_MAX_LENGTH, "other-1")

    people_sync.sync_people(session, [jira_user("xyzabc123", "x" * 150)])

    name = find(session, "xyzabc123").name
    assert len(name) == NAME_MAX_LENGTH
    assert name == "x" * (NAME_MAX_LENGTH - SUFFIX_LENGTH) + " (abc123)"


@pytest.mark.parametrize("display_name", ["", "   "])
def test_blank_display_name_falls_back_to_the_account_id(
    session: Session, display_name: str
) -> None:
    people_sync.sync_people(session, [jira_user("acc-1", display_name)])

    assert find(session, "acc-1").name == "acc-1"


def test_surrounding_spaces_of_the_display_name_are_trimmed(session: Session) -> None:
    people_sync.sync_people(session, [jira_user("acc-1", "  Ana  ")])

    assert find(session, "acc-1").name == "Ana"


def test_empty_list_changes_nothing(session: Session) -> None:
    add_person(session, "Ana", "acc-1")
    before = snapshot(session)

    result = people_sync.sync_people(session, [])

    assert result == people_sync.SyncResult(created=0, updated=0, unchanged=0, skipped=0)
    assert snapshot(session) == before


def test_repeated_account_id_in_the_input_is_processed_once(session: Session) -> None:
    users = [jira_user("acc-1", "Ana"), jira_user("acc-1", "Ana Again")]

    result = people_sync.sync_people(session, users)

    assert result == people_sync.SyncResult(created=1, updated=0, unchanged=0, skipped=0)
    assert [name for name, *_ in snapshot(session)] == ["Ana"]


def test_a_failure_in_the_middle_rolls_everything_back(session: Session) -> None:
    add_person(session, "Existing", "acc-0")
    session.execute(text(FAIL_TRIGGER_SQL))
    session.commit()
    before = snapshot(session)
    users = [
        jira_user("acc-0", "Existing Renamed"),
        jira_user("acc-1", "Ana"),
        jira_user(FAILING_ACCOUNT_ID, "Fails"),
    ]

    with pytest.raises(SQLAlchemyError):
        people_sync.sync_people(session, users)

    assert snapshot(session) == before


def test_manual_person_is_not_linked_and_the_user_gets_a_suffixed_name(session: Session) -> None:
    manual = catalog.create_person(session, "Luis Pérez")

    result = people_sync.sync_people(session, [jira_user("xyzabc123", "luis pérez")])

    session.refresh(manual)
    assert (manual.name, manual.jira_account_id, manual.active) == ("Luis Pérez", None, True)
    created = find(session, "xyzabc123")
    assert (created.name, created.active) == ("luis pérez (abc123)", False)
    assert result.created == 1


def test_cut_display_name_does_not_keep_a_trailing_space(session: Session) -> None:
    cut = "x" * (NAME_MAX_LENGTH - 1)
    add_person(session, cut, "other-1")

    people_sync.sync_people(session, [jira_user("acc-1", cut + " y")])

    assert find(session, "acc-1").name == "x" * (NAME_MAX_LENGTH - len(" (acc-1)")) + " (acc-1)"


def test_base_cut_to_fit_the_suffix_does_not_keep_a_trailing_space(session: Session) -> None:
    prefix = "x" * (NAME_MAX_LENGTH - SUFFIX_LENGTH - 1)
    add_person(session, prefix + " y", "other-1")

    people_sync.sync_people(session, [jira_user("xyzabc123", prefix + " y")])

    assert find(session, "xyzabc123").name == prefix + " (abc123)"
