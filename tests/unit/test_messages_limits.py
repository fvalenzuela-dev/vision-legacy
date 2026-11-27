"""The backend messages that quote a limit stay in sync with the constants that enforce it."""

import re

from radar_equipo import messages
from radar_equipo.jira.client import TRANSITION_ID_PATTERN
from radar_equipo.jira.comment_text import MAX_COMMENT_LENGTH

DIGIT_RANGE = re.compile(r"\{(\d+),(\d+)\}")
DIGITS_TEXT = "{minimum} to {maximum} digits"


def test_the_too_long_message_quotes_the_comment_limit():
    assert f"{MAX_COMMENT_LENGTH} characters" in messages.COMMENT_TOO_LONG_MESSAGE


def test_the_transition_id_message_quotes_the_digits_of_the_pattern():
    match = DIGIT_RANGE.search(TRANSITION_ID_PATTERN.pattern)
    assert match is not None
    expected = DIGITS_TEXT.format(minimum=match.group(1), maximum=match.group(2))

    assert expected in messages.INVALID_TRANSITION_ID_MESSAGE
