"""Inline styles of the e-mail summary: the only place with fixed colors outside ``app.css``.

``PALETTE`` is the own palette of the e-mail (the colors of the approved reference, with a few
grays and ambers darkened); a test checks the WCAG AA contrast of every text/background pair in
use. Sizes use ``px`` and system fonts because many mail clients ignore ``rem`` and web fonts.
Every constant goes inside a double-quoted ``style`` attribute, so none has quotes of any kind.
"""

from radar_equipo.web.stats_jira_view import ALERT_DANGER, ALERT_WARNING, CardTone

PALETTE: dict[str, str] = {
    "primary": "#0b5394",
    "on-primary": "#ffffff",
    "primary-soft": "#e8f0fa",
    "surface": "#ffffff",
    "surface-alt": "#f7f9fc",
    "frame": "#dde3ea",
    "row-border": "#eeeeee",
    "text": "#333333",
    "label": "#444444",
    "secondary": "#555555",
    "muted": "#666666",
    "neutral": "#888888",
    "success": "#38761d",
    "warning": "#b45f06",
    "warning-strong": "#9c5205",
    "danger": "#cc0000",
    "accent": "#674ea7",
    "development-soft": "#fff2cc",
    "development-border": "#f1c232",
    "development-text": "#7f6000",
    "qa-soft": "#d9ead3",
    "qa-border": "#93c47d",
    "qa-text": "#274e13",
    "blocked-soft": "#f4cccc",
    "blocked-border": "#e06666",
    "blocked-text": "#990000",
}

NORMAL_TEXT_MIN_CONTRAST = 4.5
LARGE_TEXT_MIN_CONTRAST = 3.0

_NORMAL_TEXT_PAIRS: tuple[tuple[str, str, float], ...] = (
    (PALETTE["on-primary"], PALETTE["primary"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["primary"], PALETTE["surface"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["primary"], PALETTE["primary-soft"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["text"], PALETTE["surface"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["text"], PALETTE["primary-soft"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["label"], PALETTE["primary-soft"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["secondary"], PALETTE["surface"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["muted"], PALETTE["surface"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["muted"], PALETTE["primary-soft"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["muted"], PALETTE["surface-alt"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["text"], PALETTE["surface-alt"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["success"], PALETTE["surface"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["success"], PALETTE["primary-soft"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["warning-strong"], PALETTE["surface-alt"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["danger"], PALETTE["surface-alt"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["accent"], PALETTE["surface-alt"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["development-text"], PALETTE["development-soft"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["qa-text"], PALETTE["qa-soft"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["blocked-text"], PALETTE["blocked-soft"], NORMAL_TEXT_MIN_CONTRAST),
)

FONT_FAMILY = "Segoe UI, Arial, sans-serif"
BORDER_WIDTH = "1px"
HEADER_BORDER_WIDTH = "2px"
ALERT_BORDER_WIDTH = "4px"
CONTAINER_RADIUS = "10px"

BODY = (
    f"margin: 0; padding: 16px; font-family: {FONT_FAMILY}; font-size: 14px; "
    f"color: {PALETTE['text']}; background-color: {PALETTE['surface']};"
)
CONTAINER = (
    f"width: 640px; max-width: 100%; margin: 0 auto; border-collapse: separate; "
    f"background-color: {PALETTE['surface']}; border: {BORDER_WIDTH} solid {PALETTE['frame']}; "
    f"border-radius: {CONTAINER_RADIUS};"
)
HEADER_CELL = (
    f"padding: 22px 24px; font-family: {FONT_FAMILY}; "
    f"background-color: {PALETTE['primary']}; color: {PALETTE['on-primary']}; "
    f"border-radius: {CONTAINER_RADIUS} {CONTAINER_RADIUS} 0 0;"
)
BRAND = f"font-size: 12px; letter-spacing: 1px; color: {PALETTE['on-primary']};"
TITLE = f"margin: 4px 0 0 0; font-size: 22px; font-weight: 700; color: {PALETTE['on-primary']};"
SUBTITLE = f"margin: 4px 0 0 0; font-size: 13px; color: {PALETTE['on-primary']};"
BLOCK_CELL = f"padding: 0 24px 8px 24px; font-family: {FONT_FAMILY};"
SECTION_HEADING = (
    f"margin: 0; padding: 22px 0 8px 0; font-size: 16px; font-weight: 700; "
    f"color: {PALETTE['primary']}; "
    f"border-bottom: {HEADER_BORDER_WIDTH} solid {PALETTE['primary-soft']};"
)
TABLE = f"border-collapse: collapse; width: 100%; border: {BORDER_WIDTH} solid {PALETTE['frame']};"
TH = (
    f"padding: 6px 10px; text-align: left; font-size: 11px; font-weight: 600; "
    f"text-transform: uppercase; color: {PALETTE['muted']}; "
    f"border-bottom: {HEADER_BORDER_WIDTH} solid {PALETTE['primary-soft']};"
)


def _cell_style(color: str, *, bold: bool = False, left: bool = False) -> str:
    """Return the style of a table cell: compact padding, 13 px text and the row separator.

    Args:
        color: Text color of the cell.
        bold: Whether the text is bold.
        left: Whether the text is aligned to the left.

    Returns:
        The inline ``style`` value.
    """
    return (
        f"padding: 6px 10px; {'text-align: left; ' if left else ''}font-size: 13px; "
        f"{'font-weight: 700; ' if bold else ''}color: {color}; "
        f"border-bottom: {BORDER_WIDTH} solid {PALETTE['row-border']};"
    )


TD = _cell_style(PALETTE["text"])
TD_TOTAL_ROW = _cell_style(PALETTE["text"], bold=True)
TD_TOTAL = _cell_style(PALETTE["primary"], bold=True)
TD_FINISHED = _cell_style(PALETTE["success"], bold=True)
TH_ROW = _cell_style(PALETTE["text"], bold=True, left=True)
KEY_LINK = f"color: {PALETTE['primary']}; text-decoration: underline;"
BAR_HEIGHT = "16px"
BAR_RADIUS = "3px"
BAR_LABEL_WIDTH = "130px"
BAR_TABLE = "border-collapse: collapse; width: 100%;"
BAR_CELL = "width: 100%;"
BAR_ROW_LABEL = (
    f"width: {BAR_LABEL_WIDTH}; padding: 4px 10px 4px 0; font-size: 13px; white-space: nowrap; "
    f"color: {PALETTE['text']}; border-bottom: {BORDER_WIDTH} solid {PALETTE['row-border']};"
)


def _bar_style(color: str) -> str:
    """Return the style of one part of a horizontal bar.

    Args:
        color: Background color of the part.

    Returns:
        The inline ``style`` value.
    """
    return (
        f"height: {BAR_HEIGHT}; font-size: 0; line-height: {BAR_HEIGHT}; "
        f"background-color: {color}; border-radius: {BAR_RADIUS};"
    )


BAR = _bar_style(PALETTE["primary"])
BAR_AI = _bar_style(PALETTE["success"])


def _bar_value_style(color: str) -> str:
    """Return the style of the figure at the end of a horizontal bar.

    Args:
        color: Text color of the figure.

    Returns:
        The inline ``style`` value.
    """
    return (
        f"padding-left: 8px; font-size: 13px; font-weight: 700; color: {color}; "
        f"white-space: nowrap;"
    )


BAR_VALUE = _bar_value_style(PALETTE["primary"])
BAR_AI_VALUE = _bar_value_style(PALETTE["success"])
NOTE = f"font-size: 13px; color: {PALETTE['muted']};"
CARD_RADIUS = "8px"
CARD_PADDING = "5px"
CARD_HEIGHT = "118px"
CARD_FIGURE_SIZE = "30px"
CARD_ROW = "table-layout: fixed; width: 100%; border-collapse: collapse;"
CARD_CELL = f"padding: {CARD_PADDING}; vertical-align: top;"
CARD_INNER = (
    f"height: {CARD_HEIGHT}; padding: 10px 6px; font-family: {FONT_FAMILY}; "
    f"text-align: center; vertical-align: middle;"
)


def _plain_tone(value: str) -> dict[str, str]:
    """Return the colors of a flat tone: soft blue box and a figure of its own color."""
    soft = PALETTE["primary-soft"]
    return {
        "background": soft,
        "border": soft,
        "value": value,
        "label": PALETTE["label"],
        "note": PALETTE["muted"],
    }


def _colored_tone(name: str) -> dict[str, str]:
    """Return the colors of a tone with its own background, border and text colors."""
    text = PALETTE[f"{name}-text"]
    return {
        "background": PALETTE[f"{name}-soft"],
        "border": PALETTE[f"{name}-border"],
        "value": text,
        "label": text,
        "note": text,
    }


CARD_TONES: dict[CardTone, dict[str, str]] = {
    CardTone.PRIMARY: _plain_tone(PALETTE["primary"]),
    CardTone.SUCCESS: _plain_tone(PALETTE["success"]),
    CardTone.NEUTRAL: _plain_tone(PALETTE["neutral"]),
    CardTone.WARNING: _plain_tone(PALETTE["warning"]),
    CardTone.DANGER: _plain_tone(PALETTE["danger"]),
    CardTone.ACCENT: _plain_tone(PALETTE["accent"]),
    CardTone.DEVELOPMENT: _colored_tone("development"),
    CardTone.QA: _colored_tone("qa"),
    CardTone.BLOCKED: _colored_tone("blocked"),
}
CARD_BOX_STYLES: dict[CardTone, str] = {
    tone: (
        f"width: 100%; border-collapse: separate; background-color: {colors['background']}; "
        f"border: {BORDER_WIDTH} solid {colors['border']}; border-radius: {CARD_RADIUS};"
    )
    for tone, colors in CARD_TONES.items()
}
CARD_VALUE_STYLES: dict[CardTone, str] = {
    tone: f"font-size: {CARD_FIGURE_SIZE}; font-weight: 700; color: {colors['value']};"
    for tone, colors in CARD_TONES.items()
}
CARD_LABEL_STYLES: dict[CardTone, str] = {
    tone: f"font-size: 12px; color: {colors['label']};" for tone, colors in CARD_TONES.items()
}
CARD_NOTE_STYLES: dict[CardTone, str] = {
    tone: f"padding-top: 4px; font-size: 10px; color: {colors['note']};"
    for tone, colors in CARD_TONES.items()
}
LARGE_FIGURE_PAIRS: tuple[tuple[str, str, float], ...] = tuple(
    (colors["value"], colors["background"], LARGE_TEXT_MIN_CONTRAST)
    for colors in CARD_TONES.values()
)
CONTRAST_PAIRS: tuple[tuple[str, str, float], ...] = _NORMAL_TEXT_PAIRS + LARGE_FIGURE_PAIRS
_ALERT_COLORS: dict[str, str] = {ALERT_DANGER: PALETTE["danger"], ALERT_WARNING: PALETTE["warning"]}


def _accent_box_style(padding: str, border_color: str, font_size: str = "") -> str:
    """Return the style of a light box with the given padding and a colored left border."""
    return (
        f"padding: {padding}; {font_size}background-color: {PALETTE['surface-alt']}; "
        f"color: {PALETTE['text']}; "
        f"border-left: {ALERT_BORDER_WIDTH} solid {border_color};"
    )


def _alert_style(kind: str) -> str:
    """Return the inline style of an alert: notice background, text and a colored left border."""
    return _accent_box_style("8px 12px", _ALERT_COLORS[kind])


ALERT_STYLES: dict[str, str] = {kind: _alert_style(kind) for kind in _ALERT_COLORS}
DANGER_ALERT = ALERT_STYLES[ALERT_DANGER]
_NOTICE_BORDER_COLORS: dict[CardTone, str] = {
    CardTone.DANGER: PALETTE["danger"],
    CardTone.ACCENT: PALETTE["accent"],
    CardTone.WARNING: PALETTE["warning"],
}
_NOTICE_TEXT_COLORS: dict[CardTone, str] = {
    CardTone.DANGER: PALETTE["danger"],
    CardTone.ACCENT: PALETTE["accent"],
    CardTone.WARNING: PALETTE["warning-strong"],
}
NOTICE_STYLES: dict[CardTone, str] = {
    tone: _accent_box_style("10px 14px", border, font_size="font-size: 13px; ")
    for tone, border in _NOTICE_BORDER_COLORS.items()
}
NOTICE_HEADING_STYLES: dict[CardTone, str] = {
    tone: f"margin: 0; font-size: 14px; font-weight: 700; color: {color};"
    for tone, color in _NOTICE_TEXT_COLORS.items()
}
NOTICE_TOTAL_STYLES: dict[CardTone, str] = {
    tone: f"font-size: 20px; font-weight: 700; color: {color};"
    for tone, color in _NOTICE_TEXT_COLORS.items()
}
NOTICE_TABLE = f"{TABLE} margin-top: 8px; background-color: {PALETTE['surface']};"
