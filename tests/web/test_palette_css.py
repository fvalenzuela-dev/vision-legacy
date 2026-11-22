import datetime as dt
import re
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from css_rules import at_rule_body, one_rule, rule_bodies, strip_at_rule
from jira_fakes import NOW, FakeJira
from radar_equipo.domain import catalog, records
from radar_equipo.web import routes_settings

COMPONENTS_CSS = Path(routes_settings.__file__).parent / "static" / "components.css"
COMMENT_PATTERN = re.compile(r"/\*.*?\*/", re.DOTALL)
LIGHT_PATTERN = re.compile(
    r"^:root:not\(\[data-theme=dark\]\),\s*\[data-theme=light\]\s*\{([^{}]*)\}", re.MULTILINE
)
MEDIA_PATTERN = re.compile(
    r"@media only screen and \(prefers-color-scheme: dark\)\s*\{\s*"
    r":root:not\(\[data-theme\]\)\s*\{([^{}]*)\}\s*\}"
)
DARK_PATTERN = re.compile(r"^\[data-theme=dark\]\s*\{([^{}]*)\}", re.MULTILINE)
DECLARATION_PATTERN = re.compile(r"(--[\w-]+)\s*:\s*([^;]+);")
HEX_PATTERN = re.compile(r"^#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
LIGHT = "light"
DARK = "dark"
THEMES = (LIGHT, DARK)
BLOCK_PATTERNS = {"light": LIGHT_PATTERN, "media": MEDIA_PATTERN, "dark": DARK_PATTERN}
THEME_BLOCKS = {LIGHT: ("light",), DARK: ("media", "dark")}
MIN_CONTRAST = 4.5
CONTRAST_TOLERANCE = 0.01

HEADING_VARIABLES = [f"--pico-h{level}-color" for level in range(1, 7)]
KEY_VARIABLES = [
    "--pico-background-color",
    "--pico-color",
    "--pico-muted-color",
    "--pico-muted-border-color",
    "--pico-primary",
    "--pico-primary-background",
    "--pico-primary-border",
    "--pico-primary-hover",
    "--pico-primary-hover-background",
    "--pico-primary-focus",
    "--pico-primary-inverse",
    "--pico-form-element-background-color",
    "--pico-form-element-border-color",
    "--pico-form-element-color",
    "--pico-secondary",
    "--pico-secondary-focus",
    "--pico-text-selection-color",
    "--pico-card-background-color",
    "--pico-table-border-color",
    "--c-selected-background",
    "--c-selected-color",
    "--c-primary-soft",
    "--c-primary-soft-foreground",
    "--c-notice-background",
    "--c-notice-color",
    "--c-error-background",
    "--c-error-color",
    "--c-header-background",
    "--c-header-border",
    *HEADING_VARIABLES,
]
APPROVED_VALUES = [
    *[(variable, "#1f1d1a", "#ece9e4") for variable in HEADING_VARIABLES],
    ("--pico-background-color", "#ffffff", "#121212"),
    ("--pico-primary", "#b45309", "#f59e0b"),
    ("--pico-primary-hover", "#92400e", "#fbbf24"),
    ("--c-primary-soft", "#fef3c7", "#3a2a12"),
    ("--c-primary-soft-foreground", "#92400e", "#fcd9a0"),
    ("--c-header-background", "#f6f5f3", "#1c1b19"),
    ("--c-header-border", "#dcd9d3", "#34312c"),
]
CONTRAST_PAIRS = [
    ("--pico-color", "--pico-background-color"),
    ("--pico-primary-inverse", "--pico-primary-background"),
    ("--c-selected-color", "--c-selected-background"),
    ("--c-primary-soft-foreground", "--c-primary-soft"),
    ("--c-notice-color", "--c-notice-background"),
    ("--c-error-color", "--c-error-background"),
    ("--pico-muted-color", "--pico-background-color"),
    ("--pico-primary-inverse", "--pico-primary-hover-background"),
    ("--pico-secondary-inverse", "--pico-secondary-background"),
    ("--pico-primary", "--pico-background-color"),
    ("--pico-primary", "--c-header-background"),
    ("--pico-color", "--c-header-background"),
]
TRANSLUCENT_VARIABLES = ["--pico-secondary-focus", "--pico-text-selection-color"]
EIGHT_DIGIT_HEX_PATTERN = re.compile(r"^#[0-9a-fA-F]{8}$")
SHADOW_VARIABLE = "--pico-card-box-shadow"
SHADOW_LAYER_PATTERN = re.compile(r"^0 (\d+)px (\d+)px (#[0-9a-fA-F]{8})$")
MAX_SHADOW_OFFSET_PX = 2
MAX_SHADOW_BLUR_PX = 6
MAX_SHADOW_LAYERS = 3
SHADOW_TONES = {LIGHT: "#1f1d1a", DARK: "#000000"}


def read_css() -> str:
    """Return components.css without comments."""
    return COMMENT_PATTERN.sub("", COMPONENTS_CSS.read_text())


def parse_blocks() -> dict[str, dict[str, str]]:
    """Return the variables declared by each theme block, keyed by block name."""
    css = read_css()
    blocks = {}
    for name, pattern in BLOCK_PATTERNS.items():
        match = pattern.search(css)
        assert match, f"missing theme block: {name}"
        blocks[name] = {key: value.strip() for key, value in DECLARATION_PATTERN.findall(match[1])}
    return blocks


def relative_luminance(color: str) -> float:
    """Return the WCAG 2.x relative luminance of a ``#rrggbb`` color."""
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise ValueError(color)
    channels = [int(color[index : index + 2], 16) / 255 for index in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(first: str, second: str) -> float:
    """Return the WCAG contrast ratio between two ``#rrggbb`` colors."""
    lighter, darker = sorted((relative_luminance(first), relative_luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def theme_value(theme: str, variable: str) -> str:
    """Return ``variable`` as declared for ``theme`` (the first block of that theme)."""
    return parse_blocks()[THEME_BLOCKS[theme][0]][variable]


@pytest.mark.parametrize("variable", KEY_VARIABLES)
def test_key_variable_is_declared_in_the_four_theme_contexts(variable):
    blocks = parse_blocks()

    for name in BLOCK_PATTERNS:
        assert HEX_PATTERN.match(blocks[name].get(variable, "")), (name, variable)


@pytest.mark.parametrize(("variable", "light", "dark"), APPROVED_VALUES)
def test_approved_values(variable, light, dark):
    assert theme_value(LIGHT, variable) == light
    assert theme_value(DARK, variable) == dark


def test_media_dark_and_data_theme_dark_declare_the_same_variables():
    blocks = parse_blocks()

    assert blocks["media"]
    assert blocks["media"] == blocks["dark"]


def test_theme_blocks_come_in_pico_order():
    css = read_css()

    light = LIGHT_PATTERN.search(css)
    media = MEDIA_PATTERN.search(css)
    dark = DARK_PATTERN.search(css)

    assert light and media and dark
    assert light.start() < media.start() < dark.start()


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize(("foreground", "background"), CONTRAST_PAIRS)
def test_text_pairs_meet_wcag_aa(theme, foreground, background):
    ratio = contrast_ratio(theme_value(theme, foreground), theme_value(theme, background))

    assert ratio >= MIN_CONTRAST


def test_contrast_ratio_matches_known_values():
    assert contrast_ratio("#000000", "#ffffff") == pytest.approx(21.0, abs=CONTRAST_TOLERANCE)
    assert contrast_ratio("#777777", "#ffffff") == pytest.approx(4.48, abs=CONTRAST_TOLERANCE)


def test_contrast_ratio_rejects_invalid_hex():
    with pytest.raises(ValueError):
        contrast_ratio("#12", "#ffffff")


def test_selected_chip_notice_and_error_use_the_palette_tokens():
    css = read_css()

    chip = re.search(r"\.c-chip:has\(:checked\)\s*\{([^{}]*)\}", css)
    notice = re.search(r"^\.notice\s*\{([^{}]*)\}", css, re.MULTILINE)
    error = re.search(r"^\.error\s*\{([^{}]*)\}", css, re.MULTILINE)

    assert chip and notice and error
    assert "background: var(--c-selected-background)" in chip[1]
    assert "color: var(--c-selected-color)" in chip[1]
    assert "border-color: var(--pico-primary-border)" in chip[1]
    assert "background: var(--c-notice-background)" in notice[1]
    assert "color: var(--c-notice-color)" in notice[1]
    assert "background: var(--c-error-background)" in error[1]
    assert "color: var(--c-error-color)" in error[1]


@pytest.mark.parametrize("variable", TRANSLUCENT_VARIABLES)
def test_translucent_variables_are_eight_digit_hex_in_the_four_contexts(variable):
    blocks = parse_blocks()

    for name in BLOCK_PATTERNS:
        assert EIGHT_DIGIT_HEX_PATTERN.match(blocks[name].get(variable, "")), (name, variable)


def test_every_palette_value_is_a_six_or_eight_digit_hex():
    blocks = parse_blocks()

    for name, declared in blocks.items():
        for variable, value in declared.items():
            if variable != SHADOW_VARIABLE:
                assert HEX_PATTERN.match(value), (name, variable, value)


def shadow_layers(block: str) -> list[re.Match[str]]:
    """Return the parsed layers of the card shadow declared by ``block``."""
    value = parse_blocks()[block].get(SHADOW_VARIABLE, "")
    matches = [SHADOW_LAYER_PATTERN.match(layer.strip()) for layer in value.split(",")]
    assert value
    assert all(matches), (block, value)
    return [match for match in matches if match]


@pytest.mark.parametrize("block", BLOCK_PATTERNS)
def test_card_shadow_is_short_with_eight_digit_hex_layers_in_the_four_contexts(block):
    layers = shadow_layers(block)

    assert 1 <= len(layers) <= MAX_SHADOW_LAYERS
    for layer in layers:
        assert int(layer[1]) <= MAX_SHADOW_OFFSET_PX
        assert int(layer[2]) <= MAX_SHADOW_BLUR_PX


@pytest.mark.parametrize("theme", THEMES)
def test_card_shadow_uses_the_graphite_tone_of_its_theme_translucent(theme):
    for block in THEME_BLOCKS[theme]:
        for layer in shadow_layers(block):
            assert layer[3].lower().startswith(SHADOW_TONES[theme])
            assert layer[3].lower() != SHADOW_TONES[theme] + "ff"


def test_card_shadow_is_the_same_in_media_dark_and_data_theme_dark():
    assert parse_blocks()["media"][SHADOW_VARIABLE] == parse_blocks()["dark"][SHADOW_VARIABLE]


def test_app_header_rule_paints_a_full_width_strip_with_palette_tokens():
    css = read_css()

    rule = re.search(r"^\.c-app-header\s*\{([^{}]*)\}", css, re.MULTILINE)

    assert rule
    assert "background: var(--c-header-background)" in rule[1]
    assert "border-bottom: 1px solid var(--c-header-border)" in rule[1]
    assert "margin-bottom: var(--pico-spacing)" in rule[1]
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", rule[1])


NAV_RULE = ".c-app-header > nav"
MENU_RULE = ".c-app-header .c-app-menu"
BRAND_RULE = ".c-app-header .c-app-brand"
TOOLS_RULE = ".c-app-header .c-app-tools"
SM_PICO = "(min-width: 576px)"
ZERO_MARGIN = re.compile(r"(?<![-\w])margin:\s*0\s*(;|$)")
MENU_LINK_RULE = ".c-app-menu a"
HEX_ANYWHERE = re.compile(r"#[0-9a-fA-F]{3,8}\b")


def test_pico_nav_is_a_two_column_grid_on_mobile_and_three_columns_from_sm():
    css = read_css()

    mobile = one_rule(strip_at_rule(css, SM_PICO), NAV_RULE)
    desktop = one_rule(at_rule_body(css, SM_PICO), NAV_RULE)

    assert "display: grid" in mobile
    assert "grid-template-columns: 1fr auto" in mobile
    assert "align-items: center" in mobile
    assert "grid-template-columns: auto 1fr auto" in desktop
    assert "1fr auto 1fr" not in css
    assert "justify-self: end" in one_rule(css, ".c-app-tools")


def test_pico_menu_row_spans_the_grid_wraps_and_is_split_by_a_border_token():
    body = one_rule(read_css(), MENU_RULE)

    assert "grid-column: 1 / -1" in body
    assert "display: flex" in body
    assert "flex-wrap: wrap" in body
    assert "border-top: 1px solid var(--c-header-border)" in body


def test_pico_nav_lists_reset_the_margins_pico_sets_on_them():
    assert ZERO_MARGIN.search(one_rule(read_css(), ".c-app-header nav ul"))


def test_pico_menu_links_keep_icon_and_text_on_one_line_without_pico_margin():
    body = one_rule(read_css(), MENU_LINK_RULE)

    assert "display: inline-flex" in body
    assert "align-items: center" in body
    assert "gap:" in body
    assert "white-space: nowrap" in body
    assert ZERO_MARGIN.search(body)


def test_pico_menu_row_margin_top_beats_the_list_margin_reset():
    css = read_css()

    assert "margin-top: .75rem" in one_rule(css, MENU_RULE)
    assert rule_bodies(css, ".c-app-menu") == []


def test_pico_menu_row_defines_neutral_link_colours_pico_would_override_on_the_link():
    body = one_rule(read_css(), MENU_RULE)

    assert "--c-menu-color: var(--pico-color)" in body
    assert "--c-menu-hover-background: var(--pico-background-color)" in body


def test_pico_menu_link_is_a_neutral_pill_without_underline():
    body = one_rule(read_css(), MENU_LINK_RULE)

    assert "border-radius: 9999px" in body
    assert "color: var(--c-menu-color)" in body
    assert "text-decoration: none" in body


def test_pico_menu_link_hover_shows_a_background_pill():
    body = one_rule(read_css(), MENU_LINK_RULE + ":hover")

    assert "background: var(--c-menu-hover-background)" in body
    assert "font-weight" not in body


def test_pico_current_link_is_a_soft_primary_pill_without_a_bottom_bar():
    css = read_css()
    body = one_rule(css, MENU_LINK_RULE + '[aria-current="page"]')

    assert "background: var(--c-primary-soft)" in body
    assert "color: var(--c-primary-soft-foreground)" in body
    assert "font-weight: 600" in body
    assert "box-shadow" not in body
    assert css.index(MENU_LINK_RULE + ":hover {") < css.index(
        MENU_LINK_RULE + '[aria-current="page"] {'
    )


def test_pico_menu_link_focus_ring_uses_the_pico_focus_colour():
    body = one_rule(read_css(), MENU_LINK_RULE + ":focus-visible")

    assert "box-shadow: 0 0 0 var(--pico-outline-width) var(--pico-primary-focus)" in body
    assert rule_bodies(read_css(), MENU_LINK_RULE + '[aria-current="page"]:focus-visible') == []


def test_pico_app_title_aligns_its_logo_and_paints_it_with_the_primary_variable():
    css = read_css()

    assert "display: inline-flex" in one_rule(css, ".c-app-title")
    assert "gap:" in one_rule(css, ".c-app-title")
    logo = one_rule(css, ".c-app-title svg")
    assert "color: var(--pico-primary)" in logo
    assert "1.25em" in logo


def test_pico_header_has_no_nth_of_type_selector_and_only_the_sm_media_rule():
    css = read_css()

    assert not re.search(r"\.c-app-header[^{}]*nth-of-type", css)
    assert re.search(r"\.c-app-(header|menu|brand|tools)", at_rule_body(css, SM_PICO))
    assert not re.search(r"\.c-app-(header|menu|brand|tools)", at_rule_body(css, "max-width"))
    assert not re.search(r"\.c-app-(header|menu|brand|tools)", at_rule_body(css, "prefers-color"))


def test_pico_mobile_places_brand_and_tools_on_row_one_and_the_menu_on_row_two():
    mobile = strip_at_rule(read_css(), SM_PICO)

    brand = one_rule(mobile, BRAND_RULE)
    tools = one_rule(mobile, TOOLS_RULE)
    menu = one_rule(mobile, MENU_RULE)

    assert "grid-row: 1" in brand
    assert "grid-column: 1" in brand
    assert "grid-row: 1" in tools
    assert "grid-column: 2" in tools
    assert "grid-row: 2" in menu
    assert "grid-column: 1 / -1" in menu
    assert "border-top: 1px solid var(--c-header-border)" in menu
    assert "border-left" not in menu


def test_pico_desktop_puts_the_menu_beside_the_brand_split_by_a_vertical_line():
    desktop = at_rule_body(read_css(), SM_PICO)

    menu = one_rule(desktop, MENU_RULE)
    tools = one_rule(desktop, TOOLS_RULE)

    assert "grid-row: 1" in menu
    assert "grid-column: 2" in menu
    assert "border-left: 1px solid var(--c-header-border)" in menu
    assert "border-top: 0" in menu
    assert "margin-top: 0" in menu
    assert "padding-top: 0" in menu
    assert re.search(r"padding-left: [\d.]+rem", menu)
    assert "grid-column: 3" in tools


def test_pico_menu_rules_use_no_hex_colours():
    css = read_css()
    bodies = [
        one_rule(css, selector)
        for selector in (
            NAV_RULE,
            MENU_RULE,
            MENU_LINK_RULE,
            MENU_LINK_RULE + ":hover",
            MENU_LINK_RULE + '[aria-current="page"]',
            MENU_LINK_RULE + ":focus-visible",
            ".c-app-title",
            ".c-app-title svg",
            ".c-app-tools",
            ".c-app-brand",
        )
    ]

    assert not any(HEX_ANYWHERE.search(body) for body in bodies)


INCIDENTS_ONLY_SELECTORS = (
    "c-ticket-summary",
    "c-ticket-table",
    "c-comment-",
    "c-origin-list",
    "c-links",
    "c-badge",
    "c-tabs",
)
REMOVED_VARIABLE = "--c-table-background"
HTML_CLASS_PATTERN = re.compile(r'class="([^"]*)"')
RULE_HEAD_PATTERN = re.compile(r"([^{}]+)\{")
STATS_PATH = "/stats"
HTMX_HEADERS = {"HX-Request": "true"}
STATS_PERIOD = {"from": "2026-11-01", "to": "2026-11-30"}
SERVER_ERROR_STATUS = 500
OK_STATUS = 200
CLASS_PREFIX = "c-"
# ``c-container`` is only defined by app.css (Pico uses ``container``) and ``c-icon`` has no CSS.
STYLED_ELSEWHERE = {"c-container", "c-icon"}

type StatsClientFactory = Callable[..., TestClient]


def rule_selectors() -> list[str]:
    """Return every selector prelude of components.css, without comments."""
    return [head.strip() for head in RULE_HEAD_PATTERN.findall(read_css())]


def defined_classes() -> set[str]:
    """Return every class name that appears in a selector of components.css."""
    selectors = " ".join(rule_selectors())
    return set(re.findall(r"\.(c-[\w-]+)", selectors))


def c_classes(html: str) -> set[str]:
    """Return the ``c-*`` classes used in the ``class`` attributes of ``html``."""
    names = {name for value in HTML_CLASS_PATTERN.findall(html) for name in value.split()}
    return {name for name in names if name.startswith(CLASS_PREFIX)}


def test_components_css_has_no_rule_for_incident_only_classes():
    selectors = rule_selectors()

    leftovers = [
        selector
        for selector in selectors
        if any(name in selector for name in INCIDENTS_ONLY_SELECTORS)
    ]

    assert leftovers == []


@pytest.mark.parametrize("block", ["light", "media", "dark"])
def test_palette_no_longer_declares_the_ticket_table_background(block):
    assert REMOVED_VARIABLE not in parse_blocks()[block]


@pytest.fixture
def ana_id(session: Session) -> int:
    """Create Ana and Luis with one shared meeting and return Ana's id."""
    ana = catalog.create_person(session, "Ana")
    luis = catalog.create_person(session, "Luis")
    data = records.RecordInput.model_validate(
        {
            "kind": "meeting",
            "date": dt.date(2026, 11, 10),
            "duration_min": 60,
            "person_ids": [ana.id, luis.id],
            "description": "Weekly sync",
        }
    )
    records.create_record(session, data, lambda: NOW)
    return ana.id


def stats_classes(client: TestClient, **extra: object) -> set[str]:
    """Return the ``c-*`` classes of the stats page for the sample period."""
    response = client.get(STATS_PATH, params={**STATS_PERIOD, **extra})
    assert response.status_code == OK_STATUS
    return c_classes(response.text)


def test_every_c_class_drawn_by_the_stats_page_has_a_rule_in_components_css(
    new_jira_client: StatsClientFactory, fake_jira: FakeJira, ana_id: int
):
    full_page = stats_classes(new_jira_client(), jira_filter="open")
    member_response = new_jira_client().get(
        STATS_PATH, params={**STATS_PERIOD, "person_id": ana_id}, headers=HTMX_HEADERS
    )
    fake_jira.search_status = SERVER_ERROR_STATUS
    with_jira_down = stats_classes(new_jira_client(), jira_filter="open")

    used = full_page | c_classes(member_response.text) | with_jira_down

    assert {"c-nowrap", "c-form--toolbar", "c-field", "c-actions", "c-app-menu"} <= used
    assert used - STYLED_ELSEWHERE - defined_classes() == set()
