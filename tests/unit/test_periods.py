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
