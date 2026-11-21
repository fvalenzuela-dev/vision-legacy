import re
from pathlib import Path

import pytest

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
    "--c-notice-background",
    "--c-notice-color",
    "--c-error-background",
    "--c-error-color",
    *HEADING_VARIABLES,
]
APPROVED_VALUES = [
    *[(variable, "#1f1d1a", "#ece9e4") for variable in HEADING_VARIABLES],
    ("--pico-background-color", "#ffffff", "#121212"),
    ("--pico-primary", "#b45309", "#f59e0b"),
    ("--pico-primary-hover", "#92400e", "#fbbf24"),
]
CONTRAST_PAIRS = [
    ("--pico-color", "--pico-background-color"),
    ("--pico-primary-inverse", "--pico-primary-background"),
    ("--c-selected-color", "--c-selected-background"),
    ("--c-notice-color", "--c-notice-background"),
    ("--c-error-color", "--c-error-background"),
    ("--pico-muted-color", "--pico-background-color"),
    ("--pico-primary-inverse", "--pico-primary-hover-background"),
    ("--pico-secondary-inverse", "--pico-secondary-background"),
    ("--pico-primary", "--pico-background-color"),
]
TRANSLUCENT_VARIABLES = ["--pico-secondary-focus", "--pico-text-selection-color"]
EIGHT_DIGIT_HEX_PATTERN = re.compile(r"^#[0-9a-fA-F]{8}$")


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
            assert HEX_PATTERN.match(value), (name, variable, value)
