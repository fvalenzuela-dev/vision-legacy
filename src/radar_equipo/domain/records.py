"""Records of meetings, emergencies and unofficial tasks: validation, persistence and queries.

Every operation that writes is atomic: it validates first and commits once at the end.
"""

import datetime as dt
import re
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from enum import StrEnum
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import BaseModel, BeforeValidator, Field, field_validator, model_validator
from sqlalchemy import ColumnElement, and_, delete, exists, select
from sqlalchemy.orm import Session

from radar_equipo.domain.catalog import CatalogError, NotFoundError
from radar_equipo.messages import (
    DUPLICATE_ISSUE_KEY_MESSAGE,
    INVALID_AREA_MESSAGE,
    INVALID_ISSUE_KEY_MESSAGE,
    INVALID_PAGE_MESSAGE,
    INVALID_PERSON_MESSAGE,
    NOT_FOUND_MESSAGE,
)
from radar_equipo.models import (
    ISSUE_KEY_MAX_LENGTH,
    MAX_DURATION_MIN,
    MIN_DURATION_MIN,
    REQUESTER_MAX_LENGTH,
    Area,
    Person,
    Record,
    RecordIssue,
    RecordPerson,
    utc_now,
)

type Clock = Callable[[], dt.datetime]

LOCAL_TIME_ZONE = ZoneInfo("America/Santiago")
PAGE_SIZE = 50
FIRST_PAGE = 1
IMPACT_MAX_LENGTH = 500
DESCRIPTION_MAX_LENGTH = 2000
MAX_ISSUES = 10
ISSUE_KEY_PATTERN = re.compile(r"[A-Z][A-Z0-9_]+-[1-9][0-9]*")


class InvalidPersonError(CatalogError):
    """Raised when a person of a record does not exist or is inactive."""


class InvalidAreaError(CatalogError):
    """Raised when the area of a record does not exist or is inactive."""


class RecordKind(StrEnum):
    """Kind of record."""

    MEETING = "meeting"
    EMERGENCY = "emergency"
    UNOFFICIAL = "unofficial"


class IssueRelation(StrEnum):
    """How an issue relates to a record."""

    RELATED = "related"
    BLOCKED = "blocked"


def _strip(value: object) -> object:
    """Trim surrounding spaces of text values, leaving any other value untouched."""
    return value.strip() if isinstance(value, str) else value


def _blank_to_none(value: object) -> object:
    """Trim text values, turning blank text into ``None``."""
    stripped = _strip(value)
    return stripped or None


class IssueLink(BaseModel):
    """Jira issue linked to a record."""

    issue_key: str
    relation: IssueRelation

    @field_validator("issue_key")
    @classmethod
    def check_issue_key(cls, value: str) -> str:
        """Uppercase the issue key and check its format and length.

        Args:
            value: Issue key as typed by the user.

        Returns:
            The normalized key.

        Raises:
            ValueError: If the key does not match ``PROJ-123`` or is too long.
        """
        issue_key = normalize_issue_key(value)
        if len(issue_key) > ISSUE_KEY_MAX_LENGTH or not ISSUE_KEY_PATTERN.fullmatch(issue_key):
            raise ValueError(INVALID_ISSUE_KEY_MESSAGE)
        return issue_key


class RecordInput(BaseModel):
    """Validated data to create or edit a record.

    A ``date`` of ``None`` means "today in Santiago" when creating and "keep the current date"
    when editing.
    """

    kind: RecordKind
    date: dt.date | None = None
    duration_min: Annotated[int, Field(ge=MIN_DURATION_MIN, le=MAX_DURATION_MIN)]
    person_ids: Annotated[list[int], Field(min_length=1)]
    area_id: int | None = None
    requester: Annotated[
        Annotated[str, Field(max_length=REQUESTER_MAX_LENGTH)] | None,
        BeforeValidator(_blank_to_none),
    ] = None
    impact: Annotated[
        Annotated[str, Field(max_length=IMPACT_MAX_LENGTH)] | None,
        BeforeValidator(_blank_to_none),
    ] = None
    description: Annotated[
        str, BeforeValidator(_strip), Field(min_length=1, max_length=DESCRIPTION_MAX_LENGTH)
    ]
    issues: Annotated[list[IssueLink], Field(max_length=MAX_ISSUES)] = []

    @field_validator("person_ids")
    @classmethod
    def drop_repeated_people(cls, value: list[int]) -> list[int]:
        """Remove repeated person ids, keeping the first occurrence order."""
        return list(dict.fromkeys(value))

    @model_validator(mode="after")
    def reject_repeated_issue_keys(self) -> RecordInput:
        """Raise ``ValueError`` if two issue links share the same key."""
        keys = [link.issue_key for link in self.issues]
        if len(set(keys)) != len(keys):
            raise ValueError(DUPLICATE_ISSUE_KEY_MESSAGE)
        return self


def normalize_issue_key(raw_key: str) -> str:
    """Trim an issue key and uppercase it (also used to normalize filters)."""
    return raw_key.strip().upper()


def santiago_today(clock: Clock = utc_now) -> dt.date:
    """Return today's date in Santiago from a clock that returns naive UTC."""
    utc_moment = clock().replace(tzinfo=dt.UTC)
    return utc_moment.astimezone(LOCAL_TIME_ZONE).date()


def _get_active_record(session: Session, record_id: int) -> Record:
    """Return a record that is not soft-deleted or raise ``NotFoundError``."""
    record = session.get(Record, record_id)
    if record is None or record.deleted_at is not None:
        raise NotFoundError(NOT_FOUND_MESSAGE)
    return record


def _ensure_people_are_valid(
    session: Session, person_ids: Iterable[int], already_linked: set[int]
) -> None:
    """Raise ``InvalidPersonError`` unless every person exists and is active or already linked."""
    wanted = set(person_ids)
    rows = session.execute(select(Person.id, Person.active).where(Person.id.in_(wanted)))
    found = {person_id: active for person_id, active in rows}
    for person_id in wanted:
        if person_id not in found or not (found[person_id] or person_id in already_linked):
            raise InvalidPersonError(INVALID_PERSON_MESSAGE)


def _ensure_area_is_valid(
    session: Session, area_id: int | None, current_area_id: int | None
) -> None:
    """Raise ``InvalidAreaError`` unless the area is empty, unchanged or exists and is active."""
    if area_id is None or area_id == current_area_id:
        return
    area = session.get(Area, area_id)
    if area is None or not area.active:
        raise InvalidAreaError(INVALID_AREA_MESSAGE)


def _replace_links(session: Session, record: Record, data: RecordInput) -> None:
    """Replace the people and issue links of a record with those of ``data``."""
    session.execute(delete(RecordPerson).where(RecordPerson.record_id == record.id))
    session.execute(delete(RecordIssue).where(RecordIssue.record_id == record.id))
    session.add_all(RecordPerson(record_id=record.id, person_id=pid) for pid in data.person_ids)
    session.add_all(
        RecordIssue(record_id=record.id, issue_key=link.issue_key, relation=link.relation.value)
        for link in data.issues
    )


def _apply_fields(record: Record, data: RecordInput) -> None:
    """Copy the scalar fields of ``data`` into ``record`` (the date is handled by the caller)."""
    record.kind = data.kind.value
    record.duration_min = data.duration_min
    record.area_id = data.area_id
    record.requester = data.requester
    record.impact = data.impact
    record.description = data.description


def create_record(session: Session, data: RecordInput, clock: Clock = utc_now) -> Record:
    """Create a record with its people and issue links.

    Args:
        session: Database session.
        data: Validated record data.
        clock: Returns the current time as naive UTC; injected for tests.

    Returns:
        The persisted record.

    Raises:
        InvalidPersonError: If a person does not exist or is inactive.
        InvalidAreaError: If the area does not exist or is inactive.
    """
    _ensure_people_are_valid(session, data.person_ids, already_linked=set())
    _ensure_area_is_valid(session, data.area_id, current_area_id=None)
    now = clock()
    record = Record(date=data.date or santiago_today(clock), created_at=now, updated_at=now)
    _apply_fields(record, data)
    session.add(record)
    session.flush()
    _replace_links(session, record, data)
    session.commit()
    return record


def update_record(
    session: Session, record_id: int, data: RecordInput, clock: Clock = utc_now
) -> Record:
    """Replace the data of a record.

    People and the area that the record already had are kept even if they were deactivated
    since. A ``date`` of ``None`` keeps the current date.

    Args:
        session: Database session.
        record_id: Id of the record to edit.
        data: Validated record data.
        clock: Returns the current time as naive UTC; injected for tests.

    Returns:
        The updated record.

    Raises:
        NotFoundError: If the record does not exist or was deleted.
        InvalidPersonError: If a new person does not exist or is inactive.
        InvalidAreaError: If a new area does not exist or is inactive.
    """
    record = _get_active_record(session, record_id)
    linked = set(
        session.scalars(select(RecordPerson.person_id).where(RecordPerson.record_id == record.id))
    )
    _ensure_people_are_valid(session, data.person_ids, already_linked=linked)
    _ensure_area_is_valid(session, data.area_id, current_area_id=record.area_id)
    _apply_fields(record, data)
    record.date = data.date or record.date
    record.updated_at = clock()
    _replace_links(session, record, data)
    session.commit()
    return record


def soft_delete_record(session: Session, record_id: int, clock: Clock = utc_now) -> Record:
    """Mark a record as deleted without removing its data.

    Args:
        session: Database session.
        record_id: Id of the record.
        clock: Returns the current time as naive UTC; injected for tests.

    Returns:
        The deleted record.

    Raises:
        NotFoundError: If the record does not exist or was already deleted.
    """
    record = _get_active_record(session, record_id)
    record.deleted_at = clock()
    session.commit()
    return record


def get_record(session: Session, record_id: int) -> Record:
    """Return a record that is not deleted.

    Args:
        session: Database session.
        record_id: Id of the record.

    Returns:
        The record.

    Raises:
        NotFoundError: If the record does not exist or was deleted.
    """
    return _get_active_record(session, record_id)


def list_records(
    session: Session,
    *,
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    kind: RecordKind | None = None,
    person_id: int | None = None,
    area_id: int | None = None,
    issue_key: str | None = None,
    page: int = FIRST_PAGE,
) -> list[Record]:
    """List records that are not deleted, newest first, in pages of 50.

    Args:
        session: Database session.
        date_from: First day to include.
        date_to: Last day to include.
        kind: Only records of this kind.
        person_id: Only records in which this person took part.
        area_id: Only records of this area.
        issue_key: Only records linked to this issue (case-insensitive).
        page: Page number, starting at 1.

    Returns:
        The records of the requested page.

    Raises:
        ValueError: If ``page`` is lower than 1.
    """
    if page < FIRST_PAGE:
        raise ValueError(INVALID_PAGE_MESSAGE)
    query = select(Record).where(Record.deleted_at.is_(None))
    if date_from is not None:
        query = query.where(Record.date >= date_from)
    if date_to is not None:
        query = query.where(Record.date <= date_to)
    if kind is not None:
        query = query.where(Record.kind == kind)
    if area_id is not None:
        query = query.where(Record.area_id == area_id)
    if person_id is not None:
        query = query.where(
            exists().where(RecordPerson.record_id == Record.id, RecordPerson.person_id == person_id)
        )
    if issue_key is not None:
        query = query.where(
            exists().where(
                RecordIssue.record_id == Record.id,
                RecordIssue.issue_key == normalize_issue_key(issue_key),
            )
        )
    query = query.order_by(Record.date.desc(), Record.id.desc())
    query = query.limit(PAGE_SIZE).offset((page - FIRST_PAGE) * PAGE_SIZE)
    return list(session.scalars(query))


def active_in_period(date_from: dt.date, date_to: dt.date) -> ColumnElement[bool]:
    """Return the condition of records that are not deleted and fall in the period (inclusive)."""
    return and_(Record.deleted_at.is_(None), Record.date >= date_from, Record.date <= date_to)


def people_names_by_record(session: Session, record_ids: Sequence[int]) -> dict[int, list[str]]:
    """Map each record id to the names of its people, ordered by name."""
    names: defaultdict[int, list[str]] = defaultdict(list)
    query = (
        select(RecordPerson.record_id, Person.name)
        .join(Person, Person.id == RecordPerson.person_id)
        .where(RecordPerson.record_id.in_(record_ids))
        .order_by(Person.name)
    )
    for record_id, name in session.execute(query):
        names[record_id].append(name)
    return names


def issue_links_by_record(
    session: Session, record_ids: Sequence[int]
) -> dict[int, list[tuple[str, str]]]:
    """Map each record id to its ``(issue_key, relation)`` pairs, ordered by key."""
    links: defaultdict[int, list[tuple[str, str]]] = defaultdict(list)
    query = (
        select(RecordIssue.record_id, RecordIssue.issue_key, RecordIssue.relation)
        .where(RecordIssue.record_id.in_(record_ids))
        .order_by(RecordIssue.issue_key)
    )
    for record_id, issue_key, relation in session.execute(query):
        links[record_id].append((issue_key, relation))
    return links


def area_names(session: Session) -> dict[int, str]:
    """Map every area id to its name."""
    return {area_id: name for area_id, name in session.execute(select(Area.id, Area.name))}
