"""Plain text of a Jira comment: cleaning, limits and the Atlassian Document Format body.

The text typed by a person is never interpreted as markup: it is sent as literal ``text`` nodes
of an ADF document, one paragraph per line and without ``marks``.
"""

import re
from enum import StrEnum
from typing import Any

from radar_equipo.messages import (
    COMMENT_CONTROL_CHARACTER_MESSAGE,
    COMMENT_EMPTY_MESSAGE,
    COMMENT_TOO_LONG_MESSAGE,
)

MAX_COMMENT_LENGTH = 2000
CONTROL_CHARACTERS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
LINE_ENDINGS = re.compile(r"\r\n|\r")
LINE_FEED = "\n"
ADF_DOC_TYPE = "doc"
ADF_VERSION = 1
ADF_PARAGRAPH_TYPE = "paragraph"
ADF_TEXT_TYPE = "text"


class CommentProblem(StrEnum):
    """Why a comment text is rejected."""

    TOO_LONG = "too_long"
    CONTROL_CHARACTER = "control_character"
    EMPTY = "empty"


COMMENT_PROBLEM_MESSAGES = {
    CommentProblem.TOO_LONG: COMMENT_TOO_LONG_MESSAGE,
    CommentProblem.CONTROL_CHARACTER: COMMENT_CONTROL_CHARACTER_MESSAGE,
    CommentProblem.EMPTY: COMMENT_EMPTY_MESSAGE,
}


class InvalidCommentError(ValueError):
    """The comment text is too long, empty or has control characters; the message has no text."""

    def __init__(self, reason: CommentProblem) -> None:
        """Create the error.

        Args:
            reason: Why the text was rejected.
        """
        super().__init__(COMMENT_PROBLEM_MESSAGES[reason])
        self.reason = reason


def clean_comment_text(raw: str) -> str:
    """Normalize line endings, trim the edges and validate a comment text.

    Control characters are looked for before trimming, because ``str.strip`` would silently drop
    some of them at the edges.

    Args:
        raw: Text as typed.

    Returns:
        The cleaned text, which is empty when only whitespace was typed.

    Raises:
        InvalidCommentError: If the text has control characters (C0 except line feed and tab,
            ``DEL`` and C1) or is longer than ``MAX_COMMENT_LENGTH`` once cleaned.
    """
    normalized = LINE_ENDINGS.sub(LINE_FEED, raw)
    if CONTROL_CHARACTERS.search(normalized):
        raise InvalidCommentError(CommentProblem.CONTROL_CHARACTER)
    cleaned = normalized.strip()
    if len(cleaned) > MAX_COMMENT_LENGTH:
        raise InvalidCommentError(CommentProblem.TOO_LONG)
    return cleaned


def plain_text_adf(text: str) -> dict[str, Any]:
    """Build an ADF document with one paragraph per line of ``text``.

    Args:
        text: Cleaned comment text.

    Returns:
        The document; blank lines become empty paragraphs and no node carries ``marks``.
    """
    paragraphs: list[dict[str, Any]] = []
    for line in text.split(LINE_FEED):
        nodes = [{"type": ADF_TEXT_TYPE, "text": line}] if line else []
        paragraphs.append({"type": ADF_PARAGRAPH_TYPE, "content": nodes})
    return {"type": ADF_DOC_TYPE, "version": ADF_VERSION, "content": paragraphs}
