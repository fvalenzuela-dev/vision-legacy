"""Catalog of people: validation, duplicate detection and (de)activation.

People are never deleted; they are deactivated so the history keeps its references.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from radar_equipo.messages import (
    DUPLICATE_NAME_MESSAGE,
    INVALID_NAME_MESSAGE,
    NOT_FOUND_MESSAGE,
)
from radar_equipo.models import NAME_MAX_LENGTH, Person


class CatalogError(Exception):
    """Base class of every catalog domain error."""


class ValidationError(CatalogError):
    """Raised when a name is not valid."""


class DuplicateNameError(CatalogError):
    """Raised when another person already uses the name, ignoring case."""


class NotFoundError(CatalogError):
    """Raised when the requested person does not exist."""


def normalize_name(raw_name: str) -> str:
    """Trim a name and check its length.

    Args:
        raw_name: Name as typed by the user.

    Returns:
        The name without surrounding spaces.

    Raises:
        ValidationError: If the trimmed name is empty or longer than 100 characters.
    """
    name = raw_name.strip()
    if not name or len(name) > NAME_MAX_LENGTH:
        raise ValidationError(INVALID_NAME_MESSAGE)
    return name


def _get_person(session: Session, person_id: int) -> Person:
    """Return the person with ``person_id`` or raise ``NotFoundError``."""
    person = session.get(Person, person_id)
    if person is None:
        raise NotFoundError(NOT_FOUND_MESSAGE)
    return person


def name_is_taken(session: Session, name: str, own_id: int | None = None) -> bool:
    """Return whether another person (not ``own_id``) uses ``name``, ignoring case."""
    wanted = name.casefold()
    return any(
        person_id != own_id and existing_name.casefold() == wanted
        for person_id, existing_name in session.execute(select(Person.id, Person.name))
    )


def _set_active(session: Session, person_id: int, active: bool) -> Person:
    """Set the ``active`` flag of a person without touching any other data."""
    person = _get_person(session, person_id)
    person.active = active
    session.commit()
    return person


def _normalize_optional(value: str | None) -> str | None:
    """Trim a free-text value, turning blank text into ``None``."""
    if value is None:
        return None
    return value.strip() or None


def new_person(
    session: Session,
    raw_name: str,
    email: str | None,
    jira_account_id: str | None,
    active: bool,
) -> Person:
    """Validate the name, check duplicates and add a new person without committing.

    Args:
        session: Database session.
        raw_name: Person name; trimmed and unique ignoring case.
        email: Email stored as given.
        jira_account_id: Jira account id stored as given.
        active: Whether the person starts active.

    Returns:
        The person added to the session.

    Raises:
        ValidationError: If the name is empty or longer than 100 characters.
        DuplicateNameError: If another person has the same name, ignoring case.
    """
    name = normalize_name(raw_name)
    if name_is_taken(session, name):
        raise DuplicateNameError(DUPLICATE_NAME_MESSAGE)
    person = Person(name=name, email=email, jira_account_id=jira_account_id, active=active)
    session.add(person)
    return person


def create_person(session: Session, name: str, email: str | None = None) -> Person:
    """Create an active person.

    Args:
        session: Database session.
        name: Person name; trimmed and unique ignoring case.
        email: Optional email; blank text is stored as ``None``.

    Returns:
        The persisted person.

    Raises:
        ValidationError: If the name is empty or longer than 100 characters.
        DuplicateNameError: If another person has the same name, ignoring case.
    """
    person = new_person(session, name, _normalize_optional(email), None, active=True)
    session.commit()
    return person


def deactivate_person(session: Session, person_id: int) -> Person:
    """Deactivate a person, keeping all their data.

    Raises:
        NotFoundError: If the person does not exist.
    """
    return _set_active(session, person_id, active=False)


def activate_person(session: Session, person_id: int) -> Person:
    """Activate a person again.

    Raises:
        NotFoundError: If the person does not exist.
    """
    return _set_active(session, person_id, active=True)


def list_people(session: Session, active_only: bool = False) -> list[Person]:
    """List people ordered by name.

    Args:
        session: Database session.
        active_only: When true, inactive people are left out.

    Returns:
        The matching people.
    """
    query = select(Person).order_by(Person.name)
    if active_only:
        query = query.where(Person.active.is_(True))
    return list(session.scalars(query))
