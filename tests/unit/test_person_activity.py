"""Tests for ``team_summary.build_person_activity``: open and resolved issues per person."""

import datetime as dt

from radar_equipo.jira import team_summary
from radar_equipo.jira.client import JiraIssue
from radar_equipo.jira.incidents import (
    IncidentsStatus,
    SummaryIssues,
    SummaryReason,
    SummarySection,
)

DATE_FROM = dt.date(2026, 11, 9)
DATE_TO = dt.date(2026, 11, 15)
ANA_ACCOUNT = "acc-ana"
PEOPLE = {ANA_ACCOUNT: "Ana Gómez"}
INSIDE = "2026-11-10T15:00:00.000+0000"
BEFORE_IN_SANTIAGO = "2026-11-09T02:00:00.000+0000"
UNASSIGNED_NAME = "Sin asignar"


def issue(
    key: str = "OPS-1",
    status: str = "Working",
    resolved: str | None = None,
    account: str | None = None,
    name: str | None = None,
) -> JiraIssue:
    return JiraIssue(
        issue_key=key,
        summary="Summary",
        status=status,
        assignee_account_id=account,
        assignee_name=name,
        priority=None,
        created=None,
        updated=None,
        resolved=resolved,
    )


def ok(*issues: JiraIssue) -> SummarySection:
    return SummarySection(status=IncidentsStatus.OK, issues=list(issues))


def activity(
    tickets_resolved: SummarySection | None = None,
    tickets_open: SummarySection | None = None,
    stories_resolved: SummarySection | None = None,
    stories_open: SummarySection | None = None,
    people: dict[str, str] | None = None,
) -> team_summary.ActivityByPerson:
    issues = SummaryIssues(
        tickets_resolved=tickets_resolved or ok(),
        tickets_open=tickets_open or ok(),
        stories_resolved=stories_resolved or ok(),
        stories_open=stories_open or ok(),
    )
    return team_summary.build_person_activity(
        issues, DATE_FROM, DATE_TO, PEOPLE if people is None else people
    )


def figures(row: team_summary.PersonActivity) -> tuple[str, int, int, int, int]:
    return (
        row.name,
        row.tickets_open,
        row.tickets_resolved,
        row.stories_open,
        row.stories_resolved,
    )


def test_open_and_resolved_tickets_of_a_catalog_person_share_one_row():
    result = activity(
        tickets_open=ok(issue("OPS-1", account=ANA_ACCOUNT, name="Ana Jira")),
        tickets_resolved=ok(issue("OPS-2", resolved=INSIDE, account=ANA_ACCOUNT)),
    )

    assert [figures(row) for row in result.rows] == [("Ana Gómez", 1, 1, 0, 0)]


def test_story_columns_come_from_the_story_sections():
    result = activity(
        stories_open=ok(issue("HIST-1", account=ANA_ACCOUNT)),
        stories_resolved=ok(issue("HIST-2", resolved=INSIDE, account=ANA_ACCOUNT)),
    )

    assert [figures(row) for row in result.rows] == [("Ana Gómez", 0, 0, 1, 1)]


def test_a_ticket_resolved_the_day_before_the_range_in_santiago_does_not_count():
    result = activity(tickets_resolved=ok(issue(resolved=BEFORE_IN_SANTIAGO, account=ANA_ACCOUNT)))

    assert result.rows == []


def test_dismissed_issues_count_nowhere_and_leave_the_person_without_a_row():
    dismissed = [
        issue(status=status, account=ANA_ACCOUNT) for status in ("Desestimado", "Rechazado")
    ]
    resolved = [
        issue(status=status, resolved=INSIDE, account=ANA_ACCOUNT)
        for status in ("Desestimado", "Rechazado")
    ]

    result = activity(
        tickets_open=ok(*dismissed),
        stories_open=ok(*dismissed),
        tickets_resolved=ok(*resolved),
        stories_resolved=ok(*resolved),
    )

    assert result.rows == []
    assert result.unassigned is None


def test_an_assignee_outside_the_catalog_has_no_row_and_is_not_unassigned():
    result = activity(tickets_open=ok(issue(account="acc-x", name="Zoe Jira")))

    assert result.rows == []
    assert result.unassigned is None


def test_an_assignee_with_a_name_and_no_account_has_no_row_and_is_not_unassigned():
    result = activity(tickets_open=ok(issue(name="Pedro")))

    assert result.rows == []
    assert result.unassigned is None


def test_a_jira_name_equal_to_a_catalog_name_does_not_add_to_that_row():
    result = activity(
        tickets_open=ok(
            issue("OPS-1", account=ANA_ACCOUNT),
            issue("OPS-2", account="acc-x", name="Ana Gómez"),
        )
    )

    assert [figures(row) for row in result.rows] == [("Ana Gómez", 1, 0, 0, 0)]


def test_only_the_catalog_person_shows_when_another_account_has_more_tickets():
    result = activity(
        tickets_open=ok(
            issue("OPS-1", account=ANA_ACCOUNT),
            *[issue(f"OPS-{n}", account="acc-x", name="Zoe") for n in range(2, 6)],
        )
    )

    assert [figures(row) for row in result.rows] == [("Ana Gómez", 1, 0, 0, 0)]


def test_unassigned_issues_go_to_their_own_field_and_not_to_the_rows():
    result = activity(
        tickets_open=ok(issue("OPS-1")),
        tickets_resolved=ok(issue("OPS-2", resolved=INSIDE)),
        stories_open=ok(issue("HIST-1")),
        stories_resolved=ok(issue("HIST-2", resolved=INSIDE)),
    )

    assert result.rows == []
    assert result.unassigned is not None
    assert figures(result.unassigned) == (UNASSIGNED_NAME, 1, 1, 1, 1)


def test_unassigned_is_none_when_nobody_without_assignee_has_data():
    result = activity(tickets_open=ok(issue(account=ANA_ACCOUNT)))

    assert result.unassigned is None


def test_rows_follow_the_person_order_key_by_the_sum_of_their_figures():
    names = {"acc-small": "Small", "acc-big": "Big", "acc-beta": "beta", "acc-alpha": "Alpha"}
    result = activity(
        tickets_open=ok(
            *[issue(f"OPS-{n}", account="acc-small") for n in range(3)],
            *[issue(f"OPS-{n + 10}", account="acc-big") for n in range(5)],
            issue("OPS-30", account="acc-beta"),
            issue("OPS-31", account="acc-alpha"),
        ),
        people=names,
    )

    assert [row.name for row in result.rows] == ["Big", "Small", "Alpha", "beta"]


def test_a_failed_section_adds_nothing_and_the_others_are_still_counted():
    failed = SummarySection(status=IncidentsStatus.ERROR, error_message="down")

    result = activity(
        stories_open=failed,
        tickets_open=ok(issue(account=ANA_ACCOUNT)),
    )

    assert [figures(row) for row in result.rows] == [("Ana Gómez", 1, 0, 0, 0)]
    assert result.stories_open.available is False
    assert result.tickets_open.available is True


def test_sections_states_keep_the_reason_of_a_skipped_section():
    skipped = SummarySection(
        status=IncidentsStatus.NOT_CONFIGURED, reason=SummaryReason.NO_HISTORY_JQL
    )

    result = activity(stories_resolved=skipped, stories_open=skipped)

    assert result.stories_resolved.reason is SummaryReason.NO_HISTORY_JQL
    assert result.stories_open.reason is SummaryReason.NO_HISTORY_JQL


def created_issue(key: str, created: str | None, **kwargs) -> JiraIssue:
    return issue(key, **kwargs).model_copy(update={"created": created})


def unassigned_keys(issues: SummaryIssues) -> list[tuple[str, bool]]:
    return [
        (item.issue.issue_key, item.story) for item in team_summary.unassigned_open_issues(issues)
    ]


def summary(tickets_open: SummarySection, stories_open: SummarySection | None = None):
    return SummaryIssues(
        tickets_resolved=ok(),
        tickets_open=tickets_open,
        stories_resolved=ok(),
        stories_open=stories_open or ok(),
    )


def test_unassigned_open_issues_skip_assigned_and_dismissed_ones():
    tickets = ok(
        issue("OPS-1"),
        issue("OPS-2", account=ANA_ACCOUNT, name="Ana"),
        issue("OPS-3", status=" Desestimado "),
        issue("OPS-4", name="Name without account"),
    )

    assert unassigned_keys(summary(tickets)) == [("OPS-1", False)]


def test_unassigned_open_issues_flag_stories_by_section_and_match_the_activity_row():
    tickets = ok(issue("OPS-1"), issue("OPS-2"))
    stories = ok(issue("HIST-1"), issue("HIST-2", account=ANA_ACCOUNT))
    sections = summary(tickets, stories)

    found = team_summary.unassigned_open_issues(sections)
    row = team_summary.build_person_activity(sections, DATE_FROM, DATE_TO, PEOPLE).unassigned

    assert row is not None
    assert sum(1 for item in found if not item.story) == row.tickets_open == 2
    assert sum(1 for item in found if item.story) == row.stories_open == 1


def test_unassigned_open_issues_are_ordered_by_created_then_natural_key():
    tickets = ok(
        created_issue("OPS-5", "2026-12-03T10:00:00.000+0000"),
        created_issue("OPS-10", "2026-12-02T10:00:00.000+0000"),
        created_issue("OPS-9", "2026-12-02T10:00:00.000+0000"),
        created_issue("OPS-4", "2026-12-01T10:00:00.000+0000"),
    )

    assert [key for key, _ in unassigned_keys(summary(tickets))] == [
        "OPS-4",
        "OPS-9",
        "OPS-10",
        "OPS-5",
    ]


def test_unassigned_open_issues_without_a_usable_created_go_last_by_key():
    tickets = ok(
        created_issue("OPS-9", None),
        created_issue("OPS-3", "not a date"),
        created_issue("OPS-7", "2026-12-01T10:00:00"),
        created_issue("OPS-8", "2026-12-01T10:00:00.000+0000"),
    )

    assert [key for key, _ in unassigned_keys(summary(tickets))] == [
        "OPS-8",
        "OPS-3",
        "OPS-7",
        "OPS-9",
    ]


def test_an_unusable_section_adds_no_unassigned_issues():
    failed = SummarySection(status=IncidentsStatus.ERROR, error_message="boom")
    skipped = SummarySection(
        status=IncidentsStatus.NOT_CONFIGURED, reason=SummaryReason.NO_HISTORY_JQL
    )

    assert unassigned_keys(summary(ok(issue("OPS-1")), failed)) == [("OPS-1", False)]
    assert unassigned_keys(summary(ok(issue("OPS-1")), skipped)) == [("OPS-1", False)]
