"""Fallbacks of the Jira summary view that the screen cannot reach with a real Jira reply."""

import datetime as dt

import pytest
from sqlalchemy.orm import Session

from radar_equipo.domain import records, stats
from radar_equipo.domain.periods import RecordPeriod
from radar_equipo.jira.client import JiraIssue
from radar_equipo.jira.incidents import (
    IncidentsStatus,
    SummaryIssues,
    SummaryReason,
    SummarySection,
)
from radar_equipo.jira.team_summary import build_team_summary
from radar_equipo.web import stats_jira_view, ui_messages

DAY = dt.date(2026, 11, 13)


def test_a_failed_section_without_a_kind_shows_the_generic_unavailable_text():
    failed = SummarySection(status=IncidentsStatus.ERROR)
    issues = SummaryIssues(
        tickets_resolved=failed, tickets_open=failed, stories_resolved=failed, stories_open=failed
    )
    team = build_team_summary(issues, DAY, DAY, DAY, {})

    view = stats_jira_view.build_jira_summary(issues, team, RecordPeriod.CURRENT_WEEK, DAY, DAY, "")

    assert view.alerts == [("danger", ui_messages.JIRA_UNAVAILABLE_TEXT)]
    assert view.stories.progress_alert == ui_messages.JIRA_UNAVAILABLE_TEXT
    assert view.stories.finished_alert == ui_messages.JIRA_UNAVAILABLE_TEXT


def build_view(**sections: SummarySection):
    """Return the summary view of four sections (all ``ok`` unless overridden)."""
    ok = SummarySection(status=IncidentsStatus.OK)
    values = {
        "tickets_resolved": ok,
        "tickets_open": ok,
        "stories_resolved": ok,
        "stories_open": ok,
    }
    values.update(sections)
    issues = SummaryIssues(**values)
    team = build_team_summary(issues, DAY, DAY, DAY, {})
    return stats_jira_view.build_jira_summary(issues, team, RecordPeriod.CURRENT_WEEK, DAY, DAY, "")


def test_jira_summary_cards_carry_the_tones_of_the_design():
    view = build_view()

    tones = stats_jira_view.CardTone
    assert [card.tone for card in view.cards] == [
        tones.PRIMARY,
        tones.SUCCESS,
        tones.NEUTRAL,
        tones.WARNING,
    ]


def test_story_cards_carry_the_tones_of_the_design():
    view = build_view()

    tones = stats_jira_view.CardTone
    assert [card.tone for card in view.story_cards] == [
        tones.SUCCESS,
        tones.QA,
        tones.DEVELOPMENT,
        tones.WARNING,
        tones.BLOCKED,
    ]


def test_without_history_jql_the_cards_keep_their_tones_and_have_no_figure():
    no_history = SummarySection(
        status=IncidentsStatus.NOT_CONFIGURED, reason=SummaryReason.NO_HISTORY_JQL
    )

    view = build_view(stories_resolved=no_history, stories_open=no_history)

    tones = stats_jira_view.CardTone
    assert [card.tone for card in view.story_cards] == [
        tones.SUCCESS,
        tones.QA,
        tones.DEVELOPMENT,
        tones.WARNING,
        tones.BLOCKED,
    ]
    assert all(card.value is None for card in view.story_cards)
    assert view.cards[1].tone is tones.SUCCESS
    assert view.cards[1].value is None


def test_a_card_without_a_tone_has_the_default_primary_tone():
    card = stats_jira_view.SummaryCard("x", "1")

    assert card.tone is stats_jira_view.CardTone.PRIMARY


def test_card_tones_are_the_nine_of_the_design():
    assert {tone.value for tone in stats_jira_view.CardTone} == {
        "primary",
        "success",
        "neutral",
        "warning",
        "danger",
        "accent",
        "development",
        "qa",
        "blocked",
    }


def story_issue(key: str, status: str, category: str) -> JiraIssue:
    """Return an open story with the given status and category."""
    return JiraIssue(
        issue_key=key,
        summary=key,
        status=status,
        assignee_account_id=None,
        assignee_name=None,
        priority=None,
        created=None,
        updated=None,
        resolved=None,
        status_category=category,
    )


def test_progress_cards_show_the_in_progress_figures_by_state_in_order():
    open_stories = SummarySection(
        status=IncidentsStatus.OK,
        issues=[
            story_issue("H-1", "En desarrollo", "indeterminate"),
            story_issue("H-2", "En desarrollo", "indeterminate"),
            story_issue("H-3", "En QA", "indeterminate"),
            story_issue("H-4", "Bloqueado", "indeterminate"),
        ],
    )

    view = build_view(stories_open=open_stories)

    tones = stats_jira_view.CardTone
    assert view.stories.progress_cards == [
        stats_jira_view.SummaryCard("En desarrollo", "2", tone=tones.DEVELOPMENT),
        stats_jira_view.SummaryCard("En QA", "1", tone=tones.QA),
        stats_jira_view.SummaryCard("Bloqueadas", "1", tone=tones.BLOCKED),
    ]


def test_progress_cards_are_empty_without_the_in_progress_section():
    failed = SummarySection(status=IncidentsStatus.ERROR)

    view = build_view(stories_open=failed)

    assert view.stories.progress_cards == []


@pytest.mark.parametrize(
    ("kind", "tone"),
    [
        (records.RecordKind.EMERGENCY, stats_jira_view.CardTone.DANGER),
        (records.RecordKind.MEETING, stats_jira_view.CardTone.ACCENT),
        (records.RecordKind.UNOFFICIAL, stats_jira_view.CardTone.WARNING),
    ],
)
def test_each_record_kind_card_has_the_tone_of_its_kind(
    session: Session, kind: records.RecordKind, tone: stats_jira_view.CardTone
):
    report = stats.compute_stats(session, DAY, DAY)

    card = stats_jira_view.build_kind_records(session, report, kind)

    assert card.tone == tone
    assert card.total == 0
