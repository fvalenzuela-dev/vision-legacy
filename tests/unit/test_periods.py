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


WEDNESDAY = date(2026, 12, 9)
MONDAY = date(2026, 12, 7)
SUNDAY = date(2026, 12, 13)


def test_current_week_goes_from_monday_to_sunday():
    assert periods.current_week(WEDNESDAY) == (MONDAY, SUNDAY)


@pytest.mark.parametrize("today", [MONDAY, SUNDAY], ids=["monday", "sunday"])
def test_current_week_of_its_own_edges_is_the_same_week(today: date):
    assert periods.current_week(today) == (MONDAY, SUNDAY)


def test_blank_dates_take_the_current_week():
    assert periods.parse_date_range("", "", WEDNESDAY) == (MONDAY, SUNDAY)


def test_given_dates_are_trimmed_and_used():
    result = periods.parse_date_range(" 2026-12-01 ", "2026-12-05", WEDNESDAY)

    assert result == (date(2026, 12, 1), date(2026, 12, 5))


def test_a_blank_from_takes_the_monday_of_the_week_and_keeps_the_given_to():
    result = periods.parse_date_range("  ", "2026-12-20", WEDNESDAY)

    assert result == (MONDAY, date(2026, 12, 20))


@pytest.mark.parametrize("raw", ["2026-13-01", "07/12/2026", "hoy"])
def test_a_text_that_is_not_an_iso_date_is_rejected_without_echoing_it(raw: str):
    with pytest.raises(periods.InvalidDateError) as caught:
        periods.parse_date_range(raw, "", WEDNESDAY)

    assert isinstance(caught.value, periods.InvalidPeriodError)
    assert raw not in str(caught.value)


def test_a_reversed_range_is_rejected():
    with pytest.raises(periods.PeriodOrderError):
        periods.parse_date_range("2026-12-10", "2026-12-09", WEDNESDAY)


def test_the_longest_range_is_accepted_and_one_day_more_is_not():
    last = START + timedelta(days=MAX_DAYS - 1)

    assert periods.parse_date_range(START.isoformat(), last.isoformat(), WEDNESDAY) == (
        START,
        last,
    )
    with pytest.raises(periods.PeriodTooLongError):
        periods.parse_date_range(
            START.isoformat(), (last + timedelta(days=1)).isoformat(), WEDNESDAY
        )


def test_a_single_day_range_is_accepted():
    assert periods.parse_date_range("2026-12-09", "2026-12-09", WEDNESDAY) == (
        WEDNESDAY,
        WEDNESDAY,
    )


def test_a_blank_end_whose_week_leaves_the_calendar_is_rejected():
    last_days = date(9999, 12, 30)

    with pytest.raises(periods.InvalidPeriodError):
        periods.parse_date_range("9999-12-31", "", last_days)
