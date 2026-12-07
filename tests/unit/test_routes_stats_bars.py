"""Bars of the resolved tickets: the helper shared by the screen and the e-mail, and the context."""

from types import SimpleNamespace

from radar_equipo.web import email_view, routes_stats
from radar_equipo.web.stats_jira_view import CountRow

SCREEN_MAX_PERCENT = 100
DAY_ROWS = [CountRow("lun 09/11", 4), CountRow("mar 10/11", 2), CountRow("mié 11/11", 0)]
PERSON_ROWS = [CountRow("Ana", 3), CountRow("Zoe", 1)]


def summary_with(by_day: list[CountRow], by_person: list[CountRow]) -> SimpleNamespace:
    """Return the only two fields of the Jira summary view the helper reads."""
    return SimpleNamespace(by_day=by_day, by_person=by_person)


def test_the_screen_scale_is_a_hundred_percent():
    assert routes_stats.SCREEN_BAR_MAX_PERCENT == SCREEN_MAX_PERCENT


def test_resolved_bars_with_the_email_width_match_the_email_rows():
    view = summary_with(DAY_ROWS, PERSON_ROWS)

    by_day, by_person = routes_stats._resolved_bars(view, email_view.BAR_MAX_WIDTH)

    assert by_day == [
        email_view.BarRow("lun 09/11", 4, 300, rest_width=300),
        email_view.BarRow("mar 10/11", 2, 150, rest_width=150),
        email_view.BarRow("mié 11/11", 0, 0, rest_width=0),
    ]
    assert by_person == [
        email_view.BarRow("Ana", 3, 300, rest_width=300),
        email_view.BarRow("Zoe", 1, 100, rest_width=100),
    ]


def test_resolved_bars_scale_each_list_to_the_given_maximum():
    view = summary_with(DAY_ROWS, PERSON_ROWS)

    by_day, by_person = routes_stats._resolved_bars(view, SCREEN_MAX_PERCENT)

    assert [row.width for row in by_day] == [100, 50, 0]
    assert [row.width for row in by_person] == [100, 33]


def test_resolved_bars_of_empty_lists_are_empty():
    view = summary_with([], [])

    assert tuple(routes_stats._resolved_bars(view, SCREEN_MAX_PERCENT)) == ([], [])


def test_the_context_without_a_report_has_empty_bar_lists():
    context = routes_stats._context(None, raw_from="bogus", raw_to="", error="Invalid range")

    assert context["resolved_by_day_bars"] == []
    assert context["resolved_by_person_bars"] == []


def test_the_context_with_a_summary_publishes_the_bars_at_the_screen_scale():
    view = summary_with(DAY_ROWS, PERSON_ROWS)

    context = routes_stats._context(None, raw_from="", raw_to="", jira_summary=view)  # type: ignore[arg-type]

    assert [row.width for row in context["resolved_by_day_bars"]] == [100, 50, 0]  # type: ignore[attr-defined]
    assert [row.width for row in context["resolved_by_person_bars"]] == [100, 33]  # type: ignore[attr-defined]
