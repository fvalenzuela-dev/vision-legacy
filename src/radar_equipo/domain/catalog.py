"""Catalog of people and areas: validation, duplicate detection and (de)activation.

Entries are never deleted; they are deactivated so the history keeps its references.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from radar_equipo.messages import (
    DUPLICATE_JIRA_ACCOUNT_MESSAGE,
    DUPLICATE_NAME_MESSAGE,
    INVALID_JIRA_ACCOUNT_MESSAGE,
    INVALID_NAME_MESSAGE,
    NOT_FOUND_MESSAGE,
)
from radar_equipo.models import NAME_MAX_LENGTH, Area, Person

type CatalogEntry = Person | Area


class CatalogError(Exception):
    """Base class of every catalog domain error."""


class ValidationError(CatalogError):
    """Raised when a name or an account id is not valid."""


class DuplicateNameError(CatalogError):
    """Raised when another entry already uses the name, ignoring case."""


class DuplicateJiraAccountError(CatalogError):
    """Raised when another person already has the Jira account id."""


class NotFoundError(CatalogError):
    """Raised when the requested entry does not exist."""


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


def _get_entry[T: CatalogEntry](session: Session, model: type[T], entry_id: int) -> T:
    """Return the entry with ``entry_id`` or raise ``NotFoundError``."""
    entry = session.get(model, entry_id)
    if entry is None:
        raise NotFoundError(NOT_FOUND_MESSAGE)
    return entry


def _ensure_name_is_free[T: CatalogEntry](
    session: Session, model: type[T], name: str, own_id: int | None = None
) -> None:
    """Raise ``DuplicateNameError`` if another entry uses ``name``, ignoring case."""
    wanted = name.casefold()
    for entry_id, existing_name in session.execute(select(model.id, model.name)):
        if entry_id != own_id and existing_name.casefold() == wanted:
            raise DuplicateNameError(DUPLICATE_NAME_MESSAGE)


def _list_entries[T: CatalogEntry](session: Session, model: type[T], active_only: bool) -> list[T]:
    """Return the entries of ``model`` ordered by name."""
    query = select(model).order_by(model.name)
    if active_only:
        query = query.where(model.active.is_(True))
    return list(session.scalars(query))


def _set_active[T: CatalogEntry](
    session: Session, model: type[T], entry_id: int, active: bool
) -> T:
    """Set the ``active`` flag of an entry without touching any other data."""
    entry = _get_entry(session, model, entry_id)
    entry.active = active
    session.commit()
    return entry


def _create_entry[T: CatalogEntry](session: Session, model: type[T], raw_name: str) -> T:
    """Validate the name, check duplicates and persist a new active entry."""
    name = normalize_name(raw_name)
    _ensure_name_is_free(session, model, name)
    entry = model(name=name)
    session.add(entry)
    session.commit()
    return entry


def _rename_entry[T: CatalogEntry](
    session: Session, model: type[T], entry_id: int, raw_name: str
) -> T:
    """Validate the new name and apply it to an existing entry (not yet committed)."""
    entry = _get_entry(session, model, entry_id)
    name = normalize_name(raw_name)
    _ensure_name_is_free(session, model, name, own_id=entry.id)
    entry.name = name
    return entry


def _normalize_optional(value: str | None) -> str | None:
    """Trim a free-text value, turning blank text into ``None``."""
    if value is None:
        return None
    return value.strip() or None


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
    person = _create_entry(session, Person, name)
    person.email = _normalize_optional(email)
    session.commit()
    return person


def update_person(session: Session, person_id: int, name: str, email: str | None = None) -> Person:
    """Change the name and email of a person.

    Args:
        session: Database session.
        person_id: Id of the person to edit.
        name: New name; trimmed and unique ignoring case.
        email: New email; blank text or ``None`` clears it.

    Returns:
        The updated person.

    Raises:
        NotFoundError: If the person does not exist.
        ValidationError: If the name is empty or longer than 100 characters.
        DuplicateNameError: If another person has the same name, ignoring case.
    """
    person = _rename_entry(session, Person, person_id, name)
    person.email = _normalize_optional(email)
    session.commit()
    return person


def set_jira_account_id(session: Session, person_id: int, account_id: str | None) -> Person:
    """Assign or remove the Jira account id of a person.

    Args:
        session: Database session.
        person_id: Id of the person.
        account_id: Jira account id; ``None`` removes it.

    Returns:
        The updated person.

    Raises:
        NotFoundError: If the person does not exist.
        ValidationError: If ``account_id`` is blank text.
        DuplicateJiraAccountError: If another person already has that account id.
    """
    person = _get_entry(session, Person, person_id)
    if account_id is not None:
        account_id = account_id.strip()
        if not account_id:
            raise ValidationError(INVALID_JIRA_ACCOUNT_MESSAGE)
        owner_id = session.scalar(select(Person.id).where(Person.jira_account_id == account_id))
        if owner_id is not None and owner_id != person.id:
            raise DuplicateJiraAccountError(DUPLICATE_JIRA_ACCOUNT_MESSAGE)
    person.jira_account_id = account_id
    session.commit()
    return person


def deactivate_person(session: Session, person_id: int) -> Person:
    """Deactivate a person, keeping all their data.

    Raises:
        NotFoundError: If the person does not exist.
    """
    return _set_active(session, Person, person_id, active=False)


def activate_person(session: Session, person_id: int) -> Person:
    """Activate a person again.

    Raises:
        NotFoundError: If the person does not exist.
    """
    return _set_active(session, Person, person_id, active=True)


def list_people(session: Session, active_only: bool = False) -> list[Person]:
    """List people ordered by name.

    Args:
        session: Database session.
        active_only: When true, inactive people are left out.

    Returns:
        The matching people.
    """
    return _list_entries(session, Person, active_only)


def create_area(session: Session, name: str) -> Area:
    """Create an active area.

    Args:
        session: Database session.
        name: Area name; trimmed and unique ignoring case.

    Returns:
        The persisted area.

    Raises:
        ValidationError: If the name is empty or longer than 100 characters.
        DuplicateNameError: If another area has the same name, ignoring case.
    """
    return _create_entry(session, Area, name)


def update_area(session: Session, area_id: int, name: str) -> Area:
    """Rename an area.

    Args:
        session: Database session.
        area_id: Id of the area to edit.
        name: New name; trimmed and unique ignoring case.

    Returns:
        The updated area.

    Raises:
        NotFoundError: If the area does not exist.
        ValidationError: If the name is empty or longer than 100 characters.
        DuplicateNameError: If another area has the same name, ignoring case.
    """
    area = _rename_entry(session, Area, area_id, name)
    session.commit()
    return area


def deactivate_area(session: Session, area_id: int) -> Area:
    """Deactivate an area, keeping all its data.

    Raises:
        NotFoundError: If the area does not exist.
    """
    return _set_active(session, Area, area_id, active=False)


def activate_area(session: Session, area_id: int) -> Area:
    """Activate an area again.

    Raises:
        NotFoundError: If the area does not exist.
    """
    return _set_active(session, Area, area_id, active=True)


def list_areas(session: Session, active_only: bool = False) -> list[Area]:
    """List areas ordered by name.

    Args:
        session: Database session.
        active_only: When true, inactive areas are left out.

    Returns:
        The matching areas.
    """
    return _list_entries(session, Area, active_only)
