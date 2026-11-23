"""Tests of the inline styles of the e-mail summary."""

import re
from pathlib import Path

from radar_equipo.web import email_style, stats_jira_view

APP_CSS = Path(__file__).resolve().parents[2] / "src/radar_equipo/web/styles/app.css"
LIGHT_BLOCK_START = ":root:not([data-theme=dark]),\n[data-theme=light] {"
TOKEN_PATTERN = re.compile(r"--c-([a-z-]+): (#[0-9a-f]{6});")
HEX_PATTERN = re.compile(r"#[0-9a-fA-F]{3,8}\b")
FORBIDDEN_FRAGMENTS = ("var(", "rem", '"', "<", ">")
STYLE_NAMES = (
    "BODY",
    "HEADING",
    "SECTION_HEADING",
    "TABLE",
    "TH",
    "TD",
    "CARD_LABEL",
    "CARD_VALUE",
    "NOTE",
)


def light_tokens() -> dict[str, str]:
    """Read the hex tokens of the light palette block of ``styles/app.css``."""
    css = APP_CSS.read_text(encoding="utf-8")
    start = css.index(LIGHT_BLOCK_START)
    block = css[start : css.index("}", start)]
    return dict(TOKEN_PATTERN.findall(block))


def all_styles() -> list[str]:
    """Return every style text of the module: the constants and the alert styles."""
    singles = [getattr(email_style, name) for name in STYLE_NAMES]
    return [*singles, email_style.FONT_FAMILY, *email_style.ALERT_STYLES.values()]


def test_palette_is_not_empty():
    assert email_style.PALETTE


def test_palette_values_equal_the_light_palette_of_app_css():
    tokens = light_tokens()

    for name, value in email_style.PALETTE.items():
        assert tokens.get(name) == value, name


def test_every_hex_in_a_style_is_a_palette_value():
    palette_values = set(email_style.PALETTE.values())

    for style in all_styles():
        for found in HEX_PATTERN.findall(style):
            assert found in palette_values, (style, found)


def test_every_style_constant_exists_and_is_not_empty():
    for name in STYLE_NAMES:
        assert getattr(email_style, name), name


def test_styles_are_safe_inside_a_style_attribute():
    for style in all_styles():
        for fragment in FORBIDDEN_FRAGMENTS:
            assert fragment not in style, (style, fragment)


def test_alert_styles_cover_exactly_the_alert_kinds():
    kinds = {stats_jira_view.ALERT_DANGER, stats_jira_view.ALERT_WARNING}

    assert set(email_style.ALERT_STYLES) == kinds


def test_alert_styles_use_the_colors_of_their_kind():
    palette = email_style.PALETTE
    for kind in (stats_jira_view.ALERT_DANGER, stats_jira_view.ALERT_WARNING):
        style = email_style.ALERT_STYLES[kind]

        assert palette[f"{kind}-soft"] in style
        assert palette[f"{kind}-soft-foreground"] in style
        assert palette[kind] in style


def test_th_has_surface_alt_background_and_muted_text():
    assert f"background-color: {email_style.PALETTE['surface-alt']}" in email_style.TH
    assert f"color: {email_style.PALETTE['muted']}" in email_style.TH


def test_td_has_a_bottom_border_of_the_border_color():
    assert f"border-bottom: 1px solid {email_style.PALETTE['border']}" in email_style.TD


def font_size(style: str) -> int:
    """Return the ``font-size`` of a style in px."""
    match = re.search(r"font-size: (\d+)px", style)
    assert match, style
    return int(match.group(1))


def test_section_heading_is_smaller_than_the_title_heading():
    assert font_size(email_style.SECTION_HEADING) < font_size(email_style.HEADING)
