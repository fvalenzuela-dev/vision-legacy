"""Tests for ``dashboard_view.build_dashboard``: formatting, dashes, total and notices."""

from radar_equipo.jira.client import JiraIssue
from radar_equipo.jira.incidents import (
    IncidentsStatus,
    SummaryIssues,
    SummaryReason,
    SummarySection,
)
from radar_equipo.jira.team_summary import ActivityByPerson, PersonActivity, SectionState
from radar_equipo.web import dashboard_view, ui_messages

DASH = ui_messages.EMPTY_CELL_TEXT
USABLE = SectionState(available=True)


def ok() -> SummarySection:
    return SummarySection(status=IncidentsStatus.OK)


def issues(**overrides: SummarySection) -> SummaryIssues:
    values = {
        "tickets_resolved": ok(),
        "tickets_open": ok(),
        "stories_resolved": ok(),
        "stories_open": ok(),
    }
    values.update(overrides)
    return SummaryIssues(**values)


def person(name: str, t_open: int, t_res: int, s_open: int, s_res: int) -> PersonActivity:
    return PersonActivity(name, t_open, t_res, s_open, s_res)


def activity(
    rows: list[PersonActivity],
    unassigned: PersonActivity | None = None,
    **states: SectionState,
) -> ActivityByPerson:
    values = {
        "tickets_resolved": USABLE,
        "tickets_open": USABLE,
        "stories_resolved": USABLE,
        "stories_open": USABLE,
    }
    values.update(states)
    return ActivityByPerson(rows=rows, unassigned=unassigned, **values)


def cells(row: dashboard_view.DashboardRow) -> list[str]:
    return [
        row.label,
        row.tickets_open,
        row.tickets_resolved,
        row.stories_open,
        row.stories_resolved,
    ]


def test_unassigned_goes_after_the_people_and_the_total_sums_every_row():
    result = activity(
        [person("Ana", 1, 2, 3, 4), person("Bruno", 10, 20, 30, 40)],
        unassigned=person(ui_messages.UNASSIGNED_HEADING, 100, 200, 300, 400),
    )

    view = dashboard_view.build_dashboard(issues(), result)

    assert view.problem is None
    assert [cells(row)[0] for row in view.rows] == ["Ana", "Bruno", ui_messages.UNASSIGNED_HEADING]
    assert cells(view.rows[0]) == ["Ana", "1", "2", "3", "4"]
    assert view.total is not None
    assert cells(view.total) == [ui_messages.TOTAL_HEADING, "111", "222", "333", "444"]


def test_without_rows_the_total_is_all_zeros():
    view = dashboard_view.build_dashboard(issues(), activity([]))

    assert view.rows == []
    assert view.total is not None
    assert cells(view.total) == [ui_messages.TOTAL_HEADING, "0", "0", "0", "0"]


def test_a_failed_section_blanks_only_its_column_and_alerts_with_danger():
    failed = SummarySection(status=IncidentsStatus.ERROR, error_message="boom")
    result = activity([person("Ana", 1, 2, 3, 4)], tickets_resolved=SectionState(available=False))

    view = dashboard_view.build_dashboard(issues(tickets_resolved=failed), result)

    assert cells(view.rows[0]) == ["Ana", "1", DASH, "3", "4"]
    assert view.total is not None
    assert cells(view.total) == [ui_messages.TOTAL_HEADING, "1", DASH, "3", "4"]
    assert [kind for kind, _ in view.alerts] == ["danger"]


def test_without_history_jql_the_story_columns_and_total_are_dashes_with_a_notice():
    skipped = SummarySection(
        status=IncidentsStatus.NOT_CONFIGURED, reason=SummaryReason.NO_HISTORY_JQL
    )
    off = SectionState(available=False, reason=SummaryReason.NO_HISTORY_JQL)
    result = activity([person("Ana", 1, 2, 0, 0)], stories_resolved=off, stories_open=off)

    view = dashboard_view.build_dashboard(
        issues(stories_resolved=skipped, stories_open=skipped), result
    )

    assert cells(view.rows[0]) == ["Ana", "1", "2", DASH, DASH]
    assert view.total is not None
    assert cells(view.total) == [ui_messages.TOTAL_HEADING, "1", "2", DASH, DASH]
    assert ("info", ui_messages.STORIES_NOT_CONFIGURED_TEXT) in view.alerts


def test_without_jira_there_is_only_the_problem_text():
    skipped = SummarySection(status=IncidentsStatus.NOT_CONFIGURED, reason=SummaryReason.NO_JIRA)
    off = SectionState(available=False, reason=SummaryReason.NO_JIRA)
    everything = {
        "tickets_resolved": skipped,
        "tickets_open": skipped,
        "stories_resolved": skipped,
        "stories_open": skipped,
    }
    states = {key: off for key in everything}

    view = dashboard_view.build_dashboard(issues(**everything), activity([], **states))

    assert view.problem == ui_messages.JIRA_NOT_CONFIGURED_TEXT
    assert view.rows == []
    assert view.total is None


BASE_URL = "https://jira.example/"


def open_issue(key: str, created: str | None = "2026-11-19T10:21:54.473-0500") -> JiraIssue:
    return JiraIssue(
        issue_key=key,
        summary=f"Summary of {key}",
        status="En QA",
        assignee_account_id=None,
        assignee_name=None,
        priority=None,
        created=created,
        updated=None,
        resolved=None,
    )


def test_unassigned_rows_are_written_with_url_kind_and_santiago_date():
    sections = issues(
        tickets_open=SummarySection(status=IncidentsStatus.OK, issues=[open_issue("OPS-1")]),
        stories_open=SummarySection(status=IncidentsStatus.OK, issues=[open_issue("HIST-1", None)]),
    )

    view = dashboard_view.build_dashboard(sections, activity([]), base_url=BASE_URL)

    assert view.unassigned_rows == [
        dashboard_view.UnassignedRow(
            "OPS-1",
            "https://jira.example/browse/OPS-1",
            "Summary of OPS-1",
            ui_messages.UNASSIGNED_KIND_TICKET,
            "En QA",
            "19-11-2026 12:21",
        ),
        dashboard_view.UnassignedRow(
            "HIST-1",
            "https://jira.example/browse/HIST-1",
            "Summary of HIST-1",
            ui_messages.UNASSIGNED_KIND_STORY,
            "En QA",
            "",
        ),
    ]


def test_without_jira_there_are_no_unassigned_rows():
    no_jira = SummarySection(status=IncidentsStatus.NOT_CONFIGURED, reason=SummaryReason.NO_JIRA)

    view = dashboard_view.build_dashboard(
        issues(tickets_resolved=no_jira), activity([]), base_url=BASE_URL
    )

    assert view.unassigned_rows == []
    assert view.problem == ui_messages.JIRA_NOT_CONFIGURED_TEXT
