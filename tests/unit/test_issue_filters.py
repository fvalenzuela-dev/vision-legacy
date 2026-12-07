from datetime import date

import pytest

from radar_equipo.jira.jql import IssueFilters
from radar_equipo.web import issue_filters
from radar_equipo.web.issue_filters import JiraRequestError, parse_issue_filters

WEDNESDAY = date(2026, 12, 9)
MONDAY = date(2026, 12, 7)
SUNDAY = date(2026, 12, 13)


def test_without_parameters_the_week_is_shown_and_closed_are_left_out():
    filters = parse_issue_filters("", "", "", WEDNESDAY)

    assert filters == IssueFilters(False, MONDAY, SUNDAY)


def test_the_checkbox_value_includes_closed():
    assert parse_issue_filters("", "", "on", WEDNESDAY).include_closed is True


@pytest.mark.parametrize("raw", ["yes", "ON", "true", "1"])
def test_any_other_checkbox_value_is_rejected(raw: str):
    with pytest.raises(JiraRequestError):
        parse_issue_filters("", "", raw, WEDNESDAY)


@pytest.mark.parametrize(
    ("raw_from", "raw_to"),
    [("2026-02-30", ""), ("hoy", ""), ("2026-12-10", "2026-12-09"), ("2024-01-01", "2026-12-09")],
    ids=["impossible", "text", "reversed", "too-long"],
)
def test_invalid_dates_raise_a_spanish_error(raw_from: str, raw_to: str):
    with pytest.raises(JiraRequestError) as caught:
        parse_issue_filters(raw_from, raw_to, "", WEDNESDAY)

    assert str(caught.value) == issue_filters.ui_messages.INVALID_DATE_RANGE_ERROR
    assert "AAAA-MM-DD" in str(caught.value)


def test_query_params_leave_out_the_checkbox_when_unchecked():
    params = issue_filters.query_params(IssueFilters(False, MONDAY, SUNDAY))

    assert list(params.items()) == [("date_from", "2026-12-07"), ("date_to", "2026-12-13")]


def test_query_params_add_the_checkbox_last_when_checked():
    params = issue_filters.query_params(IssueFilters(True, MONDAY, SUNDAY))

    assert list(params.items()) == [
        ("date_from", "2026-12-07"),
        ("date_to", "2026-12-13"),
        ("include_closed", "on"),
    ]


def test_hidden_fields_are_the_query_params_as_pairs():
    filters = IssueFilters(True, MONDAY, SUNDAY)

    assert issue_filters.hidden_fields(filters) == list(issue_filters.query_params(filters).items())


def test_the_context_of_raw_fields_repeats_them_as_typed_and_has_no_hidden_fields():
    raw = issue_filters.RawFilters("2026-02-30", "x", "on")

    context = issue_filters.filter_context(raw)

    assert context["date_from_value"] == "2026-02-30"
    assert context["date_to_value"] == "x"
    assert context["include_closed"] is True
    assert context["filters"] is None
    assert context["filter_fields"] == []
