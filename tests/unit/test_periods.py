from datetime import date, timedelta

import pytest

from radar_equipo.domain import periods

START = date(2026, 1, 1)
MAX_DAYS = 731


def test_max_range_days_is_two_years():
    assert periods.MAX_RANGE_DAYS == MAX_DAYS


def test_validate_period_accepts_a_single_day():
    periods.validate_period(START, START)


def test_validate_period_accepts_the_longest_range():
    periods.validate_period(START, START + timedelta(days=MAX_DAYS - 1))


def test_validate_period_rejects_a_range_one_day_too_long():
    with pytest.raises(periods.PeriodTooLongError, match="at most 731 days"):
        periods.validate_period(START, START + timedelta(days=MAX_DAYS))


def test_validate_period_rejects_start_after_end():
    with pytest.raises(periods.PeriodOrderError, match="must not be after"):
        periods.validate_period(START + timedelta(days=1), START)


def test_period_errors_are_told_apart_by_type():
    assert issubclass(periods.PeriodOrderError, periods.InvalidPeriodError)
    assert issubclass(periods.PeriodTooLongError, periods.InvalidPeriodError)


def test_invalid_period_error_is_a_value_error():
    assert issubclass(periods.InvalidPeriodError, ValueError)


def test_record_period_has_exactly_the_closed_values():
    values = [member.value for member in periods.RecordPeriod]

    assert values == ["current_week", "current_month", "current_year", "all"]


def test_record_period_rejects_unknown_value():
    with pytest.raises(ValueError):
        periods.RecordPeriod("week")


@pytest.mark.parametrize(
    "day",
    [date(2026, 11, 16), date(2026, 11, 19), date(2026, 11, 22)],
    ids=["monday", "thursday", "sunday"],
)
def test_week_start_returns_the_monday_of_the_iso_week(day):
    assert periods.week_start(day) == date(2026, 11, 16)


@pytest.mark.parametrize(
    ("period", "today", "expected"),
    [
        ("current_week", date(2026, 11, 16), (date(2026, 11, 16), date(2026, 11, 22))),
        ("current_week", date(2026, 11, 22), (date(2026, 11, 16), date(2026, 11, 22))),
        ("current_week", date(2026, 12, 31), (date(2026, 12, 28), date(2027, 1, 3))),
        ("current_week", date(2027, 1, 1), (date(2026, 12, 28), date(2027, 1, 3))),
        ("current_week", date(2026, 4, 1), (date(2026, 3, 30), date(2026, 4, 5))),
        ("current_month", date(2026, 11, 1), (date(2026, 11, 1), date(2026, 11, 30))),
        ("current_month", date(2026, 11, 30), (date(2026, 11, 1), date(2026, 11, 30))),
        ("current_month", date(2026, 12, 31), (date(2026, 12, 1), date(2026, 12, 31))),
        ("current_month", date(2027, 1, 1), (date(2027, 1, 1), date(2027, 1, 31))),
        ("current_month", date(2026, 2, 10), (date(2026, 2, 1), date(2026, 2, 28))),
        ("current_month", date(2028, 2, 29), (date(2028, 2, 1), date(2028, 2, 29))),
        ("current_year", date(2026, 12, 31), (date(2026, 1, 1), date(2026, 12, 31))),
        ("current_year", date(2027, 1, 1), (date(2027, 1, 1), date(2027, 12, 31))),
        ("current_year", date(2028, 2, 29), (date(2028, 1, 1), date(2028, 12, 31))),
    ],
)
def test_period_bounds_returns_inclusive_calendar_bounds(period, today, expected):
    bounds = periods.period_bounds(periods.RecordPeriod(period), today)

    assert bounds == expected


@pytest.mark.parametrize("today", [date(2026, 11, 22), date(2028, 2, 29)])
def test_period_bounds_is_none_for_all(today):
    assert periods.period_bounds(periods.RecordPeriod.ALL, today) is None


def test_leap_year_bounds_pass_validate_period():
    leap_day = date(2028, 2, 29)

    bounds = periods.period_bounds(periods.RecordPeriod.CURRENT_YEAR, leap_day)

    assert bounds is not None
    periods.validate_period(*bounds)
