"""Raw SQL helpers to set and read the legacy ``record_issue`` data that the app no longer uses."""

from sqlalchemy import text
from sqlalchemy.orm import Session


def insert_record_issue(session: Session, record_id: int, issue_key: str, relation: str) -> None:
    """Link an issue to a record with raw SQL."""
    session.execute(
        text(
            "INSERT INTO record_issue (record_id, issue_key, relation) "
            "VALUES (:record_id, :issue_key, :relation)"
        ),
        {"record_id": record_id, "issue_key": issue_key, "relation": relation},
    )
    session.commit()


def read_record_issues(session: Session, record_id: int) -> list[tuple[str, str]]:
    """Read the ``(issue_key, relation)`` pairs of a record straight from the database."""
    rows = session.execute(
        text(
            "SELECT issue_key, relation FROM record_issue "
            "WHERE record_id = :record_id ORDER BY issue_key"
        ),
        {"record_id": record_id},
    ).all()
    return [(str(key), str(relation)) for key, relation in rows]
