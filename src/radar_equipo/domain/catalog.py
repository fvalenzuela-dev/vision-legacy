"""Catalog of people: validation, duplicate detection and (de)activation.

People are never deleted; they are deactivated so the history keeps its references.
"""

from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.orm import Session

from radar_equipo.messages import (
    DUPLICATE_NAME_MESSAGE,
    INVALID_NAME_MESSAGE,
    NOT_FOUND_MESSAGE,
)
from radar_equipo.models import NAME_MAX_LENGTH, Person


class PeopleStatus(StrEnum):
    """Closed set of status filters of the people grid."""

    ALL = "all"
    ACTIVE = "active"
    INACTIVE = "inactive"


class PeopleSort(StrEnum):
    """Closed set of sort columns of the people grid."""

    NAME = "name"
    ACCOUNT = "account"
    STATUS = "status"


class SortOrder(StrEnum):
    """Sort direction of the people grid."""

    ASC = "asc"
    DESC = "desc"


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


def _name_key(person: Person) -> tuple[str, int]:
    """Sort key by name ignoring case, then by id."""
    return person.name.casefold(), person.id


def _has_account(person: Person) -> bool:
    """Whether the person has an email or a Jira account id to show and sort by."""
    return bool(person.email or person.jira_account_id)


def _account_key(person: Person) -> str:
    """Sort key by email or, when missing, by Jira account id; only for ``_has_account``."""
    return (person.email or person.jira_account_id or "").casefold()


def people_grid(
    session: Session, status: PeopleStatus, sort: PeopleSort, order: SortOrder
) -> list[Person]:
    """List people for the settings grid, filtered by status and sorted in Python.

    Names, emails and account ids are compared ignoring case. Ties are broken by name and then by
    id, always ascending: the ascending name order is applied first and the stable sort keeps it
    for equal keys, also when ``order`` is descending. With ``PeopleSort.ACCOUNT`` the people without an email and without a
    Jira account id always come last. With ``PeopleSort.STATUS`` and ascending order the active
    people come first.

    Args:
        session: Database session.
        status: Which people to keep.
        sort: Column to sort by.
        order: Sort direction.

    Returns:
        The matching people in the requested order.
    """
    people = list_people(session)
    if status is not PeopleStatus.ALL:
        wanted = status is PeopleStatus.ACTIVE
        people = [person for person in people if person.active is wanted]
    people.sort(key=_name_key)
    descending = order is SortOrder.DESC
    if sort is PeopleSort.NAME:
        people.sort(key=_name_key, reverse=descending)
    elif sort is PeopleSort.ACCOUNT:
        with_account = [person for person in people if _has_account(person)]
        without_account = [person for person in people if not _has_account(person)]
        with_account.sort(key=_account_key, reverse=descending)
        people = with_account + without_account
    else:
        people.sort(key=lambda person: not person.active, reverse=descending)
    return people
