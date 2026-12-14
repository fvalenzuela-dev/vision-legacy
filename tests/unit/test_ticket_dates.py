"""Tests for ``ticket_dates.format_ticket_date``: Santiago time, missing and foreign values."""

from radar_equipo.web import ticket_dates


def test_a_missing_date_is_the_missing_value():
    assert ticket_dates.format_ticket_date(None) == ticket_dates.MISSING_VALUE == ""


def test_a_jira_date_is_written_in_santiago_time():
    assert ticket_dates.format_ticket_date("2026-11-19T10:21:54.473-0500") == "19-11-2026 12:21"


def test_a_text_with_another_format_is_returned_as_is():
    assert ticket_dates.format_ticket_date("yesterday") == "yesterday"
