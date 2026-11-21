"""Date periods shared by statistics and Jira queries."""

import datetime as dt

from radar_equipo.messages import INVALID_PERIOD_ORDER_MESSAGE, PERIOD_TOO_LONG_MESSAGE

MAX_RANGE_DAYS = 731


class InvalidPeriodError(ValueError):
    """Raised when a period is reversed or longer than ``MAX_RANGE_DAYS``."""


def validate_period(date_from: dt.date, date_to: dt.date) -> None:
    """Check that a period is ordered and not longer than two years.

    Both ends are inclusive, so a period of one day has ``date_from == date_to``.

    Args:
        date_from: First day of the period.
        date_to: Last day of the period.

    Raises:
        InvalidPeriodError: If ``date_from`` is after ``date_to`` or the period spans more than
            ``MAX_RANGE_DAYS`` days.
    """
    if date_from > date_to:
        raise InvalidPeriodError(INVALID_PERIOD_ORDER_MESSAGE)
    if (date_to - date_from).days + 1 > MAX_RANGE_DAYS:
        raise InvalidPeriodError(PERIOD_TOO_LONG_MESSAGE)
