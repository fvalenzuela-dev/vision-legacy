from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from radar_equipo import db


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    """Path of a temporary SQLite database file, migrated by the ``session`` fixture."""
    return tmp_path / "radar.db"


@pytest.fixture
def session(db_path: Path) -> Iterator[Session]:
    """Session on a temporary SQLite database migrated to head with Alembic."""
    db.upgrade_to_head(db_path)
    engine = db.create_engine_for(db_path)
    with db.create_session_factory(engine)() as active_session:
        yield active_session
    engine.dispose()
