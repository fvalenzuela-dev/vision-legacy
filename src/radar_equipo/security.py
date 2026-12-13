"""Host and Origin protection against DNS rebinding and cross-site requests."""

from collections.abc import Iterable
from urllib.parse import urlsplit

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp

from radar_equipo.messages import CROSS_ORIGIN_REJECTED_MESSAGE, INVALID_HOST_MESSAGE

LOOPBACK_NAMES = ("127.0.0.1", "localhost")
APP_SCHEME = "http"
UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
HOST_HEADER = "host"
ORIGIN_HEADER = "origin"
REFERER_HEADER = "referer"
BAD_REQUEST_STATUS = 400
FORBIDDEN_STATUS = 403
PORT_SEPARATOR = ":"
MIN_PORT = 1
MAX_PORT = 65535


def _valid_port(raw_port: str) -> bool:
    """Check that a port text is ASCII digits within the valid TCP port range."""
    return raw_port.isascii() and raw_port.isdigit() and MIN_PORT <= int(raw_port) <= MAX_PORT


def _host_name(host: str) -> str | None:
    """Return the lowercase name of a ``Host`` value, or ``None`` if it is malformed.

    The port is optional; when present it must be a valid number. Anything with
    spaces or an empty name is malformed.
    """
    name, separator, raw_port = host.rpartition(PORT_SEPARATOR)
    if not separator:
        name = raw_port
    elif not _valid_port(raw_port):
        return None
    if not name or any(char.isspace() for char in name):
        return None
    return name.lower()


def is_allowed_host(host: str | None, extra_names: Iterable[str] = ()) -> bool:
    """Check that a ``Host`` header names this application, on any port.

    Args:
        host: Raw ``Host`` header value, or ``None`` if absent.
        extra_names: Host names or IPs accepted besides the loopback names
            (``RADAR_ALLOWED_HOSTS``).

    Returns:
        True only when the name is ``127.0.0.1``, ``localhost`` or an extra name
        (case-insensitive), with no port or a numeric one between 1 and 65535.
    """
    if host is None:
        return False
    name = _host_name(host)
    allowed = (*LOOPBACK_NAMES, *(extra.lower() for extra in extra_names))
    return name is not None and name in allowed


def _referer_origin(referer: str) -> str:
    """Reduce a ``Referer`` URL to its lowercase ``scheme://authority`` part."""
    try:
        parts = urlsplit(referer)
    except ValueError:
        return ""
    return f"{parts.scheme}://{parts.netloc}".lower()


def is_allowed_origin(origin: str | None, referer: str | None, host: str) -> bool:
    """Check that a state-changing request comes from the page served by this ``Host``.

    The ``Origin`` header decides when present; the ``Referer`` is used only when
    ``Origin`` is missing.

    Args:
        origin: Raw ``Origin`` header value, or ``None`` if absent.
        referer: Raw ``Referer`` header value, or ``None`` if absent.
        host: The ``Host`` header of the same request, already validated.

    Returns:
        True when the request origin is ``http://<host>`` (case-insensitive).
    """
    expected = f"{APP_SCHEME}://{host}".lower()
    if origin is not None:
        return origin.lower() == expected
    if referer is None:
        return False
    return _referer_origin(referer) == expected


class HostOriginMiddleware(BaseHTTPMiddleware):
    """Reject requests with a foreign ``Host`` (400) or a foreign ``Origin`` on writes (403)."""

    def __init__(self, app: ASGIApp, allowed_hosts: Iterable[str] = ()) -> None:
        """Wrap an ASGI application.

        Args:
            app: The application to protect.
            allowed_hosts: Host names or IPs accepted besides the loopback names.
        """
        super().__init__(app)
        self._allowed_hosts = tuple(allowed_hosts)

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        """Validate ``Host`` for every request and ``Origin`` for state-changing ones."""
        host = request.headers.get(HOST_HEADER)
        if host is None or not is_allowed_host(host, self._allowed_hosts):
            return JSONResponse({"detail": INVALID_HOST_MESSAGE}, status_code=BAD_REQUEST_STATUS)
        if request.method in UNSAFE_METHODS and not is_allowed_origin(
            request.headers.get(ORIGIN_HEADER),
            request.headers.get(REFERER_HEADER),
            host,
        ):
            return JSONResponse(
                {"detail": CROSS_ORIGIN_REJECTED_MESSAGE}, status_code=FORBIDDEN_STATUS
            )
        return await call_next(request)
