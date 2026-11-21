"""Host and Origin protection against DNS rebinding and cross-site requests."""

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


def _allowed_hosts(port: int) -> frozenset[str]:
    """Return the lowercase ``Host`` values that identify this application."""
    return frozenset(f"{name}:{port}" for name in LOOPBACK_NAMES)


def _allowed_origins(port: int) -> frozenset[str]:
    """Return the lowercase origins that identify this application."""
    return frozenset(f"{APP_SCHEME}://{host}" for host in _allowed_hosts(port))


def is_allowed_host(host: str | None, port: int) -> bool:
    """Check that a ``Host`` header names the loopback address and the app port.

    Args:
        host: Raw ``Host`` header value, or ``None`` if absent.
        port: Port the application listens on.

    Returns:
        True only for ``127.0.0.1:<port>`` and ``localhost:<port>`` (case-insensitive).
    """
    return host is not None and host.lower() in _allowed_hosts(port)


def _referer_origin(referer: str) -> str:
    """Reduce a ``Referer`` URL to its lowercase ``scheme://authority`` part."""
    try:
        parts = urlsplit(referer)
    except ValueError:
        return ""
    return f"{parts.scheme}://{parts.netloc}".lower()


def is_allowed_origin(origin: str | None, referer: str | None, port: int) -> bool:
    """Check that a state-changing request comes from this application.

    The ``Origin`` header decides when present; the ``Referer`` is used only when
    ``Origin`` is missing.

    Args:
        origin: Raw ``Origin`` header value, or ``None`` if absent.
        referer: Raw ``Referer`` header value, or ``None`` if absent.
        port: Port the application listens on.

    Returns:
        True when the request origin is ``http://127.0.0.1:<port>`` or
        ``http://localhost:<port>``.
    """
    allowed = _allowed_origins(port)
    if origin is not None:
        return origin.lower() in allowed
    if referer is None:
        return False
    return _referer_origin(referer) in allowed


class HostOriginMiddleware(BaseHTTPMiddleware):
    """Reject requests with a foreign ``Host`` (400) or a foreign ``Origin`` on writes (403)."""

    def __init__(self, app: ASGIApp, port: int) -> None:
        """Wrap an ASGI application.

        Args:
            app: The application to protect.
            port: Port the application listens on.
        """
        super().__init__(app)
        self._port = port

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        """Validate ``Host`` for every request and ``Origin`` for state-changing ones."""
        if not is_allowed_host(request.headers.get(HOST_HEADER), self._port):
            return JSONResponse({"detail": INVALID_HOST_MESSAGE}, status_code=BAD_REQUEST_STATUS)
        if request.method in UNSAFE_METHODS and not is_allowed_origin(
            request.headers.get(ORIGIN_HEADER), request.headers.get(REFERER_HEADER), self._port
        ):
            return JSONResponse(
                {"detail": CROSS_ORIGIN_REJECTED_MESSAGE}, status_code=FORBIDDEN_STATUS
            )
        return await call_next(request)
