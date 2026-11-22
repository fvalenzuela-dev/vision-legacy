import re
from pathlib import Path

from radar_equipo.web import routes_settings

STATIC_DIR = Path(routes_settings.__file__).parent / "static"
COMPONENTS_CSS = STATIC_DIR / "components.css"
COMMENT_PATTERN = re.compile(r"/\*.*?\*/", re.DOTALL)
MEDIA_PATTERN = re.compile(r"@media\s*([^{]+)\{((?:[^{}]*\{[^{}]*\})*)[^{}]*\}")
RULE_PATTERN = re.compile(r"([^{}]+)\{([^{}]*)\}")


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
