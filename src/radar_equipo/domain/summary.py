"""Period summary: statistics, records and the Jira snapshot of a period, ready to export as JSON.

``PeriodSummary`` is the contract of phase 2: changing its fields requires updating that plan.
"""

import datetime as dt
from collections import defaultdict

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from radar_equipo.domain.records import Clock, IssueRelation, RecordKind
from radar_equipo.domain.stats import StatsReport, compute_stats
from radar_equipo.jira.incidents import (
    IncidentService,
    IncidentsStatus,
    IncidentsView,
    IncidentTicket,
)
from radar_equipo.jira.jql import JiraFilter
from radar_equipo.models import (
    Area,
    Person,
    Record,
    RecordIssue,
    RecordPerson,
    utc_now,
)


class SummaryIssueLink(BaseModel):
    """Jira issue linked to a record."""

    issue_key: str
    relation: IssueRelation


class SummaryRecord(BaseModel):
    """A record of the period with its people, area and issues spelled out."""

    kind: RecordKind
    date: dt.date
    duration_min: int
    people: list[str]
    area: str | None
    impact: str | None
    description: str
    requester: str | None
    issues: list[SummaryIssueLink]


class SummaryTicket(BaseModel):
    """A ticket of the Jira snapshot."""

    issue_key: str
    summary: str
    status: str
    priority: str | None
    assignee: str | None
    created: str | None
    updated: str | None
    resolved: str | None


class SummaryJira(BaseModel):
    """Tickets of the Jira snapshot of the chosen filter."""

    label: str
    tickets: list[SummaryTicket]


class SummaryMeta(BaseModel):
    """Period, filter, snapshot state, counts and generation time."""

    date_from: dt.date
    date_to: dt.date
    jira_filter: JiraFilter
    jira_status: IncidentsStatus
    snapshot_fetched_at: dt.datetime | None
    stale: bool
    record_count: int
    ticket_count: int | None
    generated_at: dt.datetime


class PeriodSummary(BaseModel):
    """Statistics, records and Jira tickets of a period; ``jira`` is ``None`` without a snapshot."""

    stats: StatsReport
    records: list[SummaryRecord]
    jira: SummaryJira | None
    meta: SummaryMeta


def _summary_records(session: Session, date_from: dt.date, date_to: dt.date) -> list[SummaryRecord]:
    """Read the records of the period that are not deleted, oldest first."""
    items = list(
        session.scalars(
            select(Record)
            .where(Record.deleted_at.is_(None), Record.date >= date_from, Record.date <= date_to)
            .order_by(Record.date, Record.id)
        )
    )
    ids = [item.id for item in items]
    people: dict[int, list[str]] = defaultdict(list)
    for record_id, name in session.execute(
        select(RecordPerson.record_id, Person.name)
        .join(Person, Person.id == RecordPerson.person_id)
        .where(RecordPerson.record_id.in_(ids))
        .order_by(Person.name)
    ):
        people[record_id].append(name)
    areas = {area_id: name for area_id, name in session.execute(select(Area.id, Area.name))}
    issues: dict[int, list[SummaryIssueLink]] = defaultdict(list)
    for link in session.scalars(
        select(RecordIssue).where(RecordIssue.record_id.in_(ids)).order_by(RecordIssue.issue_key)
    ):
        issues[link.record_id].append(
            SummaryIssueLink(issue_key=link.issue_key, relation=IssueRelation(link.relation))
        )
    return [
        SummaryRecord(
            kind=RecordKind(item.kind),
            date=item.date,
            duration_min=item.duration_min,
            people=people[item.id],
            area=areas.get(item.area_id) if item.area_id is not None else None,
            impact=item.impact,
            description=item.description,
            requester=item.requester,
            issues=issues[item.id],
        )
        for item in items
    ]


def _summary_tickets(view: IncidentsView) -> list[SummaryTicket]:
    """Flatten the tickets of every section of a view, ordered by key."""
    tickets: list[IncidentTicket] = [
        *view.unassigned,
        *(ticket for section in view.people for ticket in section.tickets),
        *(ticket for group in view.outside for ticket in group.tickets),
    ]
    return [
        SummaryTicket(
            issue_key=ticket.issue_key,
            summary=ticket.summary,
            status=ticket.status,
            priority=ticket.priority,
            assignee=ticket.assignee_name,
            created=ticket.created,
            updated=ticket.updated,
            resolved=ticket.resolved,
        )
        for ticket in sorted(tickets, key=lambda item: item.issue_key)
    ]


def build_period_summary(
    session: Session,
    date_from: dt.date,
    date_to: dt.date,
    jira_filter: JiraFilter,
    incident_service: IncidentService,
    clock: Clock = utc_now,
) -> PeriodSummary:
    """Gather the statistics, records and Jira snapshot of a period.

    The figures are those of ``compute_stats``; Jira is read through the incident service without
    forcing a refresh, and with ``JiraFilter.RANGE`` it uses the dates of the period.

    Args:
        session: Database session.
        date_from: First day of the period (inclusive).
        date_to: Last day of the period (inclusive).
        jira_filter: Jira filter of the snapshot to include.
        incident_service: Source of the Jira snapshot.
        clock: Naive UTC clock used for ``generated_at``.

    Returns:
        The summary; ``jira`` is ``None`` when Jira is not configured or failed without a snapshot.

    Raises:
        InvalidPeriodError: If the period is reversed or longer than two years.
    """
    report = compute_stats(session, date_from, date_to)
    view = incident_service.get_incidents(jira_filter, date_from, date_to)
    has_snapshot = view.status is IncidentsStatus.OK
    tickets = _summary_tickets(view) if has_snapshot else None
    summary_records = _summary_records(session, date_from, date_to)
    return PeriodSummary(
        stats=report,
        records=summary_records,
        jira=SummaryJira(label=view.label, tickets=tickets) if tickets is not None else None,
        meta=SummaryMeta(
            date_from=date_from,
            date_to=date_to,
            jira_filter=jira_filter,
            jira_status=view.status,
            snapshot_fetched_at=view.fetched_at,
            stale=view.stale,
            record_count=len(summary_records),
            ticket_count=len(tickets) if tickets is not None else None,
            generated_at=clock(),
        ),
    )
