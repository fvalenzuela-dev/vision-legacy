"""Discovery of the inline styles that ``email_style`` offers, shared by the e-mail tests."""

from radar_equipo.web import email_style

PALETTE_NAME = "PALETTE"


def discover_styles() -> list[tuple[str, str]]:
    """Return every ``(name, style)`` of the module: uppercase ``str`` constants and dict values."""
    found: list[tuple[str, str]] = []
    for name, value in vars(email_style).items():
        if name.startswith("_") or not name.isupper() or name == PALETTE_NAME:
            continue
        if isinstance(value, str):
            found.append((name, value))
        elif isinstance(value, dict):
            found.extend(
                (f"{name}[{key}]", item) for key, item in value.items() if isinstance(item, str)
            )
    return found
