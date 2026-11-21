import csv
import io

import pytest

from radar_equipo.web import csv_export

BOM = "﻿"
HEADERS = ["Fecha", "Descripción"]


def parse(content: str) -> list[list[str]]:
    """Read semicolon-separated text, dropping the BOM."""
    return list(csv.reader(io.StringIO(content.removeprefix(BOM)), delimiter=";"))


@pytest.mark.parametrize("cell", ["=SUM(A1)", "+1", "-2", "@x", "\tx", "\rx"])
def test_to_csv_prefixes_formula_cells_with_a_quote(cell: str):
    content = csv_export.to_csv(HEADERS, [["2026-03-10", cell]])

    assert parse(content)[1] == ["2026-03-10", f"'{cell}"]


def test_to_csv_leaves_plain_text_and_numbers_untouched():
    content = csv_export.to_csv(HEADERS, [["2026-03-10", "Reunión semanal"], ["2026-03-11", 30]])

    assert parse(content)[1:] == [
        ["2026-03-10", "Reunión semanal"],
        ["2026-03-11", "30"],
    ]


def test_to_csv_quotes_cells_that_contain_the_separator():
    content = csv_export.to_csv(HEADERS, [["2026-03-10", "texto; con punto y coma"]])

    assert '"texto; con punto y coma"' in content
    assert parse(content)[1][1] == "texto; con punto y coma"


def test_to_csv_keeps_line_breaks_inside_quoted_cells():
    content = csv_export.to_csv(HEADERS, [["2026-03-10", "línea 1\nlínea 2"]])

    assert parse(content)[1][1] == "línea 1\nlínea 2"


def test_to_csv_with_no_rows_has_only_the_header_row_after_the_bom():
    content = csv_export.to_csv(HEADERS, [])

    assert content.startswith(BOM)
    assert parse(content) == [HEADERS]


def test_to_csv_uses_the_bom_and_the_semicolon_constants():
    assert csv_export.CSV_BOM == BOM
    assert csv_export.CSV_DELIMITER == ";"
