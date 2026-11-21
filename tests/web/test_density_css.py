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
FIXED_FONT_SIZE = "--pico-font-size: 100%"
COMMON_HEIGHT = "2.4rem"
HEIGHT_SELECTORS = {
    ".c-segmented__option",
    ".c-chip",
    ".c-button-group > button",
    ".c-field select",
}


def strip_spaces(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def parse_rules(css: str) -> list[tuple[str, str]]:
    """Return (selector, body) pairs with whitespace normalised."""
    return [
        (strip_spaces(selector), strip_spaces(body)) for selector, body in RULE_PATTERN.findall(css)
    ]


def read_css() -> str:
    return COMMENT_PATTERN.sub("", COMPONENTS_CSS.read_text())


def top_level_rules() -> list[tuple[str, str]]:
    return parse_rules(MEDIA_PATTERN.sub("", read_css()))


def media_rules(query: str) -> list[tuple[str, str]]:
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
    return PICO_FONT_MEDIA_PATTERN.findall(PICO_CSS.read_text())


def test_pico_scales_the_font_at_five_breakpoints():
    assert pico_font_breakpoints() == ["576", "768", "1024", "1280", "1536"]


def test_root_pins_the_font_size_to_100_percent():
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


def test_h1_is_smaller():
    assert "font-size: 1.6rem" in declarations(top_level_rules(), "h1")


def test_labels_and_legends_are_small_semibold_and_never_wrap():
    rules = top_level_rules()

    for selector in (".c-field", ".c-segmented legend"):
        body = declarations(rules, selector)
        assert "font-size: 13px" in body
        assert "font-weight: 600" in body
        assert "white-space: nowrap" in body


def test_controls_use_15px_regular_text():
    body = declarations(top_level_rules(), ".c-field input")

    assert "font-size: 15px" in body
    assert "font-weight: 400" in body


def test_narrow_field_fits_the_duration_label():
    body = declarations(top_level_rules(), ".c-field--narrow")

    assert "width: 7rem" in body


def test_inline_row_does_not_wrap_on_desktop():
    body = declarations(top_level_rules(), ".c-row--inline")

    assert "flex-wrap: nowrap" in body
    assert "gap: .75rem" in body


def test_inline_row_wraps_on_mobile():
    body = declarations(media_rules("(max-width: 576px)"), ".c-row--inline")

    assert "flex-wrap: wrap" in body


def test_split_row_aligns_items_to_the_end():
    body = declarations(top_level_rules(), ".c-row--split")

    assert "align-items: end" in body


@pytest.mark.parametrize("selector", sorted(HEIGHT_SELECTORS))
def test_controls_share_one_height(selector):
    rules = top_level_rules()

    body = next(
        body
        for selectors, body in rules
        if selector in {strip_spaces(part) for part in selectors.split(",")}
        and f"height: {COMMON_HEIGHT}" in body
    )

    assert "box-sizing: border-box" in body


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


def test_chips_stretch_to_their_grid_cell():
    body = declarations(top_level_rules(), ".c-chip")

    assert "justify-self: stretch" in body
    assert "align-items: center" in body
