"""Synchronization of the people catalog with the Jira users of a project.

People are matched only by Jira account id. New accounts are created inactive; nobody is deleted,
deactivated or linked to a manual entry. The whole run is one transaction.
"""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from radar_equipo.domain import catalog
from radar_equipo.jira.client import JiraUser
from radar_equipo.models import NAME_MAX_LENGTH, Person

SHORT_ID_LENGTH = 6
SUFFIX_TEMPLATE = " ({tag})"


@dataclass(frozen=True)
class SyncResult:
    """Counts of a synchronization run."""

    created: int
    updated: int
    unchanged: int
    skipped: int


def _with_suffix(base: str, tag: str) -> str | None:
    """Append ``(tag)`` to ``base``, cutting the base to fit; ``None`` if nothing fits."""
    suffix = SUFFIX_TEMPLATE.format(tag=tag)
    room = NAME_MAX_LENGTH - len(suffix)
    if room < 1:
        return None
    return base[:room].rstrip() + suffix


def _candidate_names(user: JiraUser) -> list[str]:
    """Return the names to try for a user, from the plain one to the most specific."""
    base = user.display_name.strip()[:NAME_MAX_LENGTH].rstrip() or user.account_id[:NAME_MAX_LENGTH]
    suffixed = (
        _with_suffix(base, user.account_id[-SHORT_ID_LENGTH:]),
        _with_suffix(base, user.account_id),
    )
    return [base, *(name for name in suffixed if name is not None)]


def _free_name(session: Session, user: JiraUser, own_id: int | None) -> str | None:
    """Return the first candidate name no other person uses, or ``None``."""
    for name in _candidate_names(user):
        if not catalog.name_is_taken(session, Person, name, own_id):
            return name
    return None


def _update_person(person: Person, name: str, email: str | None) -> bool:
    """Apply a new name and, if Jira has one, an email; return whether anything changed."""
    new_email = email if email is not None else person.email
    changed = person.name != name or person.email != new_email
    person.name = name
    person.email = new_email
    return changed


def sync_people(session: Session, users: list[JiraUser]) -> SyncResult:
    """Create or update people from Jira users, in a single transaction.

    Users are processed ordered by account id and each account id once. An existing person
    (same ``jira_account_id``) gets the Jira name and, if Jira provides one, the email; its
    ``active`` flag is never touched. A new account becomes an inactive person. A name already used
    by someone else gets the last six characters of the account id as a suffix, then the whole
    account id; if that is taken too, the user is skipped. People absent from ``users`` stay as
    they are.

    Args:
        session: Database session; committed on success and rolled back on any failure.
        users: Jira users of the project.

    Returns:
        How many people were created, updated, left unchanged and skipped.

    Raises:
        Exception: Any database error, after rolling the transaction back.
    """
    by_account = {user.account_id: user for user in reversed(users)}
    existing = {
        person.jira_account_id: person
        for person in session.scalars(select(Person).where(Person.jira_account_id.is_not(None)))
    }
    counts = {"created": 0, "updated": 0, "unchanged": 0, "skipped": 0}
    try:
        for account_id in sorted(by_account):
            user = by_account[account_id]
            person = existing.get(account_id)
            name = _free_name(session, user, person.id if person else None)
            if name is None:
                counts["skipped"] += 1
            elif person is None:
                catalog.new_person(session, name, user.email, account_id, active=False)
                counts["created"] += 1
            elif _update_person(person, name, user.email):
                counts["updated"] += 1
            else:
                counts["unchanged"] += 1
        session.commit()
    except Exception:
        session.rollback()
        raise
    return SyncResult(**counts)
