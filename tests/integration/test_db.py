from pathlib import Path

from sqlalchemy import text

from radar_equipo import db

JOURNAL_MODE_QUERY = text("PRAGMA journal_mode")
FOREIGN_KEYS_QUERY = text("PRAGMA foreign_keys")
VERSION_TABLE_QUERY = text(
    "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'alembic_version'"
)
WAL_MODE = "wal"
FOREIGN_KEYS_ON = 1
DB_FILE_NAME = "radar.db"


def test_engine_enables_wal_and_foreign_keys(tmp_path: Path):
    engine = db.create_engine_for(tmp_path / DB_FILE_NAME)

    with engine.connect() as connection:
        journal_mode = connection.execute(JOURNAL_MODE_QUERY).scalar_one()
        foreign_keys = connection.execute(FOREIGN_KEYS_QUERY).scalar_one()

    assert journal_mode == WAL_MODE
    assert foreign_keys == FOREIGN_KEYS_ON
    engine.dispose()


def test_engine_enables_pragmas_on_every_new_connection(tmp_path: Path):
    engine = db.create_engine_for(tmp_path / DB_FILE_NAME)
    first = engine.raw_connection()
    second = engine.raw_connection()

    try:
        results = [
            connection.cursor().execute("PRAGMA foreign_keys").fetchone()[0]
            for connection in (first, second)
        ]
    finally:
        first.close()
        second.close()
        engine.dispose()

    assert results == [FOREIGN_KEYS_ON, FOREIGN_KEYS_ON]


def test_engine_creates_missing_parent_directory(tmp_path: Path):
    db_path = tmp_path / "missing" / "nested" / DB_FILE_NAME

    engine = db.create_engine_for(db_path)

    assert db_path.parent.is_dir()
    engine.dispose()


def test_session_factory_returns_working_sessions(tmp_path: Path):
    engine = db.create_engine_for(tmp_path / DB_FILE_NAME)
    session_factory = db.create_session_factory(engine)

    with session_factory() as session:
        foreign_keys = session.execute(FOREIGN_KEYS_QUERY).scalar_one()

    assert foreign_keys == FOREIGN_KEYS_ON
    engine.dispose()


def test_upgrade_to_head_creates_version_table(tmp_path: Path):
    db_path = tmp_path / DB_FILE_NAME

    db.upgrade_to_head(db_path)

    engine = db.create_engine_for(db_path)
    with engine.connect() as connection:
        table_name = connection.execute(VERSION_TABLE_QUERY).scalar_one_or_none()
    engine.dispose()
    assert table_name == "alembic_version"


def test_upgrade_to_head_is_idempotent(tmp_path: Path):
    db_path = tmp_path / DB_FILE_NAME

    db.upgrade_to_head(db_path)
    db.upgrade_to_head(db_path)

    assert db_path.is_file()


def test_upgrade_to_head_creates_missing_parent_directory(tmp_path: Path):
    db_path = tmp_path / "data" / DB_FILE_NAME

    db.upgrade_to_head(db_path)

    assert db_path.is_file()


def test_upgrade_to_head_handles_percent_signs_in_path(tmp_path: Path):
    db_path = tmp_path / "100%data" / DB_FILE_NAME

    db.upgrade_to_head(db_path)

    assert db_path.is_file()
