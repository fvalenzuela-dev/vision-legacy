import re
from pathlib import Path

import pytest

from radar_equipo.web import routes_settings

STATIC_DIR = Path(routes_settings.__file__).parent / "static"
COMPONENTS_CSS = STATIC_DIR / "components.css"
PICO_CSS = STATIC_DIR / "pico.min.css"
COMMENT_PATTERN = re.compile(r"/\*.*?\*/", re.DOTALL)
MEDIA_PATTERN = re.compile(r"@media\s*([^{]+)\{((?:[^{}]*\{[^{}]*\})*)[^{}]*\}")
RULE_PATTERN = re.compile(r"([^{}]+)\{([^{}]*)\}")
PICO_FONT_MEDIA_PATTERN = re.compile(
    r"@media\s*\(min-width:(\d+)px\)\s*\{[^{}]*\{[^{}]*--pico-font-size"
)
FIXED_FONT_SIZE = "--pico-font-size: 93.75%"
LABEL_FONT_SIZE = "font-size: .8667rem"
OPTION_FONT_SIZE = "font-size: .9333rem"
CONTROL_FONT_SIZE = "font-size: 1rem"
PIXEL_FONT_SIZE_PATTERN = re.compile(r"font-size:\s*[\d.]+px")
REM_FONT_SIZE_PATTERN = re.compile(r"font-size:\s*([\d.]+)rem")
COMMON_HEIGHT = "2.4rem"
HEIGHT_SELECTORS = {
    ".c-segmented__option",
    ".c-button-group > button",
    ".c-field select",
}


def strip_spaces(text: str) -> str:
    """Collapse every whitespace run into one space."""
    return re.sub(r"\s+", " ", text).strip()


def parse_rules(css: str) -> list[tuple[str, str]]:
    """Return (selector, body) pairs with whitespace normalised."""
    return [
        (strip_spaces(selector), strip_spaces(body)) for selector, body in RULE_PATTERN.findall(css)
    ]


def read_css() -> str:
    """Return components.css without comments."""
    return COMMENT_PATTERN.sub("", COMPONENTS_CSS.read_text())


def top_level_rules() -> list[tuple[str, str]]:
    """Return the rules that sit outside any @media block."""
    return parse_rules(MEDIA_PATTERN.sub("", read_css()))


def media_rules(query: str) -> list[tuple[str, str]]:
    """Return the rules of every @media block with the given query."""
    rules: list[tuple[str, str]] = []
    for media_query, body in MEDIA_PATTERN.findall(read_css()):
        if strip_spaces(media_query).replace(" ", "") == query.replace(" ", ""):
            rules.extend(parse_rules(body))
    return rules


def declarations(rules: list[tuple[str, str]], selector: str) -> str:
    """Join the bodies of every rule whose selector list contains `selector`."""
    bodies = []
    for selectors, body in rules:
        parts = {strip_spaces(part) for part in selectors.split(",")}
        if selector in parts:
            bodies.append(body)
    return " ".join(bodies)


def pico_font_breakpoints() -> list[str]:
    """Return the widths at which Pico rescales --pico-font-size."""
    return PICO_FONT_MEDIA_PATTERN.findall(PICO_CSS.read_text())


def test_pico_scales_the_font_at_five_breakpoints():
    assert pico_font_breakpoints() == ["576", "768", "1024", "1280", "1536"]


def test_root_pins_the_font_size_to_93_75_percent():
    body = declarations(top_level_rules(), ":root")

    assert FIXED_FONT_SIZE in body


@pytest.mark.parametrize("width", ["576", "768", "1024", "1280", "1536"])
def test_every_pico_breakpoint_pins_the_font_size_again(width):
    rules = media_rules(f"(min-width:{width}px)")

    body = declarations(rules, ":root")

    assert FIXED_FONT_SIZE in body


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("--pico-spacing", ".75rem"),
        ("--pico-form-element-spacing-vertical", ".4rem"),
        ("--pico-form-element-spacing-horizontal", ".65rem"),
        ("--pico-typography-spacing-vertical", ".75rem"),
    ],
)
def test_root_sets_the_compact_spacing(variable, value):
    body = declarations(top_level_rules(), ":root")

    assert f"{variable}: {value}" in body


def test_html_does_not_override_the_user_font_size():
    assert "font-size" not in declarations(top_level_rules(), "html")


def test_no_font_size_is_fixed_in_pixels():
    assert not PIXEL_FONT_SIZE_PATTERN.findall(read_css())


def heading_size(tag: str) -> float:
    """Return the rem font size components.css gives to a heading tag."""
    match = REM_FONT_SIZE_PATTERN.search(declarations(top_level_rules(), tag))
    assert match, f"{tag} has no rem font-size"
    return float(match.group(1))


def test_headings_keep_a_descending_hierarchy():
    assert heading_size("h1") > heading_size("h2") > heading_size("h3")


def test_labels_and_legends_are_small_semibold_and_never_wrap():
    rules = top_level_rules()

    for selector in (".c-field", ".c-segmented legend"):
        body = declarations(rules, selector)
        assert LABEL_FONT_SIZE in body
        assert "font-weight: 600" in body
        assert "white-space: nowrap" in body


def test_controls_use_regular_text_at_the_root_size():
    body = declarations(top_level_rules(), ".c-field input")

    assert CONTROL_FONT_SIZE in body
    assert "font-weight: 400" in body


def test_narrow_field_fits_the_duration_label():
    body = declarations(top_level_rules(), ".c-field--narrow")

    assert "width: 7rem" in body


def test_inline_row_wraps_so_the_shortcuts_drop_a_line_only_when_they_do_not_fit():
    body = declarations(top_level_rules(), ".c-row--inline")

    assert "flex-wrap: wrap" in body
    assert "flex-wrap: nowrap" not in body
    assert "gap: .75rem" in body


def test_shortcut_group_never_breaks_internally():
    assert "flex-wrap: nowrap" in declarations(top_level_rules(), ".c-button-group")


def test_split_row_aligns_items_to_the_end():
    body = declarations(top_level_rules(), ".c-row--split")

    assert "align-items: end" in body


@pytest.mark.parametrize("selector", sorted(HEIGHT_SELECTORS))
def test_controls_share_one_height(selector):
    rules = top_level_rules()

    body = next(
        (
            body
            for selectors, body in rules
            if selector in {strip_spaces(part) for part in selectors.split(",")}
            and f"height: {COMMON_HEIGHT}" in body
        ),
        None,
    )

    assert body is not None, f"{selector} has no {COMMON_HEIGHT} height rule"
    assert "box-sizing: border-box" in body


def test_chip_grows_instead_of_clipping_a_long_name():
    body = declarations(top_level_rules(), ".c-chip")

    assert f"min-height: {COMMON_HEIGHT}" in body
    assert not re.search(r"(?<!min-)height:", body)


def test_text_inputs_share_the_common_height_but_not_checkbox_or_radio():
    selectors = " ".join(
        selectors for selectors, body in top_level_rules() if f"height: {COMMON_HEIGHT}" in body
    )

    assert ":not([type=checkbox])" in selectors
    assert ":not([type=radio])" in selectors


def test_segmented_options_hug_their_content_and_wrap_on_mobile():
    rules = top_level_rules()

    assert "width: max-content" in declarations(rules, ".c-segmented__options")
    assert "flex: 0 0 auto" in declarations(rules, ".c-segmented__option")
    mobile = declarations(media_rules("(max-width: 576px)"), ".c-segmented__options")
    assert "flex-wrap: wrap" in mobile


def test_action_buttons_keep_the_width_of_their_text():
    body = declarations(top_level_rules(), ".c-actions > button")

    assert "width: auto" in body


def test_filter_button_inside_noscript_gets_the_same_width_rule():
    body = declarations(top_level_rules(), ".c-actions > noscript > button")

    assert "width: auto" in body


def test_chips_fill_their_grid_cell_beating_the_pico_label_width():
    rules = top_level_rules()

    assert "width: 100%" in declarations(rules, "label.c-chip")
    body = declarations(rules, ".c-chip")
    assert "display: flex" in body
    assert "align-items: center" in body


def test_segmented_options_and_shortcut_buttons_use_the_smaller_text():
    rules = top_level_rules()

    assert OPTION_FONT_SIZE in declarations(rules, ".c-segmented__option")
    assert OPTION_FONT_SIZE in declarations(rules, ".c-button-group > button")
    assert OPTION_FONT_SIZE in declarations(rules, ".c-chip")


@pytest.mark.parametrize("selector", [".c-field", ".c-segmented legend", ".c-chips legend"])
def test_labels_and_legends_may_wrap_on_mobile(selector):
    body = declarations(media_rules("(max-width: 576px)"), selector)

    assert "white-space: normal" in body


def test_nowrap_class_keeps_table_cells_on_one_line():
    body = declarations(top_level_rules(), ".c-nowrap")

    assert "white-space: nowrap" in body


def test_row_actions_sit_side_by_side_with_small_buttons_of_their_text_width():
    rules = top_level_rules()

    container = declarations(rules, ".c-row-actions")
    buttons = declarations(rules, ".c-row-actions button")

    assert "display: flex" in container
    assert "align-items: center" in container
    assert "gap:" in container
    assert "flex-wrap: nowrap" in container
    assert "width: auto" in buttons
    assert "margin: 0" in buttons


def test_toolbar_row_puts_the_actions_at_the_bottom_of_the_same_line_and_stacks_on_mobile():
    rules = top_level_rules()

    row = declarations(rules, ".c-row--toolbar")
    actions = declarations(rules, ".c-row--toolbar > .c-actions")
    mobile = declarations(media_rules("(max-width: 576px)"), ".c-row--toolbar")

    assert "display: flex" in row
    assert "align-items: flex-end" in row
    assert "flex: 0 0 auto" in actions
    assert "flex-direction: column" in mobile


def test_toolbar_fields_do_not_grow_in_height_when_the_row_stacks_on_mobile():
    mobile = declarations(media_rules("(max-width: 576px)"), ".c-row--toolbar > .c-field")

    assert "flex: 0 0 auto" in mobile


def test_toolbar_form_keeps_a_gap_below_so_the_export_link_does_not_stick_to_the_filters():
    body = declarations(top_level_rules(), ".c-form--toolbar")

    assert "margin-bottom: var(--pico-spacing)" in body


@pytest.mark.parametrize(
    "selector", [".c-segmented__option:has(:focus-visible)", ".c-chip:has(:focus-visible)"]
)
def test_option_focus_ring_uses_the_solid_primary_color(selector):
    body = declarations(top_level_rules(), selector)

    assert "outline: 2px solid var(--pico-primary)" in body
    assert "--pico-primary-focus" not in body


def test_status_bar_rule_is_gone_from_the_css():
    assert ".c-status-bar" not in read_css()


def test_tabs_legend_is_a_small_muted_label_on_its_own_row():
    body = declarations(top_level_rules(), ".c-tabs legend")

    assert "font-size: .8rem" in body
    assert "text-transform: uppercase" in body
    assert "letter-spacing:" in body
    assert "font-weight: 600" in body
    assert "color: var(--pico-muted-color)" in body
    assert "flex-basis: 100%" in body
    assert "margin-bottom:" in body


def test_tabs_tab_has_a_bottom_line_and_rounded_top_corners():
    body = declarations(top_level_rules(), ".c-tabs__tab")

    assert "border-bottom: 1px solid var(--pico-muted-border-color)" in body
    assert "border-radius: var(--pico-border-radius) var(--pico-border-radius) 0 0" in body


def test_tabs_bar_line_fills_the_rest_of_the_row():
    body = declarations(top_level_rules(), ".c-tabs::after")

    assert 'content: ""' in body
    assert "flex: 1 1 0" in body
    assert "border-bottom: 1px solid var(--pico-muted-border-color)" in body


def test_tabs_panel_leaves_room_above_the_table():
    body = declarations(top_level_rules(), ".c-tabs__panel")

    assert "padding-top: calc(var(--pico-spacing) * 1.25)" in body


def test_tabs_fieldset_keeps_a_gap_below():
    body = declarations(top_level_rules(), ".c-tabs")

    assert "margin: 0 0 var(--pico-spacing)" in body
