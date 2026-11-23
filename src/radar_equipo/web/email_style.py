"""Inline styles of the e-mail summary: the only place with fixed colors outside ``app.css``.

The values of ``PALETTE`` are copied from the light palette of ``styles/app.css`` (a test keeps
them equal). Sizes use ``px`` and system fonts because many mail clients ignore ``rem`` and web
fonts. Every constant goes inside a double-quoted ``style`` attribute, so none has quotes.
"""

from radar_equipo.web.stats_jira_view import ALERT_DANGER, ALERT_WARNING

PALETTE: dict[str, str] = {
    "text": "#1c1917",
    "muted": "#57534e",
    "surface": "#ffffff",
    "surface-alt": "#f5f5f4",
    "border": "#e7e5e4",
    "danger": "#b91c1c",
    "danger-soft": "#fee2e2",
    "danger-soft-foreground": "#7f1d1d",
    "warning": "#a16207",
    "warning-soft": "#fef9c3",
    "warning-soft-foreground": "#713f12",
}

FONT_FAMILY = "-apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif"
BORDER_WIDTH = "1px"
ALERT_BORDER_WIDTH = "4px"

BODY = (
    f"margin: 0; padding: 16px; font-family: {FONT_FAMILY}; font-size: 14px; "
    f"color: {PALETTE['text']}; background-color: {PALETTE['surface']};"
)
HEADING = f"margin: 0 0 8px 0; font-size: 22px; font-weight: 700; color: {PALETTE['text']};"
SECTION_HEADING = (
    f"margin: 20px 0 8px 0; font-size: 17px; font-weight: 700; color: {PALETTE['text']};"
)
TABLE = f"border-collapse: collapse; width: 100%; border: {BORDER_WIDTH} solid {PALETTE['border']};"
TH = (
    f"padding: 6px 10px; text-align: left; font-size: 12px; font-weight: 600; "
    f"color: {PALETTE['muted']}; background-color: {PALETTE['surface-alt']}; "
    f"border-bottom: {BORDER_WIDTH} solid {PALETTE['border']};"
)
TD = (
    f"padding: 6px 10px; font-size: 14px; color: {PALETTE['text']}; "
    f"border-bottom: {BORDER_WIDTH} solid {PALETTE['border']};"
)
CARD_LABEL = f"font-size: 12px; font-weight: 600; color: {PALETTE['muted']};"
CARD_VALUE = f"font-size: 28px; font-weight: 700; color: {PALETTE['text']};"
NOTE = f"font-size: 13px; color: {PALETTE['muted']};"


def _alert_style(kind: str) -> str:
    """Return the inline style of an alert: soft background, soft text and a left border."""
    return (
        f"padding: 8px 12px; background-color: {PALETTE[f'{kind}-soft']}; "
        f"color: {PALETTE[f'{kind}-soft-foreground']}; "
        f"border-left: {ALERT_BORDER_WIDTH} solid {PALETTE[kind]};"
    )


ALERT_STYLES: dict[str, str] = {kind: _alert_style(kind) for kind in (ALERT_DANGER, ALERT_WARNING)}
DANGER_ALERT = ALERT_STYLES[ALERT_DANGER]
