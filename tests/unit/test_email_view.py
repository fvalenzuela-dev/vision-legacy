"""Tests of the pure view helpers of the e-mail summary: date range and bar widths."""

from datetime import date

import pytest

from radar_equipo.web import email_view, ui_messages
from radar_equipo.web.stats_jira_view import CountRow


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        (date(2026, 11, 9), date(2026, 11, 15), "Lun 9 al dom 15 de noviembre de 2026"),
        (date(2026, 11, 1), date(2026, 11, 30), "Dom 1 al lun 30 de noviembre de 2026"),
        (
            date(2026, 11, 30),
            date(2026, 12, 6),
            "Lun 30 de noviembre al dom 6 de diciembre de 2026",
        ),
        (
            date(2026, 12, 28),
            date(2027, 1, 3),
            "Lun 28 de diciembre de 2026 al dom 3 de enero de 2027",
        ),
        (date(2026, 1, 1), date(2026, 12, 31), "Jue 1 de enero al jue 31 de diciembre de 2026"),
        (date(2026, 11, 20), date(2026, 11, 20), "Vie 20 de noviembre de 2026"),
        (date(2026, 11, 11), date(2026, 11, 14), "Mié 11 al sáb 14 de noviembre de 2026"),
    ],
)
def test_date_range_text_formats_each_kind_of_range(start, end, expected):
    assert email_view.date_range_text(start, end) == expected


def test_month_names_are_the_twelve_lowercase_names():
    names = ui_messages.MONTH_NAMES

    assert len(names) == 12
    assert names[0] == "enero"
    assert names[-1] == "diciembre"
    assert all(name == name.lower() for name in names)


def widths(rows: list[tuple[str, int]], **kwargs: int) -> list[int]:
    """Return the bar widths for ``(label, amount)`` pairs."""
    return [row.width for row in email_view.bar_rows([CountRow(*pair) for pair in rows], **kwargs)]


def test_bar_rows_of_an_empty_list_is_empty():
    assert email_view.bar_rows([]) == []


def test_bar_rows_with_a_zero_maximum_gives_zero_widths():
    assert widths([("a", 0), ("b", 0)]) == [0, 0]


def test_bar_rows_single_row_takes_the_full_width():
    assert widths([("a", 5)]) == [300]


def test_bar_rows_rounds_half_up_with_integer_arithmetic():
    assert widths([("a", 8), ("b", 1)]) == [300, 38]


def test_bar_rows_scales_proportionally():
    assert widths([("a", 3), ("b", 1)]) == [300, 100]


def test_bar_rows_raises_a_tiny_positive_amount_to_the_minimum():
    assert widths([("a", 1000), ("b", 1)]) == [300, 2]


def test_bar_rows_gives_zero_to_a_zero_amount():
    assert widths([("a", 4), ("b", 0)]) == [300, 0]


def test_bar_rows_honors_a_custom_max_width():
    assert widths([("a", 2), ("b", 1)], max_width=100) == [100, 50]


def test_bar_rows_keeps_label_amount_and_order():
    rows = email_view.bar_rows([CountRow("x", 2), CountRow("y", 7), CountRow("z", 0)])

    assert [(row.label, row.amount) for row in rows] == [("x", 2), ("y", 7), ("z", 0)]


def test_bar_constants_have_the_documented_values():
    assert email_view.BAR_MAX_WIDTH == 300
    assert email_view.BAR_MIN_WIDTH == 2
