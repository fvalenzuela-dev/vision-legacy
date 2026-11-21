"""Test helper to link a person to a Jira account without a production code path for it."""

from sqlalchemy import update
from sqlalchemy.orm import Session

from radar_equipo.models import Person


def set_account(session: Session, person_id: int, account_id: str) -> None:
    """Store the Jira account id of a person, as the synchronization would."""
    session.execute(update(Person).where(Person.id == person_id).values(jira_account_id=account_id))
    session.commit()
