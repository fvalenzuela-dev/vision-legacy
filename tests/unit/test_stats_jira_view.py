"""Fallbacks of the Jira summary view that the screen cannot reach with a real Jira reply."""

import datetime as dt

from radar_equipo.domain.periods import RecordPeriod
from radar_equipo.jira.incidents import IncidentsStatus, SummaryIssues, SummarySection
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
