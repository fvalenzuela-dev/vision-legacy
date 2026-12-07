"""Date range and closed-issues filter shared by the Incidents and Stories screens.

The browser sends ``date_from``, ``date_to`` and the ``include_closed`` checkbox; this module is the
only place that reads them. Free text never reaches the JQL: only the parsed dates and the
``JiraFilter`` member chosen by ``IssueFilters.jira_filter`` do.
"""

import datetime as dt
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Form, Query, Request, status

from radar_equipo.domain.periods import InvalidPeriodError, parse_date_range
from radar_equipo.jira.jql import IssueFilters
from radar_equipo.web import ui_messages
from radar_equipo.web.deps import HTMX_REQUEST_HEADER

DATE_FROM_FIELD = "date_from"
DATE_TO_FIELD = "date_to"
INCLUDE_CLOSED_FIELD = "include_closed"
INCLUDE_CLOSED_VALUE = "on"


class JiraRequestError(Exception):
    """Raised when the filter or the dates of a Jira request are not valid; the text is Spanish."""


@dataclass(frozen=True)
class RawFilters:
    """The filter fields of a request exactly as received (they may be blank or invalid)."""

    date_from: str = ""
    date_to: str = ""
    include_closed: str = ""


def raw_query_filters(
    date_from: Annotated[str, Query()] = "",
    date_to: Annotated[str, Query()] = "",
    include_closed: Annotated[str, Query()] = "",
) -> RawFilters:
    """Read the filter fields of a ``GET`` request."""
    return RawFilters(date_from, date_to, include_closed)


def raw_form_filters(
    date_from: Annotated[str, Form()] = "",
    date_to: Annotated[str, Form()] = "",
    include_closed: Annotated[str, Form()] = "",
) -> RawFilters:
    """Read the filter fields of a ``POST`` form."""
    return RawFilters(date_from, date_to, include_closed)


def parse_issue_filters(
    raw_from: str, raw_to: str, raw_closed: str, today: dt.date
) -> IssueFilters:
    """Read the filter of a request: blank dates mean the current week and no closed issues.

    Args:
        raw_from: ``date_from`` as received.
        raw_to: ``date_to`` as received.
        raw_closed: ``include_closed`` as received; blank (or absent) is unchecked and
            ``INCLUDE_CLOSED_VALUE`` is checked.
        today: Current day in Santiago.

    Returns:
        The validated filter.

    Raises:
        JiraRequestError: With a Spanish text if a date is not valid, the range is reversed or too
            long, or the checkbox has another value.
    """
    if raw_closed not in ("", INCLUDE_CLOSED_VALUE):
        raise JiraRequestError(ui_messages.INVALID_INCLUDE_CLOSED_ERROR)
    try:
        date_from, date_to = parse_date_range(raw_from, raw_to, today)
    except InvalidPeriodError as error:
        raise JiraRequestError(ui_messages.INVALID_DATE_RANGE_ERROR) from error
    return IssueFilters(raw_closed == INCLUDE_CLOSED_VALUE, date_from, date_to)


def query_params(filters: IssueFilters) -> dict[str, str]:
    """Return the request parameters that repeat a filter, in order (the checkbox only if set)."""
    params = {
        DATE_FROM_FIELD: filters.date_from.isoformat(),
        DATE_TO_FIELD: filters.date_to.isoformat(),
    }
    if filters.include_closed:
        params[INCLUDE_CLOSED_FIELD] = INCLUDE_CLOSED_VALUE
    return params


def hidden_fields(filters: IssueFilters) -> list[tuple[str, str]]:
    """Return the ``(name, value)`` pairs of the hidden fields that carry a filter in a form."""
    return list(query_params(filters).items())


def error_status_code(request: Request) -> int:
    """Return the status of an invalid filter: 400, or 200 with HTMX (it does not swap 4xx)."""
    if HTMX_REQUEST_HEADER in request.headers:
        return status.HTTP_200_OK
    return status.HTTP_400_BAD_REQUEST


def filter_context(filters: IssueFilters | RawFilters) -> dict[str, Any]:
    """Build the template keys of the filter form from a valid filter or from the raw fields.

    Raw fields are drawn back as typed when they did not validate.
    """
    if isinstance(filters, IssueFilters):
        valid: IssueFilters | None = filters
        date_from, date_to = filters.date_from.isoformat(), filters.date_to.isoformat()
        include_closed = filters.include_closed
    else:
        valid = None
        date_from, date_to = filters.date_from, filters.date_to
        include_closed = filters.include_closed == INCLUDE_CLOSED_VALUE
    return {
        "filters": valid,
        "filter_fields": hidden_fields(valid) if valid else [],
        "date_from_value": date_from,
        "date_to_value": date_to,
        "include_closed": include_closed,
        "date_from_field": DATE_FROM_FIELD,
        "date_to_field": DATE_TO_FIELD,
        "include_closed_field": INCLUDE_CLOSED_FIELD,
        "include_closed_value": INCLUDE_CLOSED_VALUE,
    }
