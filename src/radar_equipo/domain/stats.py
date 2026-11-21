"""Team statistics over a period: person-hours, breakdowns, rankings and a weekly series.

A *person-minute* is ``duration_min`` times the number of participants of a record. Weeks are ISO
weeks, identified by their Monday. Every figure is aggregated in SQL and deleted records never
count. Ties in rankings are broken by name or key so results are stable.
"""

import datetime as dt

from pydantic import BaseModel
from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from radar_equipo.domain.periods import validate_period
from radar_equipo.domain.records import RecordKind, active_in_period
from radar_equipo.models import Area, Person, Record, RecordIssue, RecordPerson

TOP_AREAS = 5
TOP_REQUESTERS = 5
TOP_ISSUES = 10
PERCENT_DECIMALS = 1
PERCENT_BASE = 100
DAYS_PER_WEEK = 7
BLOCKED_RELATION = "blocked"
NO_PARTICIPANTS = 0
EMPTY_TEXT = ""


class KindStats(BaseModel):
    """Figures of one record kind."""

    kind: RecordKind
    count: int
    person_minutes: int
    percent: float


class TeamStats(BaseModel):
    """Totals of the whole team."""

    record_count: int
    minutes: int
    person_minutes: int
    by_kind: list[KindStats]


class MemberStats(BaseModel):
    """Figures of one team member; ``person_minutes`` of each kind are that member's minutes."""

    person_id: int
    name: str
    active: bool
    record_count: int
    minutes: int
    by_kind: list[KindStats]


class AreaStats(BaseModel):
    """Person-minutes of an area; ``area_id`` and ``name`` are ``None`` for records without area."""

    area_id: int | None
    name: str | None
    record_count: int
    person_minutes: int


class RequesterStats(BaseModel):
    """Figures of a requester, written in lowercase and without surrounding spaces."""

    requester: str
    record_count: int
    person_minutes: int


class IssueStats(BaseModel):
    """Figures of a Jira issue linked to records."""

    issue_key: str
    record_count: int
    person_minutes: int
    blocked_count: int


class WeekStats(BaseModel):
    """Person-minutes of an ISO week by kind; ``week_start`` is its Monday."""

    week_start: dt.date
    by_kind: dict[RecordKind, int]


class StatsReport(BaseModel):
    """Every statistic of a period."""

    date_from: dt.date
    date_to: dt.date
    team: TeamStats
    members: list[MemberStats]
    areas: list[AreaStats]
    requesters: list[RequesterStats]
    issues: list[IssueStats]
    weekly: list[WeekStats]


class PeriodTotals(BaseModel):
    """Headline figures of a period for the screen cards."""

    record_count: int
    minutes: int
    person_minutes: int
    people_with_records: int


def _percent(part: int, total: int) -> float:
    """Return ``part`` as a percentage of ``total`` rounded to one decimal; 0 if no total."""
    if not total:
        return 0.0
    return round(part * PERCENT_BASE / total, PERCENT_DECIMALS)


def _kind_stats(figures: dict[RecordKind, tuple[int, int]]) -> list[KindStats]:
    """Build the breakdown of every kind from ``kind -> (count, person_minutes)``."""
    total = sum(person_minutes for _, person_minutes in figures.values())
    breakdown = []
    for kind in RecordKind:
        count, person_minutes = figures.get(kind, (0, 0))
        breakdown.append(
            KindStats(
                kind=kind,
                count=count,
                person_minutes=person_minutes,
                percent=_percent(person_minutes, total),
            )
        )
    return breakdown


_PARTICIPANTS = (
    select(RecordPerson.record_id.label("record_id"), func.count().label("participants"))
    .group_by(RecordPerson.record_id)
    .subquery()
)
_PERSON_MINUTES = func.sum(
    Record.duration_min * func.coalesce(_PARTICIPANTS.c.participants, NO_PARTICIPANTS)
)


def _team(session: Session, date_from: dt.date, date_to: dt.date) -> TeamStats:
    """Compute the team totals and the breakdown by kind."""
    rows = session.execute(
        select(
            Record.kind,
            func.count(Record.id),
            func.sum(Record.duration_min),
            _PERSON_MINUTES,
        )
        .outerjoin(_PARTICIPANTS, _PARTICIPANTS.c.record_id == Record.id)
        .where(active_in_period(date_from, date_to))
        .group_by(Record.kind)
    ).all()
    figures = {RecordKind(kind): (count, pm) for kind, count, _, pm in rows}
    return TeamStats(
        record_count=sum(count for count, _ in figures.values()),
        minutes=sum(minutes for _, _, minutes, _ in rows),
        person_minutes=sum(pm for _, pm in figures.values()),
        by_kind=_kind_stats(figures),
    )


def _members(session: Session, date_from: dt.date, date_to: dt.date) -> list[MemberStats]:
    """Compute the figures of active people and of inactive ones with records in the period."""
    rows = session.execute(
        select(
            Person.id,
            Person.name,
            Person.active,
            Record.kind,
            func.count(Record.id),
            func.sum(Record.duration_min),
        )
        .select_from(Person)
        .outerjoin(RecordPerson, RecordPerson.person_id == Person.id)
        .outerjoin(
            Record,
            and_(Record.id == RecordPerson.record_id, active_in_period(date_from, date_to)),
        )
        .group_by(Person.id, Record.kind)
        .order_by(Person.name, Person.id)
    ).all()
    people: dict[int, tuple[str, bool, dict[RecordKind, tuple[int, int]]]] = {}
    for person_id, name, active, kind, count, minutes in rows:
        _, _, figures = people.setdefault(person_id, (name, active, {}))
        if kind is not None:
            figures[RecordKind(kind)] = (count, minutes)
    return [
        MemberStats(
            person_id=person_id,
            name=name,
            active=active,
            record_count=sum(count for count, _ in figures.values()),
            minutes=sum(minutes for _, minutes in figures.values()),
            by_kind=_kind_stats(figures),
        )
        for person_id, (name, active, figures) in people.items()
        if active or figures
    ]


def _areas(session: Session, date_from: dt.date, date_to: dt.date) -> list[AreaStats]:
    """Compute the top areas by person-minutes."""
    rows = session.execute(
        select(Record.area_id, Area.name, func.count(Record.id), _PERSON_MINUTES)
        .outerjoin(_PARTICIPANTS, _PARTICIPANTS.c.record_id == Record.id)
        .outerjoin(Area, Area.id == Record.area_id)
        .where(active_in_period(date_from, date_to))
        .group_by(Record.area_id, Area.name)
        .order_by(_PERSON_MINUTES.desc(), Area.name, Record.area_id)
        .limit(TOP_AREAS)
    ).all()
    return [
        AreaStats(area_id=area_id, name=name, record_count=count, person_minutes=pm)
        for area_id, name, count, pm in rows
    ]


def _requesters(session: Session, date_from: dt.date, date_to: dt.date) -> list[RequesterStats]:
    """Compute the top requesters by record count and person-minutes, ignoring blank ones."""
    requester = func.lower(func.trim(Record.requester))
    count = func.count(Record.id)
    rows = session.execute(
        select(requester, count, _PERSON_MINUTES)
        .outerjoin(_PARTICIPANTS, _PARTICIPANTS.c.record_id == Record.id)
        .where(active_in_period(date_from, date_to), requester != EMPTY_TEXT)
        .group_by(requester)
        .order_by(count.desc(), _PERSON_MINUTES.desc(), requester)
        .limit(TOP_REQUESTERS)
    ).all()
    return [
        RequesterStats(requester=name, record_count=total, person_minutes=pm)
        for name, total, pm in rows
    ]


def _issues(session: Session, date_from: dt.date, date_to: dt.date) -> list[IssueStats]:
    """Compute the top issues by record count and person-minutes."""
    count = func.count(RecordIssue.record_id)
    blocked = func.sum(case((RecordIssue.relation == BLOCKED_RELATION, 1), else_=0))
    rows = session.execute(
        select(RecordIssue.issue_key, count, _PERSON_MINUTES, blocked)
        .join(Record, Record.id == RecordIssue.record_id)
        .outerjoin(_PARTICIPANTS, _PARTICIPANTS.c.record_id == Record.id)
        .where(active_in_period(date_from, date_to))
        .group_by(RecordIssue.issue_key)
        .order_by(count.desc(), _PERSON_MINUTES.desc(), RecordIssue.issue_key)
        .limit(TOP_ISSUES)
    ).all()
    return [
        IssueStats(
            issue_key=key, record_count=total, person_minutes=pm, blocked_count=blocked_total
        )
        for key, total, pm, blocked_total in rows
    ]


def _monday(day: dt.date) -> dt.date:
    """Return the Monday of the ISO week of ``day``."""
    return day - dt.timedelta(days=day.weekday())


def _weekly(session: Session, date_from: dt.date, date_to: dt.date) -> list[WeekStats]:
    """Compute person-minutes by kind for every ISO week of the period, empty weeks included."""
    rows = session.execute(
        select(Record.date, Record.kind, _PERSON_MINUTES)
        .outerjoin(_PARTICIPANTS, _PARTICIPANTS.c.record_id == Record.id)
        .where(active_in_period(date_from, date_to))
        .group_by(Record.date, Record.kind)
    ).all()
    first_week = _monday(date_from)
    weeks: dict[dt.date, dict[RecordKind, int]] = {
        first_week + dt.timedelta(days=offset): dict.fromkeys(RecordKind, 0)
        for offset in range(0, (date_to - first_week).days + 1, DAYS_PER_WEEK)
    }
    for day, kind, pm in rows:
        weeks[_monday(day)][RecordKind(kind)] += pm
    return [WeekStats(week_start=start, by_kind=by_kind) for start, by_kind in weeks.items()]


def compute_stats(session: Session, date_from: dt.date, date_to: dt.date) -> StatsReport:
    """Compute every statistic of a period.

    Args:
        session: Database session.
        date_from: First day of the period (inclusive).
        date_to: Last day of the period (inclusive).

    Returns:
        The team totals, per-member figures, rankings and weekly series.

    Raises:
        InvalidPeriodError: If the period is reversed or longer than two years.
    """
    validate_period(date_from, date_to)
    return StatsReport(
        date_from=date_from,
        date_to=date_to,
        team=_team(session, date_from, date_to),
        members=_members(session, date_from, date_to),
        areas=_areas(session, date_from, date_to),
        requesters=_requesters(session, date_from, date_to),
        issues=_issues(session, date_from, date_to),
        weekly=_weekly(session, date_from, date_to),
    )


def period_totals(report: StatsReport) -> PeriodTotals:
    """Derive the headline totals of a period from its report, without recomputing figures.

    Args:
        report: Statistics of the period.

    Returns:
        Team totals plus the number of people with at least one record in the period.
    """
    return PeriodTotals(
        record_count=report.team.record_count,
        minutes=report.team.minutes,
        person_minutes=report.team.person_minutes,
        people_with_records=sum(1 for member in report.members if member.record_count),
    )
