"""Inline styles of the e-mail summary: the only place with fixed colors outside ``app.css``.

``PALETTE`` is the own palette of the e-mail (the colors of the approved reference, with a few
grays and ambers darkened); a test checks the WCAG AA contrast of every text/background pair in
use. Sizes use ``px`` and system fonts because many mail clients ignore ``rem`` and web fonts.
Every constant goes inside a double-quoted ``style`` attribute, so none has quotes of any kind.
"""

from radar_equipo.web.stats_jira_view import ALERT_DANGER, ALERT_WARNING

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

CONTRAST_PAIRS: tuple[tuple[str, str, float], ...] = (
    (PALETTE["on-primary"], PALETTE["primary"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["primary"], PALETTE["surface"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["primary-soft"], PALETTE["primary"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["primary"], PALETTE["primary-soft"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["text"], PALETTE["surface"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["text"], PALETTE["primary-soft"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["label"], PALETTE["primary-soft"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["secondary"], PALETTE["surface"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["muted"], PALETTE["surface"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["muted"], PALETTE["primary-soft"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["muted"], PALETTE["surface-alt"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["success"], PALETTE["surface"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["success"], PALETTE["primary-soft"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["warning-strong"], PALETTE["surface-alt"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["danger"], PALETTE["surface-alt"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["accent"], PALETTE["surface-alt"], NORMAL_TEXT_MIN_CONTRAST),
    (PALETTE["warning"], PALETTE["primary-soft"], LARGE_TEXT_MIN_CONTRAST),
    (PALETTE["neutral"], PALETTE["primary-soft"], LARGE_TEXT_MIN_CONTRAST),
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
SUBTITLE = f"margin: 4px 0 0 0; font-size: 13px; color: {PALETTE['primary-soft']};"
BLOCK_CELL = f"padding: 0 24px 8px 24px; font-family: {FONT_FAMILY};"
SECTION_HEADING = (
    f"margin: 20px 0 8px 0; font-size: 17px; font-weight: 700; color: {PALETTE['primary']}; "
    f"border-bottom: {HEADER_BORDER_WIDTH} solid {PALETTE['primary-soft']};"
)
TABLE = f"border-collapse: collapse; width: 100%; border: {BORDER_WIDTH} solid {PALETTE['frame']};"
TH = (
    f"padding: 6px 10px; text-align: left; font-size: 12px; font-weight: 600; "
    f"color: {PALETTE['muted']}; "
    f"border-bottom: {HEADER_BORDER_WIDTH} solid {PALETTE['primary-soft']};"
)
TD = (
    f"padding: 6px 10px; font-size: 14px; color: {PALETTE['text']}; "
    f"border-bottom: {BORDER_WIDTH} solid {PALETTE['row-border']};"
)
CARD_LABEL = f"font-size: 12px; font-weight: 600; color: {PALETTE['label']};"
CARD_VALUE = f"font-size: 28px; font-weight: 700; color: {PALETTE['text']};"
NOTE = f"font-size: 13px; color: {PALETTE['muted']};"
_ALERT_COLORS: dict[str, str] = {ALERT_DANGER: PALETTE["danger"], ALERT_WARNING: PALETTE["warning"]}


def _alert_style(kind: str) -> str:
    """Return the inline style of an alert: notice background, text and a colored left border."""
    return (
        f"padding: 8px 12px; background-color: {PALETTE['surface-alt']}; "
        f"color: {PALETTE['text']}; "
        f"border-left: {ALERT_BORDER_WIDTH} solid {_ALERT_COLORS[kind]};"
    )


ALERT_STYLES: dict[str, str] = {kind: _alert_style(kind) for kind in _ALERT_COLORS}
DANGER_ALERT = ALERT_STYLES[ALERT_DANGER]
