import pytest

from radar_equipo import messages
from radar_equipo.jira import comment_text

MAX_LENGTH = 2000


def test_the_maximum_length_is_two_thousand_characters():
    assert comment_text.MAX_COMMENT_LENGTH == MAX_LENGTH


def test_problems_have_fixed_values():
    assert comment_text.CommentProblem.TOO_LONG.value == "too_long"
    assert comment_text.CommentProblem.CONTROL_CHARACTER.value == "control_character"
    assert {problem.value for problem in comment_text.CommentProblem} == {
        "too_long",
        "control_character",
        "empty",
    }


def test_invalid_comment_error_is_a_value_error_with_its_reason_and_message():
    error = comment_text.InvalidCommentError(comment_text.CommentProblem.TOO_LONG)

    assert isinstance(error, ValueError)
    assert error.reason == comment_text.CommentProblem.TOO_LONG
    assert str(error) == messages.COMMENT_TOO_LONG_MESSAGE


def test_invalid_comment_error_for_a_control_character_has_its_own_message():
    error = comment_text.InvalidCommentError(comment_text.CommentProblem.CONTROL_CHARACTER)

    assert error.reason == comment_text.CommentProblem.CONTROL_CHARACTER
    assert str(error) == messages.COMMENT_CONTROL_CHARACTER_MESSAGE


def test_the_new_messages_are_distinct_and_carry_no_data_placeholders():
    texts = {
        messages.COMMENT_TOO_LONG_MESSAGE,
        messages.COMMENT_CONTROL_CHARACTER_MESSAGE,
        messages.INVALID_COMMENT_MESSAGE,
        messages.INVALID_TRANSITION_ID_MESSAGE,
    }

    assert len(texts) == 4
    assert all("{" not in text for text in texts)


def test_clean_trims_the_edges():
    assert comment_text.clean_comment_text("  hola  ") == "hola"


@pytest.mark.parametrize("raw", ["", "   ", "\n\n", " \t\r\n "])
def test_clean_returns_an_empty_text_when_only_whitespace_is_left(raw: str):
    assert comment_text.clean_comment_text(raw) == ""


def test_clean_normalizes_every_line_ending_to_a_line_feed():
    assert comment_text.clean_comment_text("a\r\nb\rc") == "a\nb\nc"


def test_clean_keeps_an_inner_tab_and_blank_lines():
    assert comment_text.clean_comment_text("a\tb\n\nc") == "a\tb\n\nc"


def test_clean_keeps_text_that_looks_like_markup_untouched():
    raw = '*bold* {code} <b>x</b> {"type": "doc"} [link|http://x]'

    assert comment_text.clean_comment_text(raw) == raw


def test_clean_accepts_exactly_the_maximum_length():
    raw = "x" * MAX_LENGTH

    assert comment_text.clean_comment_text(raw) == raw


def test_clean_rejects_one_character_over_the_maximum():
    with pytest.raises(comment_text.InvalidCommentError) as error:
        comment_text.clean_comment_text("x" * (MAX_LENGTH + 1))

    assert error.value.reason == comment_text.CommentProblem.TOO_LONG
    assert str(error.value) == messages.COMMENT_TOO_LONG_MESSAGE


def test_clean_counts_the_length_after_trimming():
    raw = " " + "x" * MAX_LENGTH + " "

    assert comment_text.clean_comment_text(raw) == "x" * MAX_LENGTH


def test_clean_counts_the_length_after_normalizing_line_endings():
    raw = "\r\n".join(["x"] * (MAX_LENGTH // 2))

    assert len(raw) > MAX_LENGTH
    assert len(raw.replace("\r\n", "\n")) <= MAX_LENGTH
    assert comment_text.clean_comment_text(raw) == raw.replace("\r\n", "\n")


@pytest.mark.parametrize("character", ["\x00", "\x01", "\x08", "\x0b", "\x0c", "\x1b", "\x1f"])
def test_clean_rejects_a_c0_control_character(character: str):
    with pytest.raises(comment_text.InvalidCommentError) as error:
        comment_text.clean_comment_text(f"a{character}b")

    assert error.value.reason == comment_text.CommentProblem.CONTROL_CHARACTER
    assert str(error.value) == messages.COMMENT_CONTROL_CHARACTER_MESSAGE


@pytest.mark.parametrize("character", ["\x7f", "\x80", "\x85", "\x9f"])
def test_clean_rejects_del_and_c1_control_characters(character: str):
    with pytest.raises(comment_text.InvalidCommentError) as error:
        comment_text.clean_comment_text(f"a{character}b")

    assert error.value.reason == comment_text.CommentProblem.CONTROL_CHARACTER


@pytest.mark.parametrize("raw", ["\x1chola", "hola\x85", "  \x00  "])
def test_clean_rejects_a_control_character_even_where_trimming_would_drop_it(raw: str):
    with pytest.raises(comment_text.InvalidCommentError) as error:
        comment_text.clean_comment_text(raw)

    assert error.value.reason == comment_text.CommentProblem.CONTROL_CHARACTER


def test_clean_accepts_the_characters_just_outside_the_control_ranges():
    raw = "a b\xa0cáñ"

    assert comment_text.clean_comment_text(raw) == raw


def test_clean_reports_a_control_character_before_the_length():
    with pytest.raises(comment_text.InvalidCommentError) as error:
        comment_text.clean_comment_text("x" * (MAX_LENGTH + 1) + "\x00")

    assert error.value.reason == comment_text.CommentProblem.CONTROL_CHARACTER


def test_the_error_message_does_not_contain_the_text():
    with pytest.raises(comment_text.InvalidCommentError) as error:
        comment_text.clean_comment_text("secret-observation\x00")

    assert "secret-observation" not in str(error.value)


def test_adf_builds_one_paragraph_per_line_with_an_empty_paragraph_for_a_blank_line():
    assert comment_text.plain_text_adf("uno\n\ndos") == {
        "type": "doc",
        "version": 1,
        "content": [
            {"type": "paragraph", "content": [{"type": "text", "text": "uno"}]},
            {"type": "paragraph", "content": []},
            {"type": "paragraph", "content": [{"type": "text", "text": "dos"}]},
        ],
    }


def test_adf_of_a_single_line_has_one_paragraph():
    assert comment_text.plain_text_adf("Listo") == {
        "type": "doc",
        "version": 1,
        "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Listo"}]}],
    }


def test_adf_keeps_markup_like_text_as_one_literal_text_node_without_marks():
    literal = '*negrita* {code} <b> [x|http://y] {"type": "doc"}'

    adf = comment_text.plain_text_adf(literal)

    assert adf["content"] == [{"type": "paragraph", "content": [{"type": "text", "text": literal}]}]
    assert "marks" not in adf["content"][0]["content"][0]


def test_adf_keeps_an_inner_tab_in_the_text_node():
    adf = comment_text.plain_text_adf("a\tb")

    assert adf["content"][0]["content"][0]["text"] == "a\tb"
