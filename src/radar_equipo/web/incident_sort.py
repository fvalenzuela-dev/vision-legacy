"""Presentation-only sorting for the Incidents tables."""

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import urlencode

from radar_equipo.jira.incidents import IncidentTicket
from radar_equipo.web import ui_messages as ui

SORT_FIELD = "sort"


class SortColumn(StrEnum):
    """Columns with a single sortable value per ticket."""

    KEY = "key"
    SUMMARY = "summary"
    STATE = "state"
    PRIORITY = "priority"
    CREATED = "created"


def _created(ticket: IncidentTicket) -> dt.datetime:
    """Compare timestamps as instants, not as formatted dates or local clocks."""
    try:
        return dt.datetime.strptime(ticket.created or "", ui.JIRA_DATE_FORMAT)
    except ValueError:
        return dt.datetime.min.replace(tzinfo=dt.UTC)


def _key(ticket: IncidentTicket) -> tuple[str, int, str]:
    """Sort the numeric suffix by length first (OPS-9 before OPS-10)."""
    prefix, _, number = ticket.issue_key.rpartition("-")
    return prefix, len(number), number


@dataclass(frozen=True)
class IncidentSort:
    """The selected column and direction, or the original Jira order."""

    column: SortColumn | None = None
    descending: bool = False

    @classmethod
    def parse(cls, raw: str, *, priority_enabled: bool = True) -> IncidentSort:
        """Read an allowlisted sort value; unknown or unavailable columns keep Jira's order."""
        try:
            column = SortColumn(raw.removeprefix("-"))
        except ValueError:
            return cls()
        if column is SortColumn.PRIORITY and not priority_enabled:
            return cls()
        return cls(column, raw.startswith("-"))

    @property
    def value(self) -> str:
        """Return the canonical value to keep in URLs and forms."""
        return self._value(self.column, self.descending) if self.column is not None else ""

    @staticmethod
    def _value(column: SortColumn, descending: bool) -> str:
        return f"-{column}" if descending else str(column)

    def next_value(self, column: SortColumn) -> str:
        """Toggle this column, or start a different one in ascending order."""
        return self._value(column, self.column == column and not self.descending)

    def aria_sort(self, column: SortColumn) -> str | None:
        """Only the active header announces its direction."""
        if self.column != column:
            return None
        return "descending" if self.descending else "ascending"

    def with_sort(self, url: str) -> str:
        """Carry the current sort on an internal Incidents link or action URL."""
        if not self.value:
            return url
        separator = "&" if "?" in url else "?"
        return f"{url}{separator}{urlencode({SORT_FIELD: self.value})}"

    def rows(self, tickets: Sequence[IncidentTicket]) -> Sequence[IncidentTicket]:
        """Sort a single group without moving tickets between tabs or owners."""
        match self.column:
            case SortColumn.KEY:
                return sorted(tickets, key=_key, reverse=self.descending)
            case SortColumn.SUMMARY:
                return sorted(
                    tickets, key=lambda ticket: ticket.summary.casefold(), reverse=self.descending
                )
            case SortColumn.STATE:
                return sorted(
                    tickets, key=lambda ticket: ticket.status.casefold(), reverse=self.descending
                )
            case SortColumn.PRIORITY:
                return sorted(
                    tickets, key=lambda ticket: ticket.prioritized, reverse=self.descending
                )
            case SortColumn.CREATED:
                return sorted(tickets, key=_created, reverse=self.descending)
            case None:
                return tickets
