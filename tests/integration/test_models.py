from datetime import date
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from area_sql import insert_area, read_record_area, set_record_area
from issue_sql import insert_record_issue, read_record_issues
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
OTHER_DESCRIPTION = "Edited description"
LEGACY_AREA_COLUMN = "area_id"
RECORD_ISSUE_COLUMNS = {"record_id", "issue_key", "relation"}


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


def test_area_table_still_rejects_duplicate_names_with_raw_sql(session: Session):
    insert_area(session, PERSON_NAME)

    with pytest.raises(IntegrityError):
        insert_area(session, PERSON_NAME)


def test_model_no_longer_maps_area():
    assert not hasattr(models, "Area")


def test_model_no_longer_maps_record_area_id():
    assert LEGACY_AREA_COLUMN not in models.Record.__table__.columns


def test_migrated_database_keeps_the_area_table_and_record_area_column(session: Session):
    engine = session.get_bind()
    assert isinstance(engine, Engine)

    columns = {row[1] for row in session.execute(text("PRAGMA table_info(record)"))}

    assert "area" in _table_names(engine)
    assert LEGACY_AREA_COLUMN in columns


def test_legacy_area_id_survives_orm_edit_and_logical_delete(session: Session):
    record = _make_record()
    record_id = _commit_record(session, record)
    area_id = insert_area(session, PERSON_NAME)
    set_record_area(session, record_id, area_id)
    session.expire_all()

    stored = session.get(models.Record, record_id)
    assert stored is not None
    stored.description = OTHER_DESCRIPTION
    session.commit()
    stored.deleted_at = models.utc_now()
    session.commit()

    assert read_record_area(session, record_id) == area_id


def test_new_record_leaves_legacy_area_id_null(session: Session):
    record_id = _commit_record(session, _make_record())

    assert read_record_area(session, record_id) is None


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


def test_record_issue_table_rejects_unknown_relation_with_raw_sql(session: Session):
    record_id = _commit_record(session, _make_record())

    with pytest.raises(IntegrityError):
        insert_record_issue(session, record_id, ISSUE_KEY, INVALID_RELATION)


def test_record_issue_table_rejects_same_key_twice_in_a_record_with_raw_sql(session: Session):
    record_id = _commit_record(session, _make_record())
    insert_record_issue(session, record_id, ISSUE_KEY, VALID_RELATION)

    with pytest.raises(IntegrityError):
        insert_record_issue(session, record_id, ISSUE_KEY, VALID_RELATION)


@pytest.mark.parametrize("name", ["RecordIssue", "RELATION_VALUES", "ISSUE_KEY_MAX_LENGTH"])
def test_model_no_longer_defines_record_issue_symbols(name: str):
    assert not hasattr(models, name)


def test_model_no_longer_maps_the_record_issue_table():
    assert "record_issue" not in models.Base.metadata.tables


def test_migrated_database_keeps_the_record_issue_table_and_columns(session: Session):
    engine = session.get_bind()
    assert isinstance(engine, Engine)

    columns = {row[1] for row in session.execute(text("PRAGMA table_info(record_issue)"))}

    assert "record_issue" in _table_names(engine)
    assert columns == RECORD_ISSUE_COLUMNS


def test_legacy_issue_link_survives_creating_another_record(session: Session):
    record_id = _commit_record(session, _make_record())
    insert_record_issue(session, record_id, ISSUE_KEY, VALID_RELATION)

    _commit_record(session, _make_record())

    assert read_record_issues(session, record_id) == [(ISSUE_KEY, VALID_RELATION)]


def test_legacy_issue_link_survives_orm_edit_and_logical_delete(session: Session):
    record_id = _commit_record(session, _make_record())
    insert_record_issue(session, record_id, ISSUE_KEY, VALID_RELATION)
    session.expire_all()

    stored = session.get(models.Record, record_id)
    assert stored is not None
    stored.description = OTHER_DESCRIPTION
    session.commit()
    stored.deleted_at = models.utc_now()
    session.commit()

    assert read_record_issues(session, record_id) == [(ISSUE_KEY, VALID_RELATION)]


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
