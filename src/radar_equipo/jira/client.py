"""Read-only Jira Cloud client.

The client exposes only searches and validations. Nothing here writes to Jira, and the API token
is never logged, shown in an error message or included in a ``repr``.
"""

import logging
import time
from collections.abc import Callable
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError

from radar_equipo.config import INVALID_PROJECT_KEY_MESSAGE, PROJECT_KEY_PATTERN, Settings
from radar_equipo.jira.jql import build_project_assignees_jql
from radar_equipo.messages import (
    JIRA_AUTH_MESSAGE,
    JIRA_MALFORMED_REASON,
    JIRA_NETWORK_REASON,
    JIRA_NOT_CONFIGURED_MESSAGE,
    JIRA_QUERY_MESSAGE,
    JIRA_QUERY_UNKNOWN_MESSAGE,
    JIRA_STATUS_REASON,
    JIRA_UNAVAILABLE_MESSAGE,
)
from radar_equipo.models import EMAIL_MAX_LENGTH

logger = logging.getLogger(__name__)

SEARCH_PATH = "/rest/api/3/search/jql"
PARSE_PATH = "/rest/api/3/jql/parse"
ASSIGNABLE_USERS_PATH = "/rest/api/3/user/assignable/search"
SEARCH_FIELDS = [
    "summary",
    "status",
    "assignee",
    "priority",
    "created",
    "updated",
    "resolutiondate",
]
PROBE_FIELDS = SEARCH_FIELDS[:1]
ASSIGNEE_FIELDS = ["assignee"]
PAGE_SIZE = 100
MAX_PAGES = 20
ASSIGNABLE_PAGE_SIZE = 100
MAX_USER_PAGES = 20
PROBE_PAGE_SIZE = 1
VALIDATION_MODE = "strict"
ATLASSIAN_ACCOUNT_TYPE = "atlassian"
MAX_ATTEMPTS = 2
DEFAULT_RETRY_WAIT_S = 2
MAX_RETRY_WAIT_S = 30
RETRY_AFTER_HEADER = "Retry-After"
RATE_LIMIT_STATUS = 429
SERVER_ERROR_STATUS = 500
BAD_REQUEST_STATUS = 400
AUTH_STATUSES = frozenset({401, 403})
FALLBACK_PARSE_STATUSES = frozenset({404, 405})
RETRY_LOG_MESSAGE = "Jira request failed (%s); retrying once"

type Sleep = Callable[[float], None]


class JiraError(Exception):
    """Base class of every Jira client error."""


class JiraAuthError(JiraError):
    """Raised when Jira rejects the login (``401``/``403``)."""


class JiraQueryError(JiraError):
    """Raised when Jira rejects the query (``400``).

    ``messages`` carries Jira's explanations and ``details`` joins them into one text.
    """

    def __init__(self, messages: tuple[str, ...]) -> None:
        """Build the error from the messages reported by Jira.

        Args:
            messages: Error texts returned by Jira; may be empty.
        """
        details = "; ".join(messages)
        text = (
            JIRA_QUERY_MESSAGE.format(details=details) if messages else JIRA_QUERY_UNKNOWN_MESSAGE
        )
        super().__init__(text)
        self.messages = messages
        self.details = details


class JiraUnavailableError(JiraError):
    """Raised when Jira cannot be reached, keeps failing or answers something unexpected."""


class JiraIssue(BaseModel):
    """Issue fields used by the application."""

    model_config = ConfigDict(frozen=True)

    issue_key: str
    summary: str
    status: str
    assignee_account_id: str | None
    assignee_name: str | None
    priority: str | None
    created: str | None
    updated: str | None
    resolved: str | None


class JiraUser(BaseModel):
    """Jira account returned by a user search."""

    model_config = ConfigDict(frozen=True)

    account_id: str
    display_name: str
    email: str | None = None


class ProjectUsers(BaseModel):
    """People found in a project and whether the page cap cut the list short."""

    users: list[JiraUser]
    truncated: bool


class SearchResult(BaseModel):
    """Issues of a search and whether the page cap or a repeated token cut it short."""

    issues: list[JiraIssue]
    truncated: bool


class JqlValidation(BaseModel):
    """Outcome of validating a JQL."""

    valid: bool
    errors: list[str]


def _unavailable(reason: str) -> JiraUnavailableError:
    """Build the error for an unreachable or misbehaving Jira."""
    return JiraUnavailableError(JIRA_UNAVAILABLE_MESSAGE.format(reason=reason))


def _json_body(response: httpx.Response) -> Any:
    """Decode a JSON body, raising ``JiraUnavailableError`` when it is not valid JSON."""
    try:
        return response.json()
    except ValueError as error:
        raise _unavailable(JIRA_MALFORMED_REASON) from error


def _error_messages(response: httpx.Response) -> tuple[str, ...]:
    """Extract Jira's ``errorMessages`` and ``errors`` texts from a ``400`` body."""
    try:
        body = response.json()
        texts = [*body.get("errorMessages", []), *body.get("errors", {}).values()]
    except ValueError, TypeError, AttributeError:
        return ()
    return tuple(str(text) for text in texts)


def _retry_wait(response: httpx.Response | None) -> float:
    """Seconds to wait before the retry: ``Retry-After`` capped at ``MAX_RETRY_WAIT_S``."""
    if response is None:
        return DEFAULT_RETRY_WAIT_S
    try:
        seconds = int(response.headers[RETRY_AFTER_HEADER])
    except KeyError, ValueError:
        return DEFAULT_RETRY_WAIT_S
    if seconds < 0:
        return DEFAULT_RETRY_WAIT_S
    return min(seconds, MAX_RETRY_WAIT_S)


def _parse_issue(raw: Any) -> JiraIssue:
    """Convert a raw Jira issue, raising ``JiraUnavailableError`` if it is malformed."""
    try:
        fields = raw["fields"]
        assignee = fields.get("assignee") or {}
        priority = fields.get("priority") or {}
        return JiraIssue(
            issue_key=raw["key"],
            summary=fields["summary"],
            status=fields["status"]["name"],
            assignee_account_id=assignee.get("accountId"),
            assignee_name=assignee.get("displayName"),
            priority=priority.get("name"),
            created=fields.get("created"),
            updated=fields.get("updated"),
            resolved=fields.get("resolutiondate"),
        )
    except (KeyError, TypeError, AttributeError, ValidationError) as error:
        raise _unavailable(JIRA_MALFORMED_REASON) from error


def _parse_email(raw: Any) -> str | None:
    """Return a usable ``emailAddress`` or ``None`` if it is missing, blank or too long."""
    if not isinstance(raw, str) or not raw or len(raw) > EMAIL_MAX_LENGTH:
        return None
    return raw


def _parse_user(raw: Any) -> JiraUser | None:
    """Convert a raw Jira user; non-Atlassian accounts give ``None``."""
    try:
        if raw.get("accountType") != ATLASSIAN_ACCOUNT_TYPE:
            return None
        return JiraUser(
            account_id=raw["accountId"],
            display_name=raw["displayName"],
            email=_parse_email(raw.get("emailAddress")),
        )
    except (KeyError, TypeError, AttributeError, ValidationError) as error:
        raise _unavailable(JIRA_MALFORMED_REASON) from error


def _parse_assignee(raw: Any) -> JiraUser | None:
    """Return the Atlassian assignee of a raw issue, or ``None`` if there is none to keep."""
    try:
        assignee = raw["fields"]["assignee"]
    except (KeyError, TypeError) as error:
        raise _unavailable(JIRA_MALFORMED_REASON) from error
    if assignee is None:
        return None
    return _parse_user(assignee)


class JiraClient:
    """Read-only client of the Jira Cloud REST API v3."""

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.BaseTransport | None = None,
        sleep: Sleep = time.sleep,
    ) -> None:
        """Create the client from the application settings.

        Args:
            settings: Application settings with a complete Jira configuration.
            transport: HTTP transport; tests inject ``httpx.MockTransport``.
            sleep: Function used to wait before a retry; tests inject a recorder.

        Raises:
            ValueError: If Jira is not fully configured.
        """
        token = settings.jira_api_token
        if settings.jira_base_url is None or settings.jira_email is None or token is None:
            raise ValueError(JIRA_NOT_CONFIGURED_MESSAGE)
        self._base_url = settings.jira_base_url
        self._auth = httpx.BasicAuth(settings.jira_email, token.get_secret_value())
        self._timeout = float(settings.jira_timeout_s)
        self._transport = transport
        self._sleep = sleep

    def _send(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> httpx.Response:
        """Send one request on a fresh connection."""
        with httpx.Client(
            base_url=self._base_url,
            auth=self._auth,
            timeout=self._timeout,
            transport=self._transport,
        ) as http:
            return http.request(method, path, json=json, params=params)

    def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        accepted: frozenset[int] = frozenset(),
    ) -> httpx.Response:
        """Send a request with at most one retry on network errors, ``5xx`` and ``429``.

        Args:
            method: HTTP method.
            path: Path below the Jira site.
            json: JSON body.
            params: Query string parameters.
            accepted: Extra statuses returned to the caller instead of raising.

        Returns:
            A successful response or one whose status is in ``accepted``.

        Raises:
            JiraAuthError: On ``401``/``403``.
            JiraQueryError: On ``400``.
            JiraUnavailableError: If the request keeps failing or the status is unexpected.
        """
        attempt = 0
        while True:
            attempt += 1
            response: httpx.Response | None = None
            try:
                response = self._send(method, path, json=json, params=params)
            except httpx.RequestError as error:
                reason = JIRA_NETWORK_REASON
                cause: Exception = error
            else:
                if response.is_success or response.status_code in accepted:
                    return response
                if response.status_code in AUTH_STATUSES:
                    raise JiraAuthError(JIRA_AUTH_MESSAGE)
                if response.status_code == BAD_REQUEST_STATUS:
                    raise JiraQueryError(_error_messages(response))
                reason = JIRA_STATUS_REASON.format(status=response.status_code)
                cause = _unavailable(reason)
                retryable = (
                    response.status_code == RATE_LIMIT_STATUS
                    or response.status_code >= SERVER_ERROR_STATUS
                )
                if not retryable:
                    raise cause
            if attempt >= MAX_ATTEMPTS:
                raise _unavailable(reason) from cause
            logger.warning(RETRY_LOG_MESSAGE, reason)
            self._sleep(_retry_wait(response))

    def search_issues(self, jql: str) -> SearchResult:
        """Search issues, following ``nextPageToken`` up to ``MAX_PAGES`` pages.

        Args:
            jql: Final JQL composed by the application.

        Returns:
            The issues found; ``truncated`` is true if the page cap was reached or a page token
            repeated.

        Raises:
            JiraAuthError: If Jira rejects the login.
            JiraQueryError: If Jira rejects the query.
            JiraUnavailableError: If Jira is unavailable or answers an unexpected format.
        """
        issues, truncated = self._search_pages(
            {"jql": jql, "fields": SEARCH_FIELDS, "maxResults": PAGE_SIZE}, _parse_issue
        )
        return SearchResult(issues=issues, truncated=truncated)

    def _search_pages[Parsed](
        self, body: dict[str, Any], parse: Callable[[Any], Parsed]
    ) -> tuple[list[Parsed], bool]:
        """Run a search following ``nextPageToken`` up to ``MAX_PAGES`` pages.

        Args:
            body: First request body.
            parse: Converts one raw issue; it may raise ``JiraUnavailableError``.

        Returns:
            The parsed issues and whether the page cap or a repeated token cut the search short.

        Raises:
            JiraAuthError: If Jira rejects the login.
            JiraQueryError: If Jira rejects the query.
            JiraUnavailableError: If Jira is unavailable or answers an unexpected format.
        """
        parsed: list[Parsed] = []
        seen_tokens: set[str] = set()
        for _ in range(MAX_PAGES):
            data = _json_body(self._request("POST", SEARCH_PATH, json=body))
            try:
                parsed.extend(parse(raw) for raw in data["issues"])
                token = data.get("nextPageToken")
            except (KeyError, TypeError, AttributeError) as error:
                raise _unavailable(JIRA_MALFORMED_REASON) from error
            if token is None or token == "":
                return parsed, False
            if not isinstance(token, str):
                raise _unavailable(JIRA_MALFORMED_REASON)
            if token in seen_tokens:
                return parsed, True
            seen_tokens.add(token)
            body = {**body, "nextPageToken": token}
        return parsed, True

    def validate_jql(self, jql: str) -> JqlValidation:
        """Validate a JQL with Jira's parser, or with a one-result search if it is unavailable.

        Args:
            jql: JQL to validate.

        Returns:
            Whether the JQL is valid and, if not, Jira's error messages.

        Raises:
            JiraAuthError: If Jira rejects the login.
            JiraUnavailableError: If Jira is unavailable or answers an unexpected format.
        """
        response = self._request(
            "POST",
            PARSE_PATH,
            json={"queries": [jql]},
            params={"validation": VALIDATION_MODE},
            accepted=FALLBACK_PARSE_STATUSES,
        )
        if not response.is_success:
            return self._validate_by_search(jql)
        data = _json_body(response)
        try:
            errors = [str(text) for text in data["queries"][0].get("errors", [])]
        except (KeyError, IndexError, TypeError, AttributeError) as error:
            raise _unavailable(JIRA_MALFORMED_REASON) from error
        return JqlValidation(valid=not errors, errors=errors)

    def _validate_by_search(self, jql: str) -> JqlValidation:
        """Validate a JQL by running it with ``maxResults=1``."""
        body = {"jql": jql, "fields": PROBE_FIELDS, "maxResults": PROBE_PAGE_SIZE}
        try:
            self._request("POST", SEARCH_PATH, json=body)
        except JiraQueryError as error:
            return JqlValidation(valid=False, errors=list(error.messages))
        return JqlValidation(valid=True, errors=[])

    def list_assignable_users(self, project_key: str) -> ProjectUsers:
        """List the people assignable in a project, keeping only ``atlassian`` accounts.

        Unverified assumption: ``GET /rest/api/3/user/assignable/search`` accepts ``project``,
        ``startAt`` and ``maxResults`` and answers a plain JSON list without a total. Pages of
        ``ASSIGNABLE_PAGE_SIZE`` raw items are requested until one comes back shorter, up to
        ``MAX_USER_PAGES`` pages. The project key travels as a query parameter, never in a JQL.

        Args:
            project_key: Jira project key; must match ``PROJECT_KEY_PATTERN``.

        Returns:
            The distinct people found and whether the page cap cut the list short.

        Raises:
            ValueError: If ``project_key`` is not a valid project key (no request is made).
            JiraAuthError: If Jira rejects the login.
            JiraUnavailableError: If Jira is unavailable or answers an unexpected format.
        """
        if not PROJECT_KEY_PATTERN.fullmatch(project_key):
            raise ValueError(INVALID_PROJECT_KEY_MESSAGE)
        users: dict[str, JiraUser] = {}
        for page_index in range(MAX_USER_PAGES):
            response = self._request(
                "GET",
                ASSIGNABLE_USERS_PATH,
                params={
                    "project": project_key,
                    "startAt": page_index * ASSIGNABLE_PAGE_SIZE,
                    "maxResults": ASSIGNABLE_PAGE_SIZE,
                },
            )
            data = _json_body(response)
            if not isinstance(data, list):
                raise _unavailable(JIRA_MALFORMED_REASON)
            for user in map(_parse_user, data):
                if user is not None:
                    users.setdefault(user.account_id, user)
            if len(data) < ASSIGNABLE_PAGE_SIZE:
                return ProjectUsers(users=list(users.values()), truncated=False)
        return ProjectUsers(users=list(users.values()), truncated=True)

    def list_project_assignees(self, project_key: str) -> ProjectUsers:
        """List the people assigned to recent issues of a project (``atlassian`` accounts only).

        The JQL comes from ``build_project_assignees_jql``; only the ``assignee`` field is read.
        Pagination and truncation follow the same rules as ``search_issues``.

        Args:
            project_key: Jira project key; must match ``PROJECT_KEY_PATTERN``.

        Returns:
            The distinct people found (first occurrence wins) and whether the search was cut
            short.

        Raises:
            ValueError: If ``project_key`` is not a valid project key (no request is made).
            JiraAuthError: If Jira rejects the login.
            JiraQueryError: If Jira rejects the query.
            JiraUnavailableError: If Jira is unavailable or answers an unexpected format.
        """
        jql = build_project_assignees_jql(project_key)
        assignees, truncated = self._search_pages(
            {"jql": jql, "fields": ASSIGNEE_FIELDS, "maxResults": PAGE_SIZE}, _parse_assignee
        )
        users: dict[str, JiraUser] = {}
        for user in assignees:
            if user is not None:
                users.setdefault(user.account_id, user)
        return ProjectUsers(users=list(users.values()), truncated=truncated)
