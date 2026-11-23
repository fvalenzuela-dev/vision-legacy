"""Pure view helpers of the e-mail summary: the date range text and the bar widths."""

from datetime import date
from typing import NamedTuple

from radar_equipo.web import ui_messages
from radar_equipo.web.stats_jira_view import CountRow

BAR_MAX_WIDTH = 300
BAR_MIN_WIDTH = 2
HALF_DIVISOR = 2


class BarRow(NamedTuple):
    """A resolved-count row with the pixel width of its bar."""

    label: str
    amount: int
    width: int


def _weekday(day: date) -> str:
    """Return the abbreviated weekday name of a date."""
    return ui_messages.WEEKDAY_ABBREVIATIONS[day.weekday()]


def _month(day: date) -> str:
    """Return the month name of a date."""
    return ui_messages.MONTH_NAMES[day.month - 1]


def _capitalize_first(text: str) -> str:
    """Upper-case only the first letter of a text."""
    return text[:1].upper() + text[1:]


def date_range_text(date_from: date, date_to: date) -> str:
    """Format an inclusive date range in Spanish without repeating the shared month or year.

    The order of the extremes is not validated: they come from the period bounds.

    Args:
        date_from: First day of the range.
        date_to: Last day of the range.

    Returns:
        The range text, with only its first letter capitalized.
    """
    values = {
        "start_weekday": _weekday(date_from),
        "start_day": date_from.day,
        "start_month": _month(date_from),
        "start_year": date_from.year,
        "end_weekday": _weekday(date_to),
        "end_day": date_to.day,
        "end_month": _month(date_to),
        "end_year": date_to.year,
    }
    if date_from == date_to:
        template = ui_messages.DATE_RANGE_SAME_DAY
    elif date_from.year != date_to.year:
        template = ui_messages.DATE_RANGE_DIFFERENT_YEAR
    elif date_from.month != date_to.month:
        template = ui_messages.DATE_RANGE_SAME_YEAR
    else:
        template = ui_messages.DATE_RANGE_SAME_MONTH
    return _capitalize_first(template.format(**values))


def _bar_width(amount: int, maximum: int, max_width: int) -> int:
    """Scale an amount to a width, rounding halves up with integer arithmetic."""
    if amount <= 0 or maximum <= 0:
        return 0
    scaled = (amount * max_width * HALF_DIVISOR + maximum) // (maximum * HALF_DIVISOR)
    return max(scaled, BAR_MIN_WIDTH)


def bar_rows(rows: list[CountRow], max_width: int = BAR_MAX_WIDTH) -> list[BarRow]:
    """Convert count rows into bar rows scaled to the largest amount.

    Args:
        rows: Label and amount pairs, in display order.
        max_width: Width given to the largest amount.

    Returns:
        One ``BarRow`` per input row; a positive amount never gets less than
        ``BAR_MIN_WIDTH`` and a zero amount (or a zero maximum) gets width 0.
    """
    maximum = max((row.amount for row in rows), default=0)
    return [
        BarRow(row.label, row.amount, _bar_width(row.amount, maximum, max_width)) for row in rows
    ]
