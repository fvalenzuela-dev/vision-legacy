"""CSV export helper: Excel-friendly format with protection against formula injection."""

import csv
import io
from collections.abc import Iterable, Sequence

from fastapi.responses import Response

from radar_equipo.web import downloads

CSV_BOM = "﻿"
CSV_DELIMITER = ";"
CSV_LINE_TERMINATOR = "\r\n"
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
FORMULA_ESCAPE = "'"
CSV_MEDIA_TYPE = "text/csv"

type Cell = str | int


def _neutralize(cell: Cell) -> Cell:
    """Prefix text that a spreadsheet could run as a formula with a quote.

    Args:
        cell: Value of the cell; numbers are never text and stay untouched.

    Returns:
        The same value, or the text prefixed with a quote when it starts with a formula
        character.
    """
    if isinstance(cell, str) and cell.startswith(FORMULA_PREFIXES):
        return f"{FORMULA_ESCAPE}{cell}"
    return cell


def to_csv(headers: Sequence[str], rows: Iterable[Sequence[Cell]]) -> str:
    """Build the CSV text: UTF-8 BOM, ``;`` separator and neutralized formula cells.

    Args:
        headers: Texts of the header row (written as they are).
        rows: Data rows; every text cell is neutralized against formula injection.

    Returns:
        The whole file content, starting with the BOM.
    """
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=CSV_DELIMITER, lineterminator=CSV_LINE_TERMINATOR)
    writer.writerow(headers)
    for row in rows:
        writer.writerow([_neutralize(cell) for cell in row])
    return f"{CSV_BOM}{buffer.getvalue()}"


def csv_download(content: str, filename: str) -> Response:
    """Wrap CSV text in a response that the browser downloads as ``filename``.

    Args:
        content: Whole CSV text, as built by ``to_csv``.
        filename: Name of the downloaded file.

    Returns:
        A ``text/csv`` response with an attachment ``Content-Disposition``.
    """
    return Response(
        content,
        media_type=CSV_MEDIA_TYPE,
        headers=downloads.attachment_headers(filename),
    )
