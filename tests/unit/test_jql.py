import hashlib
import re
from datetime import date, timedelta

import pytest

from radar_equipo.config import INVALID_PROJECT_KEY_MESSAGE
from radar_equipo.domain.periods import (
    InvalidPeriodError,
    PeriodOrderError,
    PeriodTooLongError,
)
from radar_equipo.jira import jql
from radar_equipo.jira.jql import JiraFilter
from radar_equipo.messages import PERIOD_OUT_OF_RANGE_MESSAGE

JAN_1 = date(2026, 1, 1)
JAN_31 = date(2026, 1, 31)
BASE_JQL = "project = A OR project = B"
OPEN_CLAUSE = "statusCategory != Done"
HEX_KEY_LENGTH = 64
MAX_DAYS = 731


def clause(
    jira_filter: JiraFilter,
    field: str = "created",
    date_from: date | None = None,
    date_to: date | None = None,
) -> str:
    return jql.build_filter_clause(jira_filter, field, date_from, date_to)


def test_open_filter_ignores_date_field_and_dates():
    assert clause(JiraFilter.OPEN) == OPEN_CLAUSE
    assert clause(JiraFilter.OPEN, "updated", JAN_1, JAN_31) == OPEN_CLAUSE


@pytest.mark.parametrize(
    ("jira_filter", "expected"),
    [
        (JiraFilter.WEEK, "created >= -7d"),
        (JiraFilter.MONTH, "created >= -30d"),
        (JiraFilter.YEAR, "created >= -365d"),
    ],
)
def test_relative_filters_use_created(jira_filter: JiraFilter, expected: str):
    assert clause(jira_filter) == expected


@pytest.mark.parametrize("field", ["created", "updated", "resolutiondate"])
def test_relative_filter_uses_the_configured_field(field: str):
    assert clause(JiraFilter.WEEK, field) == f"{field} >= -7d"


def test_range_uses_exclusive_next_day_upper_bound():
    result = clause(JiraFilter.RANGE, "created", JAN_1, JAN_31)

    assert result == 'created >= "2026-01-01" AND created < "2026-02-01"'


def test_range_uses_the_configured_field():
    result = clause(JiraFilter.RANGE, "updated", JAN_1, JAN_31)

    assert result == 'updated >= "2026-01-01" AND updated < "2026-02-01"'


def test_range_upper_bound_handles_leap_year():
    result = clause(JiraFilter.RANGE, "created", date(2024, 2, 28), date(2024, 2, 29))

    assert result == 'created >= "2024-02-28" AND created < "2024-03-01"'


def test_range_single_day_is_allowed():
    result = clause(JiraFilter.RANGE, "created", JAN_1, JAN_1)

    assert result == 'created >= "2026-01-01" AND created < "2026-01-02"'


def test_range_pads_early_years_to_four_digits():
    result = clause(JiraFilter.RANGE, "created", date(999, 1, 1), date(999, 1, 2))

    assert result == 'created >= "0999-01-01" AND created < "0999-01-03"'


def test_range_reversed_dates_raise_order_error():
    with pytest.raises(PeriodOrderError):
        clause(JiraFilter.RANGE, "created", JAN_31, JAN_1)


def test_range_of_exactly_max_days_is_allowed():
    date_from = date(2026, 1, 1)
    date_to = date.fromordinal(date_from.toordinal() + MAX_DAYS - 1)

    result = clause(JiraFilter.RANGE, "created", date_from, date_to)

    assert result.startswith('created >= "2026-01-01"')


def test_range_longer_than_max_days_raises_too_long_error():
    date_from = date(2026, 1, 1)
    date_to = date.fromordinal(date_from.toordinal() + MAX_DAYS)

    with pytest.raises(PeriodTooLongError):
        clause(JiraFilter.RANGE, "created", date_from, date_to)


@pytest.mark.parametrize(
    ("date_from", "date_to"),
    [(None, None), (JAN_1, None), (None, JAN_31)],
)
def test_range_without_both_dates_raises(date_from: date | None, date_to: date | None):
    with pytest.raises(InvalidPeriodError):
        clause(JiraFilter.RANGE, "created", date_from, date_to)


def test_range_ending_at_the_last_calendar_day_raises_instead_of_overflowing():
    with pytest.raises(InvalidPeriodError):
        clause(JiraFilter.RANGE, "created", date(9999, 12, 30), date.max)


def test_unknown_filter_value_is_rejected_by_the_enum():
    with pytest.raises(ValueError):
        JiraFilter("abiertas")


def test_filter_enum_values():
    assert [member.value for member in JiraFilter] == [
        "open",
        "open_or_resolved",
        "week",
        "month",
        "year",
        "range",
        "current_month",
        "current_year",
    ]


@pytest.mark.parametrize("field", ["summary", "", "Created", "created OR 1=1"])
@pytest.mark.parametrize("jira_filter", list(JiraFilter))
def test_date_field_outside_the_closed_list_is_rejected(field: str, jira_filter: JiraFilter):
    with pytest.raises(jql.InvalidDateFieldError):
        clause(jira_filter, field, JAN_1, JAN_31)


def test_date_field_error_is_a_value_error():
    assert issubclass(jql.InvalidDateFieldError, ValueError)


def test_final_jql_wraps_the_base_in_parentheses_and_adds_ordering():
    result = jql.build_final_jql(BASE_JQL, OPEN_CLAUSE, "created")

    assert result == (
        "(project = A OR project = B) AND statusCategory != Done "
        "ORDER BY priority DESC, created DESC"
    )


def test_final_jql_orders_by_the_configured_date_field():
    result = jql.build_final_jql("project = A", "updated >= -7d", "updated")

    assert result == "(project = A) AND updated >= -7d ORDER BY priority DESC, updated DESC"


def test_final_jql_rejects_an_unknown_date_field():
    with pytest.raises(jql.InvalidDateFieldError):
        jql.build_final_jql("project = A", OPEN_CLAUSE, "summary")


def test_cache_key_is_the_sha256_hex_digest():
    final_jql = jql.build_final_jql(BASE_JQL, OPEN_CLAUSE, "created")

    key = jql.cache_key(final_jql)

    assert key == hashlib.sha256(final_jql.encode("utf-8")).hexdigest()
    assert len(key) == HEX_KEY_LENGTH
    assert set(key) <= set("0123456789abcdef")


def test_cache_key_is_stable_for_the_same_jql():
    first = jql.cache_key(jql.build_final_jql(BASE_JQL, OPEN_CLAUSE, "created"))
    second = jql.cache_key(jql.build_final_jql(BASE_JQL, OPEN_CLAUSE, "created"))

    assert first == second


def test_cache_key_changes_with_a_single_character_of_the_base():
    first = jql.cache_key(jql.build_final_jql("project = A", OPEN_CLAUSE, "created"))
    second = jql.cache_key(jql.build_final_jql("project = B", OPEN_CLAUSE, "created"))

    assert first != second


def test_cache_key_of_relative_filters_is_the_hash_of_fixed_text():
    week = clause(JiraFilter.WEEK)
    final_jql = jql.build_final_jql(BASE_JQL, week, "created")

    assert "20" not in week
    assert jql.cache_key(final_jql) == jql.cache_key(
        "(project = A OR project = B) AND created >= -7d ORDER BY priority DESC, created DESC"
    )


@pytest.mark.parametrize(
    ("jira_filter", "expected"),
    [
        (JiraFilter.OPEN, "Incidencias abiertas"),
        (JiraFilter.WEEK, "Últimos 7 días"),
        (JiraFilter.MONTH, "Últimos 30 días"),
        (JiraFilter.YEAR, "Últimos 365 días"),
    ],
)
def test_filter_label_describes_each_filter_in_spanish(jira_filter: JiraFilter, expected: str):
    assert jql.filter_label(jira_filter, None, None) == expected


def test_filter_label_of_a_range_includes_both_dates():
    label = jql.filter_label(JiraFilter.RANGE, JAN_1, JAN_31)

    assert label == "Del 2026-01-01 al 2026-01-31"


def test_filter_label_of_a_range_without_dates_raises():
    with pytest.raises(InvalidPeriodError):
        jql.filter_label(JiraFilter.RANGE, None, None)


PEOPLE_WINDOW_DAYS = 90
PEOPLE_JQL = 'project = "LLT" AND assignee IS NOT EMPTY AND updated >= -90d'


def test_project_people_window_is_ninety_days():
    assert jql.PROJECT_PEOPLE_WINDOW_DAYS == PEOPLE_WINDOW_DAYS


def test_project_assignees_jql_is_the_exact_expected_query():
    assert jql.build_project_assignees_jql("LLT") == PEOPLE_JQL


def test_project_assignees_jql_takes_the_window_from_the_constant(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(jql, "PROJECT_PEOPLE_WINDOW_DAYS", 30)

    result = jql.build_project_assignees_jql("LLT")

    assert result.endswith("updated >= -30d")


def test_project_assignees_jql_quotes_a_key_that_is_a_reserved_word():
    result = jql.build_project_assignees_jql("OR")

    assert result == 'project = "OR" AND assignee IS NOT EMPTY AND updated >= -90d'


def test_project_assignees_jql_has_no_ordering_nor_base_jql():
    result = jql.build_project_assignees_jql("LLT")

    assert "ORDER BY" not in result
    assert "(" not in result


@pytest.mark.parametrize(
    "key",
    [
        "llt",
        'LLT" OR "1"="1',
        "LLT) OR (1=1",
        "LLT OR project = X",
        "A",
        "ABCDEFGHIJK",
        "",
        " LLT",
        "LLT\n",
    ],
)
def test_project_assignees_jql_rejects_an_invalid_key(key: str):
    with pytest.raises(ValueError, match=re.escape(INVALID_PROJECT_KEY_MESSAGE)):
        jql.build_project_assignees_jql(key)


CALENDAR_FIELDS = ["created", "updated", "resolutiondate"]
MONTH_FINAL_JQL = (
    "(project = A OR project = B) AND created >= startOfMonth() "
    "ORDER BY priority DESC, created DESC"
)


def test_current_month_clause_starts_at_the_start_of_the_month():
    assert clause(JiraFilter.CURRENT_MONTH) == "created >= startOfMonth()"


def test_current_year_clause_starts_at_the_start_of_the_year():
    assert clause(JiraFilter.CURRENT_YEAR) == "created >= startOfYear()"


@pytest.mark.parametrize("field", CALENDAR_FIELDS)
def test_calendar_filters_use_the_configured_field(field: str):
    assert clause(JiraFilter.CURRENT_MONTH, field) == f"{field} >= startOfMonth()"
    assert clause(JiraFilter.CURRENT_YEAR, field) == f"{field} >= startOfYear()"


def test_calendar_filters_ignore_the_application_dates():
    for jira_filter in (JiraFilter.CURRENT_MONTH, JiraFilter.CURRENT_YEAR):
        with_dates = clause(jira_filter, "created", JAN_1, JAN_31)

        assert with_dates == clause(jira_filter)
        assert "20" not in with_dates
        assert '"' not in with_dates


@pytest.mark.parametrize("field", ["summary", "created OR 1=1"])
def test_calendar_filters_reject_a_date_field_outside_the_closed_list(field: str):
    for jira_filter in (JiraFilter.CURRENT_MONTH, JiraFilter.CURRENT_YEAR):
        with pytest.raises(jql.InvalidDateFieldError):
            clause(jira_filter, field)


def test_final_jql_of_the_current_month():
    final_jql = jql.build_final_jql(BASE_JQL, clause(JiraFilter.CURRENT_MONTH), "created")

    assert final_jql == MONTH_FINAL_JQL


def test_cache_keys_of_the_screen_filters_are_distinct_and_fixed_for_calendar_text():
    keys = {
        jira_filter: jql.cache_key(jql.build_final_jql(BASE_JQL, clause(jira_filter), "created"))
        for jira_filter in (
            JiraFilter.OPEN,
            JiraFilter.CURRENT_MONTH,
            JiraFilter.CURRENT_YEAR,
            JiraFilter.WEEK,
        )
    }

    assert len(set(keys.values())) == len(keys)
    assert keys[JiraFilter.CURRENT_MONTH] == jql.cache_key(MONTH_FINAL_JQL)


def test_filter_label_of_the_calendar_filters_is_in_spanish():
    assert jql.filter_label(JiraFilter.CURRENT_MONTH, None, None) == "Mes en curso"
    assert jql.filter_label(JiraFilter.CURRENT_YEAR, None, None) == "Año en curso"


OPS_BASE = "project = OPS"
RESOLVED_FROM = date(2026, 11, 9)
RESOLVED_TO = date(2026, 11, 13)
RESOLVED_JQL = (
    '(project = LLT) AND resolutiondate >= "2026-11-08" AND resolutiondate < "2026-11-15" '
    "ORDER BY priority DESC, resolutiondate DESC"
)


def test_resolved_jql_widens_the_window_one_day_per_side():
    result = jql.build_resolved_jql("project = LLT", RESOLVED_FROM, RESOLVED_TO)

    assert result == RESOLVED_JQL


def test_resolved_jql_of_a_single_day():
    day = date(2026, 11, 10)

    result = jql.build_resolved_jql("project = LLT", day, day)

    assert '>= "2026-11-09"' in result
    assert '< "2026-11-12"' in result


def test_resolved_jql_wraps_an_or_base_in_parentheses():
    result = jql.build_resolved_jql(BASE_JQL, RESOLVED_FROM, RESOLVED_TO)

    assert result.startswith(f"({BASE_JQL}) AND resolutiondate >= ")


def test_resolved_jql_rejects_a_reversed_period():
    with pytest.raises(PeriodOrderError):
        jql.build_resolved_jql(OPS_BASE, RESOLVED_TO, RESOLVED_FROM)


def test_resolved_jql_rejects_more_than_max_days_after_widening():
    date_to = JAN_1 + timedelta(days=MAX_DAYS - 1)

    with pytest.raises(PeriodTooLongError):
        jql.build_resolved_jql(OPS_BASE, JAN_1, date_to)


@pytest.mark.parametrize(
    ("date_from", "date_to"),
    [
        (RESOLVED_FROM, date(9999, 12, 30)),
        (RESOLVED_FROM, date(9999, 12, 31)),
        (date(1, 1, 1), RESOLVED_TO),
    ],
    ids=["end-9999-12-30", "end-9999-12-31", "start-0001-01-01"],
)
def test_resolved_jql_rejects_a_widening_that_overflows_the_calendar(
    date_from: date, date_to: date
):
    with pytest.raises(InvalidPeriodError):
        jql.build_resolved_jql(OPS_BASE, date_from, date_to)


def test_resolved_window_margin_is_one_day():
    assert jql.RESOLVED_WINDOW_MARGIN == timedelta(days=1)


def test_open_jql_matches_the_open_filter_of_incidents():
    expected = jql.build_final_jql(OPS_BASE, clause(JiraFilter.OPEN), "created")

    result = jql.build_open_jql(OPS_BASE, "created")

    assert result == expected
    assert jql.cache_key(result) == jql.cache_key(expected)


def test_open_jql_wraps_an_or_base_in_parentheses_and_orders_by_the_field():
    result = jql.build_open_jql(BASE_JQL, "updated")

    assert result == f"({BASE_JQL}) AND statusCategory != Done ORDER BY priority DESC, updated DESC"


@pytest.mark.parametrize("field", ["duedate", "", "CREATED"])
def test_open_jql_rejects_a_date_field_outside_the_closed_list(field: str):
    with pytest.raises(jql.InvalidDateFieldError):
        jql.build_open_jql(OPS_BASE, field)


@pytest.mark.parametrize(
    "day",
    [date(1, 1, 1), date(9999, 12, 31)],
    ids=["first-supported-day", "last-supported-day"],
)
def test_resolved_jql_of_a_single_edge_day_overflows_only_when_widening(day: date):
    with pytest.raises(InvalidPeriodError, match=re.escape(PERIOD_OUT_OF_RANGE_MESSAGE)):
        jql.build_resolved_jql(OPS_BASE, day, day)


COMBINED_FROM = date(2026, 12, 7)
COMBINED_TO = date(2026, 12, 13)
COMBINED_CLAUSE = (
    '(statusCategory != Done OR (resolutiondate >= "2026-12-07" AND resolutiondate < "2026-12-14"))'
)


def test_open_or_resolved_combines_open_with_the_resolved_range():
    result = clause(JiraFilter.OPEN_OR_RESOLVED, "created", COMBINED_FROM, COMBINED_TO)

    assert result == COMBINED_CLAUSE


def test_open_or_resolved_always_reads_the_resolution_date():
    result = clause(JiraFilter.OPEN_OR_RESOLVED, "updated", COMBINED_FROM, COMBINED_TO)

    assert result == COMBINED_CLAUSE


@pytest.mark.parametrize(
    ("date_from", "date_to"),
    [
        (None, None),
        (COMBINED_FROM, None),
        (COMBINED_TO, COMBINED_FROM),
        (JAN_1, JAN_1 + timedelta(days=MAX_DAYS)),
    ],
    ids=["missing", "half-missing", "reversed", "too-long"],
)
def test_open_or_resolved_rejects_an_invalid_range(date_from: date | None, date_to: date | None):
    with pytest.raises(InvalidPeriodError):
        clause(JiraFilter.OPEN_OR_RESOLVED, "created", date_from, date_to)


def test_open_or_resolved_ending_at_the_last_supported_day_is_out_of_range():
    with pytest.raises(InvalidPeriodError, match=PERIOD_OUT_OF_RANGE_MESSAGE):
        clause(JiraFilter.OPEN_OR_RESOLVED, "created", date.max, date.max)


def test_open_or_resolved_label_names_the_range():
    label = jql.filter_label(JiraFilter.OPEN_OR_RESOLVED, COMBINED_FROM, COMBINED_TO)

    assert label == "Abiertas y resueltas del 2026-12-07 al 2026-12-13"


def test_only_the_open_jql_is_open_only():
    open_jql = jql.build_open_jql(BASE_JQL, "created")
    combined = jql.build_final_jql(BASE_JQL, COMBINED_CLAUSE, "created")
    ranged = jql.build_final_jql(
        BASE_JQL, clause(JiraFilter.RANGE, "created", COMBINED_FROM, COMBINED_TO), "created"
    )

    assert jql.is_open_only_jql(open_jql) is True
    assert jql.is_open_only_jql(combined) is False
    assert jql.is_open_only_jql(ranged) is False


@pytest.mark.parametrize(
    ("include_closed", "expected"),
    [(False, JiraFilter.OPEN), (True, JiraFilter.OPEN_OR_RESOLVED)],
)
def test_issue_filters_pick_the_jira_filter(include_closed: bool, expected: JiraFilter):
    filters = jql.IssueFilters(include_closed, COMBINED_FROM, COMBINED_TO)

    assert filters.jira_filter is expected
