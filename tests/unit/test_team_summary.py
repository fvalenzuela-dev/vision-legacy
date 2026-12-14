"""Tests for ``team_summary.build_team_summary``: classification and figures of the Jira summary."""

import datetime as dt

import pytest

from radar_equipo.jira import team_summary
from radar_equipo.jira.client import JiraIssue
from radar_equipo.jira.incidents import (
    IncidentsStatus,
    SummaryIssues,
    SummaryReason,
    SummarySection,
)

WEEK_FROM = dt.date(2026, 11, 9)
WEEK_TO = dt.date(2026, 11, 15)
FRIDAY = dt.date(2026, 11, 13)
MONTH_FROM = dt.date(2026, 11, 1)
MONTH_TO = dt.date(2026, 11, 30)
YEAR_FROM = dt.date(2026, 1, 1)
YEAR_TO = dt.date(2026, 12, 31)
ANA_ACCOUNT = "acc-ana"
BRUNO_ACCOUNT = "acc-bruno"
PEOPLE = {ANA_ACCOUNT: "Ana Gómez", BRUNO_ACCOUNT: "Bruno Díaz"}
MONDAY_RESOLVED = "2026-11-09T15:00:00.000+0000"
TUESDAY_RESOLVED = "2026-11-10T15:00:00.000+0000"
FRIDAY_RESOLVED = "2026-11-13T15:00:00.000+0000"
SATURDAY_RESOLVED = "2026-11-14T15:00:00.000+0000"
UNASSIGNED_NAME = "Sin asignar"


def issue(
    key: str = "OPS-1",
    status: str = "Done",
    resolved: str | None = None,
    category: str = "",
    account: str | None = None,
    name: str | None = None,
    epic: str | None = None,
    summary: str = "Summary",
    labels: tuple[str, ...] = (),
    created: str | None = None,
    deployed: str | None = None,
) -> JiraIssue:
    return JiraIssue(
        issue_key=key,
        summary=summary,
        status=status,
        assignee_account_id=account,
        assignee_name=name,
        priority=None,
        created=created,
        updated=None,
        resolved=resolved,
        status_category=category,
        epic_key=None if epic is None else "EPIC-1",
        epic_summary=epic,
        labels=labels,
        deployed=deployed,
    )


def section(*issues: JiraIssue, truncated: bool = False) -> SummarySection:
    return SummarySection(status=IncidentsStatus.OK, issues=list(issues), truncated=truncated)


def error_section(message: str = "Jira down") -> SummarySection:
    return SummarySection(status=IncidentsStatus.ERROR, error_message=message)


def skipped_section(reason: SummaryReason) -> SummarySection:
    return SummarySection(status=IncidentsStatus.NOT_CONFIGURED, reason=reason)


def make_issues(
    tickets_resolved: SummarySection | None = None,
    tickets_open: SummarySection | None = None,
    stories_resolved: SummarySection | None = None,
    stories_open: SummarySection | None = None,
) -> SummaryIssues:
    return SummaryIssues(
        tickets_resolved=tickets_resolved or section(),
        tickets_open=tickets_open or section(),
        stories_resolved=stories_resolved or section(),
        stories_open=stories_open or section(),
    )


def week_summary(issues: SummaryIssues, today: dt.date = FRIDAY) -> team_summary.TeamSummary:
    return team_summary.build_team_summary(issues, WEEK_FROM, WEEK_TO, today, PEOPLE)


def day_counts(summary: team_summary.TeamSummary) -> list[tuple[dt.date, int]]:
    return [(row.day, row.count) for row in summary.resolved_by_day]


def pending_of(status: str, category: str) -> team_summary.PendingCounts:
    issues = make_issues(tickets_open=section(issue(status=status, category=category)))
    pending = week_summary(issues).pending
    assert pending is not None
    return pending


def test_resolved_tickets_count_and_days_of_the_week():
    issues = make_issues(
        tickets_resolved=section(
            issue("OPS-1", resolved=MONDAY_RESOLVED),
            issue("OPS-2", resolved=TUESDAY_RESOLVED),
            issue("OPS-3", resolved=FRIDAY_RESOLVED),
        )
    )

    summary = week_summary(issues)

    assert summary.resolved_count == 3
    assert day_counts(summary) == [
        (dt.date(2026, 11, 9), 1),
        (dt.date(2026, 11, 10), 1),
        (dt.date(2026, 11, 11), 0),
        (dt.date(2026, 11, 12), 0),
        (dt.date(2026, 11, 13), 1),
    ]


def test_resolution_is_read_in_santiago_time():
    issues = make_issues(
        tickets_resolved=section(
            issue("OPS-1", resolved="2026-11-14T01:30:00.000+0000"),
            issue("OPS-2", resolved="2026-11-09T02:00:00.000+0000"),
        )
    )

    summary = week_summary(issues)

    assert summary.resolved_count == 1
    assert (dt.date(2026, 11, 13), 1) in day_counts(summary)
    assert dt.date(2026, 11, 8) not in [day for day, _ in day_counts(summary)]


def test_last_minute_of_the_period_counts_and_the_next_one_does_not():
    issues = make_issues(
        tickets_resolved=section(
            issue("OPS-1", resolved="2026-11-16T02:59:59.999+0000"),
            issue("OPS-2", resolved="2026-11-16T03:00:00.000+0000"),
        )
    )

    summary = week_summary(issues)

    assert summary.resolved_count == 1
    assert (dt.date(2026, 11, 15), 1) in day_counts(summary)


def test_first_minute_of_the_period_counts_and_the_previous_one_does_not():
    issues = make_issues(
        tickets_resolved=section(
            issue("OPS-1", resolved="2026-11-09T03:00:00.000+0000"),
            issue("OPS-2", resolved="2026-11-09T02:59:59.999+0000"),
        )
    )

    summary = week_summary(issues)

    assert summary.resolved_count == 1
    assert (dt.date(2026, 11, 9), 1) in day_counts(summary)


@pytest.mark.parametrize("resolved", [None, "", "not a date", "2026-11-10T15:00:00"])
def test_issue_without_a_usable_resolution_date_is_ignored(resolved):
    issues = make_issues(
        tickets_resolved=section(issue(resolved=resolved)),
        stories_resolved=section(issue(resolved=resolved)),
    )

    summary = week_summary(issues)

    assert summary.resolved_count == 0
    assert summary.finished_stories == []
    assert summary.finished_count == 0


@pytest.mark.parametrize("status", [" Desestimado ", "RECHAZADO", "desestimado", "Rechazado"])
def test_dismissed_ticket_is_listed_and_not_counted(status):
    dismissed = issue("OPS-9", status=status, resolved=TUESDAY_RESOLVED, account=ANA_ACCOUNT)
    done = issue("OPS-1", resolved=TUESDAY_RESOLVED, account=ANA_ACCOUNT)
    issues = make_issues(tickets_resolved=section(dismissed, done))

    summary = week_summary(issues)

    assert [item.issue_key for item in summary.dismissed] == ["OPS-9"]
    assert summary.resolved_count == 1
    assert (dt.date(2026, 11, 10), 1) in day_counts(summary)
    assert [(row.name, row.count) for row in summary.resolved_by_person] == [("Ana Gómez", 1)]


def test_dismissed_ticket_outside_the_period_is_not_listed():
    outside = issue("OPS-9", status="Desestimado", resolved="2026-11-02T15:00:00.000+0000")
    issues = make_issues(tickets_resolved=section(outside))

    summary = week_summary(issues)

    assert summary.dismissed == []
    assert summary.resolved_count == 0


def test_dismissed_story_is_not_a_finished_story():
    issues = make_issues(
        stories_resolved=section(
            issue("ST-1", status="Desestimado", resolved=TUESDAY_RESOLVED),
            issue("ST-2", status=" rechazado ", resolved=TUESDAY_RESOLVED),
            issue("ST-3", resolved=TUESDAY_RESOLVED),
        )
    )

    summary = week_summary(issues)

    assert [row.issue_key for row in summary.finished_stories] == ["ST-3"]
    assert summary.finished_count == 1
    assert summary.dismissed == []


def test_finished_story_carries_key_summary_epic_assignee_and_date():
    story = issue(
        "ST-1",
        resolved=FRIDAY_RESOLVED,
        account=ANA_ACCOUNT,
        epic="Epic title",
        summary="Story title",
    )
    issues = make_issues(stories_resolved=section(story))

    summary = week_summary(issues)

    assert summary.finished_stories == [
        team_summary.StoryRow(
            issue_key="ST-1",
            summary="Story title",
            epic="Epic title",
            assignee="Ana Gómez",
            finished=dt.date(2026, 11, 13),
        )
    ]


def test_finished_story_outside_the_period_is_left_out():
    issues = make_issues(
        stories_resolved=section(
            issue("ST-1", resolved="2026-11-08T15:00:00.000+0000"),
            issue("ST-2", resolved="2026-11-16T15:00:00.000+0000"),
        )
    )

    summary = week_summary(issues)

    assert summary.finished_stories == []
    assert summary.finished_count == 0


@pytest.mark.parametrize("epic", [None, ""])
def test_story_without_an_epic_summary_has_no_epic(epic):
    issues = make_issues(stories_resolved=section(issue(resolved=FRIDAY_RESOLVED, epic=epic)))

    summary = week_summary(issues)

    assert summary.finished_stories[0].epic is None


def test_finished_stories_keep_the_order_of_jira():
    issues = make_issues(
        stories_resolved=section(
            issue("ST-2", resolved=FRIDAY_RESOLVED),
            issue("ST-1", resolved=MONDAY_RESOLVED),
        )
    )

    summary = week_summary(issues)

    assert [row.issue_key for row in summary.finished_stories] == ["ST-2", "ST-1"]


def test_the_origin_section_decides_between_ticket_and_story():
    issues = make_issues(
        tickets_resolved=section(issue("OPS-1", resolved=MONDAY_RESOLVED)),
        stories_resolved=section(issue("ST-1", resolved=MONDAY_RESOLVED)),
    )

    summary = week_summary(issues)

    assert summary.resolved_count == 1
    assert [row.issue_key for row in summary.finished_stories] == ["ST-1"]
    assert summary.finished_count == 1


def test_a_deploy_status_is_deploy():
    assert pending_of(" En Deploy ", "indeterminate") == team_summary.PendingCounts(deploy=1)
    assert pending_of("DEPLOY", "new") == team_summary.PendingCounts(deploy=1)


def test_a_blocked_status_is_blocked_even_with_an_active_category():
    assert pending_of("Bloqueado", "indeterminate") == team_summary.PendingCounts(blocked=1)
    assert pending_of(" BLOQUEADO ", "") == team_summary.PendingCounts(blocked=1)


def test_other_statuses_are_split_by_category():
    assert pending_of("Working", "indeterminate") == team_summary.PendingCounts(in_progress=1)
    assert pending_of("Backlog", "new") == team_summary.PendingCounts(todo=1)


@pytest.mark.parametrize("category", ["", "done", "unknown"])
def test_an_unrecognized_category_is_other(category):
    assert pending_of("Whatever", category) == team_summary.PendingCounts(other=1)


def test_pending_total_is_the_sum_of_every_group():
    open_tickets = [
        issue("OPS-1", "En Deploy", category="new"),
        issue("OPS-2", "Bloqueado", category="new"),
        issue("OPS-3", "Working", category="indeterminate"),
        issue("OPS-4", "Backlog", category="new"),
        issue("OPS-5", "Backlog", category="new"),
        issue("OPS-6", "Odd"),
    ]

    summary = week_summary(make_issues(tickets_open=section(*open_tickets)))

    assert summary.pending == team_summary.PendingCounts(
        deploy=1, blocked=1, in_progress=1, todo=2, other=1
    )
    assert summary.pending is not None
    assert summary.pending.total == 6


@pytest.mark.parametrize("status", [" Desestimado ", "RECHAZADO", "rechazado"])
@pytest.mark.parametrize("category", ["indeterminate", "new", ""])
def test_a_dismissed_open_ticket_is_not_pending(status, category):
    assert pending_of(status, category) == team_summary.PendingCounts()


def test_pending_total_excludes_dismissed_tickets():
    open_tickets = [
        issue("OPS-1", "Backlog", category="new"),
        issue("OPS-2", "Desestimado", category="new"),
        issue("OPS-3", "Working", category="indeterminate"),
        issue("OPS-4", "Rechazado", category="indeterminate"),
        issue("OPS-5", "Desestimado"),
    ]

    summary = week_summary(make_issues(tickets_open=section(*open_tickets)))

    assert summary.pending == team_summary.PendingCounts(in_progress=1, todo=1)
    assert summary.pending is not None
    assert summary.pending.total == 2


def test_pending_ignores_the_resolution_date():
    open_ticket = issue("OPS-1", "Backlog", category="new", resolved=MONDAY_RESOLVED)

    summary = week_summary(make_issues(tickets_open=section(open_ticket)))

    assert summary.resolved_count == 0
    assert summary.pending == team_summary.PendingCounts(todo=1)


def in_progress_issues() -> SummaryIssues:
    ana = {"account": ANA_ACCOUNT}
    bruno = {"account": BRUNO_ACCOUNT}
    return make_issues(
        stories_open=section(
            issue("ST-1", "En Desarrollo", category="indeterminate", **ana),
            issue("ST-2", " en desarrollo ", category="indeterminate", **bruno),
            issue("ST-3", "En QA", category="indeterminate", **ana),
            issue("ST-4", "QA", category="indeterminate", **ana),
            issue("ST-5", "EN QA", category="indeterminate", **bruno),
            issue("ST-6", "Revisión", category="indeterminate", **bruno),
            issue("ST-7", "Backlog", category="new", **ana),
            issue("ST-8", "En QA", category="new", **ana),
            issue("ST-9", "En desarrollo", category="done", **ana),
        ),
        stories_resolved=section(
            issue("ST-10", resolved=MONDAY_RESOLVED, **ana),
            issue("ST-11", resolved=TUESDAY_RESOLVED, **ana),
            issue("ST-12", resolved=TUESDAY_RESOLVED, **bruno),
        ),
    )


def progress_issues() -> SummaryIssues:
    ana = {"account": ANA_ACCOUNT}
    bruno = {"account": BRUNO_ACCOUNT}
    zoe = {"name": "Zoe", "account": "acc-zoe"}
    return make_issues(
        stories_open=section(
            issue("ST-1", "En Desarrollo", category="indeterminate", **ana),
            issue("ST-2", "En QA", category="indeterminate", **ana),
            issue("ST-3", "QA", category="indeterminate", **ana),
            issue("ST-4", "Backlog", category="new", **ana),
            issue("ST-5", "En QA", category="new", **ana),
            issue("ST-6", "En desarrollo", category="done", **ana),
            issue("ST-7", "Bloqueado", category="new", **ana),
            issue("ST-8", " en desarrollo ", category="indeterminate", **bruno),
            issue("ST-9", "EN QA", category="indeterminate", **bruno),
            issue("ST-10", "Revisión", category="indeterminate", **bruno),
            issue("ST-11", " BLOQUEADA ", category="indeterminate", **bruno),
            issue("ST-12", "Bloqueado", category="done", **zoe),
            issue("ST-13", "bloqueada", category="indeterminate", **zoe),
        ),
        stories_resolved=section(
            issue("ST-20", resolved=MONDAY_RESOLVED, **ana),
            issue("ST-21", resolved=TUESDAY_RESOLVED, **ana),
            issue("ST-22", resolved=TUESDAY_RESOLVED, **bruno),
        ),
    )


def progress_row(
    name: str,
    figures: tuple[int, int, int],
    total: int,
    finished: int | None,
) -> team_summary.StoryProgressRow:
    development, qa, blocked = figures
    return team_summary.StoryProgressRow(
        name=name,
        development=development,
        qa=qa,
        blocked=blocked,
        total=total,
        finished=finished,
    )


def test_stories_in_progress_are_split_by_status_name():
    summary = week_summary(progress_issues())

    assert summary.in_progress is not None
    assert summary.in_progress.development == 2
    assert summary.in_progress.qa == 3
    assert summary.in_progress.blocked == 4
    assert summary.in_progress.total == 9


def test_in_progress_rows_by_assignee_have_a_total_row():
    summary = week_summary(progress_issues())

    assert summary.in_progress is not None
    assert summary.in_progress.rows == [
        progress_row("Ana Gómez", (1, 2, 1), total=4, finished=2),
        progress_row("Bruno Díaz", (1, 1, 1), total=3, finished=1),
        progress_row("Zoe", (0, 0, 2), total=2, finished=0),
    ]
    assert summary.in_progress.total_row == progress_row("Total", (2, 3, 4), total=9, finished=3)


def unassigned_progress_issues() -> SummaryIssues:
    ana = {"account": ANA_ACCOUNT}
    return make_issues(
        stories_open=section(
            issue("ST-1", "En Desarrollo", category="indeterminate", **ana),
            issue("ST-2", "En QA", category="indeterminate", **ana),
            issue("ST-3", "Bloqueado", category="new", **ana),
            issue("ST-4", "En Desarrollo", category="indeterminate"),
            issue("ST-5", "En desarrollo", category="indeterminate"),
            issue("ST-6", "En QA", category="indeterminate"),
            issue("ST-7", "QA", category="indeterminate"),
            issue("ST-8", "En QA", category="indeterminate"),
            issue("ST-9", "Bloqueada", category="indeterminate"),
        ),
        stories_resolved=section(
            issue("ST-20", resolved=MONDAY_RESOLVED, **ana),
            issue("ST-21", resolved=TUESDAY_RESOLVED),
            issue("ST-22", resolved=TUESDAY_RESOLVED),
        ),
    )


def test_unassigned_stories_have_no_row_and_do_not_count_in_the_total_row():
    summary = week_summary(unassigned_progress_issues())

    assert summary.in_progress is not None
    assert summary.in_progress.rows == [progress_row("Ana Gómez", (1, 1, 1), total=3, finished=1)]
    assert summary.in_progress.total_row == progress_row("Total", (1, 1, 1), total=3, finished=1)


def test_unassigned_stories_still_count_in_the_global_in_progress_figures():
    summary = week_summary(unassigned_progress_issues())

    assert summary.in_progress is not None
    assert summary.in_progress.development == 3
    assert summary.in_progress.qa == 4
    assert summary.in_progress.blocked == 2
    assert summary.in_progress.total == 9
    assert summary.blocked_stories == 2
    assert summary.finished_count == 3


def test_with_only_unassigned_stories_there_are_no_rows_and_the_total_row_is_zero():
    summary = week_summary(
        make_issues(
            stories_open=section(
                issue("ST-1", "En QA", category="indeterminate"),
                issue("ST-2", "Bloqueado", category="new"),
            ),
            stories_resolved=section(issue("ST-3", resolved=MONDAY_RESOLVED)),
        )
    )

    assert summary.in_progress is not None
    assert summary.in_progress.rows == []
    assert summary.in_progress.total_row == progress_row("Total", (0, 0, 0), total=0, finished=0)
    assert summary.in_progress.total == 2


def test_blocked_stories_card_figure_matches_the_in_progress_blocked_columns():
    summary = week_summary(progress_issues())

    assert summary.in_progress is not None
    assert summary.blocked_stories == 4
    assert summary.in_progress.blocked == 4
    assert summary.in_progress.total_row.blocked == 4


def test_a_new_category_blocked_story_gives_its_assignee_a_blocked_row():
    summary = week_summary(
        make_issues(
            stories_open=section(issue("ST-1", "Bloqueado", category="new", account=ANA_ACCOUNT))
        )
    )

    assert summary.in_progress is not None
    assert summary.in_progress.rows == [progress_row("Ana Gómez", (0, 0, 1), total=1, finished=0)]


def test_an_indeterminate_blocked_story_is_blocked():
    summary = week_summary(
        make_issues(stories_open=section(issue("ST-1", "Bloqueado", category="indeterminate")))
    )

    assert summary.in_progress is not None
    assert summary.in_progress.blocked == 1
    assert summary.in_progress.total == 1


def test_an_unrecognized_story_status_is_not_in_the_total():
    summary = week_summary(
        make_issues(stories_open=section(issue("ST-1", "Revisión", category="indeterminate")))
    )

    assert summary.in_progress is not None
    assert summary.in_progress.total == 0
    assert summary.in_progress.total_row.total == 0


def test_a_person_with_only_other_stories_and_none_finished_has_no_row():
    carla = {"name": "Carla", "account": "acc-carla"}
    summary = week_summary(
        make_issues(
            stories_open=section(issue("ST-1", "Revisión", category="indeterminate", **carla))
        )
    )

    assert summary.in_progress is not None
    assert summary.in_progress.rows == []


def test_a_person_with_only_other_stories_and_one_finished_has_a_row_of_zeros():
    diego = {"name": "Diego", "account": "acc-diego"}
    summary = week_summary(
        make_issues(
            stories_open=section(issue("ST-1", "Revisión", category="indeterminate", **diego)),
            stories_resolved=section(issue("ST-2", resolved=MONDAY_RESOLVED, **diego)),
        )
    )

    assert summary.in_progress is not None
    assert summary.in_progress.rows == [progress_row("Diego", (0, 0, 0), total=0, finished=1)]


def test_the_in_progress_models_have_no_other_field():
    assert "other" not in team_summary.StoryProgressRow.model_fields
    assert "other" not in team_summary.InProgressSummary.model_fields


def test_story_status_name_lists_are_pairwise_disjoint():
    names = [
        team_summary.BLOCKED_STATUS_NAMES,
        team_summary.DEV_STATUS_NAMES,
        team_summary.QA_STATUS_NAMES,
    ]

    assert names[0].isdisjoint(names[1])
    assert names[0].isdisjoint(names[2])
    assert names[1].isdisjoint(names[2])


def test_in_progress_rows_are_ordered_by_total_then_name_and_include_finishers():
    issues = make_issues(
        stories_open=section(
            issue("ST-1", "En QA", category="indeterminate", account=BRUNO_ACCOUNT),
            issue("ST-2", "En QA", category="indeterminate", account=BRUNO_ACCOUNT),
            issue("ST-3", "En QA", category="indeterminate", account=ANA_ACCOUNT),
            issue("ST-4", "En QA", category="indeterminate", name="Zoe", account="acc-zoe"),
        ),
        stories_resolved=section(
            issue("ST-5", resolved=MONDAY_RESOLVED, name="Aaron", account="acc-aaron")
        ),
    )

    summary = week_summary(issues)

    assert summary.in_progress is not None
    assert [(row.name, row.total, row.finished) for row in summary.in_progress.rows] == [
        ("Bruno Díaz", 2, 0),
        ("Ana Gómez", 1, 0),
        ("Zoe", 1, 0),
        ("Aaron", 0, 1),
    ]


def test_blocked_is_computed_without_usable_finished_stories():
    issues = make_issues(
        stories_open=section(issue("ST-1", "Bloqueado", category="new", account=ANA_ACCOUNT)),
        stories_resolved=error_section(),
    )

    summary = week_summary(issues)

    assert summary.in_progress is not None
    assert summary.in_progress.rows == [
        progress_row("Ana Gómez", (0, 0, 1), total=1, finished=None)
    ]
    assert summary.in_progress.total_row == progress_row("Total", (0, 0, 1), total=1, finished=None)


def test_in_progress_total_row_is_zero_without_stories():
    summary = week_summary(make_issues())

    assert summary.in_progress is not None
    assert summary.in_progress.rows == []
    assert summary.in_progress.total_row == progress_row("Total", (0, 0, 0), total=0, finished=0)


def test_people_come_from_the_catalog_then_jira_then_unassigned():
    issues = make_issues(
        tickets_resolved=section(
            issue("OPS-1", resolved=MONDAY_RESOLVED, account=ANA_ACCOUNT, name="Ana (Jira)"),
            issue("OPS-2", resolved=MONDAY_RESOLVED, account="acc-x", name="Xavier"),
            issue("OPS-3", resolved=MONDAY_RESOLVED, account="acc-y", name=None),
            issue("OPS-4", resolved=MONDAY_RESOLVED),
            issue("OPS-5", resolved=MONDAY_RESOLVED, name="Loose name"),
        )
    )

    summary = week_summary(issues)

    names = {row.name for row in summary.resolved_by_person}
    assert names == {"Ana Gómez", "Xavier", UNASSIGNED_NAME, "Loose name"}


def test_resolved_by_person_is_ordered_by_count_then_name():
    issues = make_issues(
        tickets_resolved=section(
            issue("OPS-1", resolved=MONDAY_RESOLVED, name="Zoe", account="acc-z"),
            issue("OPS-2", resolved=MONDAY_RESOLVED, name="beto", account="acc-b"),
            issue("OPS-3", resolved=MONDAY_RESOLVED, name="Carla", account="acc-c"),
            issue("OPS-4", resolved=MONDAY_RESOLVED, name="Carla", account="acc-c"),
            issue("OPS-5", resolved=MONDAY_RESOLVED, name="Aaron", account="acc-a"),
            issue("OPS-6", resolved=MONDAY_RESOLVED, name="Aaron", account="acc-a"),
        )
    )

    summary = week_summary(issues)

    assert [(row.name, row.count) for row in summary.resolved_by_person] == [
        ("Aaron", 2),
        ("Carla", 2),
        ("beto", 1),
        ("Zoe", 1),
    ]


def test_week_shows_saturday_with_resolved_but_not_sunday():
    issues = make_issues(tickets_resolved=section(issue(resolved=SATURDAY_RESOLVED)))

    summary = week_summary(issues)

    assert day_counts(summary) == [
        (dt.date(2026, 11, 9), 0),
        (dt.date(2026, 11, 10), 0),
        (dt.date(2026, 11, 11), 0),
        (dt.date(2026, 11, 12), 0),
        (dt.date(2026, 11, 13), 0),
        (dt.date(2026, 11, 14), 1),
    ]


def test_week_shows_the_whole_working_week_even_before_friday():
    summary = week_summary(make_issues(), today=dt.date(2026, 11, 10))

    assert [row.day for row in summary.resolved_by_day] == [
        dt.date(2026, 11, day) for day in (9, 10, 11, 12, 13)
    ]


def test_month_shows_working_days_up_to_today_plus_weekends_with_resolved():
    issues = make_issues(
        tickets_resolved=section(
            issue("OPS-1", resolved="2026-11-07T15:00:00.000+0000"),
            issue("OPS-2", resolved="2026-11-07T16:00:00.000+0000"),
            issue("OPS-3", resolved="2026-11-20T15:00:00.000+0000"),
        )
    )

    summary = team_summary.build_team_summary(
        issues, MONTH_FROM, MONTH_TO, dt.date(2026, 11, 20), PEOPLE
    )

    expected_days = [
        dt.date(2026, 11, day) for day in (2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 16, 17, 18, 19, 20)
    ]
    assert [row.day for row in summary.resolved_by_day] == expected_days
    assert dict(day_counts(summary))[dt.date(2026, 11, 7)] == 2
    assert dict(day_counts(summary))[dt.date(2026, 11, 20)] == 1
    assert summary.resolved_count == 3
    assert sum(row.count for row in summary.resolved_by_day) == summary.resolved_count


def test_month_keeps_a_working_day_after_today_when_it_has_resolved():
    issues = make_issues(tickets_resolved=section(issue(resolved="2026-11-24T15:00:00.000+0000")))

    summary = team_summary.build_team_summary(
        issues, MONTH_FROM, MONTH_TO, dt.date(2026, 11, 20), PEOPLE
    )

    assert summary.resolved_by_day[-1] == team_summary.DayCount(day=dt.date(2026, 11, 24), count=1)
    assert dt.date(2026, 11, 23) not in [row.day for row in summary.resolved_by_day]


def test_a_period_of_thirty_one_days_is_a_month():
    summary = team_summary.build_team_summary(
        make_issues(), dt.date(2026, 1, 1), dt.date(2026, 1, 31), dt.date(2026, 1, 8), PEOPLE
    )

    assert [row.day for row in summary.resolved_by_day] == [
        dt.date(2026, 1, 1),
        dt.date(2026, 1, 2),
        dt.date(2026, 1, 5),
        dt.date(2026, 1, 6),
        dt.date(2026, 1, 7),
        dt.date(2026, 1, 8),
    ]


def test_a_period_of_twenty_eight_days_is_a_month():
    summary = team_summary.build_team_summary(
        make_issues(), dt.date(2026, 2, 1), dt.date(2026, 2, 28), dt.date(2026, 2, 3), PEOPLE
    )

    assert [row.day for row in summary.resolved_by_day] == [
        dt.date(2026, 2, 2),
        dt.date(2026, 2, 3),
    ]


def test_month_today_after_the_period_shows_the_whole_period():
    summary = team_summary.build_team_summary(
        make_issues(), dt.date(2026, 2, 1), dt.date(2026, 2, 28), dt.date(2026, 6, 1), PEOPLE
    )

    assert summary.resolved_by_day[-1].day == dt.date(2026, 2, 27)
    assert len(summary.resolved_by_day) == 20


def test_year_has_one_row_per_iso_week_up_to_the_current_one():
    issues = make_issues(
        tickets_resolved=section(
            issue("OPS-1", resolved="2026-01-05T15:00:00.000+0000"),
            issue("OPS-2", resolved="2026-01-11T15:00:00.000+0000"),
            issue("OPS-3", resolved="2026-11-20T15:00:00.000+0000"),
        )
    )

    summary = team_summary.build_team_summary(
        issues, YEAR_FROM, YEAR_TO, dt.date(2026, 11, 20), PEOPLE
    )

    rows = summary.resolved_by_day
    assert len(rows) == 47
    assert rows[0] == team_summary.DayCount(day=dt.date(2025, 12, 29), count=0)
    assert rows[1] == team_summary.DayCount(day=dt.date(2026, 1, 5), count=2)
    assert rows[-1] == team_summary.DayCount(day=dt.date(2026, 11, 16), count=1)
    assert all(row.day.weekday() == 0 for row in rows)
    assert sum(row.count for row in rows) == summary.resolved_count == 3


def test_year_keeps_a_later_week_that_has_resolved():
    issues = make_issues(tickets_resolved=section(issue(resolved="2026-12-02T15:00:00.000+0000")))

    summary = team_summary.build_team_summary(
        issues, YEAR_FROM, YEAR_TO, dt.date(2026, 11, 20), PEOPLE
    )

    assert summary.resolved_by_day[-1] == team_summary.DayCount(day=dt.date(2026, 11, 30), count=1)
    assert summary.resolved_by_day[-2].day == dt.date(2026, 11, 16)


def test_without_issues_every_figure_is_zero_and_lists_are_empty():
    summary = week_summary(make_issues())

    assert summary.resolved_count == 0
    assert summary.resolved_by_person == []
    assert summary.dismissed == []
    assert summary.finished_stories == []
    assert summary.finished_count == 0
    assert summary.pending == team_summary.PendingCounts()
    assert [row.count for row in summary.resolved_by_day] == [0, 0, 0, 0, 0]
    assert len(summary.resolved_by_day) == 5
    for state in (
        summary.tickets_resolved_state,
        summary.tickets_open_state,
        summary.stories_resolved_state,
        summary.stories_open_state,
    ):
        assert state == team_summary.SectionState(available=True)


def test_failed_resolved_tickets_leave_their_figures_empty_and_keep_the_rest():
    issues = make_issues(
        tickets_resolved=error_section("Jira down"),
        tickets_open=section(issue("OPS-1", "Backlog", category="new")),
    )

    summary = week_summary(issues)

    assert summary.resolved_count is None
    assert summary.resolved_by_day == []
    assert summary.resolved_by_person == []
    assert summary.dismissed == []
    assert summary.tickets_resolved_state == team_summary.SectionState(
        available=False, error_message="Jira down"
    )
    assert summary.pending == team_summary.PendingCounts(todo=1)
    assert summary.tickets_open_state.available is True


def test_failed_open_tickets_have_no_pending_counts():
    summary = week_summary(make_issues(tickets_open=error_section("boom")))

    assert summary.pending is None
    assert summary.tickets_open_state == team_summary.SectionState(
        available=False, error_message="boom"
    )
    assert summary.resolved_count == 0


def test_stories_without_history_jql_have_no_story_figures():
    reason = SummaryReason.NO_HISTORY_JQL
    issues = make_issues(
        stories_resolved=skipped_section(reason), stories_open=skipped_section(reason)
    )

    summary = week_summary(issues)

    assert summary.finished_count is None
    assert summary.finished_stories == []
    assert summary.in_progress is None
    assert summary.stories_resolved_state == team_summary.SectionState(
        available=False, reason=reason
    )
    assert summary.stories_open_state == team_summary.SectionState(available=False, reason=reason)
    assert summary.resolved_count == 0


def test_without_jira_nothing_is_available():
    reason = SummaryReason.NO_JIRA
    no_jira = skipped_section(reason)
    issues = SummaryIssues(
        tickets_resolved=no_jira,
        tickets_open=no_jira,
        stories_resolved=no_jira,
        stories_open=no_jira,
    )

    summary = week_summary(issues)

    assert summary.resolved_count is None
    assert summary.pending is None
    assert summary.finished_count is None
    assert summary.in_progress is None
    assert summary.tickets_open_state.reason is SummaryReason.NO_JIRA


def test_open_stories_without_finished_stories_have_unknown_finished_counts():
    issues = make_issues(
        stories_open=section(issue("ST-1", "En QA", category="indeterminate", account=ANA_ACCOUNT)),
        stories_resolved=error_section(),
    )

    summary = week_summary(issues)

    assert summary.in_progress is not None
    assert summary.in_progress.rows == [
        progress_row("Ana Gómez", (0, 1, 0), total=1, finished=None)
    ]
    assert summary.in_progress.total_row.finished is None
    assert summary.finished_count is None


def test_finished_stories_without_open_stories_have_no_progress():
    issues = make_issues(
        stories_open=error_section(),
        stories_resolved=section(issue("ST-1", resolved=MONDAY_RESOLVED)),
    )

    summary = week_summary(issues)

    assert summary.in_progress is None
    assert summary.finished_count == 1


@pytest.mark.parametrize(
    "field",
    ["tickets_resolved", "tickets_open", "stories_resolved", "stories_open"],
)
def test_a_truncated_section_marks_only_its_part_as_incomplete(field):
    sections = {field: section(truncated=True)}
    states = {
        "tickets_resolved": "tickets_resolved_state",
        "tickets_open": "tickets_open_state",
        "stories_resolved": "stories_resolved_state",
        "stories_open": "stories_open_state",
    }

    summary = week_summary(make_issues(**sections))

    flags = {name: getattr(summary, attribute).incomplete for name, attribute in states.items()}
    assert flags == {name: name == field for name in states}
    assert getattr(summary, states[field]).available is True


def test_pending_counts_start_at_zero():
    counts = team_summary.PendingCounts()

    assert (counts.deploy, counts.blocked, counts.in_progress, counts.todo, counts.other) == (
        0,
        0,
        0,
        0,
        0,
    )
    assert counts.total == 0


def test_pending_counts_every_ticket_of_a_group():
    statuses = [
        ("En Deploy", "new"),
        ("Deploy", "new"),
        ("Bloqueado", "new"),
        ("Bloqueado", "new"),
        ("Working", "indeterminate"),
        ("Working", "indeterminate"),
        ("Odd", ""),
        ("Odd", ""),
    ]
    open_tickets = [
        issue(f"OPS-{number}", status, category=category)
        for number, (status, category) in enumerate(statuses)
    ]

    summary = week_summary(make_issues(tickets_open=section(*open_tickets)))

    assert summary.pending == team_summary.PendingCounts(
        deploy=2, blocked=2, in_progress=2, other=2
    )


def test_a_period_of_eight_days_lists_days_up_to_today():
    summary = team_summary.build_team_summary(
        make_issues(), dt.date(2026, 11, 9), dt.date(2026, 11, 16), dt.date(2026, 11, 10), PEOPLE
    )

    assert [row.day for row in summary.resolved_by_day] == [
        dt.date(2026, 11, 9),
        dt.date(2026, 11, 10),
    ]


def test_a_period_of_thirty_two_days_is_listed_by_week():
    summary = team_summary.build_team_summary(
        make_issues(), dt.date(2026, 1, 1), dt.date(2026, 2, 1), dt.date(2026, 2, 1), PEOPLE
    )

    assert [row.day for row in summary.resolved_by_day] == [
        dt.date(2025, 12, 29),
        dt.date(2026, 1, 5),
        dt.date(2026, 1, 12),
        dt.date(2026, 1, 19),
        dt.date(2026, 1, 26),
    ]


def test_year_keeps_the_week_of_the_last_day_when_it_has_resolved():
    issues = make_issues(tickets_resolved=section(issue(resolved="2026-12-30T15:00:00.000+0000")))

    summary = team_summary.build_team_summary(
        issues, YEAR_FROM, YEAR_TO, dt.date(2026, 11, 20), PEOPLE
    )

    assert summary.resolved_by_day[-1] == team_summary.DayCount(day=dt.date(2026, 12, 28), count=1)


def test_in_progress_skips_inactive_stories_and_keeps_reading_the_rest():
    issues = make_issues(
        stories_open=section(
            issue("ST-1", "Backlog", category="new", account=ANA_ACCOUNT),
            issue("ST-2", "En QA", category="indeterminate", account=ANA_ACCOUNT),
        )
    )

    summary = week_summary(issues)

    assert summary.in_progress is not None
    assert summary.in_progress.qa == 1
    assert summary.in_progress.total == 1


def unassigned_todo_of(*issues: JiraIssue) -> int | None:
    return week_summary(make_issues(stories_open=section(*issues))).unassigned_todo_stories


def test_unassigned_new_story_counts_as_pending():
    assert unassigned_todo_of(issue("ST-1", "Backlog", category="new")) == 1


def test_new_story_with_an_assignee_does_not_count():
    assert unassigned_todo_of(issue("ST-1", category="new", account=ANA_ACCOUNT, name="Ana")) == 0


@pytest.mark.parametrize(
    ("account", "name"), [(ANA_ACCOUNT, None), (None, "Ana")], ids=["only-account", "only-name"]
)
def test_new_story_with_a_partial_assignee_does_not_count(account, name):
    assert unassigned_todo_of(issue("ST-1", category="new", account=account, name=name)) == 0


@pytest.mark.parametrize("category", ["indeterminate", "done"])
def test_unassigned_story_of_another_category_does_not_count(category):
    assert unassigned_todo_of(issue("ST-1", category=category)) == 0


def test_unassigned_new_story_named_qa_counts_and_is_not_in_qa():
    summary = week_summary(
        make_issues(stories_open=section(issue("ST-1", "En QA", category="new")))
    )

    assert summary.unassigned_todo_stories == 1
    assert summary.in_progress is not None
    assert summary.in_progress.qa == 0


def test_unassigned_count_in_a_mix_leaves_in_progress_unchanged():
    base = in_progress_issues()
    extra = [issue("ST-20", "Backlog", category="new"), issue("ST-21", "En QA", category="new")]
    mixed = make_issues(
        stories_open=section(*base.stories_open.issues, *extra),
        stories_resolved=base.stories_resolved,
    )

    summary = week_summary(mixed)

    assert summary.unassigned_todo_stories == 2
    assert summary.in_progress == week_summary(base).in_progress


def test_without_open_stories_the_unassigned_count_is_zero():
    assert unassigned_todo_of() == 0


@pytest.mark.parametrize(
    "open_stories",
    [error_section("boom"), skipped_section(SummaryReason.NO_HISTORY_JQL)],
    ids=["error", "no-history-jql"],
)
def test_unavailable_open_stories_have_no_unassigned_count(open_stories):
    summary = week_summary(make_issues(stories_open=open_stories))

    assert summary.unassigned_todo_stories is None


def test_unassigned_new_tickets_do_not_count_as_stories():
    issues = make_issues(tickets_open=section(issue("OPS-1", category="new")))

    assert week_summary(issues).unassigned_todo_stories == 0


def development_of(*issues: JiraIssue) -> int:
    summary = week_summary(make_issues(stories_open=section(*issues)))
    assert summary.in_progress is not None
    return summary.in_progress.development


@pytest.mark.parametrize("status", ["En curso", " EN CURSO ", "En desarrollo"])
def test_story_in_progress_status_counts_as_development(status):
    assert development_of(issue("ST-1", status, category="indeterminate")) == 1


def blocked_of(*issues: JiraIssue, tickets: tuple[JiraIssue, ...] = ()) -> int | None:
    summary = week_summary(
        make_issues(stories_open=section(*issues), tickets_open=section(*tickets))
    )
    return summary.blocked_stories


@pytest.mark.parametrize("category", ["indeterminate", "new"])
@pytest.mark.parametrize("status", ["Bloqueado", "Bloqueada", " BLOQUEADA "])
def test_blocked_stories_count_in_any_category(status, category):
    assert blocked_of(issue("ST-1", status, category=category)) == 1


def test_other_statuses_are_not_blocked_stories():
    assert blocked_of(issue("ST-1", "En curso", category="indeterminate")) == 0


def test_blocked_tickets_are_not_blocked_stories():
    assert blocked_of(tickets=(issue("OPS-1", "Bloqueado", category="indeterminate"),)) == 0


def test_blocked_story_stays_out_of_development_and_qa_buckets():
    base = in_progress_issues()
    extra = issue("ST-90", "Bloqueado", category="indeterminate")
    mixed = make_issues(
        stories_open=section(*base.stories_open.issues, extra),
        stories_resolved=base.stories_resolved,
    )

    before = week_summary(base).in_progress
    after = week_summary(mixed).in_progress
    assert before is not None
    assert after is not None
    assert (after.development, after.qa) == (before.development, before.qa)


def test_without_open_stories_blocked_count_is_zero():
    assert blocked_of() == 0


@pytest.mark.parametrize(
    "open_stories",
    [error_section("boom"), skipped_section(SummaryReason.NO_HISTORY_JQL)],
    ids=["error", "no-history-jql"],
)
def test_unavailable_open_stories_have_no_blocked_count(open_stories):
    summary = week_summary(make_issues(stories_open=open_stories))

    assert summary.blocked_stories is None


PRIORITY_LABEL = "LLT_Priorizado"
PRIORITIZED_FIELDS = {"prioritized_enabled", "prioritized_count"}
DAY_BEFORE_PERIOD_RESOLVED = "2026-11-08T15:00:00.000+0000"
NAIVE_RESOLVED = "2026-11-10T15:00:00"
LAST_DAY_SANTIAGO_RESOLVED = "2026-11-16T01:30:00.000+0000"
DISMISSED_STATUS = "Desestimado"
REJECTED_STATUS = "Rechazado"
PRIORITIZED = (PRIORITY_LABEL,)


def prioritized_count_of(
    issues: SummaryIssues, label: str | None = PRIORITY_LABEL
) -> team_summary.TeamSummary:
    return team_summary.build_team_summary(
        issues, WEEK_FROM, WEEK_TO, FRIDAY, PEOPLE, priority_label=label
    )


def test_without_a_priority_label_the_count_is_disabled_and_the_rest_is_unchanged():
    issues = make_issues(
        tickets_resolved=section(issue("OPS-1", resolved=MONDAY_RESOLVED, labels=PRIORITIZED)),
        tickets_open=section(issue("OPS-2", status="Open", category="new", labels=PRIORITIZED)),
    )

    without = week_summary(issues)
    explicit_none = prioritized_count_of(issues, None)

    assert without.prioritized_enabled is False
    assert without.prioritized_count is None
    assert explicit_none.prioritized_enabled is False
    assert explicit_none.prioritized_count is None
    assert explicit_none.model_dump(exclude=PRIORITIZED_FIELDS) == without.model_dump(
        exclude=PRIORITIZED_FIELDS
    )


def test_a_pending_ticket_with_the_label_counts():
    issues = make_issues(
        tickets_open=section(issue(status="Open", category="new", labels=PRIORITIZED))
    )

    summary = prioritized_count_of(issues)

    assert summary.prioritized_enabled is True
    assert summary.prioritized_count == 1


def test_a_dismissed_pending_ticket_with_the_label_does_not_count():
    issues = make_issues(
        tickets_open=section(issue(status=DISMISSED_STATUS, category="new", labels=PRIORITIZED))
    )

    assert prioritized_count_of(issues).prioritized_count == 0


def test_a_pending_ticket_without_the_label_does_not_count():
    issues = make_issues(tickets_open=section(issue(status="Open", category="new", labels=("x",))))

    assert prioritized_count_of(issues).prioritized_count == 0


def test_a_ticket_resolved_in_the_period_with_the_label_counts():
    issues = make_issues(
        tickets_resolved=section(issue(resolved=MONDAY_RESOLVED, labels=PRIORITIZED))
    )

    assert prioritized_count_of(issues).prioritized_count == 1


def test_a_rejected_resolved_ticket_with_the_label_does_not_count():
    issues = make_issues(
        tickets_resolved=section(
            issue(status=REJECTED_STATUS, resolved=MONDAY_RESOLVED, labels=PRIORITIZED)
        )
    )

    assert prioritized_count_of(issues).prioritized_count == 0


def test_a_ticket_resolved_the_day_before_the_period_does_not_count():
    issues = make_issues(
        tickets_resolved=section(issue(resolved=DAY_BEFORE_PERIOD_RESOLVED, labels=PRIORITIZED))
    )

    assert prioritized_count_of(issues).prioritized_count == 0


@pytest.mark.parametrize("resolved", [None, "", NAIVE_RESOLVED], ids=["none", "empty", "naive"])
def test_a_resolved_ticket_without_a_usable_date_does_not_count(resolved: str | None):
    issues = make_issues(tickets_resolved=section(issue(resolved=resolved, labels=PRIORITIZED)))

    assert prioritized_count_of(issues).prioritized_count == 0


def test_a_ticket_resolved_after_midnight_utc_on_the_last_day_in_santiago_counts():
    issues = make_issues(
        tickets_resolved=section(issue(resolved=LAST_DAY_SANTIAGO_RESOLVED, labels=PRIORITIZED))
    )

    summary = prioritized_count_of(issues)

    assert summary.resolved_count == 1
    assert summary.prioritized_count == 1


def test_the_label_is_compared_after_strip_and_casefold():
    issues = make_issues(
        tickets_open=section(issue(status="Open", category="new", labels=(" llt_priorizado ",)))
    )

    assert prioritized_count_of(issues).prioritized_count == 1


@pytest.mark.parametrize("label", ["LLT_Priorizado2", "XLLT_Priorizado"])
def test_a_label_that_only_contains_the_configured_one_does_not_count(label: str):
    issues = make_issues(
        tickets_open=section(issue(status="Open", category="new", labels=(label,)))
    )

    assert prioritized_count_of(issues).prioritized_count == 0


def test_an_issue_with_several_labels_counts_once():
    issues = make_issues(
        tickets_open=section(
            issue(status="Open", category="new", labels=("a", PRIORITY_LABEL, "b"))
        )
    )

    assert prioritized_count_of(issues).prioritized_count == 1


def test_the_same_key_in_both_sections_counts_once():
    issues = make_issues(
        tickets_open=section(issue("OPS-1", status="Open", category="new", labels=PRIORITIZED)),
        tickets_resolved=section(issue("OPS-1", resolved=MONDAY_RESOLVED, labels=PRIORITIZED)),
    )

    assert prioritized_count_of(issues).prioritized_count == 1


def test_two_pending_and_one_resolved_ticket_count_three():
    issues = make_issues(
        tickets_open=section(
            issue("OPS-1", status="Open", category="new", labels=PRIORITIZED),
            issue("OPS-2", status="In progress", category="indeterminate", labels=PRIORITIZED),
        ),
        tickets_resolved=section(issue("OPS-3", resolved=MONDAY_RESOLVED, labels=PRIORITIZED)),
    )

    assert prioritized_count_of(issues).prioritized_count == 3


def test_empty_available_sections_count_zero():
    summary = prioritized_count_of(make_issues())

    assert summary.prioritized_enabled is True
    assert summary.prioritized_count == 0


def test_the_count_is_none_when_open_tickets_fail():
    issues = make_issues(
        tickets_open=error_section(),
        tickets_resolved=section(issue(resolved=MONDAY_RESOLVED, labels=PRIORITIZED)),
    )

    summary = prioritized_count_of(issues)

    assert summary.prioritized_enabled is True
    assert summary.prioritized_count is None


def test_the_count_is_none_when_resolved_tickets_fail():
    issues = make_issues(
        tickets_open=section(issue(status="Open", category="new", labels=PRIORITIZED)),
        tickets_resolved=error_section(),
    )

    summary = prioritized_count_of(issues)

    assert summary.prioritized_enabled is True
    assert summary.prioritized_count is None


def test_the_count_is_none_without_jira():
    issues = make_issues(
        tickets_open=skipped_section(SummaryReason.NO_JIRA),
        tickets_resolved=skipped_section(SummaryReason.NO_JIRA),
    )

    summary = prioritized_count_of(issues)

    assert summary.prioritized_enabled is True
    assert summary.prioritized_count is None


def test_a_truncated_open_section_counts_what_was_received():
    issues = make_issues(
        tickets_open=section(
            issue(status="Open", category="new", labels=PRIORITIZED), truncated=True
        )
    )

    assert prioritized_count_of(issues).prioritized_count == 1


def test_a_truncated_resolved_section_counts_what_was_received():
    issues = make_issues(
        tickets_resolved=section(
            issue(resolved=MONDAY_RESOLVED, labels=PRIORITIZED), truncated=True
        )
    )

    assert prioritized_count_of(issues).prioritized_count == 1


def test_stories_do_not_add_to_the_count():
    issues = make_issues(
        stories_open=section(issue(status="Open", category="new", labels=PRIORITIZED)),
        stories_resolved=section(issue(resolved=MONDAY_RESOLVED, labels=PRIORITIZED)),
    )

    assert prioritized_count_of(issues).prioritized_count == 0


AGENT_LABEL = "LLT_Agent_Resolved"
DAY_AFTER_PERIOD_RESOLVED = "2026-11-16T15:00:00.000+0000"
AGENTS = (AGENT_LABEL,)


def agent_summary(
    issues: SummaryIssues,
    label: str | None = AGENT_LABEL,
    priority_label: str | None = None,
) -> team_summary.TeamSummary:
    return team_summary.build_team_summary(
        issues,
        WEEK_FROM,
        WEEK_TO,
        FRIDAY,
        PEOPLE,
        priority_label=priority_label,
        agent_label=label,
    )


def resolved_issues(*issues: JiraIssue) -> SummaryIssues:
    return make_issues(tickets_resolved=section(*issues))


def test_without_an_agent_label_the_agent_figure_is_disabled():
    issues = resolved_issues(issue("OPS-1", resolved=MONDAY_RESOLVED, labels=AGENTS))

    summary = agent_summary(issues, None)

    assert summary.agent_resolved_enabled is False
    assert summary.agent_resolved_count is None


def test_the_default_summary_has_the_agent_figure_disabled():
    summary = week_summary(make_issues())

    assert summary.agent_resolved_enabled is False
    assert summary.agent_resolved_count is None


def test_counts_the_resolved_tickets_that_carry_the_agent_label():
    issues = resolved_issues(
        issue("OPS-1", resolved=MONDAY_RESOLVED, labels=AGENTS),
        issue("OPS-2", resolved=TUESDAY_RESOLVED, labels=AGENTS),
        issue("OPS-3", resolved=TUESDAY_RESOLVED, labels=("other",)),
    )

    summary = agent_summary(issues)

    assert summary.agent_resolved_enabled is True
    assert summary.agent_resolved_count == 2


def test_the_label_is_compared_normalized_and_exactly():
    issues = resolved_issues(
        issue("OPS-1", resolved=MONDAY_RESOLVED, labels=(" llt_agent_resolved ",)),
        issue("OPS-2", resolved=MONDAY_RESOLVED, labels=(f"{AGENT_LABEL}_Old",)),
        issue("OPS-3", resolved=MONDAY_RESOLVED, labels=("Agent",)),
    )

    assert agent_summary(issues).agent_resolved_count == 1


@pytest.mark.parametrize(
    "resolved",
    [DAY_BEFORE_PERIOD_RESOLVED, DAY_AFTER_PERIOD_RESOLVED, None],
    ids=["before", "after", "no-date"],
)
def test_a_labeled_ticket_resolved_outside_the_period_does_not_count(resolved):
    issues = resolved_issues(issue("OPS-1", resolved=resolved, labels=AGENTS))

    assert agent_summary(issues).agent_resolved_count == 0


@pytest.mark.parametrize("status", [DISMISSED_STATUS, REJECTED_STATUS])
def test_a_dismissed_labeled_ticket_does_not_count(status):
    issues = resolved_issues(issue("OPS-1", status=status, resolved=MONDAY_RESOLVED, labels=AGENTS))

    assert agent_summary(issues).agent_resolved_count == 0


def test_a_pending_labeled_ticket_does_not_count():
    issues = make_issues(
        tickets_open=section(issue("OPS-1", status="Open", category="new", labels=AGENTS))
    )

    assert agent_summary(issues).agent_resolved_count == 0


def test_a_resolved_labeled_story_does_not_count():
    issues = make_issues(
        stories_resolved=section(issue("OPS-1", resolved=MONDAY_RESOLVED, labels=AGENTS))
    )

    assert agent_summary(issues).agent_resolved_count == 0


def test_the_same_key_twice_counts_once():
    issues = resolved_issues(
        issue("OPS-1", resolved=MONDAY_RESOLVED, labels=AGENTS),
        issue("OPS-1", resolved=TUESDAY_RESOLVED, labels=AGENTS),
    )

    assert agent_summary(issues).agent_resolved_count == 1


def test_no_labeled_ticket_gives_zero_not_none():
    issues = resolved_issues(issue("OPS-1", resolved=MONDAY_RESOLVED))

    assert agent_summary(issues).agent_resolved_count == 0


@pytest.mark.parametrize(
    "unusable",
    [error_section(), skipped_section(SummaryReason.NO_JIRA)],
    ids=["error", "no-jira"],
)
def test_an_unusable_resolved_section_gives_none_but_stays_enabled(unusable):
    summary = agent_summary(make_issues(tickets_resolved=unusable))

    assert summary.agent_resolved_enabled is True
    assert summary.agent_resolved_count is None


def test_a_failed_pending_section_does_not_affect_the_agent_figure():
    issues = make_issues(
        tickets_resolved=section(issue("OPS-1", resolved=MONDAY_RESOLVED, labels=AGENTS)),
        tickets_open=error_section(),
    )

    assert agent_summary(issues).agent_resolved_count == 1


def test_a_truncated_resolved_section_counts_the_labeled_tickets_received():
    issues = make_issues(
        tickets_resolved=section(
            issue("OPS-1", resolved=MONDAY_RESOLVED, labels=AGENTS), truncated=True
        )
    )

    assert agent_summary(issues).agent_resolved_count == 1


def test_the_agent_figure_never_exceeds_the_resolved_count():
    issues = resolved_issues(
        issue("OPS-1", resolved=MONDAY_RESOLVED, labels=AGENTS),
        issue("OPS-2", status=DISMISSED_STATUS, resolved=MONDAY_RESOLVED, labels=AGENTS),
        issue("OPS-3", resolved=TUESDAY_RESOLVED),
    )

    summary = agent_summary(issues)

    assert summary.resolved_count is not None
    assert summary.agent_resolved_count is not None
    assert summary.agent_resolved_count <= summary.resolved_count


def test_the_agent_label_does_not_change_the_prioritized_count():
    issues = make_issues(
        tickets_resolved=section(
            issue("OPS-1", resolved=MONDAY_RESOLVED, labels=(PRIORITY_LABEL, AGENT_LABEL)),
            issue("OPS-2", resolved=MONDAY_RESOLVED, labels=AGENTS),
        ),
        tickets_open=section(issue("OPS-3", status="Open", category="new", labels=PRIORITIZED)),
    )

    with_agent = agent_summary(issues, AGENT_LABEL, PRIORITY_LABEL)
    without_agent = agent_summary(issues, None, PRIORITY_LABEL)

    assert with_agent.prioritized_count == without_agent.prioritized_count == 2


def person_rows(
    summary: team_summary.TeamSummary,
) -> dict[str, tuple[int, int | None]]:
    return {row.name: (row.count, row.agent_count) for row in summary.resolved_by_person}


def test_each_person_row_carries_its_agent_count():
    issues = resolved_issues(
        issue("OPS-1", resolved=MONDAY_RESOLVED, account=ANA_ACCOUNT, labels=AGENTS),
        issue("OPS-2", resolved=MONDAY_RESOLVED, account=ANA_ACCOUNT, labels=AGENTS),
        issue("OPS-3", resolved=MONDAY_RESOLVED, account=ANA_ACCOUNT),
        issue("OPS-4", resolved=MONDAY_RESOLVED, account="acc-z", name="Zoe"),
    )

    summary = agent_summary(issues)

    assert person_rows(summary) == {"Ana Gómez": (3, 2), "Zoe": (1, 0)}


def test_without_an_agent_label_every_person_agent_count_is_none():
    issues = resolved_issues(
        issue("OPS-1", resolved=MONDAY_RESOLVED, account=ANA_ACCOUNT, labels=AGENTS),
        issue("OPS-2", resolved=MONDAY_RESOLVED, account="acc-z", name="Zoe"),
    )

    summary = agent_summary(issues, None)

    assert person_rows(summary) == {"Ana Gómez": (1, None), "Zoe": (1, None)}


def test_person_agent_count_normalizes_the_label_but_not_substrings():
    issues = resolved_issues(
        issue(
            "OPS-1",
            resolved=MONDAY_RESOLVED,
            account=ANA_ACCOUNT,
            labels=(" llt_agent_resolved ",),
        ),
        issue(
            "OPS-2",
            resolved=MONDAY_RESOLVED,
            account=ANA_ACCOUNT,
            labels=("LLT_Agent_Resolved_old",),
        ),
    )

    summary = agent_summary(issues)

    assert person_rows(summary) == {"Ana Gómez": (2, 1)}


def test_person_agent_count_skips_dismissed_and_out_of_period_tickets():
    issues = resolved_issues(
        issue("OPS-1", resolved=MONDAY_RESOLVED, account=ANA_ACCOUNT, labels=AGENTS),
        issue(
            "OPS-2",
            status=DISMISSED_STATUS,
            resolved=MONDAY_RESOLVED,
            account=ANA_ACCOUNT,
            labels=AGENTS,
        ),
        issue("OPS-3", resolved=DAY_AFTER_PERIOD_RESOLVED, account=ANA_ACCOUNT, labels=AGENTS),
    )

    summary = agent_summary(issues)

    assert person_rows(summary) == {"Ana Gómez": (1, 1)}


def test_an_unassigned_labeled_ticket_counts_in_the_unassigned_row():
    issues = resolved_issues(issue("OPS-1", resolved=MONDAY_RESOLVED, labels=AGENTS))

    summary = agent_summary(issues)

    assert person_rows(summary) == {UNASSIGNED_NAME: (1, 1)}


def test_the_person_agent_counts_add_up_to_the_agent_resolved_count():
    issues = resolved_issues(
        issue("OPS-1", resolved=MONDAY_RESOLVED, account=ANA_ACCOUNT, labels=AGENTS),
        issue("OPS-2", resolved=MONDAY_RESOLVED, account=BRUNO_ACCOUNT, labels=AGENTS),
        issue("OPS-3", resolved=MONDAY_RESOLVED, account=BRUNO_ACCOUNT, labels=AGENTS),
        issue("OPS-4", resolved=MONDAY_RESOLVED, labels=AGENTS),
        issue("OPS-5", resolved=MONDAY_RESOLVED, account=ANA_ACCOUNT),
    )

    summary = agent_summary(issues)

    total = sum(row.agent_count or 0 for row in summary.resolved_by_person)
    assert total == summary.agent_resolved_count == 4


def test_the_person_order_does_not_depend_on_the_agent_label():
    issues = resolved_issues(
        issue("OPS-1", resolved=MONDAY_RESOLVED, account=ANA_ACCOUNT),
        issue("OPS-2", resolved=MONDAY_RESOLVED, account=ANA_ACCOUNT),
        issue("OPS-3", resolved=MONDAY_RESOLVED, account=BRUNO_ACCOUNT, labels=AGENTS),
    )

    with_label = [row.name for row in agent_summary(issues).resolved_by_person]
    without_label = [row.name for row in agent_summary(issues, None).resolved_by_person]

    assert with_label == without_label == ["Ana Gómez", "Bruno Díaz"]


def test_a_failed_resolved_section_leaves_no_person_rows_with_the_agent_label():
    summary = agent_summary(make_issues(tickets_resolved=error_section()))

    assert summary.resolved_by_person == []


def agent_keys_of(*issues: JiraIssue) -> tuple[str, ...] | None:
    return agent_summary(resolved_issues(*issues)).agent_resolved_keys


def test_the_agent_keys_are_the_labeled_resolved_tickets():
    summary = agent_summary(
        resolved_issues(
            issue("OPS-1", resolved=MONDAY_RESOLVED, labels=AGENTS),
            issue("OPS-2", resolved=TUESDAY_RESOLVED, labels=AGENTS),
            issue("OPS-3", resolved=TUESDAY_RESOLVED, labels=("other",)),
        )
    )

    assert summary.agent_resolved_keys == ("OPS-1", "OPS-2")
    assert summary.agent_resolved_count == 2


def test_the_agent_keys_are_ordered_by_day_then_by_natural_key():
    keys = agent_keys_of(
        issue("LLT-10", resolved=TUESDAY_RESOLVED, labels=AGENTS),
        issue("LLT-30", resolved=MONDAY_RESOLVED, labels=AGENTS),
        issue("LLT-9", resolved=TUESDAY_RESOLVED, labels=AGENTS),
    )

    assert keys == ("LLT-30", "LLT-9", "LLT-10")


def test_the_agent_keys_of_one_day_are_ordered_by_project_prefix_first():
    keys = agent_keys_of(
        issue("LLT-1", resolved=MONDAY_RESOLVED, labels=AGENTS),
        issue("ABC-20", resolved=MONDAY_RESOLVED, labels=AGENTS),
    )

    assert keys == ("ABC-20", "LLT-1")


def test_an_unusual_key_does_not_break_the_ordering():
    keys = agent_keys_of(
        issue("weird", resolved=MONDAY_RESOLVED, labels=AGENTS),
        issue("LLT-2", resolved=MONDAY_RESOLVED, labels=AGENTS),
    )

    assert keys is not None
    assert set(keys) == {"weird", "LLT-2"}


def test_a_dismissed_labeled_ticket_is_not_in_the_agent_keys():
    keys = agent_keys_of(
        issue("OPS-1", status=DISMISSED_STATUS, resolved=MONDAY_RESOLVED, labels=AGENTS),
        issue("OPS-2", resolved=MONDAY_RESOLVED, labels=AGENTS),
    )

    assert keys == ("OPS-2",)


def test_a_labeled_ticket_resolved_outside_the_period_is_not_in_the_agent_keys():
    keys = agent_keys_of(
        issue("OPS-1", resolved=DAY_BEFORE_PERIOD_RESOLVED, labels=AGENTS),
        issue("OPS-2", resolved=DAY_AFTER_PERIOD_RESOLVED, labels=AGENTS),
    )

    assert keys == ()


def test_the_agent_keys_normalize_the_label_but_not_substrings():
    keys = agent_keys_of(
        issue("OPS-1", resolved=MONDAY_RESOLVED, labels=(" llt_agent_resolved ",)),
        issue("OPS-2", resolved=MONDAY_RESOLVED, labels=(f"{AGENT_LABEL}_old",)),
    )

    assert keys == ("OPS-1",)


def test_a_repeated_key_appears_once_in_the_agent_keys():
    keys = agent_keys_of(
        issue("OPS-1", resolved=MONDAY_RESOLVED, labels=AGENTS),
        issue("OPS-1", resolved=TUESDAY_RESOLVED, labels=AGENTS),
    )

    assert keys == ("OPS-1",)


def test_without_labeled_tickets_the_agent_keys_are_empty_and_the_count_is_zero():
    summary = agent_summary(resolved_issues(issue("OPS-1", resolved=MONDAY_RESOLVED)))

    assert summary.agent_resolved_keys == ()
    assert summary.agent_resolved_count == 0


def test_without_an_agent_label_the_agent_keys_are_none():
    issues = resolved_issues(issue("OPS-1", resolved=MONDAY_RESOLVED, labels=AGENTS))

    summary = agent_summary(issues, None)

    assert summary.agent_resolved_keys is None
    assert summary.agent_resolved_enabled is False


def test_the_default_summary_has_no_agent_keys():
    assert week_summary(make_issues()).agent_resolved_keys is None


@pytest.mark.parametrize(
    "unusable",
    [error_section(), skipped_section(SummaryReason.NO_JIRA)],
    ids=["error", "no-jira"],
)
def test_an_unusable_resolved_section_gives_no_agent_keys(unusable):
    summary = agent_summary(make_issues(tickets_resolved=unusable))

    assert summary.agent_resolved_keys is None
    assert summary.agent_resolved_count is None


def test_a_truncated_resolved_section_lists_the_labeled_tickets_received():
    issues = make_issues(
        tickets_resolved=section(
            issue("OPS-1", resolved=MONDAY_RESOLVED, labels=AGENTS), truncated=True
        )
    )

    assert agent_summary(issues).agent_resolved_keys == ("OPS-1",)


@pytest.mark.parametrize(("days", "expected"), [(31, False), (32, True), (1, False), (45, True)])
def test_a_range_is_weekly_only_beyond_thirty_one_days(days: int, expected: bool):
    date_from = dt.date(2026, 11, 1)

    assert (
        team_summary.is_weekly_range(date_from, date_from + dt.timedelta(days=days - 1)) is expected
    )


AGENT_LABEL = "llt_ai_resolved"
HOUR = dt.timedelta(hours=1)


def timed(key: str, hours: float, labels: tuple[str, ...] = (), status: str = "Done") -> JiraIssue:
    """Build a ticket resolved on Friday that reached deploy ``hours`` after its creation."""
    resolved = dt.datetime(2026, 11, 13, 15, tzinfo=dt.UTC)
    created = resolved - dt.timedelta(days=5)
    return issue(
        key,
        status=status,
        resolved=resolved.isoformat(),
        created=created.isoformat(),
        deployed=(created + dt.timedelta(hours=hours)).isoformat(),
        labels=labels,
    )


def resolution_times(*issues: JiraIssue) -> team_summary.ResolutionTimes:
    return team_summary.build_resolution_times(
        make_issues(tickets_resolved=section(*issues)), WEEK_FROM, WEEK_TO, AGENT_LABEL
    )


DOCUMENTS_LABEL = "LLT_Bloqueo_Documentos"
MAIL_LABEL = "LLT_Bloqueo_Mail"


def kind_order() -> list[team_summary.ResolutionKind]:
    return [
        team_summary.ResolutionKind.DOCUMENTS,
        team_summary.ResolutionKind.MAIL,
        team_summary.ResolutionKind.OTHER,
    ]


EMPTY_GROUP = team_summary.ResolutionGroup(0, None, None)


def kind_times(
    result: team_summary.ResolutionTimes, kind: team_summary.ResolutionKind
) -> team_summary.ResolutionKindTimes:
    return next(item for item in result.kinds if item.kind is kind)


def all_groups(result: team_summary.ResolutionTimes) -> list[team_summary.ResolutionGroup]:
    return [group for item in result.kinds for group in (item.agents, item.people)]


def test_resolution_times_split_agents_and_people_with_median_and_mean():
    agent = (AGENT_LABEL,)
    result = resolution_times(
        timed("A-1", 1, agent),
        timed("A-2", 2, agent),
        timed("A-3", 6, agent),
        timed("P-1", 1),
        timed("P-2", 3),
    )

    other = kind_times(result, team_summary.ResolutionKind.OTHER)
    assert other.agents == team_summary.ResolutionGroup(3, 2 * HOUR, 3 * HOUR)
    assert other.people == team_summary.ResolutionGroup(2, 2 * HOUR, 2 * HOUR)
    assert result.tickets_resolved.available


def test_resolution_times_single_ticket_group():
    result = resolution_times(timed("A-1", 0.75, (AGENT_LABEL,)))

    other = kind_times(result, team_summary.ResolutionKind.OTHER)
    assert other.agents == team_summary.ResolutionGroup(
        1, dt.timedelta(minutes=45), dt.timedelta(minutes=45)
    )


def test_resolution_times_empty_group_has_no_figures():
    result = resolution_times(timed("P-1", 1))

    assert kind_times(result, team_summary.ResolutionKind.OTHER).agents == EMPTY_GROUP


def test_resolution_times_count_tickets_without_a_usable_duration_apart_from_the_figures():
    no_created = issue("N-1", resolved=FRIDAY_RESOLVED, deployed="2026-11-13T10:00:00.000+0000")
    no_zone = issue(
        "N-2",
        resolved=FRIDAY_RESOLVED,
        created="2026-11-13T10:00:00+00:00",
        deployed="2026-11-13T12:00:00",
    )
    backwards = issue(
        "N-3",
        resolved=FRIDAY_RESOLVED,
        created="2026-11-14T15:00:00.000+0000",
        deployed="2026-11-13T15:00:00.000+0000",
        labels=(MAIL_LABEL,),
    )
    no_deploy = issue("N-4", resolved=FRIDAY_RESOLVED, created="2026-11-13T10:00:00.000+0000")

    result = resolution_times(no_created, no_zone, backwards, no_deploy)

    assert kind_times(result, team_summary.ResolutionKind.OTHER).people == (
        team_summary.ResolutionGroup(3, None, None)
    )
    assert kind_times(result, team_summary.ResolutionKind.MAIL).people == (
        team_summary.ResolutionGroup(1, None, None)
    )


def test_resolution_times_measure_creation_to_deploy_not_to_resolution():
    created = issue(
        "D-1",
        resolved="2026-11-13T15:00:00.000+0000",
        created="2026-11-10T10:00:00.000+0000",
        deployed="2026-11-11T12:00:00.000+0000",
    )

    group = kind_times(resolution_times(created), team_summary.ResolutionKind.OTHER).people

    assert group == team_summary.ResolutionGroup(
        1, dt.timedelta(days=1, hours=2), dt.timedelta(days=1, hours=2)
    )


def test_resolution_times_accept_deploy_equal_to_creation():
    same = issue(
        "D-2",
        resolved="2026-11-13T15:00:00.000+0000",
        created="2026-11-10T10:00:00.000+0000",
        deployed="2026-11-10T10:00:00.000+0000",
    )

    group = kind_times(resolution_times(same), team_summary.ResolutionKind.OTHER).people

    assert group == team_summary.ResolutionGroup(1, dt.timedelta(0), dt.timedelta(0))


def test_resolution_times_count_the_missing_deploy_and_use_only_the_valid_durations():
    no_deploy = issue("M-1", resolved=FRIDAY_RESOLVED, created="2026-11-13T10:00:00.000+0000")

    result = resolution_times(timed("P-1", 1), timed("P-2", 3), no_deploy)

    assert kind_times(result, team_summary.ResolutionKind.OTHER).people == (
        team_summary.ResolutionGroup(3, 2 * HOUR, 2 * HOUR)
    )
    assert result.missing_deploy == 1


def test_resolution_times_do_not_count_a_deploy_before_creation_as_missing():
    backwards = issue(
        "B-1",
        resolved=FRIDAY_RESOLVED,
        created="2026-11-13T10:00:00.000+0000",
        deployed="2026-11-12T10:00:00.000+0000",
    )

    result = resolution_times(backwards)

    assert kind_times(result, team_summary.ResolutionKind.OTHER).people.count == 1
    assert result.missing_deploy == 0


def test_resolution_times_missing_deploy_ignores_dismissed_and_outside_tickets():
    outside = issue("O-1", resolved=SATURDAY_RESOLVED.replace("11-14", "11-20"))
    dismissed = issue("D-1", status="Desestimado", resolved=FRIDAY_RESOLVED)

    result = resolution_times(outside, dismissed)

    assert result.missing_deploy == 0
    assert all_groups(result) == [EMPTY_GROUP] * 6


def test_resolution_times_leave_out_dismissed_outside_and_repeat_once():
    outside = issue(
        "O-1",
        resolved=SATURDAY_RESOLVED.replace("11-14", "11-20"),
        created="2026-11-01T10:00:00.000+0000",
    )
    result = resolution_times(
        timed("D-1", 1, status="Desestimado"),
        outside,
        timed("P-1", 2),
        timed("P-1", 2),
    )

    other = kind_times(result, team_summary.ResolutionKind.OTHER)
    assert other.people == team_summary.ResolutionGroup(1, 2 * HOUR, 2 * HOUR)


def test_resolution_times_match_the_label_normalized_and_never_by_substring():
    result = resolution_times(
        timed("A-1", 1, (" LLT_AI_RESOLVED ",)), timed("P-1", 1, ("llt_ai_resolved_old",))
    )

    other = kind_times(result, team_summary.ResolutionKind.OTHER)
    assert other.agents.count == 1
    assert other.people.count == 1


def test_resolution_times_of_a_failed_section_are_empty_and_unavailable():
    result = team_summary.build_resolution_times(
        make_issues(tickets_resolved=error_section()), WEEK_FROM, WEEK_TO, AGENT_LABEL
    )

    assert [item.kind for item in result.kinds] == kind_order()
    assert all_groups(result) == [EMPTY_GROUP] * 6
    assert result.missing_deploy == 0
    assert not result.tickets_resolved.available


def test_resolution_kind_documents_label():
    assert team_summary.resolution_kind(timed("K-1", 1, (DOCUMENTS_LABEL,))) is (
        team_summary.ResolutionKind.DOCUMENTS
    )


def test_resolution_kind_mail_label_is_normalized():
    assert team_summary.resolution_kind(timed("K-1", 1, (" llt_bloqueo_mail ",))) is (
        team_summary.ResolutionKind.MAIL
    )


def test_resolution_kind_prefers_documents_over_mail():
    ticket = timed("K-1", 1, (MAIL_LABEL, DOCUMENTS_LABEL))

    assert team_summary.resolution_kind(ticket) is team_summary.ResolutionKind.DOCUMENTS


@pytest.mark.parametrize("labels", [(), ("LLT_Bloqueo_Mail_Extra",), ("other",)])
def test_resolution_kind_falls_back_to_other(labels):
    assert team_summary.resolution_kind(timed("K-1", 1, labels)) is (
        team_summary.ResolutionKind.OTHER
    )


def test_resolution_times_without_tickets_list_the_three_kinds_in_order():
    result = resolution_times()

    assert [item.kind for item in result.kinds] == kind_order()
    assert all_groups(result) == [EMPTY_GROUP] * 6


def test_resolution_times_split_each_kind_between_agents_and_people():
    agent = AGENT_LABEL
    result = resolution_times(
        timed("D-1", 1, (DOCUMENTS_LABEL, agent)),
        timed("D-2", 3, (DOCUMENTS_LABEL,)),
        timed("M-1", 2, (MAIL_LABEL, agent)),
        timed("B-1", 4, (MAIL_LABEL, DOCUMENTS_LABEL)),
    )

    documents = kind_times(result, team_summary.ResolutionKind.DOCUMENTS)
    mail = kind_times(result, team_summary.ResolutionKind.MAIL)
    assert documents.agents == team_summary.ResolutionGroup(1, HOUR, HOUR)
    assert documents.people == team_summary.ResolutionGroup(2, 3.5 * HOUR, 3.5 * HOUR)
    assert mail.agents == team_summary.ResolutionGroup(1, 2 * HOUR, 2 * HOUR)
    assert mail.people == EMPTY_GROUP


def test_resolution_times_sums_match_the_team_summary():
    agent = AGENT_LABEL
    tickets = (
        timed("D-1", 1, (DOCUMENTS_LABEL, agent)),
        timed("M-1", 2, (MAIL_LABEL,)),
        timed("M-2", 2, (MAIL_LABEL, agent)),
        timed("O-1", 3, (agent,)),
        timed("O-2", 3),
        timed("X-1", 1, (agent,), status="Desestimado"),
    )
    issues = make_issues(tickets_resolved=section(*tickets))

    result = team_summary.build_resolution_times(issues, WEEK_FROM, WEEK_TO, AGENT_LABEL)
    summary = team_summary.build_team_summary(
        issues, WEEK_FROM, WEEK_TO, WEEK_TO, {}, agent_label=AGENT_LABEL
    )

    assert sum(group.count for group in all_groups(result)) == summary.resolved_count
    assert sum(item.agents.count for item in result.kinds) == summary.agent_resolved_count
