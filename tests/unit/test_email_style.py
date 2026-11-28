"""Tests of the inline styles of the e-mail summary."""

import re

import pytest

from contrast import contrast_ratio
from email_styles import discover_styles
from radar_equipo.web import email_style, stats_jira_view

HEX_PATTERN = re.compile(r"#[0-9a-fA-F]{3,8}\b")
COLOR_PATTERN = re.compile(r"(?<![-\w])color: (#[0-9a-f]{6})")
BACKGROUND_PATTERN = re.compile(r"background-color: (#[0-9a-f]{6})")
FORBIDDEN_FRAGMENTS = ("var(", "rem", "opacity", '"', "'", "<", ">")
NORMAL_TEXT_MIN = 4.5
LARGE_TEXT_MIN = 3.0
WEAK_GRAY = "#888888"
WHITE = "#ffffff"


def all_styles() -> list[str]:
    """Return the text of every discovered style."""
    return [style for _, style in discover_styles()]


def test_palette_has_the_colors_of_the_reference():
    palette = email_style.PALETTE

    assert palette.get("primary") == "#0b5394"
    assert palette.get("primary-soft") == "#e8f0fa"
    assert palette.get("success") == "#38761d"
    assert palette.get("warning") == "#b45f06"
    assert palette.get("danger") == "#cc0000"
    assert palette.get("accent") == "#674ea7"
    assert palette.get("neutral") == "#888888"
    assert palette.get("surface-alt") == "#f7f9fc"
    assert palette.get("muted") == "#666666"
    assert palette.get("warning-strong") == "#9c5205"


@pytest.mark.parametrize(
    ("tone", "soft", "border", "text"),
    [
        ("development", "#fff2cc", "#f1c232", "#7f6000"),
        ("qa", "#d9ead3", "#93c47d", "#274e13"),
        ("blocked", "#f4cccc", "#e06666", "#990000"),
    ],
)
def test_palette_has_the_trio_of_each_card_tone(tone, soft, border, text):
    palette = email_style.PALETTE

    assert palette.get(f"{tone}-soft") == soft
    assert palette.get(f"{tone}-border") == border
    assert palette.get(f"{tone}-text") == text


def test_contrast_pairs_are_not_empty():
    assert email_style.CONTRAST_PAIRS


def test_every_contrast_pair_meets_its_minimum():
    for foreground, background, minimum in email_style.CONTRAST_PAIRS:
        assert contrast_ratio(foreground, background) >= minimum, (foreground, background)


def test_contrast_pairs_only_use_palette_colors():
    palette_values = set(email_style.PALETTE.values())

    for foreground, background, _ in email_style.CONTRAST_PAIRS:
        assert foreground in palette_values
        assert background in palette_values


def test_contrast_pair_minimums_are_the_two_thresholds():
    assert email_style.NORMAL_TEXT_MIN_CONTRAST == NORMAL_TEXT_MIN
    assert email_style.LARGE_TEXT_MIN_CONTRAST == LARGE_TEXT_MIN
    allowed = {NORMAL_TEXT_MIN, LARGE_TEXT_MIN}
    for _, _, minimum in email_style.CONTRAST_PAIRS:
        assert minimum in allowed


def test_large_figure_pairs_come_from_the_card_tones():
    expected = {
        (colors["value"], colors["background"], LARGE_TEXT_MIN)
        for colors in email_style.CARD_TONES.values()
    }

    assert set(email_style.LARGE_FIGURE_PAIRS) == expected


def test_only_the_large_figure_pairs_use_the_relaxed_minimum():
    relaxed = [pair for pair in email_style.CONTRAST_PAIRS if pair[2] == LARGE_TEXT_MIN]

    assert relaxed
    assert set(relaxed) == set(email_style.LARGE_FIGURE_PAIRS)


def test_every_text_color_of_a_style_is_covered_by_a_contrast_pair():
    covered = {foreground for foreground, _, _ in email_style.CONTRAST_PAIRS}

    for name, style in discover_styles():
        for color in COLOR_PATTERN.findall(style):
            assert color in covered, (name, color)


def test_a_weak_gray_pair_is_detected_by_the_threshold():
    assert contrast_ratio(WEAK_GRAY, WHITE) < NORMAL_TEXT_MIN


def test_every_style_with_color_and_background_meets_normal_contrast():
    checked = 0
    for name, style in discover_styles():
        color = COLOR_PATTERN.search(style)
        background = BACKGROUND_PATTERN.search(style)
        if color and background:
            checked += 1
            assert contrast_ratio(color.group(1), background.group(1)) >= NORMAL_TEXT_MIN, name

    assert checked


def test_every_hex_in_a_style_is_a_palette_value():
    palette_values = set(email_style.PALETTE.values())

    for style in all_styles():
        for found in HEX_PATTERN.findall(style):
            assert found in palette_values, (style, found)


def test_discovery_includes_the_known_styles():
    names = {name for name, _ in discover_styles()}

    assert {"BODY", "TH", "TD", "FONT_FAMILY"} <= names
    assert {f"ALERT_STYLES[{kind}]" for kind in email_style.ALERT_STYLES} <= names


def test_discovery_leaves_out_the_alert_colors_map():
    names = {name for name, _ in discover_styles()}

    assert not any(name.lstrip("_").startswith("ALERT_COLORS") for name in names)


@pytest.mark.parametrize("alias", ["_NORMAL", "_LARGE"])
def test_the_module_has_no_threshold_aliases(alias):
    assert not hasattr(email_style, alias)


def test_styles_are_safe_inside_a_style_attribute():
    for name, style in discover_styles():
        for fragment in FORBIDDEN_FRAGMENTS:
            assert fragment not in style, (name, fragment)


def test_font_family_is_unquoted_and_used_by_body():
    assert email_style.FONT_FAMILY == "Segoe UI, Arial, sans-serif"
    assert email_style.FONT_FAMILY in email_style.BODY


def test_alert_styles_cover_exactly_the_alert_kinds():
    kinds = {stats_jira_view.ALERT_DANGER, stats_jira_view.ALERT_WARNING}

    assert set(email_style.ALERT_STYLES) == kinds


@pytest.mark.parametrize(
    ("kind", "border"),
    [(stats_jira_view.ALERT_DANGER, "#cc0000"), (stats_jira_view.ALERT_WARNING, "#b45f06")],
)
def test_alert_styles_use_the_notice_look_with_the_border_of_their_kind(kind, border):
    style = email_style.ALERT_STYLES[kind]

    assert "background-color: #f7f9fc" in style
    assert "color: #333333" in style
    assert f"border-left: 4px solid {border}" in style


def test_th_uses_the_muted_text_color():
    assert f"color: {email_style.PALETTE['muted']}" in email_style.TH
    assert "color: #666666" in email_style.TH


def test_td_has_a_bottom_border_of_the_row_border_color():
    assert "border-bottom: 1px solid #eeeeee" in email_style.TD
    assert email_style.PALETTE.get("row-border") == "#eeeeee"


def font_size(style: str) -> int:
    """Return the ``font-size`` of a style in px."""
    match = re.search(r"font-size: (\d+)px", style)
    assert match, style
    return int(match.group(1))


def test_section_heading_is_smaller_than_the_title_heading():
    assert font_size(email_style.SECTION_HEADING) < font_size(email_style.TITLE)


def style_value(style: str, prop: str) -> str:
    """Return the value of a CSS property of a style, or fail if it is missing."""
    match = re.search(rf"(?<![-\w]){re.escape(prop)}: ([^;]+);", style)
    assert match, (prop, style)
    return match.group(1)


def test_header_cell_is_white_on_the_primary_blue():
    assert (
        style_value(email_style.HEADER_CELL, "background-color") == email_style.PALETTE["primary"]
    )
    assert style_value(email_style.HEADER_CELL, "color") == email_style.PALETTE["on-primary"]
    assert contrast_ratio(email_style.PALETTE["on-primary"], email_style.PALETTE["primary"]) >= (
        NORMAL_TEXT_MIN
    )


def test_header_texts_are_readable_on_the_primary_blue():
    primary = email_style.PALETTE["primary"]

    for style in (email_style.BRAND, email_style.TITLE, email_style.SUBTITLE):
        assert contrast_ratio(style_value(style, "color"), primary) >= NORMAL_TEXT_MIN, style
    assert style_value(email_style.SUBTITLE, "color") == email_style.PALETTE["on-primary"]
    stale_pair = (email_style.PALETTE["primary-soft"], primary, NORMAL_TEXT_MIN)
    assert stale_pair not in email_style.CONTRAST_PAIRS


def test_section_heading_follows_the_design_decisions():
    heading = email_style.SECTION_HEADING

    assert style_value(heading, "font-size") == "16px"
    assert style_value(heading, "font-weight") == "700"
    assert style_value(heading, "color") == email_style.PALETTE["primary"]
    assert style_value(heading, "margin") == "0"
    assert style_value(heading, "padding") == "22px 0 8px 0"


def test_section_heading_does_not_repeat_the_side_padding_of_the_block_cell():
    side = style_value(email_style.BLOCK_CELL, "padding").split()[1]

    assert side != "0"
    assert style_value(email_style.SECTION_HEADING, "padding").split()[1] == "0"


def test_section_heading_has_the_soft_blue_underline():
    assert "border-bottom: 2px solid #e8f0fa" in email_style.SECTION_HEADING


def test_container_is_a_640_px_card_with_the_frame_border():
    assert style_value(email_style.CONTAINER, "width") == "640px"
    assert email_style.PALETTE["frame"] in style_value(email_style.CONTAINER, "border")
    assert style_value(email_style.CONTAINER, "background-color") == email_style.PALETTE["surface"]


def test_block_cell_pads_the_content_of_each_row():
    assert style_value(email_style.BLOCK_CELL, "padding") == "0 24px 8px 24px"
    assert style_value(email_style.BLOCK_CELL, "font-family") == email_style.FONT_FAMILY


def test_the_old_heading_constant_is_replaced_by_title():
    assert not hasattr(email_style, "HEADING")
    assert hasattr(email_style, "TITLE")


CARD_TONE_KEYS = {"background", "border", "value", "label", "note"}
PLAIN_TONES = ("primary", "success", "neutral", "warning", "danger", "accent")
ALL_TONES = (*PLAIN_TONES, "development", "qa", "blocked")
PLAIN_CARD_BACKGROUND = "#e8f0fa"
CARD_FIGURE_SIZE = "30px"
CARD_HEIGHT = "118px"
CARD_STYLE_DICTS = (
    "CARD_BOX_STYLES",
    "CARD_VALUE_STYLES",
    "CARD_LABEL_STYLES",
    "CARD_NOTE_STYLES",
)


def test_card_tones_have_one_entry_per_card_tone():
    assert set(email_style.CARD_TONES) == set(stats_jira_view.CardTone)
    for tone, colors in email_style.CARD_TONES.items():
        assert set(colors) == CARD_TONE_KEYS, tone


@pytest.mark.parametrize("tone", ALL_TONES)
def test_each_card_tone_meets_the_contrast_of_its_texts(tone):
    colors = email_style.CARD_TONES[tone]
    background = colors["background"]

    assert contrast_ratio(colors["value"], background) >= LARGE_TEXT_MIN
    assert contrast_ratio(colors["label"], background) >= NORMAL_TEXT_MIN
    assert contrast_ratio(colors["note"], background) >= NORMAL_TEXT_MIN


@pytest.mark.parametrize("name", CARD_STYLE_DICTS)
def test_card_style_dicts_have_one_style_per_card_tone(name):
    styles = getattr(email_style, name)

    assert set(styles) == set(stats_jira_view.CardTone)


@pytest.mark.parametrize(
    ("tone", "soft", "border"),
    [
        ("development", "#fff2cc", "#f1c232"),
        ("qa", "#d9ead3", "#93c47d"),
        ("blocked", "#f4cccc", "#e06666"),
    ],
)
def test_colored_card_boxes_use_their_own_background_and_border(tone, soft, border):
    box = email_style.CARD_BOX_STYLES[tone]

    assert style_value(box, "background-color") == soft
    assert f"1px solid {border}" in style_value(box, "border")
    assert style_value(box, "border-radius") == "8px"


@pytest.mark.parametrize("tone", PLAIN_TONES)
def test_plain_card_boxes_use_the_soft_blue_background(tone):
    box = email_style.CARD_BOX_STYLES[tone]

    assert style_value(box, "background-color") == PLAIN_CARD_BACKGROUND


@pytest.mark.parametrize("tone", ALL_TONES)
def test_card_values_are_30_px_bold_in_the_color_of_the_tone(tone):
    value = email_style.CARD_VALUE_STYLES[tone]

    assert style_value(value, "font-size") == CARD_FIGURE_SIZE
    assert style_value(value, "font-weight") == "700"
    assert style_value(value, "color") == email_style.CARD_TONES[tone]["value"]


@pytest.mark.parametrize("tone", ALL_TONES)
def test_card_label_and_note_use_the_colors_of_the_tone(tone):
    label = email_style.CARD_LABEL_STYLES[tone]
    note = email_style.CARD_NOTE_STYLES[tone]

    assert style_value(label, "color") == email_style.CARD_TONES[tone]["label"]
    assert style_value(note, "color") == email_style.CARD_TONES[tone]["note"]
    assert style_value(label, "font-size") == "12px"
    assert style_value(note, "font-size") == "10px"


def test_plain_tones_change_only_the_figure_color():
    labels = {email_style.CARD_TONES[tone]["label"] for tone in PLAIN_TONES}
    values = {email_style.CARD_TONES[tone]["value"] for tone in PLAIN_TONES}

    assert len(labels) == 1
    assert len(values) == len(PLAIN_TONES)


def test_card_row_has_equal_fixed_columns():
    assert style_value(email_style.CARD_ROW, "table-layout") == "fixed"
    assert style_value(email_style.CARD_ROW, "width") == "100%"


def test_card_cell_and_inner_follow_the_card_layout():
    assert style_value(email_style.CARD_CELL, "padding") == "5px"
    assert style_value(email_style.CARD_CELL, "vertical-align") == "top"
    assert style_value(email_style.CARD_INNER, "height") == CARD_HEIGHT
    assert style_value(email_style.CARD_INNER, "text-align") == "center"


def test_total_row_figures_are_bold_in_the_text_color_like_the_other_cells():
    style = email_style.TD_TOTAL_ROW

    assert style_value(style, "font-weight") == "700"
    assert style_value(style, "color") == email_style.PALETTE["text"]
    assert style_value(style, "font-size") == "13px"
    assert style_value(style, "border-bottom") == email_style.TD.split("border-bottom: ")[1][:-1]


def test_bar_cell_only_sets_the_width_of_the_cell_that_holds_the_bar():
    assert style_value(email_style.BAR_CELL, "width") == "100%"
    assert email_style.BAR_CELL != email_style.BAR_TABLE
    assert "border-collapse" not in email_style.BAR_CELL


NOTICE_TONES = ("danger", "accent", "warning")
NOTICE_BORDERS = {"danger": "#cc0000", "accent": "#674ea7", "warning": "#b45f06"}
NOTICE_TEXT_COLORS = {"danger": "#cc0000", "accent": "#674ea7", "warning": "#9c5205"}
NOTICE_BACKGROUND = "#f7f9fc"
NOTICE_STYLE_DICTS = ("NOTICE_STYLES", "NOTICE_HEADING_STYLES", "NOTICE_TOTAL_STYLES")


@pytest.mark.parametrize("name", NOTICE_STYLE_DICTS)
def test_notice_style_dicts_have_one_style_per_record_tone(name):
    assert set(getattr(email_style, name)) == set(NOTICE_TONES)


@pytest.mark.parametrize("tone", NOTICE_TONES)
def test_a_notice_has_the_light_background_and_a_left_border_of_its_tone(tone):
    style = email_style.NOTICE_STYLES[tone]

    assert style_value(style, "background-color") == NOTICE_BACKGROUND
    assert style_value(style, "border-left") == f"4px solid {NOTICE_BORDERS[tone]}"
    assert style_value(style, "color") == email_style.PALETTE["text"]


@pytest.mark.parametrize("tone", NOTICE_TONES)
def test_notice_headings_and_figures_use_the_text_color_of_the_tone(tone):
    heading = email_style.NOTICE_HEADING_STYLES[tone]
    total = email_style.NOTICE_TOTAL_STYLES[tone]

    assert style_value(heading, "color") == NOTICE_TEXT_COLORS[tone]
    assert style_value(total, "color") == NOTICE_TEXT_COLORS[tone]
    assert style_value(total, "font-size") == "20px"
    assert style_value(total, "font-weight") == "700"


def test_a_notice_heading_is_14px_bold():
    heading = email_style.NOTICE_HEADING_STYLES["accent"]

    assert style_value(heading, "font-size") == "14px"
    assert style_value(heading, "font-weight") == "700"


@pytest.mark.parametrize("tone", NOTICE_TONES)
def test_a_notice_cell_has_13px_text_padding_and_no_margin(tone):
    style = email_style.NOTICE_STYLES[tone]

    assert style_value(style, "font-size") == "13px"
    assert style_value(style, "padding") == "10px 14px"
    assert "margin" not in style


def test_the_warning_notice_text_uses_the_darker_amber():
    heading = email_style.NOTICE_HEADING_STYLES["warning"]

    assert style_value(heading, "color") == email_style.PALETTE["warning-strong"]
    assert style_value(heading, "color") != NOTICE_BORDERS["warning"]


@pytest.mark.parametrize("tone", NOTICE_TONES)
def test_every_notice_text_is_readable_on_the_notice_background(tone):
    background = email_style.PALETTE["surface-alt"]
    heading = style_value(email_style.NOTICE_HEADING_STYLES[tone], "color")

    assert contrast_ratio(heading, background) >= NORMAL_TEXT_MIN
    assert (heading, background, NORMAL_TEXT_MIN) in email_style.CONTRAST_PAIRS


def test_the_text_color_has_a_contrast_pair_on_the_notice_background():
    pair = (email_style.PALETTE["text"], email_style.PALETTE["surface-alt"], NORMAL_TEXT_MIN)

    assert pair in email_style.CONTRAST_PAIRS


def test_the_notice_table_is_a_full_width_white_table():
    style = email_style.NOTICE_TABLE

    assert style_value(style, "width") == "100%"
    assert style_value(style, "border-collapse") == "collapse"
    assert style_value(style, "background-color") == email_style.PALETTE["surface"]


def test_the_plain_card_figure_constant_is_gone():
    assert not hasattr(email_style, "CARD_VALUE")


def test_ai_bar_is_the_bar_in_the_success_green():
    for prop in ("height", "font-size", "line-height", "border-radius"):
        assert style_value(email_style.BAR_AI, prop) == style_value(email_style.BAR, prop)
    assert style_value(email_style.BAR_AI, "background-color") == email_style.PALETTE["success"]
    assert style_value(email_style.BAR, "background-color") == email_style.PALETTE["primary"]


def test_bar_keeps_its_exact_style():
    assert email_style.BAR == (
        "height: 16px; font-size: 0; line-height: 16px; "
        f"background-color: {email_style.PALETTE['primary']}; border-radius: 3px;"
    )


def test_agent_bar_figure_is_the_bar_figure_in_the_success_green():
    for prop in ("padding-left", "font-size", "font-weight", "white-space"):
        assert style_value(email_style.BAR_AI_VALUE, prop) == style_value(
            email_style.BAR_VALUE, prop
        )
    assert style_value(email_style.BAR_AI_VALUE, "color") == email_style.PALETTE["success"]
    assert style_value(email_style.BAR_VALUE, "color") == email_style.PALETTE["primary"]
    assert email_style.BAR_AI_VALUE == email_style.BAR_VALUE.replace(
        email_style.PALETTE["primary"], email_style.PALETTE["success"]
    )


def test_agent_bar_figure_success_green_has_a_contrast_pair():
    pairs = {(text, background) for text, background, _ in email_style.CONTRAST_PAIRS}

    assert (email_style.PALETTE["success"], email_style.PALETTE["surface"]) in pairs


def test_key_link_is_a_primary_link_with_its_contrast_pair():
    assert ("KEY_LINK", email_style.KEY_LINK) in discover_styles()
    assert style_value(email_style.KEY_LINK, "color") == email_style.PALETTE["primary"]
    pair = (email_style.PALETTE["primary"], email_style.PALETTE["surface"], NORMAL_TEXT_MIN)
    assert pair in email_style.CONTRAST_PAIRS
