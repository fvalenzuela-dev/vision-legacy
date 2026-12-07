"""Date periods shared by statistics, Jira queries and calendar period filters."""

import calendar
import datetime as dt
import enum
from collections.abc import Callable

from radar_equipo.messages import (
    INVALID_DATE_MESSAGE,
    INVALID_PERIOD_ORDER_MESSAGE,
    PERIOD_OUT_OF_RANGE_MESSAGE,
    PERIOD_TOO_LONG_MESSAGE,
)

MAX_RANGE_DAYS = 731
DAYS_PER_WEEK = 7
FIRST_MONTH = 1
LAST_MONTH = 12
FIRST_DAY = 1
LAST_DAY_OF_DECEMBER = 31


class RecordPeriod(enum.StrEnum):
    """Closed set of calendar periods offered to filter records."""

    CURRENT_WEEK = "current_week"
    CURRENT_MONTH = "current_month"
    CURRENT_YEAR = "current_year"
    ALL = "all"


class InvalidPeriodError(ValueError):
    """Raised when a period is reversed or longer than ``MAX_RANGE_DAYS``."""


class InvalidDateError(InvalidPeriodError):
    """Raised when a date typed by the user is not an ISO ``YYYY-MM-DD`` date."""


class PeriodOrderError(InvalidPeriodError):
    """Raised when the start of a period is after its end."""


class PeriodTooLongError(InvalidPeriodError):
    """Raised when a period spans more than ``MAX_RANGE_DAYS`` days."""


def validate_period(date_from: dt.date, date_to: dt.date) -> None:
    """Check that a period is ordered and not longer than two years.

    Both ends are inclusive, so a period of one day has ``date_from == date_to``.

    Args:
        date_from: First day of the period.
        date_to: Last day of the period.

    Raises:
        PeriodOrderError: If ``date_from`` is after ``date_to``.
        PeriodTooLongError: If the period spans more than ``MAX_RANGE_DAYS`` days.
    """
    if date_from > date_to:
        raise PeriodOrderError(INVALID_PERIOD_ORDER_MESSAGE)
    if (date_to - date_from).days + 1 > MAX_RANGE_DAYS:
        raise PeriodTooLongError(PERIOD_TOO_LONG_MESSAGE.format(max_days=MAX_RANGE_DAYS))


def week_start(day: dt.date) -> dt.date:
    """Return the Monday of the ISO week of ``day``.

    Args:
        day: Any day of the week.

    Returns:
        The Monday of that week.
    """
    return day - dt.timedelta(days=day.weekday())


def period_bounds(period: RecordPeriod, today: dt.date) -> tuple[dt.date, dt.date] | None:
    """Return the first and last day (both included) of a calendar period.

    Args:
        period: Calendar period to resolve.
        today: Current day, already computed by the caller; no clock is read here.

    Returns:
        The inclusive ``(first_day, last_day)`` of the period containing ``today``,
        or ``None`` for ``RecordPeriod.ALL`` (no restriction).
    """
    if period is RecordPeriod.CURRENT_WEEK:
        monday = week_start(today)
        return monday, monday + dt.timedelta(days=DAYS_PER_WEEK - 1)
    if period is RecordPeriod.CURRENT_MONTH:
        last_day = calendar.monthrange(today.year, today.month)[1]
        return today.replace(day=FIRST_DAY), today.replace(day=last_day)
    if period is RecordPeriod.CURRENT_YEAR:
        return (
            dt.date(today.year, FIRST_MONTH, FIRST_DAY),
            dt.date(today.year, LAST_MONTH, LAST_DAY_OF_DECEMBER),
        )
    return None


def current_week(today: dt.date) -> tuple[dt.date, dt.date]:
    """Return the Monday and the Sunday of the week of ``today``.

    Args:
        today: Current day, already computed by the caller; no clock is read here.

    Returns:
        The inclusive ``(monday, sunday)`` of that week.
    """
    monday = week_start(today)
    return monday, monday + dt.timedelta(days=DAYS_PER_WEEK - 1)


def _parse_iso_date(raw: str, default: Callable[[], dt.date]) -> dt.date:
    """Read an ISO date, or return ``default()`` when the text is blank.

    Raises:
        InvalidDateError: If the text is not a valid ISO date.
    """
    text = raw.strip()
    if not text:
        return default()
    try:
        return dt.date.fromisoformat(text)
    except ValueError as error:
        raise InvalidDateError(INVALID_DATE_MESSAGE) from error


def parse_date_range(raw_from: str, raw_to: str, today: dt.date) -> tuple[dt.date, dt.date]:
    """Read the ``From`` and ``To`` dates of a request; a blank end takes the current week's.

    This is the only place that reads dates typed in the browser.

    Args:
        raw_from: First day as received (``YYYY-MM-DD``) or blank.
        raw_to: Last day as received (``YYYY-MM-DD``) or blank.
        today: Current day in Santiago, computed by the caller.

    Returns:
        The validated inclusive ``(date_from, date_to)``.

    Raises:
        InvalidDateError: If an end is not an ISO date.
        PeriodOrderError: If ``date_from`` is after ``date_to``.
        PeriodTooLongError: If the range spans more than ``MAX_RANGE_DAYS`` days.
        InvalidPeriodError: If the current week of a blank end goes beyond the calendar.
    """
    try:
        date_from = _parse_iso_date(raw_from, lambda: current_week(today)[0])
        date_to = _parse_iso_date(raw_to, lambda: current_week(today)[1])
    except OverflowError as error:
        raise InvalidPeriodError(PERIOD_OUT_OF_RANGE_MESSAGE) from error
    validate_period(date_from, date_to)
    return date_from, date_to
