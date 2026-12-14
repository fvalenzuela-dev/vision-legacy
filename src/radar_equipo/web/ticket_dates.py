"""Ticket dates: a Jira timestamp written in Santiago time for the screens."""

import datetime as dt

from radar_equipo.jira.incidents import local_time_text
from radar_equipo.web import ui_messages

MISSING_VALUE = ""


def format_ticket_date(raw: str | None) -> str:
    """Write a Jira timestamp in Santiago time, or the raw text if it has another format."""
    if raw is None:
        return MISSING_VALUE
    try:
        moment = dt.datetime.strptime(raw, ui_messages.JIRA_DATE_FORMAT)
    except ValueError:
        return raw
    utc_moment = moment.astimezone(dt.UTC).replace(tzinfo=None)
    return local_time_text(utc_moment, ui_messages.TICKET_DATE_FORMAT)
