"""SQLAlchemy declarative models for the MVP tables."""

from datetime import UTC, date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

KIND_VALUES = ("meeting", "emergency", "unofficial")
RELATION_VALUES = ("related", "blocked")
MIN_DURATION_MIN = 1
MAX_DURATION_MIN = 1440
NAME_MAX_LENGTH = 100
JIRA_ACCOUNT_ID_MAX_LENGTH = 100
EMAIL_MAX_LENGTH = 254
ISSUE_KEY_MAX_LENGTH = 50
CACHE_KEY_LENGTH = 64
REQUESTER_MAX_LENGTH = 200
FILTER_LABEL_MAX_LENGTH = 200


def utc_now() -> datetime:
    """Return the current UTC time as a naive datetime.

    Columns are ``DateTime`` without time zone and every stored value is UTC, so reads from the
    database and values from this function compare without offset errors.
    """
    return datetime.now(UTC).replace(tzinfo=None)


def _in_list(column: str, values: tuple[str, ...]) -> str:
    """Build the SQL ``column IN (...)`` expression for a ``CHECK`` constraint."""
    quoted = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({quoted})"


class Base(DeclarativeBase):
    """Declarative base of every model."""


class Person(Base):
    """Team member who can take part in records."""

    __tablename__ = "person"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH), unique=True)
    email: Mapped[str | None] = mapped_column(String(EMAIL_MAX_LENGTH))
    jira_account_id: Mapped[str | None] = mapped_column(
        String(JIRA_ACCOUNT_ID_MAX_LENGTH), unique=True
    )
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class Area(Base):
    """Area that originates interruptions."""

    __tablename__ = "area"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH), unique=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Record(Base):
    """Meeting, emergency or unofficial task logged for the team."""

    __tablename__ = "record"
    __table_args__ = (
        CheckConstraint(_in_list("kind", KIND_VALUES), name="ck_record_kind"),
        CheckConstraint(
            f"duration_min BETWEEN {MIN_DURATION_MIN} AND {MAX_DURATION_MIN}",
            name="ck_record_duration_min",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))
    date: Mapped[date] = mapped_column(Date)
    duration_min: Mapped[int] = mapped_column(Integer)
    requester: Mapped[str | None] = mapped_column(String(REQUESTER_MAX_LENGTH))
    area_id: Mapped[int | None] = mapped_column(ForeignKey("area.id"))
    impact: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime)


class RecordPerson(Base):
    """Participation of a person in a record."""

    __tablename__ = "record_person"

    record_id: Mapped[int] = mapped_column(ForeignKey("record.id"), primary_key=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("person.id"), primary_key=True)


class RecordIssue(Base):
    """Jira issue linked to a record."""

    __tablename__ = "record_issue"
    __table_args__ = (
        CheckConstraint(_in_list("relation", RELATION_VALUES), name="ck_record_issue_relation"),
    )

    record_id: Mapped[int] = mapped_column(ForeignKey("record.id"), primary_key=True)
    issue_key: Mapped[str] = mapped_column(String(ISSUE_KEY_MAX_LENGTH), primary_key=True)
    relation: Mapped[str] = mapped_column(String(20))


class JiraSnapshot(Base):
    """Cached Jira search result, keyed by the hash of the final JQL."""

    __tablename__ = "jira_snapshot"

    cache_key: Mapped[str] = mapped_column(String(CACHE_KEY_LENGTH), primary_key=True)
    filter_label: Mapped[str] = mapped_column(String(FILTER_LABEL_MAX_LENGTH))
    final_jql: Mapped[str] = mapped_column(Text)
    fetched_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[datetime] = mapped_column(DateTime)
    success: Mapped[bool] = mapped_column(Boolean)
    error: Mapped[str | None] = mapped_column(Text)
    issues_json: Mapped[str | None] = mapped_column(Text)
