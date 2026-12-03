"""Component rules of the compiled Tailwind bundle (`static/app.css`), the CSS the browser gets."""

import re
from pathlib import Path

import pytest

from css_rules import (
    RULE_PATTERN,
    SM_MEDIA,
    at_rule_body,
    compiled_css,
    normalize_selector,
    one_rule,
    rule_bodies,
    strip_at_rule,
)
from radar_equipo.web.stats_jira_view import KIND_CARD_TONES, CardTone

FORMS_TEMPLATE = (
    Path(__file__).resolve().parents[2]
    / "src"
    / "radar_equipo"
    / "web"
    / "templates"
    / "components"
    / "forms.html"
)
CLASS_PATTERN = re.compile(r"\bc-[a-z]+(?:__[a-z]+)?(?:--?[a-z0-9]+)*")
FIXED_COLOR_PATTERN = re.compile(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(|\boklch\(|color-mix")
FIXED_FONT_PIXELS_PATTERN = re.compile(r"font-size:\s*[\d.]+px")
ALERT_KINDS = ["success", "danger", "warning", "info"]
BADGE_KINDS = [*ALERT_KINDS, "primary", "caution"]
DYNAMIC_CLASSES = [
    "c-field--narrow",
    "c-field--date",
    "c-row--auto",
    "c-row--split",
    "c-row--inline",
    "c-row--toolbar",
    "c-chips--2",
    "c-chips--3",
    "c-chips--4",
    "c-chips--auto",
    "c-btn--primary",
    "c-btn--secondary",
    "c-btn--danger",
    "c-btn--success-soft",
    "c-btn--danger-soft",
    "c-btn--info-soft",
    "c-cell-center",
    "c-btn--sm",
    *[f"c-alert--{kind}" for kind in ALERT_KINDS],
    *[f"c-badge--{kind}" for kind in BADGE_KINDS],
]
SOLID_BUTTON_VARIANTS = ["primary", "danger"]
EVEN_FORMS = ("nth-child(2n)", "nth-child(even)")
FOCUS_SELECTORS = [
    ".c-btn:focus-visible",
    ".c-segmented__option:has(:focus-visible)",
    ".c-chip:has(:focus-visible)",
]
OPTION_SELECTORS = [".c-segmented__option:has(:checked)", ".c-chip:has(:checked)"]
HEIGHT_SELECTORS = [".c-field select", ".c-segmented__option", ".c-button-group>button"]
COMMON_HEIGHT = "height:2.4rem"
LABEL_FONT_SIZE = "font-size:.8667rem"
OPTION_FONT_SIZE = "font-size:.9333rem"
CONTROL_FONT_SIZE = "font-size:1rem"


def defined_classes(css: str) -> set[str]:
    """Return every class name that appears in a selector of ``css``."""
    selectors = " ".join(selectors for selectors, _ in RULE_PATTERN.findall(css))
    return {name for name in re.findall(r"\.([A-Za-z_][\w-]*)", selectors)}


def used_classes(template: Path) -> set[str]:
    """Return the literal ``c-*`` classes written in ``template``."""
    return set(CLASS_PATTERN.findall(template.read_text(encoding="utf-8")))


def test_every_form_class_is_defined_in_the_compiled_bundle():
    wanted = used_classes(FORMS_TEMPLATE) | set(DYNAMIC_CLASSES)

    missing = sorted(name for name in wanted if name not in defined_classes(compiled_css()))

    assert missing == []


@pytest.mark.parametrize("variant", SOLID_BUTTON_VARIANTS)
def test_button_variant_uses_its_solid_and_foreground_tokens(variant):
    body = one_rule(compiled_css(), f".c-btn--{variant}")

    assert f"var(--c-{variant})" in body
    assert f"var(--c-{variant}-foreground)" in body


def test_secondary_button_is_outlined_on_the_surface_and_darkens_its_border_on_hover():
    css = compiled_css()
    base = one_rule(css, ".c-btn--secondary")
    hover = one_rule(css, ".c-btn--secondary:hover")

    for token in ("surface", "text", "border"):
        assert f"var(--c-{token})" in base
    assert "var(--c-surface-alt)" in hover
    assert "var(--c-muted)" in hover


def test_button_card_and_badge_radii():
    css = compiled_css()

    assert "border-radius:.5rem" in one_rule(css, ".c-btn")
    assert "border-radius:.625rem" in one_rule(css, ".c-card")
    assert "border-radius:9999px" in one_rule(css, ".c-badge")


def test_table_header_is_a_shaded_muted_uppercase_small_label():
    body = one_rule(compiled_css(), ".c-table th")
    size = re.search(r"font-size:([\d.]+)rem", body)

    assert "var(--c-surface-alt)" in body
    assert "var(--c-muted)" in body
    assert "text-transform:uppercase" in body
    assert size
    assert float(size[1]) < 1


def test_table_header_links_inherit_the_header_color_and_underline_on_hover():
    css = compiled_css()

    assert "color:inherit" in one_rule(css, ".c-table th a")
    assert "text-decoration:underline" in one_rule(css, ".c-table th a:hover")


def last_rule_index(css: str, selectors: tuple[str, ...], token: str) -> int:
    """Return the offset of the last rule for any of ``selectors`` that uses ``token``."""
    indexes = [
        match.start()
        for match in RULE_PATTERN.finditer(css)
        if token in match[2]
        and normalize_selector(match[1]) in {normalize_selector(item) for item in selectors}
    ]
    assert indexes, (selectors, token)
    return indexes[-1]


def test_even_rows_use_the_stripe_token_and_hover_comes_after_so_it_wins():
    css = compiled_css()
    even = tuple(f".c-table tbody tr:{form}" for form in EVEN_FORMS)

    stripe_at = last_rule_index(css, even, "var(--c-table-stripe)")
    hover_at = last_rule_index(css, (".c-table tbody tr:hover",), "var(--c-table-hover)")

    assert hover_at > stripe_at


def test_table_wrap_has_a_rounded_border_that_clips_its_corners():
    body = one_rule(compiled_css(), ".c-table-wrap")

    assert "border:1px solid var(--c-border)" in body
    assert "border-radius:.625rem" in body


@pytest.mark.parametrize("cell", ["td", "th"])
def test_last_body_row_has_no_bottom_line(cell):
    body = one_rule(compiled_css(), f".c-table tbody tr:last-child {cell}")

    assert "border-bottom:0" in body


def test_button_is_a_clickable_centered_flex_box_and_small_size_is_tighter():
    css = compiled_css()
    base = one_rule(css, ".c-btn")
    small = one_rule(css, ".c-btn--sm")

    assert "cursor:pointer" in base
    assert "justify-content:center" in base
    assert "align-items:center" in base
    assert "padding" in small
    assert "font-size:.8667rem" in small


@pytest.mark.parametrize("selector", OPTION_SELECTORS)
def test_checked_option_uses_semantic_tokens(selector):
    body = one_rule(compiled_css(), selector)

    assert "var(--c-" in body


def test_checked_segmented_option_is_solid_primary_and_checked_chip_is_selected():
    css = compiled_css()
    segmented = one_rule(css, ".c-segmented__option:has(:checked)")
    chip = one_rule(css, ".c-chip:has(:checked)")

    assert "var(--c-primary)" in segmented
    assert "var(--c-primary-foreground)" in segmented
    assert "var(--c-selected)" in chip
    assert "var(--c-selected-foreground)" in chip


def test_option_inputs_are_hidden_by_size_and_opacity_and_never_with_display_none():
    body = one_rule(compiled_css(), ".c-segmented__option input")

    assert "opacity:0" in body
    assert "width:1px" in body
    assert "height:1px" in body
    assert "display:none" not in body
    assert rule_bodies(compiled_css(), ".c-chip input") == rule_bodies(
        compiled_css(), ".c-segmented__option input"
    )


@pytest.mark.parametrize("selector", FOCUS_SELECTORS)
def test_focusable_component_draws_a_visible_outline_with_a_focus_or_primary_token(selector):
    body = one_rule(compiled_css(), selector)

    assert "outline:2px solid" in body
    assert "var(--c-focus)" in body or "var(--c-primary)" in body


def test_text_inputs_selects_and_textareas_use_border_surface_and_focus_tokens():
    css = compiled_css()
    control = one_rule(css, ".c-field input")
    focus = one_rule(css, ".c-field input:focus")

    assert "var(--c-border)" in control
    assert "var(--c-surface-alt)" in control
    assert "var(--c-focus)" in focus
    for selector in (".c-field select", ".c-field textarea"):
        assert "var(--c-border)" in one_rule(css, selector)
        assert "var(--c-surface-alt)" in one_rule(css, selector)


def test_text_inputs_share_the_common_height_but_not_checkbox_or_radio():
    selectors = [
        selectors
        for selectors, body in RULE_PATTERN.findall(compiled_css())
        if COMMON_HEIGHT in body.replace(" ", "") and ".c-field input" in selectors
    ]

    assert len(selectors) == 1
    assert "checkbox" in selectors[0]
    assert "radio" in selectors[0]


@pytest.mark.parametrize("selector", HEIGHT_SELECTORS)
def test_controls_share_one_height_with_border_box_sizing(selector):
    body = one_rule(compiled_css(), selector)

    assert COMMON_HEIGHT in body
    assert "box-sizing:border-box" in body


def test_chip_grows_instead_of_clipping_a_long_name():
    body = one_rule(compiled_css(), ".c-chip")

    assert "min-height:2.4rem" in body
    assert not re.search(r"(?<!min-)height:", body)


def test_font_sizes_follow_the_compact_scale_and_none_is_fixed_in_pixels():
    css = compiled_css()

    assert LABEL_FONT_SIZE in one_rule(css, ".c-field")
    assert OPTION_FONT_SIZE in one_rule(css, ".c-segmented__option")
    assert CONTROL_FONT_SIZE in one_rule(css, ".c-field input")
    assert not FIXED_FONT_PIXELS_PATTERN.search(css)


@pytest.mark.parametrize("selector", [".c-row--auto", ".c-row--split"])
def test_two_column_rows_are_one_column_below_sm_and_wide_only_inside_the_sm_query(selector):
    css = compiled_css()
    mobile = strip_at_rule(css, SM_MEDIA)
    desktop = at_rule_body(css, SM_MEDIA)

    assert "grid-template-columns:1fr" in one_rule(mobile, selector)
    assert "repeat(" not in one_rule(mobile, selector)
    assert "repeat(" in one_rule(desktop, selector)


@pytest.mark.parametrize(("selector", "columns"), [(".c-chips--3", "3"), (".c-chips--4", "4")])
def test_wide_chip_grids_use_two_columns_below_sm_and_their_own_count_from_sm(selector, columns):
    css = compiled_css()
    mobile = one_rule(strip_at_rule(css, SM_MEDIA), selector)
    desktop = one_rule(at_rule_body(css, SM_MEDIA), selector)

    assert "repeat(2,minmax(0,1fr))" in mobile
    assert f"repeat({columns},minmax(0,1fr))" in desktop


def test_labels_and_legends_wrap_below_sm_and_never_wrap_from_sm():
    css = compiled_css()
    mobile = strip_at_rule(css, SM_MEDIA)
    desktop = at_rule_body(css, SM_MEDIA)

    for selector in (".c-field", ".c-segmented legend", ".c-chips legend"):
        assert "white-space:nowrap" in one_rule(desktop, selector)
        assert "white-space:nowrap" not in ";".join(rule_bodies(mobile, selector))


def test_labels_and_legends_are_small_and_semibold():
    css = compiled_css()

    for selector in (".c-field", ".c-segmented legend", ".c-chips legend"):
        body = one_rule(css, selector)
        assert LABEL_FONT_SIZE in body
        assert "font-weight:600" in body


def test_controls_use_regular_weight():
    assert "font-weight:400" in one_rule(compiled_css(), ".c-field input")


@pytest.mark.parametrize(
    ("selector", "width"), [(".c-field--narrow", "7rem"), (".c-field--date", "10rem")]
)
def test_fixed_width_fields(selector, width):
    assert f"width:{width}" in one_rule(compiled_css(), selector)


def test_inline_row_wraps_and_split_row_aligns_to_the_end():
    css = compiled_css()
    inline = one_rule(css, ".c-row--inline")

    assert "flex-wrap:wrap" in inline
    assert "gap:.75rem" in inline
    assert "align-items:end" in one_rule(css, ".c-row--split")


def test_shortcut_group_never_breaks_internally_and_its_buttons_use_the_option_size():
    css = compiled_css()

    assert "flex-wrap:nowrap" in one_rule(css, ".c-button-group")
    assert OPTION_FONT_SIZE in one_rule(css, ".c-button-group>button")


def test_segmented_options_hug_their_content_and_wrap():
    css = compiled_css()
    options = one_rule(css, ".c-segmented__options")

    assert "width:max-content" in options
    assert "flex-wrap:wrap" in options
    assert "flex:none" in one_rule(css, ".c-segmented__option")


def test_chips_fill_their_grid_cell():
    body = one_rule(compiled_css(), ".c-chip")

    assert "width:100%" in body
    assert "display:flex" in body
    assert "align-items:center" in body
    assert OPTION_FONT_SIZE in body


def test_auto_chips_wrap_and_size_to_their_text_as_pills():
    css = compiled_css()
    container = one_rule(css, ".c-chips--auto")
    chip = one_rule(css, ".c-chips--auto .c-chip")

    assert "display:flex" in container
    assert "flex-wrap:wrap" in container
    assert "gap:.5rem" in container
    assert "width:auto" in chip
    assert "white-space:nowrap" in chip
    assert "border-radius:9999px" in chip
    assert "min-height:2rem" in chip
    assert "min-width" not in chip


def test_empty_text_keeps_its_own_row_in_auto_chips():
    body = one_rule(compiled_css(), ".c-chips--auto p")

    assert "flex-basis:100%" in body


def test_action_buttons_get_extra_horizontal_padding_also_inside_noscript():
    css = compiled_css()

    assert "padding-inline:1.5rem" in one_rule(css, ".c-actions>.c-btn")
    assert "padding-inline:1.5rem" in one_rule(css, ".c-actions>noscript>.c-btn")


def test_row_actions_sit_side_by_side_without_wrapping():
    body = one_rule(compiled_css(), ".c-row-actions")

    assert "display:flex" in body
    assert "align-items:center" in body
    assert "flex-wrap:nowrap" in body
    assert "gap:" in body


def test_toolbar_row_stacks_below_sm_and_aligns_to_the_bottom_of_one_line_from_sm():
    css = compiled_css()
    mobile = strip_at_rule(css, SM_MEDIA)
    desktop = at_rule_body(css, SM_MEDIA)

    assert "flex-direction:column" in one_rule(mobile, ".c-row--toolbar")
    assert "flex-flow:wrap" in one_rule(desktop, ".c-row--toolbar")
    assert "align-items:flex-end" in one_rule(desktop, ".c-row--toolbar")
    assert "flex:none" in one_rule(mobile, ".c-row--toolbar>.c-field")
    assert "flex:10rem" in one_rule(desktop, ".c-row--toolbar>.c-field")
    assert "flex:none" in one_rule(css, ".c-row--toolbar>.c-actions")


def test_toolbar_form_keeps_a_gap_below():
    assert "margin-bottom:.75rem" in one_rule(compiled_css(), ".c-form--toolbar")


def test_form_is_a_column_of_fields():
    body = one_rule(compiled_css(), ".c-form")

    assert "display:flex" in body
    assert "flex-direction:column" in body


def test_component_rules_use_no_fixed_colors():
    offenders = [
        selectors.strip()
        for selectors, body in RULE_PATTERN.findall(compiled_css())
        if ".c-" in normalize_selector(selectors) and FIXED_COLOR_PATTERN.search(body)
    ]

    assert offenders == []


def test_status_bar_rule_is_gone_from_the_compiled_bundle():
    assert ".c-status-bar" not in compiled_css()


@pytest.mark.parametrize("kind", ALERT_KINDS)
def test_alert_kind_uses_its_soft_tokens_and_a_solid_left_border(kind):
    body = one_rule(compiled_css(), f".c-alert--{kind}")

    assert f"var(--c-{kind}-soft)" in body
    assert f"var(--c-{kind}-soft-foreground)" in body
    assert f"var(--c-{kind})" in body


def test_alert_has_padding_rounded_corners_and_a_left_border():
    body = one_rule(compiled_css(), ".c-alert")

    assert "padding" in body
    assert "border-radius" in body
    assert "border-left-width" in body


@pytest.mark.parametrize("kind", BADGE_KINDS)
def test_badge_kind_uses_its_soft_tokens_and_its_solid_border(kind):
    body = one_rule(compiled_css(), f".c-badge--{kind}")

    assert f"var(--c-{kind}-soft)" in body
    assert f"var(--c-{kind}-soft-foreground)" in body
    assert f"var(--c-{kind})" in body


def test_badge_is_a_small_inline_semibold_label():
    body = one_rule(compiled_css(), ".c-badge")

    assert "display:inline-block" in body
    assert "font-weight:600" in body


def test_tabs_panel_is_hidden_by_default_and_shown_for_the_checked_radio():
    css = compiled_css()

    assert "display:none" in one_rule(css, ".c-tabs__panel")
    shown = one_rule(css, ".c-tabs__radio:checked+.c-tabs__tab+.c-tabs__panel")
    assert "display:block" in shown


def test_checked_tab_uses_selected_tokens_and_a_primary_bar():
    body = one_rule(compiled_css(), ".c-tabs__radio:checked+.c-tabs__tab")

    assert "var(--c-selected)" in body
    assert "var(--c-selected-foreground)" in body
    assert "inset 0 -2px 0 var(--c-primary)" in body
    assert "font-weight:600" in body


def test_tab_label_shows_a_focus_outline_when_its_radio_has_keyboard_focus():
    body = one_rule(compiled_css(), ".c-tabs__radio:focus-visible+.c-tabs__tab")

    assert "outline:2px solid" in body
    assert "var(--c-primary)" in body or "var(--c-focus)" in body


def test_tabs_bar_wraps_and_allows_shrinking():
    css = compiled_css()

    assert "wrap" in one_rule(css, ".c-tabs")
    assert "min-width:0" in one_rule(css, ".c-tabs")
    assert "min-width:0" in one_rule(css, ".c-tabs__panel")


def test_tabs_legend_is_a_small_muted_uppercase_label_on_its_own_row():
    body = one_rule(compiled_css(), ".c-tabs legend")

    assert "font-size:.8rem" in body
    assert "text-transform:uppercase" in body
    assert "letter-spacing:" in body
    assert "font-weight:600" in body
    assert "var(--c-muted)" in body
    assert "flex-basis:100%" in body
    assert "margin-bottom:" in body


def test_tab_has_a_bottom_line_and_rounded_top_corners():
    body = one_rule(compiled_css(), ".c-tabs__tab")

    assert "var(--c-border)" in body
    assert "border-radius:.25rem .25rem 0 0" in body
    assert "white-space:nowrap" in body
    assert "cursor:pointer" in body


def test_tabs_bar_line_fills_the_rest_of_the_row():
    body = one_rule(compiled_css(), ".c-tabs:after")

    assert 'content:""' in body
    assert "flex:1" in body
    assert "var(--c-border)" in body


def test_tabs_panel_leaves_room_above_the_table_and_hides_the_radio_inputs():
    css = compiled_css()

    assert "padding-top:" in one_rule(css, ".c-tabs__panel")
    radio = one_rule(css, ".c-tabs__radio")
    assert "opacity:0" in radio
    assert "display:none" not in radio


def test_tabs_fieldset_keeps_a_gap_below():
    assert "margin-bottom:" in one_rule(compiled_css(), ".c-tabs")


def test_table_wrap_scrolls_horizontally_on_its_own():
    assert "overflow-x:auto" in one_rule(compiled_css(), ".c-table-wrap")


def test_table_cells_are_compact_with_a_bottom_line_and_bold_headers():
    css = compiled_css()

    for selector in (".c-table th", ".c-table td"):
        body = one_rule(css, selector)
        assert "var(--c-border)" in body
        assert "padding" in body
    assert "font-weight:600" in one_rule(css, ".c-table th")


def test_table_collapses_borders_and_fills_its_wrapper():
    body = one_rule(compiled_css(), ".c-table")

    assert "border-collapse:collapse" in body
    assert "width:100%" in body


def test_card_uses_surface_border_and_shadow_tokens():
    body = one_rule(compiled_css(), ".c-card")

    assert "var(--c-surface)" in body
    assert "var(--c-border)" in body
    assert "var(--c-shadow)" in body


def test_card_grid_is_one_column_below_sm_and_several_from_sm():
    css = compiled_css()
    mobile = one_rule(strip_at_rule(css, SM_MEDIA), ".c-card-grid")
    desktop = one_rule(at_rule_body(css, SM_MEDIA), ".c-card-grid")

    assert "display:grid" in mobile
    assert "grid-template-columns:1fr" in mobile
    assert "repeat(" in desktop


def test_compact_card_grid_fits_narrow_columns_from_sm_only():
    css = compiled_css()
    desktop = one_rule(at_rule_body(css, SM_MEDIA), ".c-card-grid--compact")
    desktop_base = one_rule(at_rule_body(css, SM_MEDIA), ".c-card-grid")

    assert "minmax(9rem" in desktop
    assert "minmax(14rem" in desktop_base
    assert ".c-card-grid--compact" not in strip_at_rule(css, SM_MEDIA)


def test_card_has_roomy_padding_that_grows_from_sm():
    css = compiled_css()
    mobile = one_rule(strip_at_rule(css, SM_MEDIA), ".c-card")
    desktop = one_rule(at_rule_body(css, SM_MEDIA), ".c-card")

    assert "padding:1.25rem" in mobile
    assert "padding:1.5rem" in desktop


def test_card_stack_separates_cards_and_keeps_distance_from_the_page_heading():
    body = one_rule(compiled_css(), ".c-card-stack")

    assert "gap:1.5rem" in body
    assert "margin-top:1.5rem" in body


def test_card_grid_uses_the_same_gap_as_the_stack():
    body = one_rule(strip_at_rule(compiled_css(), SM_MEDIA), ".c-card-grid")

    assert "gap:1.5rem" in body


def test_card_heading_leaves_room_before_the_content():
    body = one_rule(compiled_css(), ".c-card h2")

    assert "margin-bottom:1rem" in body


def test_nowrap_keeps_a_cell_on_one_line():
    assert "white-space:nowrap" in one_rule(compiled_css(), ".c-nowrap")


@pytest.mark.parametrize("kind", ["success", "danger", "info"])
def test_soft_button_uses_the_soft_tokens_and_the_solid_border(kind):
    css = compiled_css()
    body = one_rule(css, f".c-btn--{kind}-soft")
    hover = one_rule(css, f".c-btn--{kind}-soft:hover")

    assert f"background-color:var(--c-{kind}-soft)" in body
    assert f"color:var(--c-{kind}-soft-foreground)" in body
    assert f"border-color:var(--c-{kind})" in body
    assert f"var(--c-{kind})" in hover
    assert "opacity:1" in hover


def test_soft_buttons_share_one_minimum_width_in_rem():
    css = compiled_css()
    widths = {
        re.search(r"min-width:([\d.]+rem)", one_rule(css, f".c-btn--{kind}-soft")).group(1)
        for kind in ("success", "danger", "info")
    }

    assert len(widths) == 1


def test_cell_center_aligns_text_to_the_center():
    assert "text-align:center" in one_rule(compiled_css(), ".c-cell-center")


def test_card_header_puts_its_children_on_one_row_spread_apart():
    body = one_rule(compiled_css(), ".c-card-header")

    assert "display:flex" in body
    assert "justify-content:space-between" in body
    assert "align-items:center" in body


SOURCE_CSS = (
    Path(__file__).resolve().parents[2] / "src" / "radar_equipo" / "web" / "styles" / "app.css"
)
INCIDENTS_MARKER = "/* Incidents"
PALETTE_MARKER = "/* Palette"
INCIDENT_SELECTORS = [
    ".c-ticket-summary",
    ".c-origin-cell .c-origin-list",
    ".c-origin-status-cell .c-origin-list",
    ".c-ticket-group+.c-ticket-group",
]
INCIDENT_CLASSES = [
    "c-ticket-summary",
    "c-origin-list",
    "c-origin-status-cell",
    "c-ticket-group",
]
REMOVED_INCIDENT_CLASSES = ["c-comment-", "c-links"]
TABLE_CELL_PROPERTIES = ["padding", "border-bottom", "vertical-align", "background"]


def test_ticket_summary_column_keeps_a_minimum_width_in_rem():
    assert "min-width:24rem" in one_rule(compiled_css(), ".c-ticket-summary")


@pytest.mark.parametrize(
    "selector", [".c-origin-cell .c-origin-list", ".c-origin-status-cell .c-origin-list"]
)
def test_origin_list_is_a_column_with_a_gap_inside_both_origin_cells(selector):
    body = one_rule(compiled_css(), selector)

    assert "display:flex" in body
    assert "flex-direction:column" in body
    assert re.search(r"gap:[\d.]+rem", body)


def test_both_origin_lists_use_the_same_gap_so_lines_align():
    gaps = {
        re.search(r"gap:([\d.]+rem)", one_rule(compiled_css(), selector)).group(1)
        for selector in (".c-origin-cell .c-origin-list", ".c-origin-status-cell .c-origin-list")
    }

    assert len(gaps) == 1


def test_consecutive_ticket_groups_are_separated_by_one_and_a_half_rem():
    body = one_rule(compiled_css(), ".c-ticket-group+.c-ticket-group")

    assert "margin-top:1.5rem" in body


@pytest.mark.parametrize("selector", INCIDENT_SELECTORS)
def test_incident_rules_use_only_tokens_and_rem(selector):
    body = one_rule(compiled_css(), selector)

    assert not FIXED_COLOR_PATTERN.search(body)
    assert "px" not in body


@pytest.mark.parametrize("selector", INCIDENT_SELECTORS)
def test_incident_rules_do_not_compete_with_the_table_cells(selector):
    body = one_rule(compiled_css(), selector)
    properties = [declaration.split(":")[0] for declaration in body.split(";")]

    for forbidden in TABLE_CELL_PROPERTIES:
        assert not [name for name in properties if name.startswith(forbidden)], forbidden


@pytest.mark.parametrize("name", INCIDENT_CLASSES)
def test_incident_classes_are_not_inside_a_media_query(name):
    assert name not in at_rule_body(compiled_css(), "")


def test_incidents_source_block_has_no_literal_breakpoint():
    source = SOURCE_CSS.read_text(encoding="utf-8")

    assert INCIDENTS_MARKER in source
    block = source[source.index(INCIDENTS_MARKER) : source.index(PALETTE_MARKER)]
    assert "36rem" not in block
    assert ".c-ticket-summary" in block


@pytest.mark.parametrize("name", REMOVED_INCIDENT_CLASSES)
def test_compiled_css_has_no_rule_for_the_removed_comment_and_link_classes(name):
    assert name not in compiled_css()


@pytest.mark.parametrize("name", REMOVED_INCIDENT_CLASSES)
def test_incidents_source_block_has_no_rule_for_the_removed_classes(name):
    source = SOURCE_CSS.read_text(encoding="utf-8")

    block = source[source.index(INCIDENTS_MARKER) : source.index(PALETTE_MARKER)]
    assert name not in block


STATS_MARKER = "/* Stats"
STATS_SELECTORS = [
    ".c-stat__label",
    ".c-stat__value",
    ".c-stat__note",
    ".c-stats-results",
    ".c-stats-toolbar",
]
STATS_CLASSES = ["c-stat__label", "c-stat__value", "c-stat__note", "c-stats-results"]
CARD_OWNED_PROPERTIES = ["padding", "border", "background"]


def test_stat_label_is_a_small_muted_semibold_label():
    body = one_rule(compiled_css(), ".c-stat__label")

    assert "var(--c-muted)" in body
    assert "font-size:.8rem" in body
    assert "font-weight:600" in body
    assert "letter-spacing:.06em" in body


def test_stat_label_is_not_uppercase():
    assert "text-transform" not in one_rule(compiled_css(), ".c-stat__label")


def test_stat_value_is_a_big_bold_block_in_the_text_color():
    body = one_rule(compiled_css(), ".c-stat__value")

    assert "display:block" in body
    assert "font-size:2rem" in body
    assert "font-weight:700" in body
    assert "line-height:1.2" in body
    assert "margin-top:.25rem" in body
    assert "var(--c-text)" in body


def test_stat_note_is_a_muted_small_line_under_the_value():
    body = one_rule(compiled_css(), ".c-stat__note")

    assert "var(--c-muted)" in body
    assert "font-size:.875rem" in body
    assert "margin-top:.25rem" in body


def test_stats_results_is_a_column_with_one_and_a_half_rem_between_blocks():
    body = one_rule(compiled_css(), ".c-stats-results")

    assert "display:flex" in body
    assert "flex-direction:column" in body
    assert "gap:1.5rem" in body


def test_stats_toolbar_pushes_its_action_to_the_end():
    body = one_rule(compiled_css(), ".c-stats-toolbar")

    assert "display:flex" in body
    assert "justify-content:flex-end" in body


@pytest.mark.parametrize("selector", STATS_SELECTORS)
def test_stats_rules_use_only_tokens_and_rem(selector):
    body = one_rule(compiled_css(), selector)

    assert not FIXED_COLOR_PATTERN.search(body)
    assert "px" not in body


@pytest.mark.parametrize("name", STATS_CLASSES)
def test_stats_classes_are_not_inside_a_media_query(name):
    assert name in compiled_css()
    assert name not in at_rule_body(compiled_css(), "")


def test_stat_card_leaves_padding_border_and_background_to_the_card():
    css = compiled_css()
    bodies = rule_bodies(css, ".c-stat")

    assert bodies
    assert ".c-stat__value" in css
    for body in bodies:
        properties = [item.split(":")[0] for item in body.split(";")]
        for forbidden in CARD_OWNED_PROPERTIES:
            assert not [name for name in properties if name.startswith(forbidden)], forbidden


NOTICE = ".c-card.c-notice"
NOTICE_TONE_TOKENS = {
    "danger": ("danger", "danger"),
    "accent": ("accent", "accent"),
    "warning": ("warning", "warning-strong"),
}
NOTICE_RULE_SELECTORS = [
    NOTICE,
    ".c-notice .c-stat__value",
    ".c-notice .c-stat__note",
    *[f".c-notice.c-notice--{tone}" for tone in NOTICE_TONE_TOKENS],
    *[
        f".c-notice--{tone} {part}"
        for tone in NOTICE_TONE_TOKENS
        for part in (".c-notice__heading", ".c-stat__value")
    ],
]
NOTICE_CLASS_PATTERN = re.compile(r"\.(c-notice--[a-z0-9-]+)")


def declarations(body: str) -> dict[str, str]:
    """Return the property -> value pairs of a rule body."""
    pairs = (item.split(":", 1) for item in body.split(";") if item)
    return {name.strip(): value.strip() for name, value in pairs}


def test_notice_has_the_notice_background_and_text_colors():
    properties = declarations(one_rule(compiled_css(), NOTICE))

    assert properties["background-color"] == "var(--c-report-notice)"
    assert properties["color"] == "var(--c-report-notice-text)"


def test_notice_has_no_shadow():
    assert declarations(one_rule(compiled_css(), NOTICE))["box-shadow"] == "none"


def test_notice_has_no_border_but_the_left_one():
    properties = declarations(one_rule(compiled_css(), NOTICE))

    top, right, bottom, left = properties["border-width"].split()
    assert (top, right, bottom) == ("0", "0", "0")
    assert left != "0"


def test_notice_left_border_is_a_quarter_rem_wide():
    properties = declarations(one_rule(compiled_css(), NOTICE))

    assert properties["border-width"].split()[-1] == ".25rem"


def test_notice_left_border_is_solid():
    assert declarations(one_rule(compiled_css(), NOTICE))["border-left-style"] == "solid"


@pytest.mark.parametrize("tone", NOTICE_TONE_TOKENS)
def test_notice_tone_colors_its_border(tone):
    body = one_rule(compiled_css(), f".c-notice.c-notice--{tone}")

    assert declarations(body)["border-left-color"] == f"var(--c-report-{tone})"


@pytest.mark.parametrize(("tone", "tokens"), NOTICE_TONE_TOKENS.items())
@pytest.mark.parametrize("part", [".c-notice__heading", ".c-stat__value"])
def test_notice_tone_colors_the_heading_and_the_figure(tone, tokens, part):
    body = one_rule(compiled_css(), f".c-notice--{tone} {part}")

    assert declarations(body)["color"] == f"var(--c-report-{tokens[1]})"


def test_notice_figure_is_smaller_than_a_card_figure():
    body = one_rule(compiled_css(), ".c-notice .c-stat__value")

    assert declarations(body)["font-size"] == "1.3333rem"


def test_notice_note_uses_the_card_note_color():
    body = one_rule(compiled_css(), ".c-notice .c-stat__note")

    assert declarations(body)["color"] == "var(--c-report-card-note)"


def test_notice_tone_classes_are_exactly_the_tones_of_the_kind_cards():
    classes = set(NOTICE_CLASS_PATTERN.findall(compiled_css()))

    assert classes == {f"c-notice--{tone}" for tone in set(KIND_CARD_TONES.values())}


@pytest.mark.parametrize("selector", NOTICE_RULE_SELECTORS)
def test_notice_rules_use_only_tokens_and_rem(selector):
    body = one_rule(compiled_css(), selector)

    assert not FIXED_COLOR_PATTERN.search(body)
    assert "px" not in body


@pytest.mark.parametrize("selector", NOTICE_RULE_SELECTORS)
def test_notice_rules_are_not_inside_a_media_query(selector):
    assert rule_bodies(strip_at_rule(compiled_css(), ""), selector)
    assert not rule_bodies(at_rule_body(compiled_css(), ""), selector)


STAT = ".c-stat"
FLAT_TONES = ("primary", "success", "neutral", "warning", "danger", "accent")
STATE_TONES = ("development", "qa", "blocked")
STAT_PARTS = {"value": ".c-stat__value", "label": ".c-stat__label", "note": ".c-stat__note"}
STAT_CLASS_PATTERN = re.compile(r"\.(c-stat--[a-z0-9-]+)")
STAT_RULE_SELECTORS = [
    *[f".c-stat.c-stat--{tone}" for tone in (*FLAT_TONES, *STATE_TONES)],
    *[
        f".c-stat--{tone} {part}"
        for tone in (*FLAT_TONES, *STATE_TONES)
        for part in STAT_PARTS.values()
    ],
]


def test_stat_card_text_is_centered():
    assert declarations(one_rule(compiled_css(), STAT))["text-align"] == "center"


def test_stat_value_is_a_two_rem_bold_block():
    properties = declarations(one_rule(compiled_css(), ".c-stat__value"))

    assert properties["font-size"] == "2rem"
    assert properties["font-weight"] == "700"
    assert properties["display"] == "block"


@pytest.mark.parametrize("tone", FLAT_TONES)
def test_flat_tone_card_has_the_report_card_background(tone):
    assert (
        declarations(one_rule(compiled_css(), f".c-stat.c-stat--{tone}"))["background-color"]
        == "var(--c-report-card)"
    )


@pytest.mark.parametrize("tone", FLAT_TONES)
def test_flat_tone_card_has_the_report_card_border(tone):
    assert (
        declarations(one_rule(compiled_css(), f".c-stat.c-stat--{tone}"))["border-color"]
        == "var(--c-report-card)"
    )


@pytest.mark.parametrize("tone", FLAT_TONES)
def test_flat_tone_colors_the_figure_with_its_report_color(tone):
    body = one_rule(compiled_css(), f".c-stat--{tone} .c-stat__value")

    assert declarations(body)["color"] == f"var(--c-report-{tone})"


@pytest.mark.parametrize("tone", FLAT_TONES)
def test_flat_tone_label_uses_the_card_label_color(tone):
    body = one_rule(compiled_css(), f".c-stat--{tone} .c-stat__label")

    assert declarations(body)["color"] == "var(--c-report-card-label)"


@pytest.mark.parametrize("tone", FLAT_TONES)
def test_flat_tone_note_uses_the_card_note_color(tone):
    body = one_rule(compiled_css(), f".c-stat--{tone} .c-stat__note")

    assert declarations(body)["color"] == "var(--c-report-card-note)"


@pytest.mark.parametrize("tone", STATE_TONES)
def test_state_tone_card_has_its_soft_background(tone):
    body = one_rule(compiled_css(), f".c-stat.c-stat--{tone}")

    assert declarations(body)["background-color"] == f"var(--c-report-{tone}-soft)"


@pytest.mark.parametrize("tone", STATE_TONES)
def test_state_tone_card_has_its_border(tone):
    body = one_rule(compiled_css(), f".c-stat.c-stat--{tone}")

    assert declarations(body)["border-color"] == f"var(--c-report-{tone}-border)"


@pytest.mark.parametrize("tone", STATE_TONES)
@pytest.mark.parametrize("part", STAT_PARTS)
def test_state_tone_colors_the_figure_label_and_note_with_its_text_color(tone, part):
    body = one_rule(compiled_css(), f".c-stat--{tone} {STAT_PARTS[part]}")

    assert declarations(body)["color"] == f"var(--c-report-{tone}-text)"


def test_stat_tone_classes_are_exactly_the_card_tones():
    classes = set(STAT_CLASS_PATTERN.findall(compiled_css()))

    assert classes == {f"c-stat--{tone}" for tone in CardTone}


@pytest.mark.parametrize("selector", STAT_RULE_SELECTORS)
def test_stat_tone_rules_use_only_tokens_and_rem(selector):
    body = one_rule(compiled_css(), selector)

    assert not FIXED_COLOR_PATTERN.search(body)
    assert "px" not in body


@pytest.mark.parametrize("selector", [STAT, *STAT_RULE_SELECTORS])
def test_stat_rules_are_not_inside_a_media_query(selector):
    assert rule_bodies(strip_at_rule(compiled_css(), ""), selector)
    assert not rule_bodies(at_rule_body(compiled_css(), ""), selector)


STATS_HEADING = ".c-stats-heading"


def test_stats_heading_is_bold_primary_text():
    properties = declarations(one_rule(compiled_css(), STATS_HEADING))

    assert properties["color"] == "var(--c-report-primary)"
    assert properties["font-weight"] == "700"


def test_stats_heading_has_a_two_pixel_soft_primary_line_below():
    properties = declarations(one_rule(compiled_css(), STATS_HEADING))

    assert properties["border-bottom"] == "2px solid var(--c-report-primary-soft)"


def test_stats_heading_keeps_half_a_rem_between_the_text_and_the_line():
    assert declarations(one_rule(compiled_css(), STATS_HEADING))["padding-bottom"] == ".5rem"


def test_stats_heading_uses_only_tokens_and_is_not_inside_a_media_query():
    body = one_rule(compiled_css(), STATS_HEADING)

    assert not FIXED_COLOR_PATTERN.search(body)
    assert rule_bodies(strip_at_rule(compiled_css(), ""), STATS_HEADING)
    assert not rule_bodies(at_rule_body(compiled_css(), ""), STATS_HEADING)


def test_stats_source_block_sits_before_the_palette_without_a_literal_breakpoint():
    source = SOURCE_CSS.read_text(encoding="utf-8")

    assert STATS_MARKER in source
    assert source.index(STATS_MARKER) < source.index(PALETTE_MARKER)
    block = source[source.index(STATS_MARKER) : source.index(PALETTE_MARKER)]
    assert "36rem" not in block
    assert ".c-stat__value" in block


TABLE_CELL = ".c-table td"
TABLE_HEADER = ".c-table th"
STATS_TOTAL = ".c-table .c-stats-total"
STATS_FINISHED = ".c-table .c-stats-finished"
STATS_TOTAL_ROW_CELL = ".c-table .c-stats-total-row td"
STATS_TOTAL_ROW_HEADER = ".c-table .c-stats-total-row th"
INHERITED_BACKGROUND = "inherit"
SPECIFICITY_CLASS = re.compile(r"\.[\w-]+")
SPECIFICITY_ELEMENT = re.compile(r"(?:^|[\s>+~])([a-z][\w-]*)")


def specificity(selector: str) -> tuple[int, int]:
    """Return the (classes, elements) specificity of a selector without ids or pseudo-classes."""
    return (
        len(SPECIFICITY_CLASS.findall(selector)),
        len(SPECIFICITY_ELEMENT.findall(selector)),
    )


def test_stats_total_column_is_bold_primary_report_blue():
    assert declarations(one_rule(compiled_css(), STATS_TOTAL))["color"] == "var(--c-report-primary)"


def test_stats_total_column_is_bold():
    assert declarations(one_rule(compiled_css(), STATS_TOTAL))["font-weight"] == "700"


def test_stats_finished_column_is_report_green():
    assert (
        declarations(one_rule(compiled_css(), STATS_FINISHED))["color"] == "var(--c-report-success)"
    )


def test_stats_finished_column_is_bold():
    assert declarations(one_rule(compiled_css(), STATS_FINISHED))["font-weight"] == "700"


def test_stats_total_row_cells_are_bold():
    assert declarations(one_rule(compiled_css(), STATS_TOTAL_ROW_CELL))["font-weight"] == "700"


def test_stats_total_row_header_is_bold():
    assert declarations(one_rule(compiled_css(), STATS_TOTAL_ROW_HEADER))["font-weight"] == "700"


def test_stats_total_row_header_uses_the_text_color():
    assert (
        declarations(one_rule(compiled_css(), STATS_TOTAL_ROW_HEADER))["color"] == "var(--c-text)"
    )


def test_stats_total_row_header_is_not_uppercase():
    properties = declarations(one_rule(compiled_css(), STATS_TOTAL_ROW_HEADER))

    assert properties["text-transform"] == "none"


def test_stats_total_row_header_has_normal_letter_spacing():
    properties = declarations(one_rule(compiled_css(), STATS_TOTAL_ROW_HEADER))

    assert properties["letter-spacing"] == "normal"


def test_stats_total_row_header_takes_the_font_size_of_a_cell():
    assert declarations(one_rule(compiled_css(), STATS_TOTAL_ROW_HEADER))["font-size"] == "inherit"


def test_stats_total_row_header_has_no_header_shading():
    properties = declarations(one_rule(compiled_css(), STATS_TOTAL_ROW_HEADER))

    assert properties["background-color"] == INHERITED_BACKGROUND


@pytest.mark.parametrize(
    ("selector", "table_rule"),
    [
        (STATS_TOTAL, TABLE_CELL),
        (STATS_FINISHED, TABLE_CELL),
        (STATS_TOTAL_ROW_CELL, TABLE_CELL),
        (STATS_TOTAL_ROW_HEADER, TABLE_HEADER),
    ],
)
def test_stats_table_rules_beat_the_table_cell_rules_in_specificity(selector, table_rule):
    assert rule_bodies(compiled_css(), selector)
    assert specificity(selector) > specificity(table_rule)


@pytest.mark.parametrize(
    "selector", [STATS_TOTAL, STATS_FINISHED, STATS_TOTAL_ROW_CELL, STATS_TOTAL_ROW_HEADER]
)
def test_stats_table_rules_are_not_inside_a_media_query(selector):
    assert rule_bodies(strip_at_rule(compiled_css(), ""), selector)
    assert not rule_bodies(at_rule_body(compiled_css(), ""), selector)


BARS = ".c-bars"
BAR = ".c-bar"
BAR_LABEL = ".c-bar__label"
BAR_TRACK = ".c-bar__track"
BAR_FILL = ".c-bar__fill"
BAR_VALUE = ".c-bar__value"
BAR_FILL_AI = ".c-bar__fill-ai"
BAR_FIGURES = ".c-bar__figures"
BAR_VALUE_AI = ".c-bar__value--ai"
OLD_BAR_AI = ".c-bar__ai"
BAR_SELECTORS = [
    BARS,
    BAR,
    BAR_LABEL,
    BAR_TRACK,
    BAR_FILL,
    BAR_VALUE,
    BAR_FILL_AI,
    BAR_FIGURES,
    BAR_VALUE_AI,
]
BAR_COLUMNS = re.compile(r"^minmax\(0,\s?\d+(\.\d+)?rem\) 1fr auto$")
PIXEL_VALUE = re.compile(r"[\d.]px\b")


def test_bar_is_a_grid_of_label_track_and_figure_columns():
    properties = declarations(one_rule(compiled_css(), BAR))

    assert properties["display"] == "grid"
    assert BAR_COLUMNS.match(properties["grid-template-columns"])


def test_bar_label_column_is_capped_in_rem_and_the_track_takes_the_rest():
    columns = declarations(one_rule(compiled_css(), BAR))["grid-template-columns"]

    assert "rem" in columns.split(" 1fr")[0]
    assert columns.endswith("1fr auto")


def test_bar_centers_its_columns_vertically():
    assert declarations(one_rule(compiled_css(), BAR))["align-items"] == "center"


def test_bar_keeps_three_quarters_of_a_rem_between_its_columns():
    assert declarations(one_rule(compiled_css(), BAR))["gap"] == ".75rem"


def test_bar_fill_uses_the_report_primary_token():
    assert declarations(one_rule(compiled_css(), BAR_FILL))["fill"] == "var(--c-report-primary)"


def test_bar_track_is_sixteen_pixels_tall_in_rem():
    assert declarations(one_rule(compiled_css(), BAR_TRACK))["height"] == "1.0667rem"


def test_bar_track_fills_its_column():
    assert declarations(one_rule(compiled_css(), BAR_TRACK))["width"] == "100%"


def test_bar_value_uses_the_report_primary_token():
    assert declarations(one_rule(compiled_css(), BAR_VALUE))["color"] == "var(--c-report-primary)"


def test_bar_value_is_bold():
    assert declarations(one_rule(compiled_css(), BAR_VALUE))["font-weight"] == "700"


def test_bar_ai_fill_uses_the_report_success_token():
    assert declarations(one_rule(compiled_css(), BAR_FILL_AI))["fill"] == "var(--c-report-success)"


def test_bar_ai_value_is_green_and_bold():
    properties = declarations(one_rule(compiled_css(), BAR_VALUE_AI))

    assert properties["color"] == "var(--c-report-success)"
    assert properties["font-weight"] == "700"


def test_the_old_ai_text_rule_is_gone():
    assert not rule_bodies(compiled_css(), OLD_BAR_AI)


def test_bar_figures_never_wrap():
    assert declarations(one_rule(compiled_css(), BAR_FIGURES))["white-space"] == "nowrap"


def test_bar_label_never_wraps():
    assert declarations(one_rule(compiled_css(), BAR_LABEL))["white-space"] == "nowrap"


def test_bar_label_clips_a_long_name_with_an_ellipsis():
    properties = declarations(one_rule(compiled_css(), BAR_LABEL))

    assert properties["overflow"] == "hidden"
    assert properties["text-overflow"] == "ellipsis"


def test_bars_is_a_list_without_bullets_margin_or_padding():
    properties = declarations(one_rule(compiled_css(), BARS))

    assert properties["list-style"] == "none"
    assert properties["margin"] == "0"
    assert properties["padding"] == "0"


def test_bars_stack_their_rows_with_half_a_rem_between_them():
    properties = declarations(one_rule(compiled_css(), BARS))

    assert properties["display"] == "flex"
    assert properties["flex-direction"] == "column"
    assert properties["gap"] == ".5rem"


@pytest.mark.parametrize("selector", BAR_SELECTORS)
def test_bar_rules_use_only_tokens_and_rem(selector):
    body = one_rule(compiled_css(), selector)

    assert not FIXED_COLOR_PATTERN.search(body)
    assert not PIXEL_VALUE.search(body)


@pytest.mark.parametrize("selector", BAR_SELECTORS)
def test_bar_rules_are_not_inside_a_media_query(selector):
    assert rule_bodies(strip_at_rule(compiled_css(), ""), selector)
    assert not rule_bodies(at_rule_body(compiled_css(), ""), selector)


MENU_Z_INDEX = 10
DIALOG_BORDER_PATTERN = re.compile(r"border:1px solid var\(--c-border\)")


def test_the_action_dialog_is_fixed_above_the_menu_and_uses_tokens_and_rem():
    body = one_rule(compiled_css(), ".c-dialog")
    z_index = re.search(r"z-index:(\d+)", body)

    assert "position:fixed" in body
    assert z_index is not None
    assert int(z_index.group(1)) > MENU_Z_INDEX
    assert "var(--c-surface)" in body
    assert "var(--c-shadow)" in body
    assert DIALOG_BORDER_PATTERN.search(body)
    assert not FIXED_COLOR_PATTERN.search(body)
    assert "px" not in body.replace("1px solid", "")


def test_an_empty_container_of_the_card_stack_takes_no_space():
    assert "display:none" in one_rule(compiled_css(), ".c-card-stack>:empty")


def test_the_row_actions_of_a_centered_cell_are_centered():
    body = one_rule(compiled_css(), ".c-cell-center>.c-row-actions")

    assert "justify-content:center" in body
    assert not FIXED_COLOR_PATTERN.search(body)
    assert "px" not in body


def test_the_action_dialog_scrolls_when_it_is_taller_than_the_window():
    body = one_rule(compiled_css(), ".c-dialog")

    assert re.search(r"max-height:calc\(100vh - [\d.]+rem\)", body)
    assert "overflow-y:auto" in body


def test_icon_button_is_a_fixed_size_square_without_the_soft_minimum_width():
    css = compiled_css()
    body = declarations(one_rule(css, ".c-btn--icon"))

    assert re.fullmatch(r"[\d.]+rem", body["width"])
    assert body["width"] == body["height"]
    assert body["min-width"] == body["width"]
    assert body["padding"] == "0"
    assert not FIXED_COLOR_PATTERN.search(one_rule(css, ".c-btn--icon"))


def test_icon_actions_reserve_three_equal_fixed_slots_and_place_each_action_in_its_own():
    css = compiled_css()
    grid = declarations(one_rule(css, ".c-icon-actions"))

    assert grid["display"] == "grid"
    assert re.fullmatch(r"repeat\(3, ?[\d.]+rem\)", grid["grid-template-columns"])
    assert grid["justify-content"] == "center"
    assert "grid-column:1" in one_rule(css, ".c-icon-actions>.c-action-slot-1")
    assert "grid-column:2" in one_rule(css, ".c-icon-actions>.c-action-slot-2")
    assert "grid-column:3" in one_rule(css, ".c-icon-actions>.c-action-slot-3")
    assert not FIXED_COLOR_PATTERN.search(one_rule(css, ".c-icon-actions>.c-action-slot-3"))
    assert "px" not in one_rule(css, ".c-icon-actions>.c-action-slot-3")
    assert "px" not in one_rule(css, ".c-icon-actions")
