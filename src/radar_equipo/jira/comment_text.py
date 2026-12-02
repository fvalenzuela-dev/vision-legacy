"""Plain text of a Jira comment: cleaning, limits and the Atlassian Document Format body.

The text typed by a person is never interpreted as markup: it is sent as literal ``text`` nodes
of an ADF document, one paragraph per line and without ``marks``. The reverse direction,
``adf_plain_text``, flattens the ADF body of a comment read from Jira into plain text.
"""

import re
from dataclasses import dataclass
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
ADF_MENTION_TYPE = "mention"
MENTION_PREFIX = "@"
MENTION_SEPARATOR = " "
ADF_HARD_BREAK_TYPE = "hardBreak"
ADF_EMOJI_TYPE = "emoji"
ADF_INLINE_CARD_TYPE = "inlineCard"
ADF_LEAF_BLOCK_TYPES = frozenset({ADF_PARAGRAPH_TYPE, "heading", "codeBlock"})
ADF_CONTAINER_TYPES = frozenset(
    {
        ADF_DOC_TYPE,
        "blockquote",
        "bulletList",
        "orderedList",
        "listItem",
        "panel",
        "expand",
        "table",
        "tableRow",
        "tableCell",
        "tableHeader",
        "mediaSingle",
        "mediaGroup",
        "taskList",
        "decisionList",
        "taskItem",
        "decisionItem",
    }
)
MAX_ADF_DEPTH = 32
EXCESS_LINE_FEEDS = re.compile(r"\n{3,}")
PARAGRAPH_BREAK = "\n\n"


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


def _attribute_text(node: dict[str, Any], *names: str) -> str:
    """Return the first non-empty text attribute of ``node`` among ``names``, or ``""``."""
    attrs = node.get("attrs")
    if not isinstance(attrs, dict):
        return ""
    for name in names:
        value = attrs.get(name)
        if isinstance(value, str) and value:
            return value
    return ""


def _children_text(node: dict[str, Any], depth: int, separator: str) -> str:
    """Render the children of ``node`` and join them with ``separator``."""
    children = node.get("content")
    if not isinstance(children, list):
        return ""
    return separator.join(_node_text(child, depth + 1) for child in children)


def _node_text(node: Any, depth: int) -> str:
    """Render one ADF node as plain text; anything unusable or too deep gives ``""``."""
    if depth > MAX_ADF_DEPTH or not isinstance(node, dict):
        return ""
    node_type = node.get("type")
    if node_type == ADF_TEXT_TYPE:
        value = node.get("text")
        return value if isinstance(value, str) else ""
    if node_type == ADF_HARD_BREAK_TYPE:
        return LINE_FEED
    if node_type == ADF_MENTION_TYPE:
        return _attribute_text(node, "text")
    if node_type == ADF_EMOJI_TYPE:
        return _attribute_text(node, "text", "shortName")
    if node_type == ADF_INLINE_CARD_TYPE:
        return _attribute_text(node, "url")
    if node_type in ADF_CONTAINER_TYPES:
        return _children_text(node, depth, LINE_FEED)
    return _children_text(node, depth, "")


def adf_plain_text(body: Any) -> str:
    """Flatten the ADF body of a Jira comment into plain text.

    Block nodes (paragraphs, headings, quotes, list items, code blocks) end up on their own
    line, ``hardBreak`` is a line feed, a mention is its ``attrs.text``, an emoji its text or
    short name, an inline card its URL and ``marks`` are ignored. An unknown node contributes the
    text of its children. Nesting deeper than ``MAX_ADF_DEPTH`` is dropped. The result is raw
    text: escaping it is the job of the template.

    Args:
        body: The ``body`` of a comment: an ADF document, a plain string or anything else.

    Returns:
        The text with runs of three or more line feeds reduced to two and the edges trimmed;
        ``""`` when ``body`` is neither an ADF document nor a string.
    """
    if isinstance(body, str):
        text = body
    elif isinstance(body, dict):
        text = _node_text(body, 0)
    else:
        return ""
    return EXCESS_LINE_FEEDS.sub(PARAGRAPH_BREAK, text).strip()


@dataclass(frozen=True)
class CommentMention:
    """A person to mention in a comment.

    Attributes:
        account_id: Atlassian account id of the person.
        name: Display name; it is written as ``@<name>`` next to the mention.
    """

    account_id: str
    name: str


def _mention_nodes(mentions: tuple[CommentMention, ...]) -> list[dict[str, Any]]:
    """Build one ``mention`` node, followed by a space, for each mention."""
    nodes: list[dict[str, Any]] = []
    for mention in mentions:
        attrs = {"id": mention.account_id, "text": f"{MENTION_PREFIX}{mention.name}"}
        nodes.append({"type": ADF_MENTION_TYPE, "attrs": attrs})
        nodes.append({"type": ADF_TEXT_TYPE, "text": MENTION_SEPARATOR})
    return nodes


def comment_adf(text: str, mentions: tuple[CommentMention, ...]) -> dict[str, Any]:
    """Build the ADF document of a comment with mentions at the start of its first paragraph.

    Without mentions the result equals ``plain_text_adf(text)``. The text is still literal: no
    node carries ``marks``.

    Args:
        text: Cleaned comment text.
        mentions: People to mention, in the order they are written.

    Returns:
        The document; each mention is a ``mention`` node followed by a space.
    """
    document = plain_text_adf(text)
    if mentions:
        first = document["content"][0]
        first["content"] = [*_mention_nodes(mentions), *first["content"]]
    return document
