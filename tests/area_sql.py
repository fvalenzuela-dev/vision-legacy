"""Raw SQL helpers to set and read the legacy ``area`` data that the app no longer writes."""

from sqlalchemy import text
from sqlalchemy.orm import Session


def insert_area(session: Session, name: str) -> int:
    """Insert an active area with raw SQL and return its id."""
    session.execute(text("INSERT INTO area (name, active) VALUES (:name, 1)"), {"name": name})
    session.commit()
    return int(
        session.execute(text("SELECT id FROM area WHERE name = :name"), {"name": name}).one()[0]
    )


def set_record_area(session: Session, record_id: int, area_id: int) -> None:
    """Point a record at an area with raw SQL."""
    session.execute(
        text("UPDATE record SET area_id = :area_id WHERE id = :record_id"),
        {"area_id": area_id, "record_id": record_id},
    )
    session.commit()


def read_record_area(session: Session, record_id: int) -> int | None:
    """Read the ``area_id`` of a record straight from the database."""
    area_id: int | None = session.scalar(
        text("SELECT area_id FROM record WHERE id = :record_id"), {"record_id": record_id}
    )
    return area_id
