"""Tests for ``dashboard_view.build_dashboard``: formatting, dashes, total and notices."""

import datetime as dt

import pytest

from radar_equipo.jira.incidents import (
    IncidentsStatus,
    SummaryIssues,
    SummaryReason,
    SummarySection,
)
from radar_equipo.jira.team_summary import (
    ActivityByPerson,
    PersonActivity,
    ResolutionGroup,
    ResolutionKind,
    ResolutionKindTimes,
    ResolutionTimes,
    SectionState,
)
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


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, DASH),
        (dt.timedelta(seconds=30), "0 min"),
        (dt.timedelta(minutes=45), "45 min"),
        (dt.timedelta(hours=5, minutes=30), "5 h 30 min"),
        (dt.timedelta(hours=5), "5 h"),
        (dt.timedelta(days=2, hours=4), "2 d 4 h"),
        (dt.timedelta(days=2), "2 d"),
    ],
)
def test_duration_text(value, expected):
    assert dashboard_view.duration_text(value) == expected


def resolution(available: bool = True, missing_deploy: int = 0) -> ResolutionTimes:
    empty = ResolutionGroup(0, None, None)
    return ResolutionTimes(
        kinds=(
            ResolutionKindTimes(
                ResolutionKind.DOCUMENTS,
                agents=ResolutionGroup(3, dt.timedelta(hours=2), dt.timedelta(hours=3)),
                people=empty,
            ),
            ResolutionKindTimes(ResolutionKind.MAIL, agents=empty, people=empty),
            ResolutionKindTimes(
                ResolutionKind.OTHER,
                agents=empty,
                people=ResolutionGroup(1, dt.timedelta(minutes=45), dt.timedelta(minutes=45)),
            ),
        ),
        tickets_resolved=SectionState(available=available),
        missing_deploy=missing_deploy,
    )


def test_build_dashboard_without_resolution_times_has_none():
    view = dashboard_view.build_dashboard(issues(), activity([]))

    assert view.resolution_times is None


def test_build_dashboard_formats_the_resolution_rows():
    view = dashboard_view.build_dashboard(issues(), activity([]), resolution_times=resolution())
    docs = ui_messages.DOCUMENTS_BLOCK_KIND_LABEL
    mail = ui_messages.MAIL_BLOCK_KIND_LABEL
    other = ui_messages.OTHER_KIND_LABEL
    agents = ui_messages.AGENT_RESOLVED_GROUP_LABEL
    people = ui_messages.PEOPLE_RESOLVED_GROUP_LABEL

    assert view.resolution_times is not None
    assert view.resolution_times.alert is None
    assert [
        (row.kind, row.label, row.tickets, row.median, row.mean)
        for row in view.resolution_times.rows
    ] == [
        (docs, agents, "3", "2 h", "3 h"),
        (docs, people, "0", DASH, DASH),
        (mail, agents, "0", DASH, DASH),
        (mail, people, "0", DASH, DASH),
        (other, agents, "0", DASH, DASH),
        (other, people, "1", "45 min", "45 min"),
    ]


def test_build_dashboard_resolution_with_failed_section_shows_dashes_and_alert():
    failed = SummarySection(status=IncidentsStatus.ERROR, error_message="boom")

    view = dashboard_view.build_dashboard(
        issues(tickets_resolved=failed),
        activity([], tickets_resolved=SectionState(available=False)),
        resolution_times=resolution(available=False),
    )

    assert view.resolution_times is not None
    assert view.resolution_times.alert
    assert len(view.resolution_times.rows) == 6
    assert all(
        (row.tickets, row.median, row.mean) == (DASH, DASH, DASH)
        for row in view.resolution_times.rows
    )


def test_build_dashboard_resolution_warns_about_tickets_without_deploy_date():
    view = dashboard_view.build_dashboard(
        issues(), activity([]), resolution_times=resolution(missing_deploy=2)
    )

    assert view.resolution_times is not None
    assert view.resolution_times.warning == (
        ui_messages.DASHBOARD_RESOLUTION_MISSING_DEPLOY_TEXT.format(count=2)
    )
    assert "2 tickets no tienen fecha de paso a «En Deploy»" in view.resolution_times.warning


def test_build_dashboard_resolution_warning_uses_the_singular_for_one_ticket():
    view = dashboard_view.build_dashboard(
        issues(), activity([]), resolution_times=resolution(missing_deploy=1)
    )

    assert view.resolution_times is not None
    assert view.resolution_times.warning == (
        "1 ticket no tiene fecha de paso a «En Deploy»: "
        "se cuenta en Tickets, pero no en la mediana ni el promedio."
    )


def test_build_dashboard_resolution_has_no_warning_without_missing_deploy():
    view = dashboard_view.build_dashboard(issues(), activity([]), resolution_times=resolution())

    assert view.resolution_times is not None
    assert view.resolution_times.warning is None


def test_build_dashboard_resolution_has_no_warning_when_the_section_failed():
    view = dashboard_view.build_dashboard(
        issues(), activity([]), resolution_times=resolution(available=False, missing_deploy=3)
    )

    assert view.resolution_times is not None
    assert view.resolution_times.warning is None
