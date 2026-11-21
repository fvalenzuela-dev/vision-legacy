from datetime import date
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from radar_equipo import db, models

EXPECTED_TABLES = {
    "person",
    "area",
    "record",
    "record_person",
    "record_issue",
    "jira_snapshot",
    "alembic_version",
}
APP_TABLES = EXPECTED_TABLES - {"alembic_version"}
BASE_REVISION = "base"
VALID_KIND = "meeting"
INVALID_KIND = "party"
VALID_RELATION = "related"
INVALID_RELATION = "other"
MIN_DURATION = 1
MAX_DURATION = 1440
BELOW_MIN_DURATION = 0
ABOVE_MAX_DURATION = 1441
RECORD_DATE = date(2026, 11, 20)
ISSUE_KEY = "PROJ-123"
ACCOUNT_ID = "5b10a2844c20165700ede21g"
PERSON_NAME = "Ana Pérez"
OTHER_PERSON_NAME = "Luis Soto"
MISSING_PERSON_ID = 999
RECORD_DESCRIPTION = "Production incident"


def _table_names(engine: Engine) -> set[str]:
    return set(inspect(engine).get_table_names())


def _make_record(duration_min: int = MIN_DURATION, kind: str = VALID_KIND) -> models.Record:
    return models.Record(
        kind=kind, date=RECORD_DATE, duration_min=duration_min, description=RECORD_DESCRIPTION
    )


def _commit_record(session: Session, record: models.Record) -> int:
    session.add(record)
    session.commit()
    return record.id


def test_migration_creates_exactly_the_six_tables(session: Session):
    engine = session.get_bind()

    assert isinstance(engine, Engine)
    assert _table_names(engine) == EXPECTED_TABLES


def test_downgrade_to_base_removes_the_six_tables(session: Session, db_path: Path):
    engine = session.get_bind()
    assert isinstance(engine, Engine)
    assert APP_TABLES <= _table_names(engine)
    config = Config(toml_file=str(db.ALEMBIC_TOML_FILE))
    config.attributes[db.DB_PATH_ATTRIBUTE] = db_path
    session.close()

    command.downgrade(config, BASE_REVISION)

    assert not (APP_TABLES & _table_names(engine))


def test_person_rejects_duplicate_name(session: Session):
    session.add(models.Person(name=PERSON_NAME))
    session.commit()

    session.add(models.Person(name=PERSON_NAME))

    with pytest.raises(IntegrityError):
        session.commit()


def test_person_accepts_several_null_jira_account_ids(session: Session):
    session.add_all(
        [
            models.Person(name=PERSON_NAME, jira_account_id=None),
            models.Person(name=OTHER_PERSON_NAME, jira_account_id=None),
        ]
    )

    session.commit()

    assert session.query(models.Person).count() == 2


def test_person_rejects_duplicate_jira_account_id(session: Session):
    session.add(models.Person(name=PERSON_NAME, jira_account_id=ACCOUNT_ID))
    session.commit()

    session.add(models.Person(name=OTHER_PERSON_NAME, jira_account_id=ACCOUNT_ID))

    with pytest.raises(IntegrityError):
        session.commit()


def test_person_defaults_to_active_with_creation_time(session: Session):
    person = models.Person(name=PERSON_NAME)
    session.add(person)
    session.commit()

    assert person.active is True
    assert person.created_at is not None


def test_area_rejects_duplicate_name(session: Session):
    session.add(models.Area(name=PERSON_NAME))
    session.commit()

    session.add(models.Area(name=PERSON_NAME))

    with pytest.raises(IntegrityError):
        session.commit()


@pytest.mark.parametrize("duration_min", [BELOW_MIN_DURATION, ABOVE_MAX_DURATION])
def test_record_rejects_duration_out_of_range(session: Session, duration_min: int):
    session.add(_make_record(duration_min=duration_min))

    with pytest.raises(IntegrityError):
        session.commit()


@pytest.mark.parametrize("duration_min", [MIN_DURATION, MAX_DURATION])
def test_record_accepts_duration_limits(session: Session, duration_min: int):
    record = _make_record(duration_min=duration_min)

    record_id = _commit_record(session, record)

    assert session.get(models.Record, record_id) is not None


def test_record_rejects_missing_description(session: Session):
    session.add(models.Record(kind=VALID_KIND, date=RECORD_DATE, duration_min=MIN_DURATION))

    with pytest.raises(IntegrityError):
        session.commit()


def test_record_rejects_unknown_kind(session: Session):
    session.add(_make_record(kind=INVALID_KIND))

    with pytest.raises(IntegrityError):
        session.commit()


def test_record_issue_rejects_unknown_relation(session: Session):
    record_id = _commit_record(session, _make_record())
    session.add(
        models.RecordIssue(record_id=record_id, issue_key=ISSUE_KEY, relation=INVALID_RELATION)
    )

    with pytest.raises(IntegrityError):
        session.commit()


def test_record_issue_rejects_same_key_twice_in_a_record(session: Session):
    record_id = _commit_record(session, _make_record())
    session.add(
        models.RecordIssue(record_id=record_id, issue_key=ISSUE_KEY, relation=VALID_RELATION)
    )
    session.commit()

    session.add(
        models.RecordIssue(record_id=record_id, issue_key=ISSUE_KEY, relation=VALID_RELATION)
    )

    with pytest.raises(IntegrityError):
        session.commit()


def test_record_person_rejects_missing_person(session: Session):
    record_id = _commit_record(session, _make_record())
    session.add(models.RecordPerson(record_id=record_id, person_id=MISSING_PERSON_ID))

    with pytest.raises(IntegrityError):
        session.commit()


def test_record_person_rejects_duplicate_pair(session: Session):
    person = models.Person(name=PERSON_NAME)
    session.add(person)
    record_id = _commit_record(session, _make_record())
    session.add(models.RecordPerson(record_id=record_id, person_id=person.id))
    session.commit()

    session.add(models.RecordPerson(record_id=record_id, person_id=person.id))

    with pytest.raises(IntegrityError):
        session.commit()


def test_jira_snapshot_round_trips_issues_json_as_text(session: Session):
    snapshot = models.JiraSnapshot(
        cache_key="abc",
        filter_label="open",
        final_jql="project = X",
        fetched_at=models.utc_now(),
        used_at=models.utc_now(),
        success=True,
        issues_json='[{"key": "PROJ-1"}]',
    )
    session.add(snapshot)
    session.commit()
    session.expire_all()

    stored = session.get(models.JiraSnapshot, "abc")

    assert stored is not None
    assert stored.issues_json == '[{"key": "PROJ-1"}]'
    assert stored.error is None


def test_jira_account_id_column_uses_its_own_length_constant():
    column = models.Person.__table__.c.jira_account_id

    assert column.type.length == models.JIRA_ACCOUNT_ID_MAX_LENGTH


def test_utc_now_returns_a_naive_datetime():
    assert models.utc_now().tzinfo is None


def test_stored_datetime_can_be_compared_with_utc_now_after_reading(session: Session):
    person = models.Person(name=PERSON_NAME)
    session.add(person)
    session.commit()
    session.expire_all()

    stored = session.get(models.Person, person.id)

    assert stored is not None
    assert stored.created_at <= models.utc_now()
