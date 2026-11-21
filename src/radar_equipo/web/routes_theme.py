"""Light/dark theme switch: the cookie, the cycle and the ``POST /theme`` route.

The theme lives in a ``theme`` cookie. Only values of ``ThemeChoice`` reach a template, never the
raw cookie text. The module imports no other screen and no message module, and ``create_app``
registers it through ``install``, so there is no import cycle.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Form
from fastapi.responses import RedirectResponse
from jinja2 import Environment
from starlette.requests import Request

THEME_PATH = "/theme"
THEME_COOKIE_NAME = "theme"
THEME_COOKIE_MAX_AGE = 31_536_000
THEME_COOKIE_SAMESITE: Literal["lax"] = "lax"
THEME_COOKIE_PATH = "/"
THEME_FORM_FIELD = "next"
ROOT_PATH = "/"
PROTOCOL_RELATIVE_PREFIX = "//"
BACKSLASH = "\\"
QUERY_SEPARATOR = "?"
ENCODED_SEPARATORS = ("%2f", "%5c")
PATH_END_PATTERN = re.compile(r"[?#]")
SEE_OTHER_STATUS = 303
SAFE_RETURN_METHOD = "GET"


class ThemeChoice(StrEnum):
    """Theme the person picked; ``SYSTEM`` follows the operating system."""

    SYSTEM = "system"
    LIGHT = "light"
    DARK = "dark"


THEME_CYCLE: tuple[ThemeChoice, ...] = (ThemeChoice.SYSTEM, ThemeChoice.LIGHT, ThemeChoice.DARK)


def next_theme(current: ThemeChoice) -> ThemeChoice:
    """Return the theme that follows ``current`` in the cycle system, light, dark.

    Args:
        current: Theme in use.

    Returns:
        The next theme; after ``DARK`` the cycle returns to ``SYSTEM``.
    """
    position = THEME_CYCLE.index(current)
    return THEME_CYCLE[(position + 1) % len(THEME_CYCLE)]


def parse_theme(raw: str | None) -> ThemeChoice:
    """Turn a raw cookie value into a theme.

    Args:
        raw: Cookie text, or ``None`` when the cookie is absent.

    Returns:
        The matching ``ThemeChoice``; any unknown or missing value counts as ``SYSTEM``.
    """
    try:
        return ThemeChoice(raw or "")
    except ValueError:
        return ThemeChoice.SYSTEM


def safe_return_path(raw: str | None) -> str:
    """Accept only a local path as the place to go back to (allow list, no open redirect).

    The value must start with a single ``/``, hold no backslash, control character, space or
    encoded slash (``%2F``) or backslash (``%5C``) in its path, and show no scheme or host to
    ``urlsplit``. Browsers drop tabs and line breaks, so ``/<TAB>/evil.com`` would become
    ``//evil.com``; those characters are refused outright.

    Args:
        raw: Value of the ``next`` form field, or ``None`` when absent.

    Returns:
        ``raw`` when it is a local path, otherwise ``/``.
    """
    if not raw or not raw.startswith(ROOT_PATH) or raw.startswith(PROTOCOL_RELATIVE_PREFIX):
        return ROOT_PATH
    if BACKSLASH in raw or any(char.isspace() or not char.isprintable() for char in raw):
        return ROOT_PATH
    path = PATH_END_PATTERN.split(raw, maxsplit=1)[0].lower()
    parts = urlsplit(raw)
    if any(separator in path for separator in ENCODED_SEPARATORS) or parts.scheme or parts.netloc:
        return ROOT_PATH
    return raw


@dataclass(frozen=True)
class ThemeToggle:
    """What the menu button needs to render.

    Attributes:
        current: Theme in use.
        data_theme: Value for ``<html data-theme>``, or ``None`` to follow the system.
        return_path: Current path and query, sent back as ``next``; ``/`` when the page answers
            something other than a ``GET``, because that URL would not accept a ``GET`` later.
    """

    current: ThemeChoice
    data_theme: str | None
    return_path: str


def theme_toggle(request: Request) -> ThemeToggle:
    """Build the menu button state from the theme cookie and the current URL.

    Args:
        request: Current request.

    Returns:
        The state of the theme button for this page.
    """
    current = parse_theme(request.cookies.get(THEME_COOKIE_NAME))
    query = request.url.query
    return_path = f"{request.url.path}{QUERY_SEPARATOR}{query}" if query else request.url.path
    if request.method != SAFE_RETURN_METHOD:
        return_path = ROOT_PATH
    return ThemeToggle(
        current=current,
        data_theme=None if current is ThemeChoice.SYSTEM else current.value,
        return_path=return_path,
    )


def install(jinja_env: Environment) -> None:
    """Expose ``theme_toggle`` and ``ThemeChoice`` to the templates of an environment.

    Args:
        jinja_env: Jinja environment to register the helper in.
    """
    jinja_env.globals["theme_toggle"] = theme_toggle
    jinja_env.globals["ThemeChoice"] = ThemeChoice


router = APIRouter()


@router.post(THEME_PATH)
def switch_theme(
    request: Request,
    next_path: Annotated[str | None, Form(alias=THEME_FORM_FIELD)] = None,
) -> RedirectResponse:
    """Store the next theme in the cookie and go back to a local page.

    Args:
        request: Current request; its ``theme`` cookie holds the theme in use.
        next_path: Page to return to; anything but a local path becomes ``/``.

    Returns:
        A ``303`` redirect that sets the ``theme`` cookie. ``Referer`` is never read.
    """
    chosen = next_theme(parse_theme(request.cookies.get(THEME_COOKIE_NAME)))
    response = RedirectResponse(safe_return_path(next_path), status_code=SEE_OTHER_STATUS)
    response.set_cookie(
        THEME_COOKIE_NAME,
        chosen.value,
        max_age=THEME_COOKIE_MAX_AGE,
        path=THEME_COOKIE_PATH,
        httponly=True,
        samesite=THEME_COOKIE_SAMESITE,
        secure=False,
    )
    return response
