"""Safe composition of the final JQL.

No free text from the browser ever reaches the JQL: only ``JiraFilter`` members, parsed dates,
a date field from a closed list and the constant Jira calendar functions (``startOfMonth()``,
``startOfYear()``) are interpolated. The one configuration value that also enters a
JQL, besides the base JQL, is the ``JIRA_PROJECT`` key, and only through
``build_project_assignees_jql``, which validates it again and wraps it in double quotes.
"""

import datetime as dt
import hashlib
from dataclasses import dataclass
from enum import StrEnum

from radar_equipo.config import INVALID_PROJECT_KEY_MESSAGE, PROJECT_KEY_PATTERN
from radar_equipo.domain.periods import InvalidPeriodError, validate_period
from radar_equipo.messages import (
    INVALID_DATE_FIELD_MESSAGE,
    MISSING_PERIOD_MESSAGE,
    PERIOD_OUT_OF_RANGE_MESSAGE,
)
from radar_equipo.web import ui_messages

DATE_FIELDS = frozenset({"created", "updated", "resolutiondate"})
OPEN_CLAUSE = "statusCategory != Done"
RELATIVE_CLAUSE = "{field} >= -{days}d"
CALENDAR_CLAUSE = "{field} >= {start}"
RANGE_CLAUSE = '{field} >= "{date_from}" AND {field} < "{date_to}"'
OPEN_OR_RESOLVED_CLAUSE = f"({OPEN_CLAUSE} OR ({RANGE_CLAUSE}))"
FINAL_JQL = "({base}) AND {clause} ORDER BY priority DESC, {field} DESC"
FINAL_JQL_ORDER_MARK = " ORDER BY "
PROJECT_PEOPLE_WINDOW_DAYS = 90
PROJECT_ASSIGNEES_JQL = 'project = "{project_key}" AND assignee IS NOT EMPTY AND {clause}'
PEOPLE_DATE_FIELD = "updated"
WEEK_DAYS = 7
MONTH_DAYS = 30
YEAR_DAYS = 365
ONE_DAY = dt.timedelta(days=1)
RESOLVED_WINDOW_MARGIN = dt.timedelta(days=1)
RESOLVED_DATE_FIELD = "resolutiondate"


class JiraFilter(StrEnum):
    """Closed set of Jira filters; each screen offers its own subset."""

    OPEN = "open"
    OPEN_OR_RESOLVED = "open_or_resolved"
    WEEK = "week"
    MONTH = "month"
    YEAR = "year"
    RANGE = "range"
    CURRENT_MONTH = "current_month"
    CURRENT_YEAR = "current_year"


RELATIVE_DAYS = {
    JiraFilter.WEEK: WEEK_DAYS,
    JiraFilter.MONTH: MONTH_DAYS,
    JiraFilter.YEAR: YEAR_DAYS,
}
CALENDAR_STARTS = {
    JiraFilter.CURRENT_MONTH: "startOfMonth()",
    JiraFilter.CURRENT_YEAR: "startOfYear()",
}
LABELS = {
    JiraFilter.OPEN: ui_messages.FILTER_LABEL_OPEN,
    JiraFilter.WEEK: ui_messages.FILTER_LABEL_WEEK,
    JiraFilter.MONTH: ui_messages.FILTER_LABEL_MONTH,
    JiraFilter.YEAR: ui_messages.FILTER_LABEL_YEAR,
    JiraFilter.CURRENT_MONTH: ui_messages.FILTER_LABEL_CURRENT_MONTH,
    JiraFilter.CURRENT_YEAR: ui_messages.FILTER_LABEL_CURRENT_YEAR,
}


RANGE_LABELS = {
    JiraFilter.RANGE: ui_messages.FILTER_LABEL_RANGE,
    JiraFilter.OPEN_OR_RESOLVED: ui_messages.FILTER_LABEL_OPEN_OR_RESOLVED,
}


class InvalidDateFieldError(ValueError):
    """Raised when the date field is not one of the allowed Jira fields."""


def _check_date_field(date_field: str) -> None:
    """Reject a date field outside ``DATE_FIELDS``."""
    if date_field not in DATE_FIELDS:
        raise InvalidDateFieldError(INVALID_DATE_FIELD_MESSAGE)


def _checked_range(date_from: dt.date | None, date_to: dt.date | None) -> tuple[dt.date, dt.date]:
    """Return a validated inclusive period.

    Raises:
        InvalidPeriodError: If a date is missing or the period is reversed or too long.
    """
    if date_from is None or date_to is None:
        raise InvalidPeriodError(MISSING_PERIOD_MESSAGE)
    validate_period(date_from, date_to)
    return date_from, date_to


def _range_bounds(date_from: dt.date | None, date_to: dt.date | None) -> tuple[str, str]:
    """Return the ISO first day and the exclusive end of a validated inclusive period.

    Raises:
        InvalidPeriodError: If a date is missing, the period is reversed or too long, or the end
            is the last supported calendar day.
    """
    first, last = _checked_range(date_from, date_to)
    try:
        exclusive_end = last + ONE_DAY
    except OverflowError as error:
        raise InvalidPeriodError(PERIOD_OUT_OF_RANGE_MESSAGE) from error
    return first.isoformat(), exclusive_end.isoformat()


def build_filter_clause(
    jira_filter: JiraFilter,
    date_field: str,
    date_from: dt.date | None,
    date_to: dt.date | None,
) -> str:
    """Build the JQL clause of a filter.

    Args:
        jira_filter: Selected filter.
        date_field: Jira date field used by the period filters.
        date_from: First day of the range; only used by ``RANGE`` and ``OPEN_OR_RESOLVED``.
        date_to: Last day of the range (inclusive); only used by the same two filters.

    Returns:
        The clause (the other filters ignore both dates) to combine with the base JQL. The
        ``OPEN_OR_RESOLVED`` clause always reads ``resolutiondate``, whatever ``date_field`` is.

    Raises:
        InvalidDateFieldError: If ``date_field`` is not allowed.
        InvalidPeriodError: If a range is missing a date, is reversed, is too long or ends at
            the last supported calendar day.
    """
    _check_date_field(date_field)
    if jira_filter is JiraFilter.OPEN:
        return OPEN_CLAUSE
    if jira_filter is JiraFilter.RANGE:
        first, end = _range_bounds(date_from, date_to)
        return RANGE_CLAUSE.format(field=date_field, date_from=first, date_to=end)
    if jira_filter is JiraFilter.OPEN_OR_RESOLVED:
        first, end = _range_bounds(date_from, date_to)
        return OPEN_OR_RESOLVED_CLAUSE.format(
            field=RESOLVED_DATE_FIELD, date_from=first, date_to=end
        )
    if jira_filter in CALENDAR_STARTS:
        return CALENDAR_CLAUSE.format(field=date_field, start=CALENDAR_STARTS[jira_filter])
    return RELATIVE_CLAUSE.format(field=date_field, days=RELATIVE_DAYS[jira_filter])


def build_final_jql(base_jql: str, clause: str, date_field: str) -> str:
    """Combine the base JQL, the filter clause and the application ordering.

    The base is always wrapped in parentheses so an ``OR`` inside it cannot escape the filter.

    Args:
        base_jql: JQL from the configuration (it never carries ``ORDER BY``).
        clause: Clause produced by ``build_filter_clause``.
        date_field: Jira date field used as secondary ordering.

    Returns:
        The JQL sent to Jira.

    Raises:
        InvalidDateFieldError: If ``date_field`` is not allowed.
    """
    _check_date_field(date_field)
    return FINAL_JQL.format(base=base_jql, clause=clause, field=date_field)


def build_resolved_jql(base_jql: str, date_from: dt.date, date_to: dt.date) -> str:
    """Build the JQL of the issues resolved in a period, with the window widened.

    Jira reads dates in the time zone of the token user, so the window grows by
    ``RESOLVED_WINDOW_MARGIN`` on each side; the domain trims it afterwards by the local day.

    Args:
        base_jql: JQL from the configuration (it never carries ``ORDER BY``).
        date_from: First day of the period.
        date_to: Last day of the period (inclusive).

    Returns:
        The JQL sent to Jira, ordered by ``resolutiondate``.

    Raises:
        InvalidPeriodError: If a date is missing, the period is reversed or too long (also
            after widening), or widening leaves the supported calendar.
    """
    first, last = _checked_range(date_from, date_to)
    try:
        wide_from = first - RESOLVED_WINDOW_MARGIN
        wide_to = last + RESOLVED_WINDOW_MARGIN
    except OverflowError as error:
        raise InvalidPeriodError(PERIOD_OUT_OF_RANGE_MESSAGE) from error
    clause = build_filter_clause(JiraFilter.RANGE, RESOLVED_DATE_FIELD, wide_from, wide_to)
    return build_final_jql(base_jql, clause, RESOLVED_DATE_FIELD)


def build_open_jql(base_jql: str, date_field: str) -> str:
    """Build the JQL of the open issues, identical to the ``open`` filter of Incidents.

    Args:
        base_jql: JQL from the configuration (it never carries ``ORDER BY``).
        date_field: Jira date field used as secondary ordering.

    Returns:
        The JQL sent to Jira.

    Raises:
        InvalidDateFieldError: If ``date_field`` is not allowed.
    """
    clause = build_filter_clause(JiraFilter.OPEN, date_field, None, None)
    return build_final_jql(base_jql, clause, date_field)


def is_open_only_jql(final_jql: str) -> bool:
    """Whether a final JQL filters only by ``OPEN_CLAUSE`` (the ``open`` filter).

    The clause of ``OPEN_OR_RESOLVED`` contains ``OPEN_CLAUSE`` as text, so a substring test is
    not enough: the clause must be exactly the open one.

    Args:
        final_jql: JQL produced by ``build_final_jql``.

    Returns:
        ``True`` only when the filter clause is exactly ``OPEN_CLAUSE``.
    """
    return f") AND {OPEN_CLAUSE}{FINAL_JQL_ORDER_MARK}" in final_jql


@dataclass(frozen=True)
class IssueFilters:
    """The filter of the Jira issue screens: closed issues included or not, and the dates.

    The dates only change the JQL when ``include_closed`` is set.
    """

    include_closed: bool
    date_from: dt.date
    date_to: dt.date

    @property
    def jira_filter(self) -> JiraFilter:
        """The Jira filter to query: open issues, or open plus resolved in the dates."""
        return JiraFilter.OPEN_OR_RESOLVED if self.include_closed else JiraFilter.OPEN


def build_project_assignees_jql(project_key: str) -> str:
    """Build the JQL that finds the issues of a project updated in the people window.

    The key is validated again with ``PROJECT_KEY_PATTERN`` and always placed between double
    quotes, so it can neither close the string nor be read as a JQL reserved word.

    Args:
        project_key: Jira project key from the configuration, never from the browser.

    Returns:
        The JQL of the assigned issues updated in the last ``PROJECT_PEOPLE_WINDOW_DAYS`` days.

    Raises:
        ValueError: If ``project_key`` does not match ``PROJECT_KEY_PATTERN``.
    """
    if not PROJECT_KEY_PATTERN.fullmatch(project_key):
        raise ValueError(INVALID_PROJECT_KEY_MESSAGE)
    clause = RELATIVE_CLAUSE.format(field=PEOPLE_DATE_FIELD, days=PROJECT_PEOPLE_WINDOW_DAYS)
    return PROJECT_ASSIGNEES_JQL.format(project_key=project_key, clause=clause)


def cache_key(final_jql: str) -> str:
    """Return the cache key of a final JQL: its SHA-256 as lowercase hexadecimal."""
    return hashlib.sha256(final_jql.encode("utf-8")).hexdigest()


def filter_label(
    jira_filter: JiraFilter, date_from: dt.date | None, date_to: dt.date | None
) -> str:
    """Describe a filter in Spanish for the screen.

    Args:
        jira_filter: Selected filter.
        date_from: First day of the range; only used by the range filters.
        date_to: Last day of the range; only used by the range filters.

    Returns:
        The human readable description.

    Raises:
        InvalidPeriodError: If the range lacks a date.
    """
    if jira_filter in RANGE_LABELS:
        first, last = _checked_range(date_from, date_to)
        return RANGE_LABELS[jira_filter].format(
            date_from=first.isoformat(), date_to=last.isoformat()
        )
    return LABELS[jira_filter]
