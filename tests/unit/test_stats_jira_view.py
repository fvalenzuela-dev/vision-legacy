"""Fallbacks of the Jira summary view that the screen cannot reach with a real Jira reply."""

import datetime as dt

import pytest
from sqlalchemy.orm import Session

from radar_equipo.domain import records, stats
from radar_equipo.jira import team_summary
from radar_equipo.jira.client import JiraIssue
from radar_equipo.jira.incidents import (
    IncidentsStatus,
    SummaryIssues,
    SummaryReason,
    SummarySection,
)
from radar_equipo.jira.team_summary import PersonCount, build_team_summary
from radar_equipo.web import stats_jira_view, ui_messages

DAY = dt.date(2026, 11, 13)


def test_a_failed_section_without_a_kind_shows_the_generic_unavailable_text():
    failed = SummarySection(status=IncidentsStatus.ERROR)
    issues = SummaryIssues(
        tickets_resolved=failed, tickets_open=failed, stories_resolved=failed, stories_open=failed
    )
    team = build_team_summary(issues, DAY, DAY, DAY, {})

    view = stats_jira_view.build_jira_summary(issues, team, DAY, DAY, "")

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
    return stats_jira_view.build_jira_summary(issues, team, DAY, DAY, "")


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


def test_stories_view_no_longer_has_progress_cards():
    assert "progress_cards" not in stats_jira_view.StoriesView._fields
    assert not hasattr(stats_jira_view, "_progress_cards")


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


PRIORITY_LABEL = "LLT_Priorizado"
PRIORITIZED_CARD_INDEX = 4
BASE_CARD_TITLES = [
    ui_messages.TICKETS_RESOLVED_CARD_TITLE,
    ui_messages.STORIES_FINISHED_CARD_TITLE,
    ui_messages.TICKETS_DISMISSED_CARD_TITLE,
    ui_messages.TICKETS_PENDING_CARD_TITLE,
]
PRIORITIZED_TITLE = "Tickets priorizados"


def prioritized_ticket(key: str) -> JiraIssue:
    """Return a pending ticket that carries the priority label."""
    return JiraIssue(
        issue_key=key,
        summary="Summary",
        status="Open",
        assignee_account_id=None,
        assignee_name=None,
        priority=None,
        created=None,
        updated=None,
        resolved=None,
        status_category="new",
        labels=(PRIORITY_LABEL,),
    )


def build_labeled_view(label: str | None, **sections: SummarySection):
    """Return the summary view built with a priority label (all sections ``ok`` by default)."""
    ok = SummarySection(status=IncidentsStatus.OK)
    values = {
        "tickets_resolved": ok,
        "tickets_open": SummarySection(
            status=IncidentsStatus.OK,
            issues=[prioritized_ticket("OPS-1"), prioritized_ticket("OPS-2")],
        ),
        "stories_resolved": ok,
        "stories_open": ok,
    }
    values.update(sections)
    issues = SummaryIssues(**values)
    team = build_team_summary(issues, DAY, DAY, DAY, {}, priority_label=label)
    return stats_jira_view.build_jira_summary(issues, team, DAY, DAY, "")


def prioritized_card(view: stats_jira_view.JiraSummaryView) -> stats_jira_view.SummaryCard:
    """Return the fifth card, after checking that the view draws five."""
    assert len(view.cards) == PRIORITIZED_CARD_INDEX + 1
    return view.cards[PRIORITIZED_CARD_INDEX]


def test_the_prioritized_title_is_the_agreed_text():
    assert ui_messages.TICKETS_PRIORITIZED_CARD_TITLE == PRIORITIZED_TITLE


def test_with_a_label_the_fifth_card_shows_the_count():
    view = build_labeled_view(PRIORITY_LABEL)

    card = prioritized_card(view)
    assert card.label == PRIORITIZED_TITLE
    assert card.value == "2"


def test_the_prioritized_card_has_no_notes():
    card = prioritized_card(build_labeled_view(PRIORITY_LABEL))

    assert not card.note
    assert not card.footnote


def test_the_prioritized_card_has_the_accent_tone():
    card = prioritized_card(build_labeled_view(PRIORITY_LABEL))

    assert card.tone is stats_jira_view.CardTone.ACCENT


def test_with_a_label_the_first_four_cards_keep_their_order():
    view = build_labeled_view(PRIORITY_LABEL)

    assert len(view.cards) == PRIORITIZED_CARD_INDEX + 1
    assert [card.label for card in view.cards[:PRIORITIZED_CARD_INDEX]] == BASE_CARD_TITLES


def test_without_a_label_there_are_four_cards_and_none_is_prioritized():
    view = build_labeled_view(None)

    assert [card.label for card in view.cards] == BASE_CARD_TITLES
    assert PRIORITIZED_TITLE not in [card.label for card in view.cards]


def test_with_a_label_and_no_count_the_card_shows_the_empty_text_without_notes():
    failed = SummarySection(status=IncidentsStatus.ERROR)

    view = build_labeled_view(PRIORITY_LABEL, tickets_open=failed)

    card = prioritized_card(view)
    assert card.label == PRIORITIZED_TITLE
    assert card.value == ui_messages.EMPTY_CELL_TEXT
    assert not card.note
    assert not card.footnote
    assert card.tone is stats_jira_view.CardTone.ACCENT


def test_without_jira_there_is_a_problem_and_no_cards_even_with_a_label():
    no_jira = SummarySection(status=IncidentsStatus.NOT_CONFIGURED, reason=SummaryReason.NO_JIRA)

    view = build_labeled_view(
        PRIORITY_LABEL,
        tickets_resolved=no_jira,
        tickets_open=no_jira,
        stories_resolved=no_jira,
        stories_open=no_jira,
    )

    assert view.problem == ui_messages.JIRA_NOT_CONFIGURED_TEXT
    assert view.cards == []


def test_stories_view_no_longer_has_a_progress_note():
    assert "progress_note" not in stats_jira_view.StoriesView._fields


def test_the_progress_note_message_is_gone():
    assert not hasattr(stats_jira_view.ui_messages, "STORIES_PROGRESS_NOTE")


@pytest.mark.parametrize("name", ["DAY_HEADING", "WEEK_COLUMN_HEADING", "RESOLVED_COUNT_HEADING"])
def test_the_resolved_table_header_texts_are_gone(name: str):
    assert not hasattr(ui_messages, name)


def test_the_jira_summary_view_has_no_day_header_field():
    assert "by_day_header" not in stats_jira_view.JiraSummaryView._fields


AGENT_TITLE = "Tickets resueltos por agentes"
AGENT_FIGURE = 2
FOUR_CARDS = 4
SIX_CARDS = 6
PRIORITIZED_INDEX = 4
AGENT_INDEX_WITH_BOTH = 5


def build_agent_view(
    *, agent_count: int | None = AGENT_FIGURE, agent_enabled: bool = True, priority: bool = False
):
    """Return the summary view with the agent figure forced on the team summary."""
    ok = SummarySection(status=IncidentsStatus.OK)
    issues = SummaryIssues(
        tickets_resolved=ok, tickets_open=ok, stories_resolved=ok, stories_open=ok
    )
    team = build_team_summary(
        issues, DAY, DAY, DAY, {}, priority_label="p" if priority else None
    ).model_copy(
        update={"agent_resolved_enabled": agent_enabled, "agent_resolved_count": agent_count}
    )
    return stats_jira_view.build_jira_summary(issues, team, DAY, DAY, "")


def test_the_agent_title_is_the_agreed_text():
    assert ui_messages.TICKETS_AGENT_RESOLVED_CARD_TITLE == AGENT_TITLE


def test_the_last_card_is_the_agent_card_with_the_count_tone_and_no_notes():
    view = build_agent_view()

    assert len(view.cards) == FOUR_CARDS + 1
    card = view.cards[-1]
    assert card.label == AGENT_TITLE
    assert card.value == str(AGENT_FIGURE)
    assert not card.note
    assert not card.footnote
    assert card.tone is stats_jira_view.CardTone.PRIMARY


def test_with_both_labels_prioritized_is_fifth_and_agents_sixth():
    view = build_agent_view(priority=True)

    assert len(view.cards) == SIX_CARDS
    assert view.cards[PRIORITIZED_INDEX].label == PRIORITIZED_TITLE
    assert view.cards[AGENT_INDEX_WITH_BOTH].label == AGENT_TITLE


def test_without_the_figure_the_agent_card_shows_the_empty_text():
    view = build_agent_view(agent_count=None)

    assert view.cards[-1].label == AGENT_TITLE
    assert view.cards[-1].value == ui_messages.EMPTY_CELL_TEXT


def test_without_the_agent_label_there_is_no_agent_card():
    view = build_agent_view(agent_enabled=False, agent_count=None)

    assert [card.label for card in view.cards] == BASE_CARD_TITLES


def build_person_view(*rows: tuple[str, int, int | None]):
    """Return the summary view whose resolved-by-person rows are ``(name, count, agent_count)``."""
    ok = SummarySection(status=IncidentsStatus.OK)
    issues = SummaryIssues(
        tickets_resolved=ok, tickets_open=ok, stories_resolved=ok, stories_open=ok
    )
    people = [PersonCount(name=name, count=count, agent_count=agent) for name, count, agent in rows]
    team = build_team_summary(issues, DAY, DAY, DAY, {}).model_copy(
        update={"resolved_by_person": people}
    )
    return stats_jira_view.build_jira_summary(issues, team, DAY, DAY, "")


def test_by_person_subtracts_the_agent_tickets_and_adds_the_agent_row():
    view = build_person_view(("Ana", 5, 2), ("Zoe", 3, 0))

    assert view.by_person == [
        stats_jira_view.CountRow("Ana", 3),
        stats_jira_view.CountRow("Zoe", 3),
        stats_jira_view.CountRow(ui_messages.AGENT_ROW_LABEL, 2, agent=True),
    ]


def test_by_person_puts_the_agent_last_even_when_it_has_the_most_tickets():
    view = build_person_view(("Ana", 5, 4), ("Zoe", 3, 0))

    assert [row.label for row in view.by_person] == ["Zoe", "Ana", ui_messages.AGENT_ROW_LABEL]


def test_by_person_breaks_ties_by_name_ignoring_case_and_the_agent_stays_last():
    view = build_person_view(("bruno", 2, 0), ("Zoe", 4, 2))

    assert [(row.label, row.amount) for row in view.by_person] == [
        ("bruno", 2),
        ("Zoe", 2),
        (ui_messages.AGENT_ROW_LABEL, 2),
    ]


def test_a_person_with_everything_resolved_by_the_agent_leaves_the_rows():
    view = build_person_view(("Ana", 3, 3))

    assert view.by_person == [stats_jira_view.CountRow(ui_messages.AGENT_ROW_LABEL, 3, agent=True)]


def test_without_agent_tickets_there_is_no_agent_row():
    view = build_person_view(("Ana", 3, 0), ("Zoe", 1, 0))

    assert view.by_person == [
        stats_jira_view.CountRow("Ana", 3),
        stats_jira_view.CountRow("Zoe", 1),
    ]


def test_without_an_agent_label_the_rows_are_the_same_as_before():
    view = build_person_view(("Ana", 3, None), ("Zoe", 1, None))

    assert view.by_person == [
        stats_jira_view.CountRow("Ana", 3),
        stats_jira_view.CountRow("Zoe", 1),
    ]


def test_without_resolved_tickets_by_person_is_empty():
    view = build_person_view()

    assert view.by_person == []


def test_the_person_rows_add_up_to_the_resolved_by_person_total():
    rows = (("Ana", 5, 2), ("Zoe", 3, 1), ("Bruno", 4, 0))

    view = build_person_view(*rows)

    assert sum(row.amount for row in view.by_person) == sum(count for _, count, _ in rows)


def test_person_order_key_sorts_by_count_descending_then_name_ignoring_case():
    people = [("bruno", 3), ("Ana", 3), ("Zoe", 5)]

    ordered = sorted(people, key=lambda entry: team_summary.person_order_key(*entry))

    assert ordered == [("Zoe", 5), ("Ana", 3), ("bruno", 3)]


def test_by_day_rows_never_carry_the_agent_flag():
    view = build_agent_view()

    assert view.by_day
    assert all(row.agent is False for row in view.by_day)


def test_only_the_agent_row_carries_the_agent_flag():
    view = build_person_view(("Ana", 5, 2), ("Zoe", 3, 0))

    assert [(row.label, row.agent) for row in view.by_person] == [
        ("Ana", False),
        ("Zoe", False),
        (ui_messages.AGENT_ROW_LABEL, True),
    ]


def test_without_an_agent_label_no_row_carries_the_agent_flag():
    view = build_person_view(("Ana", 3, None))

    assert [row.agent for row in view.by_person] == [False]


BASE_URL = "https://jira.example.com"
PER_ROW = 5


def keys_of(rows):
    """Return the key of every cell of every row, ``None`` for the blank ones."""
    return [[cell.issue_key if cell else None for cell in row] for row in rows]


def test_key_rows_without_keys_is_empty():
    assert stats_jira_view.key_rows((), BASE_URL, PER_ROW) == ()


def test_key_rows_with_one_full_row_has_no_blank_cell():
    keys = ("A-1", "A-2", "A-3", "A-4", "A-5")

    rows = stats_jira_view.key_rows(keys, BASE_URL, PER_ROW)

    assert keys_of(rows) == [list(keys)]


def test_key_rows_pads_the_last_row_with_none_up_to_the_row_length():
    keys = tuple(f"A-{number}" for number in range(1, 8))

    rows = stats_jira_view.key_rows(keys, BASE_URL, PER_ROW)

    assert keys_of(rows) == [
        ["A-1", "A-2", "A-3", "A-4", "A-5"],
        ["A-6", "A-7", None, None, None],
    ]
    assert all(len(row) == PER_ROW for row in rows)


def test_key_rows_of_an_exact_multiple_builds_full_rows_only():
    keys = tuple(f"A-{number}" for number in range(1, 11))

    rows = stats_jira_view.key_rows(keys, BASE_URL, PER_ROW)

    assert len(rows) == 2
    assert None not in [cell for row in rows for cell in row]


def test_key_rows_link_each_key_to_its_jira_page():
    rows = stats_jira_view.key_rows(("A-1",), f"{BASE_URL}/", PER_ROW)

    assert rows[0][0] == stats_jira_view.KeyLink("A-1", f"{BASE_URL}/browse/A-1")


def agent_view(tickets_resolved: SummarySection, agent_label: str | None):
    """Return the summary view of the given resolved tickets with an agent label."""
    ok = SummarySection(status=IncidentsStatus.OK)
    issues = SummaryIssues(
        tickets_resolved=tickets_resolved, tickets_open=ok, stories_resolved=ok, stories_open=ok
    )
    team = build_team_summary(issues, DAY, DAY, DAY, {}, agent_label=agent_label)
    return stats_jira_view.build_jira_summary(issues, team, DAY, DAY, BASE_URL)


def test_agent_keys_are_hidden_when_the_resolved_tickets_are_unavailable():
    failed = SummarySection(status=IncidentsStatus.ERROR)

    view = agent_view(failed, "agent")

    assert view.show_agent_keys is False
    assert view.agent_key_rows == ()


def test_agent_keys_are_shown_without_rows_when_nothing_is_labeled():
    view = agent_view(SummarySection(status=IncidentsStatus.OK), "agent")

    assert view.show_agent_keys is True
    assert view.agent_key_rows == ()


def test_agent_keys_are_hidden_without_the_agent_label():
    view = agent_view(SummarySection(status=IncidentsStatus.OK), None)

    assert view.show_agent_keys is False


def test_agent_keys_are_hidden_without_jira():
    section = SummarySection(status=IncidentsStatus.NOT_CONFIGURED, reason=SummaryReason.NO_JIRA)

    view = agent_view(section, "agent")

    assert view.show_agent_keys is False
    assert view.agent_key_rows == ()


def _by_day_labels(date_from: dt.date, date_to: dt.date) -> list[str]:
    ok = SummarySection(status=IncidentsStatus.OK)
    issues = SummaryIssues(
        tickets_resolved=ok, tickets_open=ok, stories_resolved=ok, stories_open=ok
    )
    team = build_team_summary(issues, date_from, date_to, date_to, {})
    view = stats_jira_view.build_jira_summary(issues, team, date_from, date_to, "")
    return [row.label for row in view.by_day]


def test_a_range_of_forty_five_days_labels_its_rows_as_weeks():
    labels = _by_day_labels(dt.date(2026, 11, 1), dt.date(2026, 12, 15))

    assert labels
    assert all(label.startswith("Semana del ") for label in labels)


def test_a_range_of_seven_days_labels_its_rows_as_days():
    labels = _by_day_labels(dt.date(2026, 12, 7), dt.date(2026, 12, 13))

    assert labels
    assert not any(label.startswith("Semana del ") for label in labels)
