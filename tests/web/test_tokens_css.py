"""Semantic color tokens of the Tailwind source (`styles/app.css`) and its compiled bundle."""

import re
from pathlib import Path

import pytest

from contrast import contrast_ratio
from radar_equipo.web.email_style import PALETTE

ROOT = Path(__file__).resolve().parents[2]
WEB_DIR = ROOT / "src" / "radar_equipo" / "web"
SOURCE_CSS = WEB_DIR / "styles" / "app.css"
COMPILED_CSS = WEB_DIR / "static" / "app.css"
GITATTRIBUTES = ROOT / ".gitattributes"

PALETTE_MARKER = "/* Palette"
NOT_FOUND = -1
COMMENT_PATTERN = re.compile(r"/\*.*?\*/", re.DOTALL)
LIGHT_PATTERN = re.compile(
    r"^:root:not\(\[data-theme=dark\]\),\s*\[data-theme=light\]\s*\{([^{}]*)\}", re.MULTILINE
)
MEDIA_PATTERN = re.compile(
    r"@media \(prefers-color-scheme: dark\)\s*\{\s*:root:not\(\[data-theme\]\)\s*\{([^{}]*)\}\s*\}"
)
DARK_PATTERN = re.compile(r"^\[data-theme=dark\]\s*\{([^{}]*)\}", re.MULTILINE)
THEME_PATTERN = re.compile(r"@theme\s*\{([^{}]*)\}")
THEME_INLINE_PATTERN = re.compile(r"@theme inline\s*\{([^{}]*)\}")
DECLARATION_PATTERN = re.compile(r"([\w*-]+)\s*:\s*([^;]+);")
HEX_PATTERN = re.compile(r"^#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
EIGHT_DIGIT_HEX_PATTERN = re.compile(r"^#[0-9a-fA-F]{8}$")
ANY_HEX_PATTERN = re.compile(r"#[0-9a-fA-F]{3,8}\b")
COLOR_FUNCTION_PATTERN = re.compile(r"\b(?:rgba?|hsla?|oklch|oklab|lab|lch|hwb)\(", re.IGNORECASE)
COLOR_NAME_PATTERN = re.compile(
    r"(?<![\w-])(?:red|blue|green|white|black|gray|grey|orange|yellow|purple|pink|teal|cyan)(?![\w-])",
    re.IGNORECASE,
)
DEFAULT_PALETTE_PATTERN = re.compile(
    r"--color-(?:red|blue|green|slate|zinc|gray|amber|yellow|emerald)-\d{2,3}"
)
SHADOW_LAYER_PATTERN = re.compile(r"^0 (\d+)px (\d+)px (#[0-9a-fA-F]{8})$")
MAX_SHADOW_OFFSET_PX = 2
MAX_SHADOW_BLUR_PX = 8
MAX_SHADOW_LAYERS = 3
EXPECTED_LIGHT_LAYERS = 2
EXPECTED_DARK_LAYERS = 1

LIGHT = "light"
DARK = "dark"
THEMES = (LIGHT, DARK)
BLOCK_PATTERNS = {"light": LIGHT_PATTERN, "media": MEDIA_PATTERN, "dark": DARK_PATTERN}
THEME_BLOCKS = {LIGHT: "light", DARK: "media"}
COLOR_SCHEMES = {"light": "light", "media": "dark", "dark": "dark"}
COLOR_SCHEME_PROPERTY = "color-scheme"
MIN_CONTRAST = 4.5
CONTRAST_TOLERANCE = 0.01

TYPES = ("primary", "secondary", "success", "danger", "warning", "info", "caution")
TYPE_SUFFIXES = ("", "-foreground", "-soft", "-soft-foreground")
TYPE_TOKENS = [f"{kind}{suffix}" for kind in TYPES for suffix in TYPE_SUFFIXES]
SURFACE_TOKENS = [
    "background",
    "surface",
    "surface-alt",
    "border",
    "text",
    "muted",
    "selected",
    "selected-foreground",
    "table-stripe",
    "table-hover",
]
FOCUS_TOKEN = "focus"
SHADOW_TOKEN = "shadow"
HEX_TOKENS = [*TYPE_TOKENS, *SURFACE_TOKENS, FOCUS_TOKEN]
ALL_TOKENS = [*HEX_TOKENS, SHADOW_TOKEN]

APPROVED_VALUES = [
    ("background", "#fafaf9", "#121110"),
    ("surface", "#ffffff", "#1c1a18"),
    ("surface-alt", "#f5f5f4", "#262321"),
    ("border", "#e7e5e4", "#33302c"),
    ("text", "#1c1917", "#ece9e4"),
    ("muted", "#57534e", "#a8a29e"),
    ("primary", "#b45309", "#f59e0b"),
    ("primary-foreground", "#ffffff", "#1c1917"),
    ("primary-soft", "#fef3c7", "#3a2a12"),
    ("primary-soft-foreground", "#92400e", "#fcd9a0"),
    ("selected", "#fef3c7", "#3a2a12"),
    ("selected-foreground", "#92400e", "#fcd9a0"),
    ("secondary", "#57534e", "#a8a29e"),
    ("secondary-foreground", "#ffffff", "#1c1917"),
    ("secondary-soft", "#f5f5f4", "#292524"),
    ("secondary-soft-foreground", "#1c1917", "#ece9e4"),
    ("success", "#15803d", "#4ade80"),
    ("success-foreground", "#ffffff", "#052e16"),
    ("success-soft", "#dcfce7", "#14532d"),
    ("success-soft-foreground", "#14532d", "#dcfce7"),
    ("danger", "#b91c1c", "#f87171"),
    ("danger-foreground", "#ffffff", "#1f0707"),
    ("danger-soft", "#fee2e2", "#7f1d1d"),
    ("danger-soft-foreground", "#7f1d1d", "#fee2e2"),
    ("warning", "#a16207", "#facc15"),
    ("warning-foreground", "#ffffff", "#422006"),
    ("warning-soft", "#fef9c3", "#3f2e05"),
    ("warning-soft-foreground", "#713f12", "#fef08a"),
    ("caution", "#c2410c", "#fb923c"),
    ("caution-foreground", "#ffffff", "#431407"),
    ("caution-soft", "#ffedd5", "#431407"),
    ("caution-soft-foreground", "#7c2d12", "#ffedd5"),
    ("info", "#1d4ed8", "#60a5fa"),
    ("info-foreground", "#ffffff", "#172554"),
    ("info-soft", "#dbeafe", "#1e3a8a"),
    ("info-soft-foreground", "#1e3a8a", "#dbeafe"),
    ("focus", "#b4530966", "#f59e0b66"),
    ("table-stripe", "#fafaf9", "#211f1c"),
    ("table-hover", "#fffbeb", "#2c2721"),
]
APPROVED_SHADOWS = {
    LIGHT: "0 1px 2px #1c19170f, 0 2px 8px #1c19170a",
    DARK: "0 1px 2px #00000099",
}
TABLE_ROW_TOKENS = ("table-stripe", "table-hover")
CONTRAST_PAIRS = [
    ("text", "background"),
    ("text", "surface"),
    ("text", "surface-alt"),
    ("muted", "background"),
    ("muted", "surface"),
    ("primary", "background"),
    ("primary", "surface-alt"),
    ("primary", "surface"),
    ("muted", "surface-alt"),
    *[(foreground, row) for row in TABLE_ROW_TOKENS for foreground in ("text", "muted", "primary")],
    ("selected-foreground", "selected"),
    *[(f"{kind}-foreground", kind) for kind in TYPES],
    *[(f"{kind}-soft-foreground", f"{kind}-soft") for kind in TYPES],
]
MIN_LARGE_CONTRAST = 3.0
REPORT_PALETTE_KEYS = {
    "report-card": "primary-soft",
    "report-card-label": "label",
    "report-card-note": "muted",
    "report-primary": "primary",
    "report-primary-soft": "primary-soft",
    "report-success": "success",
    "report-neutral": "neutral",
    "report-warning": "warning",
    "report-warning-strong": "warning-strong",
    "report-danger": "danger",
    "report-accent": "accent",
    "report-development-soft": "development-soft",
    "report-development-border": "development-border",
    "report-development-text": "development-text",
    "report-qa-soft": "qa-soft",
    "report-qa-border": "qa-border",
    "report-qa-text": "qa-text",
    "report-blocked-soft": "blocked-soft",
    "report-blocked-border": "blocked-border",
    "report-blocked-text": "blocked-text",
    "report-notice": "surface-alt",
    "report-notice-text": "text",
}
REPORT_TOKENS = list(REPORT_PALETTE_KEYS)
REPORT_APPROVED_DARK = {
    "report-card": "#172536",
    "report-card-label": "#d5dde7",
    "report-card-note": "#b3bfcc",
    "report-primary": "#8cbcf0",
    "report-primary-soft": "#172536",
    "report-success": "#93d07a",
    "report-neutral": "#a8b0ba",
    "report-warning": "#f2a85a",
    "report-warning-strong": "#f5b878",
    "report-danger": "#ff8a8a",
    "report-accent": "#c3b0f5",
    "report-development-soft": "#3a2f08",
    "report-development-border": "#c9a227",
    "report-development-text": "#ffe28a",
    "report-qa-soft": "#1d3517",
    "report-qa-border": "#6fa257",
    "report-qa-text": "#c8ebb8",
    "report-blocked-soft": "#451717",
    "report-blocked-border": "#c95454",
    "report-blocked-text": "#ffc4c4",
    "report-notice": "#232a33",
    "report-notice-text": "#e3e8ee",
}
FLAT_TONES = ("primary", "success", "neutral", "warning", "danger", "accent")
STATE_TONES = ("development", "qa", "blocked")
REPORT_STATE_PAIRS = [(f"report-{tone}-text", f"report-{tone}-soft") for tone in STATE_TONES]
REPORT_LARGE_PAIRS = [
    *[(f"report-{tone}", "report-card") for tone in FLAT_TONES],
    *REPORT_STATE_PAIRS,
]
REPORT_TEXT_PAIRS = [
    ("report-card-label", "report-card"),
    ("report-card-note", "report-card"),
    *REPORT_STATE_PAIRS,
    ("report-notice-text", "report-notice"),
    ("report-card-note", "report-notice"),
    ("report-danger", "report-notice"),
    ("report-accent", "report-notice"),
    ("report-warning-strong", "report-notice"),
    ("report-primary", "surface"),
    ("report-primary", "background"),
    *[
        (foreground, row)
        for row in ("surface", *TABLE_ROW_TOKENS)
        for foreground in ("report-primary", "report-success", "report-notice-text")
    ],
]
REPORT_NON_TEXT_PAIRS = [("report-primary", "surface"), ("report-success", "surface")]
GITATTRIBUTES_LINE = "src/radar_equipo/web/static/app.css -diff linguist-generated"


def split_palette(css: str) -> tuple[str, str]:
    """Return the CSS before the Palette marker and the Palette block, both without comments.

    A missing marker leaves the Palette empty; ``test_palette_block_has_the_three_theme_blocks``
    reports it.
    """
    index = css.find(PALETTE_MARKER)
    if index == NOT_FOUND:
        return COMMENT_PATTERN.sub("", css), ""
    return COMMENT_PATTERN.sub("", css[:index]), COMMENT_PATTERN.sub("", css[index:])


def parse_blocks(css: str) -> dict[str, dict[str, str]]:
    """Return the declarations of each theme block of the Palette, keyed by block name.

    A block that is not found maps to an empty dict.
    """
    _, palette = split_palette(css)
    blocks = {}
    for name, pattern in BLOCK_PATTERNS.items():
        match = pattern.search(palette)
        declarations = DECLARATION_PATTERN.findall(match[1]) if match else []
        blocks[name] = {key: value.strip() for key, value in declarations}
    return blocks


def missing_tokens(
    blocks: dict[str, dict[str, str]], tokens: list[str] = ALL_TOKENS
) -> list[tuple[str, str]]:
    """Return the (block, token) pairs whose ``--c-<token>`` is not declared."""
    return [
        (name, token)
        for name, declarations in blocks.items()
        for token in tokens
        if f"--c-{token}" not in declarations
    ]


@pytest.fixture(scope="module")
def source_css() -> str:
    return SOURCE_CSS.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def blocks(source_css: str) -> dict[str, dict[str, str]]:
    return parse_blocks(source_css)


def declared(blocks: dict[str, dict[str, str]], block: str, name: str) -> str:
    """Return the value of ``name`` in ``block``, failing the test if it is not declared."""
    assert name in blocks[block], f"{name} is not declared in the {block} block"
    return blocks[block][name]


def theme_value(blocks: dict[str, dict[str, str]], theme: str, token: str) -> str:
    """Return ``--c-<token>`` as declared for ``theme``."""
    return declared(blocks, THEME_BLOCKS[theme], f"--c-{token}")


def test_palette_block_has_the_three_theme_blocks(source_css):
    assert PALETTE_MARKER in source_css
    assert all(parse_blocks(source_css)[name] for name in BLOCK_PATTERNS)


@pytest.mark.parametrize("token", HEX_TOKENS)
def test_token_is_a_hex_color_in_the_four_theme_contexts(blocks, token):
    for name in BLOCK_PATTERNS:
        assert HEX_PATTERN.match(blocks[name].get(f"--c-{token}", "")), (name, token)


def test_every_token_is_declared_in_the_four_theme_contexts(blocks):
    assert missing_tokens(blocks) == []


def test_missing_token_is_detected_in_a_sample_css():
    sample = (
        f"{PALETTE_MARKER} */\n"
        ":root:not([data-theme=dark]), [data-theme=light] { --c-primary: #b45309; }\n"
        "@media (prefers-color-scheme: dark) {\n"
        "  :root:not([data-theme]) { --c-primary: #f59e0b; }\n"
        "}\n"
        "[data-theme=dark] { --c-primary: #f59e0b; }\n"
    )

    missing = missing_tokens(parse_blocks(sample))

    assert ("light", "primary-foreground") in missing
    assert ("dark", "danger-soft") in missing
    assert ("media", "primary") not in missing


def test_missing_table_hover_is_detected_in_one_context():
    sample = (
        f"{PALETTE_MARKER} */\n"
        ":root:not([data-theme=dark]), [data-theme=light] { --c-table-hover: #fffbeb; }\n"
        "@media (prefers-color-scheme: dark) {\n"
        "  :root:not([data-theme]) { --c-table-stripe: #211f1c; }\n"
        "}\n"
        "[data-theme=dark] { --c-table-hover: #2c2721; }\n"
    )

    missing = missing_tokens(parse_blocks(sample))

    assert ("media", "table-hover") in missing
    assert ("light", "table-hover") not in missing
    assert ("dark", "table-hover") not in missing


def test_media_dark_and_data_theme_dark_declare_the_same_variables(blocks):
    assert blocks["media"]
    assert blocks["media"] == blocks["dark"]


@pytest.mark.parametrize(("token", "light", "dark"), APPROVED_VALUES)
def test_approved_values(blocks, token, light, dark):
    assert theme_value(blocks, LIGHT, token) == light
    assert theme_value(blocks, DARK, token) == dark


@pytest.mark.parametrize("theme", THEMES)
def test_surface_stripe_hover_and_selected_are_four_distinct_colors(blocks, theme):
    names = ("surface", *TABLE_ROW_TOKENS, "selected")

    colors = {theme_value(blocks, theme, name) for name in names}

    assert len(colors) == len(names)


@pytest.mark.parametrize("theme", THEMES)
def test_approved_shadow_values(blocks, theme):
    assert theme_value(blocks, theme, SHADOW_TOKEN) == APPROVED_SHADOWS[theme]


def test_light_shadow_has_two_layers_and_dark_has_one(blocks):
    light = theme_value(blocks, LIGHT, SHADOW_TOKEN).split(",")
    dark = theme_value(blocks, DARK, SHADOW_TOKEN).split(",")

    assert len(light) == EXPECTED_LIGHT_LAYERS
    assert len(dark) == EXPECTED_DARK_LAYERS


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize(("foreground", "background"), CONTRAST_PAIRS)
def test_text_pairs_meet_wcag_aa(blocks, theme, foreground, background):
    ratio = contrast_ratio(
        theme_value(blocks, theme, foreground), theme_value(blocks, theme, background)
    )

    assert ratio >= MIN_CONTRAST


@pytest.mark.parametrize("token", REPORT_TOKENS)
def test_report_token_is_a_hex_color_in_the_four_theme_contexts(blocks, token):
    for name in BLOCK_PATTERNS:
        assert HEX_PATTERN.match(blocks[name].get(f"--c-{token}", "")), (name, token)


def test_every_report_token_is_declared_in_the_four_theme_contexts(blocks):
    assert missing_tokens(blocks, REPORT_TOKENS) == []


def test_missing_report_token_is_detected_in_a_sample_css():
    sample = (
        f"{PALETTE_MARKER} */\n"
        ":root:not([data-theme=dark]), [data-theme=light] { --c-report-card: #e8f0fa; }\n"
        "@media (prefers-color-scheme: dark) {\n"
        "  :root:not([data-theme]) { --c-report-primary: #8cbcf0; }\n"
        "}\n"
        "[data-theme=dark] { --c-report-card: #172536; }\n"
    )

    missing = missing_tokens(parse_blocks(sample), REPORT_TOKENS)

    assert ("media", "report-card") in missing
    assert ("light", "report-card") not in missing
    assert ("dark", "report-card") not in missing


@pytest.mark.parametrize(("token", "key"), list(REPORT_PALETTE_KEYS.items()))
def test_report_token_in_light_matches_the_email_palette(blocks, token, key):
    assert theme_value(blocks, LIGHT, token) == PALETTE[key]


@pytest.mark.parametrize(("token", "dark"), list(REPORT_APPROVED_DARK.items()))
def test_report_token_in_dark_has_the_approved_value(blocks, token, dark):
    assert theme_value(blocks, DARK, token) == dark


def test_report_dark_values_cover_every_report_token():
    assert set(REPORT_APPROVED_DARK) == set(REPORT_TOKENS)


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize(("foreground", "background"), REPORT_LARGE_PAIRS)
def test_report_large_text_pairs_meet_three_to_one(blocks, theme, foreground, background):
    ratio = contrast_ratio(
        theme_value(blocks, theme, foreground), theme_value(blocks, theme, background)
    )

    assert ratio >= MIN_LARGE_CONTRAST


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize(("foreground", "background"), REPORT_TEXT_PAIRS)
def test_report_text_pairs_meet_wcag_aa(blocks, theme, foreground, background):
    ratio = contrast_ratio(
        theme_value(blocks, theme, foreground), theme_value(blocks, theme, background)
    )

    assert ratio >= MIN_CONTRAST


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize(("foreground", "background"), REPORT_NON_TEXT_PAIRS)
def test_report_bar_fill_meets_non_text_contrast(blocks, theme, foreground, background):
    ratio = contrast_ratio(
        theme_value(blocks, theme, foreground), theme_value(blocks, theme, background)
    )

    assert ratio >= MIN_LARGE_CONTRAST


def test_report_tokens_are_not_mapped_in_theme_inline(source_css):
    outside, _ = split_palette(source_css)
    inline = THEME_INLINE_PATTERN.search(outside)

    assert inline
    assert "report" not in inline[1]


def test_contrast_ratio_matches_known_values():
    assert contrast_ratio("#000000", "#ffffff") == pytest.approx(21.0, abs=CONTRAST_TOLERANCE)
    assert contrast_ratio("#777777", "#ffffff") == pytest.approx(4.48, abs=CONTRAST_TOLERANCE)


def test_contrast_ratio_rejects_invalid_hex():
    with pytest.raises(ValueError):
        contrast_ratio("#12", "#ffffff")


@pytest.mark.parametrize("block", list(BLOCK_PATTERNS))
def test_focus_is_an_eight_digit_hex(blocks, block):
    assert EIGHT_DIGIT_HEX_PATTERN.match(declared(blocks, block, f"--c-{FOCUS_TOKEN}"))


@pytest.mark.parametrize("block", list(BLOCK_PATTERNS))
def test_shadow_has_few_short_layers_with_eight_digit_hex(blocks, block):
    layers = [layer.strip() for layer in declared(blocks, block, f"--c-{SHADOW_TOKEN}").split(",")]

    assert 1 <= len(layers) <= MAX_SHADOW_LAYERS
    for layer in layers:
        match = SHADOW_LAYER_PATTERN.match(layer)
        assert match, layer
        assert int(match[1]) <= MAX_SHADOW_OFFSET_PX
        assert int(match[2]) <= MAX_SHADOW_BLUR_PX


def test_no_fixed_colors_outside_the_palette_block(source_css):
    assert PALETTE_MARKER in source_css
    outside, _ = split_palette(source_css)

    assert not ANY_HEX_PATTERN.search(outside)
    assert not COLOR_FUNCTION_PATTERN.search(outside)
    assert not COLOR_NAME_PATTERN.search(outside)


@pytest.mark.parametrize(
    ("css", "expected"),
    [
        ("white-space:nowrap", False),
        ("color:white", True),
        ("border-color:red;", True),
        ("--c-red-soft:1", False),
    ],
)
def test_color_name_pattern_ignores_hyphenated_words(css, expected):
    assert bool(COLOR_NAME_PATTERN.search(css)) is expected


def test_palette_declares_colors_only_in_c_variables(source_css):
    _, palette = split_palette(source_css)

    assert palette
    for pattern in BLOCK_PATTERNS.values():
        match = pattern.search(palette)
        assert match
        for name, _ in DECLARATION_PATTERN.findall(match[1]):
            assert name.startswith("--c-") or name == COLOR_SCHEME_PROPERTY, name
        palette = palette.replace(match[1], "")
    assert not ANY_HEX_PATTERN.search(palette)
    assert not COLOR_FUNCTION_PATTERN.search(palette)


@pytest.mark.parametrize(("block", "scheme"), list(COLOR_SCHEMES.items()))
def test_each_theme_block_declares_its_color_scheme(blocks, block, scheme):
    assert declared(blocks, block, COLOR_SCHEME_PROPERTY) == scheme


def test_theme_resets_the_default_palette_and_sets_the_breakpoint(source_css):
    outside, _ = split_palette(source_css)
    theme = THEME_PATTERN.search(outside)

    assert theme
    declarations = dict(DECLARATION_PATTERN.findall(theme[1]))
    assert declarations["--color-*"].strip() == "initial"
    assert declarations["--shadow-*"].strip() == "initial"
    assert declarations["--breakpoint-sm"].strip() == "36rem"


@pytest.mark.parametrize("token", HEX_TOKENS)
def test_theme_inline_maps_each_token_to_its_variable(source_css, token):
    outside, _ = split_palette(source_css)
    inline = THEME_INLINE_PATTERN.search(outside)

    assert inline
    declarations = {k: v.strip() for k, v in DECLARATION_PATTERN.findall(inline[1])}
    assert declarations[f"--color-{token}"] == f"var(--c-{token})"


def test_theme_inline_maps_the_shadow_token(source_css):
    outside, _ = split_palette(source_css)
    inline = THEME_INLINE_PATTERN.search(outside)

    assert inline
    declarations = {k: v.strip() for k, v in DECLARATION_PATTERN.findall(inline[1])}
    assert declarations["--shadow-card"] == f"var(--c-{SHADOW_TOKEN})"


def test_compiled_bundle_has_the_palette_and_no_default_tailwind_colors():
    compiled = COMPILED_CSS.read_text(encoding="utf-8")

    assert "--c-danger-soft-foreground" in compiled
    assert "36rem" in compiled
    assert not DEFAULT_PALETTE_PATTERN.search(compiled)


def test_compiled_bundle_has_report_variables_but_no_report_utilities():
    compiled = COMPILED_CSS.read_text(encoding="utf-8")

    assert "--c-report-card" in compiled
    assert "--color-report-" not in compiled


def test_gitattributes_marks_the_compiled_bundle_as_generated():
    assert GITATTRIBUTES.exists()
    lines = GITATTRIBUTES.read_text(encoding="utf-8").splitlines()

    assert GITATTRIBUTES_LINE in lines
