"""SQLite engine (WAL, foreign keys), session factory and Alembic migrations."""

from pathlib import Path
from sqlite3 import Connection as SQLiteConnection
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session, sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ALEMBIC_TOML_FILE = PROJECT_ROOT / "pyproject.toml"
DB_PATH_ATTRIBUTE = "db_path"
HEAD_REVISION = "head"
SQLITE_DRIVER = "sqlite"
WAL_PRAGMA = "PRAGMA journal_mode=WAL"
FOREIGN_KEYS_PRAGMA = "PRAGMA foreign_keys=ON"


def _apply_pragmas(dbapi_connection: SQLiteConnection, _connection_record: Any) -> None:
    """Enable WAL and foreign key enforcement on a new SQLite connection."""
    cursor = dbapi_connection.cursor()
    cursor.execute(WAL_PRAGMA)
    cursor.execute(FOREIGN_KEYS_PRAGMA)
    cursor.close()


def create_engine_for(db_path: Path) -> Engine:
    """Create the SQLite engine, creating the parent folder when it is missing.

    Every new connection runs with ``journal_mode=WAL`` and ``foreign_keys=ON``.

    Args:
        db_path: Path of the SQLite database file.

    Returns:
        A SQLAlchemy engine bound to ``db_path``.
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(URL.create(SQLITE_DRIVER, database=str(db_path)))
    event.listen(engine, "connect", _apply_pragmas)
    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Return a session factory bound to ``engine``.

    Args:
        engine: Engine the sessions use.

    Returns:
        A ``sessionmaker`` producing sessions bound to ``engine``.
    """
    return sessionmaker(bind=engine)


def upgrade_to_head(db_path: Path) -> None:
    """Apply every pending Alembic migration to the database at ``db_path``.

    Running it more than once is safe: already applied migrations are skipped.

    Args:
        db_path: Path of the SQLite database file; created if it does not exist.
    """
    config = Config(toml_file=str(ALEMBIC_TOML_FILE))
    config.attributes[DB_PATH_ATTRIBUTE] = db_path
    command.upgrade(config, HEAD_REVISION)
