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


def doc(*blocks: dict) -> dict:
    return {"type": "doc", "version": 1, "content": list(blocks)}


def para(*nodes: dict) -> dict:
    return {"type": "paragraph", "content": list(nodes)}


def text_node(value: str, **extra) -> dict:
    return {"type": "text", "text": value, **extra}


def test_adf_text_of_two_paragraphs_is_joined_by_a_line_feed():
    adf = doc(para(text_node("uno")), para(text_node("dos")))

    assert comment_text.adf_plain_text(adf) == "uno\ndos"


def test_adf_text_turns_a_hard_break_into_a_line_feed():
    adf = doc(para(text_node("a"), {"type": "hardBreak"}, text_node("b")))

    assert comment_text.adf_plain_text(adf) == "a\nb"


def test_adf_text_writes_the_mention_text_in_its_place():
    adf = doc(para({"type": "mention", "attrs": {"id": "1", "text": "@Ana"}}, text_node(" hola")))

    assert comment_text.adf_plain_text(adf) == "@Ana hola"


def test_adf_text_of_a_mention_without_text_is_nothing():
    adf = doc(para(text_node("x"), {"type": "mention", "attrs": {"id": "1"}}, text_node("y")))

    assert comment_text.adf_plain_text(adf) == "xy"


def test_adf_text_ignores_marks_and_link_urls():
    marks = [
        {"type": "link", "attrs": {"href": "https://example.com/secret"}},
        {"type": "strong"},
    ]
    adf = doc(para(text_node("enlace", marks=marks)))

    assert comment_text.adf_plain_text(adf) == "enlace"


def test_adf_text_writes_the_url_of_an_inline_card():
    adf = doc(para({"type": "inlineCard", "attrs": {"url": "https://example.com/x"}}))

    assert comment_text.adf_plain_text(adf) == "https://example.com/x"


def test_adf_text_of_an_emoji_prefers_its_text_then_its_short_name():
    with_text = para({"type": "emoji", "attrs": {"shortName": ":smile:", "text": "😄"}})
    short_only = para({"type": "emoji", "attrs": {"shortName": ":smile:"}})

    assert comment_text.adf_plain_text(doc(with_text)) == "😄"
    assert comment_text.adf_plain_text(doc(short_only)) == ":smile:"


def test_adf_text_puts_every_list_item_and_code_block_on_its_own_line():
    bullet = {
        "type": "bulletList",
        "content": [
            {"type": "listItem", "content": [para(text_node("uno"))]},
            {"type": "listItem", "content": [para(text_node("dos"))]},
        ],
    }
    code = {"type": "codeBlock", "content": [text_node("print(1)")]}

    assert comment_text.adf_plain_text(doc(bullet, code)) == "uno\ndos\nprint(1)"


def test_adf_text_puts_headings_and_quotes_on_their_own_line():
    heading = {"type": "heading", "attrs": {"level": 2}, "content": [text_node("Titulo")]}
    quote = {"type": "blockquote", "content": [para(text_node("cita"))]}

    assert comment_text.adf_plain_text(doc(heading, quote)) == "Titulo\ncita"


def test_adf_text_of_an_unknown_node_is_the_text_of_its_children():
    unknown = {"type": "futureThing", "content": [text_node("a"), text_node("b")]}

    assert comment_text.adf_plain_text(doc(para(unknown))) == "ab"


def test_adf_text_of_an_unknown_node_without_children_is_nothing():
    adf = doc(para(text_node("a"), {"type": "futureThing"}, text_node("b")))

    assert comment_text.adf_plain_text(adf) == "ab"


def test_adf_text_stops_at_the_maximum_depth_without_failing():
    deep: dict = para(text_node("hundido"))
    for _ in range(comment_text.MAX_ADF_DEPTH + 8):
        deep = {"type": "blockquote", "content": [deep]}
    adf = doc(para(text_node("arriba")), deep)

    result = comment_text.adf_plain_text(adf)

    assert result == "arriba"


def test_adf_text_keeps_content_just_inside_the_maximum_depth():
    inner: dict = para(text_node("visible"))
    for _ in range(comment_text.MAX_ADF_DEPTH - 3):
        inner = {"type": "blockquote", "content": [inner]}

    assert comment_text.adf_plain_text(doc(inner)) == "visible"


@pytest.mark.parametrize("value", [None, [], ["x"], 5, 1.5, True, {}])
def test_adf_text_of_a_non_document_is_empty(value):
    assert comment_text.adf_plain_text(value) == ""


def test_adf_text_of_a_plain_string_is_the_same_text():
    assert comment_text.adf_plain_text("cuerpo simple") == "cuerpo simple"


def test_adf_text_reduces_three_or_more_line_feeds_to_two_and_trims_the_edges():
    adf = doc(
        para(),
        para(text_node("a")),
        para(),
        para(),
        para(),
        para(text_node("b")),
        para(),
    )

    assert comment_text.adf_plain_text(adf) == "a\n\nb"


def test_adf_text_ignores_children_that_are_not_objects_or_texts_that_are_not_strings():
    adf = doc(para(text_node("a"), "x", None, {"type": "text", "text": 5}, text_node("b")))

    assert comment_text.adf_plain_text(adf) == "ab"


def test_adf_text_returns_markup_literally_for_the_template_to_escape():
    adf = doc(para(text_node("<script>alert(1)</script>")))

    assert comment_text.adf_plain_text(adf) == "<script>alert(1)</script>"


def ana() -> comment_text.CommentMention:
    return comment_text.CommentMention(account_id="acc-ana", name="Ana")


def luis() -> comment_text.CommentMention:
    return comment_text.CommentMention(account_id="557058:luis", name="Luis")


def mention_node(mention: comment_text.CommentMention) -> dict:
    return {"type": "mention", "attrs": {"id": mention.account_id, "text": f"@{mention.name}"}}


def test_comment_mention_is_frozen_and_holds_account_id_and_name():
    with pytest.raises(AttributeError):
        ana().name = "Otra"  # type: ignore[misc]

    assert (ana().account_id, ana().name) == ("acc-ana", "Ana")


def test_comment_adf_without_mentions_equals_the_plain_text_adf():
    assert comment_text.comment_adf("hola", ()) == comment_text.plain_text_adf("hola")
    assert comment_text.comment_adf("a\n\nb", ()) == comment_text.plain_text_adf("a\n\nb")


def test_comment_adf_puts_the_mentions_at_the_start_of_the_first_paragraph():
    adf = comment_text.comment_adf("hola\nchao", (ana(), luis()))

    assert adf == {
        "type": "doc",
        "version": 1,
        "content": [
            {
                "type": "paragraph",
                "content": [
                    mention_node(ana()),
                    {"type": "text", "text": " "},
                    mention_node(luis()),
                    {"type": "text", "text": " "},
                    {"type": "text", "text": "hola"},
                ],
            },
            {"type": "paragraph", "content": [{"type": "text", "text": "chao"}]},
        ],
    }


def test_comment_adf_with_an_empty_first_line_keeps_only_the_mentions_in_the_first_paragraph():
    adf = comment_text.comment_adf("\nchao", (ana(),))

    assert adf["content"][0]["content"] == [mention_node(ana()), {"type": "text", "text": " "}]
    assert adf["content"][1] == {"type": "paragraph", "content": [{"type": "text", "text": "chao"}]}


def test_comment_adf_never_adds_marks_and_keeps_markup_literal():
    adf = comment_text.comment_adf("*negrita* [a](b)", (ana(),))

    nodes = [node for paragraph in adf["content"] for node in paragraph["content"]]
    assert all("marks" not in node for node in nodes)
    assert nodes[-1] == {"type": "text", "text": "*negrita* [a](b)"}


def test_comment_adf_does_not_change_the_given_mentions_order():
    adf = comment_text.comment_adf("x", (luis(), ana()))

    ids = [n["attrs"]["id"] for n in adf["content"][0]["content"] if n["type"] == "mention"]
    assert ids == ["557058:luis", "acc-ana"]


@pytest.mark.parametrize("attrs", ["x", None, 5, ["text"]])
def test_adf_text_of_a_node_whose_attrs_are_not_an_object_is_nothing(attrs):
    adf = doc(para(text_node("a"), {"type": "mention", "attrs": attrs}, text_node("b")))

    assert comment_text.adf_plain_text(adf) == "ab"
