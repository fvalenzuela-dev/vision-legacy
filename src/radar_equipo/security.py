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


def _allowed_hosts(port: int, extra_names: Iterable[str] = ()) -> frozenset[str]:
    """Return the lowercase ``Host`` values that identify this application."""
    names = (*LOOPBACK_NAMES, *(name.lower() for name in extra_names))
    return frozenset(f"{name}:{port}" for name in names)


def _allowed_origins(port: int, extra_names: Iterable[str] = ()) -> frozenset[str]:
    """Return the lowercase origins that identify this application."""
    return frozenset(f"{APP_SCHEME}://{host}" for host in _allowed_hosts(port, extra_names))


def is_allowed_host(host: str | None, port: int, extra_names: Iterable[str] = ()) -> bool:
    """Check that a ``Host`` header names this application and its port.

    Args:
        host: Raw ``Host`` header value, or ``None`` if absent.
        port: Port the application listens on.
        extra_names: Host names or IPs accepted besides the loopback names
            (``RADAR_ALLOWED_HOSTS``).

    Returns:
        True only for ``127.0.0.1:<port>``, ``localhost:<port>`` or ``<extra name>:<port>``
        (case-insensitive).
    """
    return host is not None and host.lower() in _allowed_hosts(port, extra_names)


def _referer_origin(referer: str) -> str:
    """Reduce a ``Referer`` URL to its lowercase ``scheme://authority`` part."""
    try:
        parts = urlsplit(referer)
    except ValueError:
        return ""
    return f"{parts.scheme}://{parts.netloc}".lower()


def is_allowed_origin(
    origin: str | None, referer: str | None, port: int, extra_names: Iterable[str] = ()
) -> bool:
    """Check that a state-changing request comes from this application.

    The ``Origin`` header decides when present; the ``Referer`` is used only when
    ``Origin`` is missing.

    Args:
        origin: Raw ``Origin`` header value, or ``None`` if absent.
        referer: Raw ``Referer`` header value, or ``None`` if absent.
        port: Port the application listens on.
        extra_names: Host names or IPs accepted besides the loopback names.

    Returns:
        True when the request origin is ``http://127.0.0.1:<port>``,
        ``http://localhost:<port>`` or ``http://<extra name>:<port>``.
    """
    allowed = _allowed_origins(port, extra_names)
    if origin is not None:
        return origin.lower() in allowed
    if referer is None:
        return False
    return _referer_origin(referer) in allowed


class HostOriginMiddleware(BaseHTTPMiddleware):
    """Reject requests with a foreign ``Host`` (400) or a foreign ``Origin`` on writes (403)."""

    def __init__(self, app: ASGIApp, port: int, allowed_hosts: Iterable[str] = ()) -> None:
        """Wrap an ASGI application.

        Args:
            app: The application to protect.
            port: Port the application listens on.
            allowed_hosts: Host names or IPs accepted besides the loopback names.
        """
        super().__init__(app)
        self._port = port
        self._allowed_hosts = tuple(allowed_hosts)

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        """Validate ``Host`` for every request and ``Origin`` for state-changing ones."""
        if not is_allowed_host(request.headers.get(HOST_HEADER), self._port, self._allowed_hosts):
            return JSONResponse({"detail": INVALID_HOST_MESSAGE}, status_code=BAD_REQUEST_STATUS)
        if request.method in UNSAFE_METHODS and not is_allowed_origin(
            request.headers.get(ORIGIN_HEADER),
            request.headers.get(REFERER_HEADER),
            self._port,
            self._allowed_hosts,
        ):
            return JSONResponse(
                {"detail": CROSS_ORIGIN_REJECTED_MESSAGE}, status_code=FORBIDDEN_STATUS
            )
        return await call_next(request)
