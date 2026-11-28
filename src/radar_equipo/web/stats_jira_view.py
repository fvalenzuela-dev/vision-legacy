"""View models of the Jira summary and the per-kind record cards of the stats screen.

The templates only draw what is built here: every figure comes from ``TeamSummary`` or from the
statistics report, and every text is already formatted.
"""

import datetime as dt
from enum import StrEnum
from typing import NamedTuple

from sqlalchemy.orm import Session

from radar_equipo.domain import periods, records, stats
from radar_equipo.jira.connection import error_text
from radar_equipo.jira.incidents import (
    IncidentsStatus,
    SummaryIssues,
    SummaryReason,
    SummarySection,
    browse_url,
)
from radar_equipo.jira.team_summary import (
    DayCount,
    StoryProgressRow,
    TeamSummary,
    person_order_key,
)
from radar_equipo.web import ui_messages


class CardTone(StrEnum):
    """Color family of a card; the stats screen and the e-mail summary both read it."""

    PRIMARY = "primary"
    SUCCESS = "success"
    NEUTRAL = "neutral"
    WARNING = "warning"
    DANGER = "danger"
    ACCENT = "accent"
    DEVELOPMENT = "development"
    QA = "qa"
    BLOCKED = "blocked"


ALERT_DANGER = "danger"
ALERT_WARNING = "warning"
WEEKLY_PERIOD = periods.RecordPeriod.CURRENT_YEAR
KIND_CARD_HEADINGS = {
    records.RecordKind.EMERGENCY: ("stats-warroom-heading", ui_messages.WARROOM_HEADING),
    records.RecordKind.MEETING: (
        "stats-meeting-heading",
        ui_messages.KIND_LABELS[records.RecordKind.MEETING.value],
    ),
    records.RecordKind.UNOFFICIAL: (
        "stats-unofficial-heading",
        ui_messages.KIND_LABELS[records.RecordKind.UNOFFICIAL.value],
    ),
}
KIND_CARD_TONES = {
    records.RecordKind.EMERGENCY: CardTone.DANGER,
    records.RecordKind.MEETING: CardTone.ACCENT,
    records.RecordKind.UNOFFICIAL: CardTone.WARNING,
}
AGENT_KEYS_PER_ROW = 5
OTHER_KIND_CARDS = (records.RecordKind.MEETING, records.RecordKind.UNOFFICIAL)


class SummaryCard(NamedTuple):
    """One card of the Jira summary grid; ``value`` is ``None`` when the card has no figure.

    ``tone`` picks the card color on the stats screen and in the e-mail summary.
    """

    label: str
    value: str | None
    note: str | None = None
    footnote: str | None = None
    tone: CardTone = CardTone.PRIMARY


class CountRow(NamedTuple):
    """A label with a count, as drawn in the resolved tables."""

    label: str
    amount: int
    agent: bool = False


class KeyLink(NamedTuple):
    """A ticket key with the link to its Jira page."""

    issue_key: str
    url: str


class StoryRowView(NamedTuple):
    """A finished story: key with its link, summary, epic, assignee and date, already formatted."""

    issue_key: str
    url: str
    summary: str
    epic: str
    assignee: str
    finished: str


class ProgressRowView(NamedTuple):
    """In-progress stories of one assignee (or the total), already formatted."""

    name: str
    development: str
    qa: str
    blocked: str
    total: str
    finished: str


class StoriesView(NamedTuple):
    """The two story cards; a ``*_problem`` replaces the content of its card."""

    finished_problem: str | None
    finished_alert: str | None
    finished_rows: list[StoryRowView]
    progress_problem: str | None
    progress_alert: str | None
    progress_rows: list[ProgressRowView]
    progress_total: ProgressRowView | None


class JiraSummaryView(NamedTuple):
    """Everything the template draws for the Jira summary."""

    problem: str | None
    alerts: list[tuple[str, str]]
    cards: list[SummaryCard]
    by_day: list[CountRow]
    by_person: list[CountRow]
    show_resolved: bool
    stories: StoriesView
    story_cards: list[SummaryCard]
    show_agent_keys: bool = False
    agent_key_rows: tuple[tuple[KeyLink | None, ...], ...] = ()


class KindRecordsRow(NamedTuple):
    """A record of one kind: date, duration, people names and description, already formatted."""

    date: str
    duration: str
    people: list[str]
    description: str


class KindRecords(NamedTuple):
    """The records of one kind in the period: heading, count, first rows and the unlisted rest.

    ``tone`` is the color family of the kind; the screen and the e-mail summary read it.
    """

    heading_id: str
    heading: str
    total: int
    rows: list[KindRecordsRow]
    more: str | None
    tone: CardTone = CardTone.PRIMARY


def _figure(value: int | None) -> str:
    """Write a count, or the empty-cell text when its section has no data."""
    return ui_messages.EMPTY_CELL_TEXT if value is None else str(value)


def _error_alert(section: SummarySection) -> str | None:
    """Return the failure text of a section, or ``None`` if it did not fail."""
    if section.status is not IncidentsStatus.ERROR:
        return None
    if section.error_kind:
        return error_text(section.error_kind, section.error_message)
    return ui_messages.JIRA_UNAVAILABLE_TEXT


def _alerts(issues: SummaryIssues) -> list[tuple[str, str]]:
    """List the alerts of the four sections: failures first-come, then notices, without repeats."""
    sections: list[SummarySection] = [
        issues.tickets_resolved,
        issues.tickets_open,
        issues.stories_resolved,
        issues.stories_open,
    ]
    alerts: list[tuple[str, str]] = []
    for section in sections:
        failure = _error_alert(section)
        if failure:
            alerts.append((ALERT_DANGER, failure))
        alerts.extend((ALERT_WARNING, warning) for warning in section.warnings)
    return list(dict.fromkeys(alerts))


def _day_label(row: DayCount, weekly: bool) -> str:
    """Write a day as ``lun 09/11``, or a week as ``Semana del 09/11``."""
    if weekly:
        return ui_messages.WEEK_ROW_FORMAT.format(day=row.day)
    weekday = ui_messages.WEEKDAY_ABBREVIATIONS[row.day.weekday()]
    return ui_messages.DAY_ROW_FORMAT.format(weekday=weekday, day=row.day)


def _cards(issues: SummaryIssues, team: TeamSummary) -> list[SummaryCard]:
    """Build the four base cards, then prioritized and agent-resolved if each is enabled."""
    stories_missing = issues.stories_resolved.reason is SummaryReason.NO_HISTORY_JQL
    finished = (
        SummaryCard(
            ui_messages.STORIES_FINISHED_CARD_TITLE,
            None,
            ui_messages.STORIES_NOT_CONFIGURED_TEXT,
            tone=CardTone.SUCCESS,
        )
        if stories_missing
        else SummaryCard(
            ui_messages.STORIES_FINISHED_CARD_TITLE,
            _figure(team.finished_count),
            tone=CardTone.SUCCESS,
        )
    )
    dismissed = len(team.dismissed) if team.tickets_resolved_state.available else None
    pending = team.pending
    if pending is None:
        pending_card = SummaryCard(
            ui_messages.TICKETS_PENDING_CARD_TITLE, _figure(None), tone=CardTone.WARNING
        )
    else:
        note = ui_messages.PENDING_NOTE.format(
            deploy=pending.deploy,
            in_progress=pending.in_progress,
            todo=pending.todo,
            blocked=pending.blocked,
            other=pending.other,
        )
        pending_card = SummaryCard(
            ui_messages.TICKETS_PENDING_CARD_TITLE,
            _figure(pending.total),
            note,
            ui_messages.PENDING_SNAPSHOT_NOTE,
            tone=CardTone.WARNING,
        )
    cards = [
        SummaryCard(
            ui_messages.TICKETS_RESOLVED_CARD_TITLE,
            _figure(team.resolved_count),
            tone=CardTone.PRIMARY,
        ),
        finished,
        SummaryCard(
            ui_messages.TICKETS_DISMISSED_CARD_TITLE, _figure(dismissed), tone=CardTone.NEUTRAL
        ),
        pending_card,
    ]
    if team.prioritized_enabled:
        cards.append(
            SummaryCard(
                ui_messages.TICKETS_PRIORITIZED_CARD_TITLE,
                _figure(team.prioritized_count),
                tone=CardTone.ACCENT,
            )
        )
    if team.agent_resolved_enabled:
        cards.append(
            SummaryCard(
                ui_messages.TICKETS_AGENT_RESOLVED_CARD_TITLE,
                _figure(team.agent_resolved_count),
                tone=CardTone.PRIMARY,
            )
        )
    return cards


STORY_CARD_TONES = (
    CardTone.SUCCESS,
    CardTone.QA,
    CardTone.DEVELOPMENT,
    CardTone.WARNING,
    CardTone.BLOCKED,
)
STORY_CARD_TITLES = (
    ui_messages.STORY_CARD_FINISHED_TITLE,
    ui_messages.QA_HEADING,
    ui_messages.STORY_CARD_DEVELOPMENT_TITLE,
    ui_messages.STORY_CARD_PENDING_TITLE,
    ui_messages.STORY_CARD_BLOCKED_TITLE,
)


def _story_cards(issues: SummaryIssues, team: TeamSummary) -> list[SummaryCard]:
    """Build the row of five story cards: finished, in QA, in development, pending and blocked.

    Without ``JIRA_JQL_HISTORY`` the cards carry no figure and say so; a card whose section
    failed shows the empty-cell text.
    """
    in_progress = team.in_progress
    finished_title, qa_title, development_title, pending_title, blocked_title = STORY_CARD_TITLES
    if issues.stories_resolved.reason is SummaryReason.NO_HISTORY_JQL:
        return [
            SummaryCard(title, None, ui_messages.STORIES_NOT_CONFIGURED_TEXT, tone=tone)
            for title, tone in zip(STORY_CARD_TITLES, STORY_CARD_TONES, strict=True)
        ]
    finished_tone, qa_tone, development_tone, pending_tone, blocked_tone = STORY_CARD_TONES
    return [
        SummaryCard(finished_title, _figure(team.finished_count), tone=finished_tone),
        SummaryCard(qa_title, _figure(in_progress.qa if in_progress else None), tone=qa_tone),
        SummaryCard(
            development_title,
            _figure(in_progress.development if in_progress else None),
            tone=development_tone,
        ),
        SummaryCard(
            pending_title,
            _figure(team.unassigned_todo_stories),
            ui_messages.STORY_CARD_PENDING_NOTE,
            tone=pending_tone,
        ),
        SummaryCard(blocked_title, _figure(team.blocked_stories), tone=blocked_tone),
    ]


def _progress_row(row: StoryProgressRow) -> ProgressRowView:
    """Format a row of the in-progress breakdown; no finished figure shows the empty-cell text."""
    return ProgressRowView(
        row.name,
        str(row.development),
        str(row.qa),
        str(row.blocked),
        str(row.total),
        _figure(row.finished),
    )


def _build_stories(issues: SummaryIssues, team: TeamSummary, base_url: str) -> StoriesView:
    """Build the finished and in-progress story cards from the summary."""
    missing = issues.stories_resolved.reason is SummaryReason.NO_HISTORY_JQL
    not_configured = ui_messages.STORIES_NOT_CONFIGURED_TEXT if missing else None
    in_progress = team.in_progress
    return StoriesView(
        finished_problem=not_configured,
        finished_alert=_error_alert(issues.stories_resolved),
        finished_rows=[
            StoryRowView(
                story.issue_key,
                browse_url(base_url, story.issue_key),
                story.summary,
                story.epic or ui_messages.EMPTY_CELL_TEXT,
                story.assignee,
                story.finished.strftime(ui_messages.SHORT_DATE_FORMAT),
            )
            for story in team.finished_stories
        ],
        progress_problem=not_configured,
        progress_alert=_error_alert(issues.stories_open),
        progress_rows=[_progress_row(row) for row in in_progress.rows] if in_progress else [],
        progress_total=_progress_row(in_progress.total_row) if in_progress else None,
    )


def key_rows(
    keys: tuple[str, ...], base_url: str, per_row: int
) -> tuple[tuple[KeyLink | None, ...], ...]:
    """Split ticket keys into rows of ``per_row`` links, padding the last row with ``None``.

    Args:
        keys: Ticket keys, in the order to show.
        base_url: Jira site URL, used to build each link.
        per_row: Number of cells of every row.

    Returns:
        The rows; every row has exactly ``per_row`` cells and none if there are no keys.
    """
    links = [KeyLink(key, browse_url(base_url, key)) for key in keys]
    return tuple(
        tuple(links[start : start + per_row]) + (None,) * (start + per_row - len(links))
        for start in range(0, len(links), per_row)
    )


def _person_rows(team: TeamSummary) -> list[CountRow]:
    """Build the resolved-by-person rows: each person without the agent's tickets, then the agent.

    Without agent counts (no label, no Jira) the rows are the plain per-person totals. With them,
    each person keeps ``count - agent_count`` (rows left at 0 are dropped) and one agent row with
    the sum of ``agent_count`` (omitted at 0) follows them. People are sorted by
    ``person_order_key``; the agent row is always last, whatever its amount.

    Args:
        team: The team summary whose ``resolved_by_person`` rows are used.

    Returns:
        The rows in display order; the agent row, if any, is last and flagged ``agent=True``.
    """
    people = team.resolved_by_person
    if all(item.agent_count is None for item in people):
        return [CountRow(item.name, item.count) for item in people]
    rows = [
        CountRow(item.name, item.count - (item.agent_count or 0))
        for item in people
        if item.count > (item.agent_count or 0)
    ]
    rows.sort(key=lambda row: person_order_key(row.label, row.amount))
    agent_total = sum(item.agent_count or 0 for item in people)
    if agent_total > 0:
        rows.append(CountRow(ui_messages.AGENT_ROW_LABEL, agent_total, agent=True))
    return rows


def build_jira_summary(
    issues: SummaryIssues,
    team: TeamSummary,
    period: periods.RecordPeriod,
    date_from: dt.date,
    date_to: dt.date,
    base_url: str,
) -> JiraSummaryView:
    """Build the Jira summary block of the stats screen.

    Args:
        issues: The four sections read from Jira (for their notices and failures).
        team: The classified summary computed from them.
        period: Period on screen; a year is shown by week and the rest by day.
        date_from: First day of the period.
        date_to: Last day of the period.
        base_url: Jira site URL, used to link the finished stories.

    Returns:
        The block; without Jira it only carries ``problem``.
    """
    weekly = period is WEEKLY_PERIOD
    tickets_ok = team.tickets_resolved_state.available
    if issues.tickets_resolved.reason is SummaryReason.NO_JIRA:
        return JiraSummaryView(
            ui_messages.JIRA_NOT_CONFIGURED_TEXT,
            [],
            [],
            [],
            [],
            False,
            _build_stories(issues, team, base_url),
            [],
        )
    return JiraSummaryView(
        problem=None,
        alerts=_alerts(issues),
        cards=_cards(issues, team),
        by_day=[CountRow(_day_label(row, weekly), row.count) for row in team.resolved_by_day],
        by_person=_person_rows(team),
        show_resolved=tickets_ok,
        stories=_build_stories(issues, team, base_url),
        story_cards=_story_cards(issues, team),
        show_agent_keys=team.agent_resolved_keys is not None,
        agent_key_rows=key_rows(team.agent_resolved_keys or (), base_url, AGENT_KEYS_PER_ROW),
    )


def build_kind_records(
    session: Session, report: stats.StatsReport, kind: records.RecordKind
) -> KindRecords:
    """Build the card of one record kind: the report count and the newest records of the period.

    Args:
        session: Database session.
        report: Statistics of the period; its count for ``kind`` is the figure shown.
        kind: Kind of record of the card.

    Returns:
        The heading, the count, up to one page of records, the "y N más" text if there are more,
        and the tone of the kind.
    """
    count = next((item.count for item in report.team.by_kind if item.kind is kind), 0)
    found = records.list_records(
        session, date_from=report.date_from, date_to=report.date_to, kind=kind
    )
    people = records.people_names_by_record(session, [record.id for record in found])
    rows = [
        KindRecordsRow(
            record.date.strftime(ui_messages.LONG_DATE_FORMAT),
            ui_messages.DURATION_FORMAT.format(minutes=record.duration_min),
            people[record.id],
            record.description,
        )
        for record in found
    ]
    remaining = count - len(rows)
    more = ui_messages.KIND_RECORDS_MORE_TEXT.format(count=remaining) if remaining > 0 else None
    heading_id, heading = KIND_CARD_HEADINGS[kind]
    return KindRecords(heading_id, heading, count, rows, more, KIND_CARD_TONES[kind])
