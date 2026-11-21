"""Alembic environment: runs migrations against the configured SQLite database."""

from alembic import context

from radar_equipo.config import load_settings
from radar_equipo.db import create_engine_for


def run_migrations_online() -> None:
    """Run migrations with a real connection.

    The database comes from the ``db_path`` attribute set by ``upgrade_to_head`` or, when
    Alembic runs from the command line, from the application settings.
    """
    db_path = context.config.attributes.get("db_path") or load_settings().db_path
    engine = create_engine_for(db_path)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=None)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


run_migrations_online()
