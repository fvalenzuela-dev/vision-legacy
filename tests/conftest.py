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


CONFIG_ENV_VARS = (
    "RADAR_PORT",
    "RADAR_DB_PATH",
    "JIRA_BASE_URL",
    "JIRA_EMAIL",
    "JIRA_API_TOKEN",
    "JIRA_JQL",
    "JIRA_PROJECT",
    "JIRA_CAMPO_FECHA",
    "JIRA_CACHE_TTL_MIN",
    "JIRA_TIMEOUT_S",
)


@pytest.fixture(autouse=True)
def clean_config_env(monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory):
    """Remove machine-level config variables so tests never read the real environment."""
    for name in CONFIG_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path_factory.mktemp("cwd"))
