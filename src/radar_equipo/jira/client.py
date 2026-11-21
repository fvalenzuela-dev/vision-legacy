"""Read-only Jira Cloud client.

The client exposes only reads: searches and the lookup of the account behind the API token.
Nothing here writes to Jira, and the API token
is never logged, shown in an error message or included in a ``repr``.
"""

import logging
import time
from collections.abc import Callable
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError

from radar_equipo.config import Settings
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
MYSELF_PATH = "/rest/api/3/myself"
SEARCH_FIELDS = [
    "summary",
    "status",
    "assignee",
    "priority",
    "created",
    "updated",
    "resolutiondate",
    "issuelinks",
    "comment",
]
ASSIGNEE_FIELDS = ["assignee"]
PAGE_SIZE = 100
MAX_PAGES = 20
ATLASSIAN_ACCOUNT_TYPE = "atlassian"
APP_ACCOUNT_TYPE = "app"
DONE_CATEGORY_KEY = "done"
OUTWARD_SIDE = "outward"
INWARD_SIDE = "inward"
LINKED_ISSUE_SIDES = (OUTWARD_SIDE, INWARD_SIDE)
BLOCKS_LINK_TYPE = "Blocks"
MAX_COMMENT_TEXT = 2000
MAX_ADF_DEPTH = 32
TEXT_NODE = "text"
MENTION_NODE = "mention"
HARD_BREAK_NODE = "hardBreak"
LINE_BREAK = "\n"
BLOCK_NODES = frozenset({"paragraph", "heading", "listItem"})
OMITTED_NODES = frozenset({"table", "media", "mediaSingle", "mediaGroup", "mediaInline"})
MAX_ATTEMPTS = 2
DEFAULT_RETRY_WAIT_S = 2
MAX_RETRY_WAIT_S = 30
RETRY_AFTER_HEADER = "Retry-After"
RATE_LIMIT_STATUS = 429
SERVER_ERROR_STATUS = 500
BAD_REQUEST_STATUS = 400
AUTH_STATUSES = frozenset({401, 403})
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


class LinkedIssue(BaseModel):
    """Issue linked to another one, with the relation read from the side of the owner.

    ``link_type`` is the name of the Jira link type and ``side`` is ``outward`` or ``inward``
    (where the other issue sits). Both are empty in snapshots of older versions.
    """

    model_config = ConfigDict(frozen=True)

    relation: str
    issue_key: str
    summary: str
    status: str
    done: bool
    link_type: str = ""
    side: str = ""


class LastComment(BaseModel):
    """Author, date and plain text (cut at ``MAX_COMMENT_TEXT``) of the last comment of an issue.

    ``text`` is empty when the comment has no readable text or the snapshot is from an older
    version. The raw ADF body is never kept.
    """

    model_config = ConfigDict(frozen=True)

    author_account_id: str | None
    author_name: str | None
    created: str | None
    text: str = ""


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
    links: tuple[LinkedIssue, ...] = ()
    last_comment: LastComment | None = None
    comments_incomplete: bool = False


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


def _text(value: Any) -> str:
    """Return ``value`` if it is text, otherwise an empty string."""
    return value if isinstance(value, str) else ""


def _mapping(value: Any) -> dict[str, Any]:
    """Return ``value`` if it is a JSON object, otherwise an empty one."""
    return value if isinstance(value, dict) else {}


def _parse_link(raw: Any) -> LinkedIssue | None:
    """Convert a raw ``issuelinks`` entry; an unusable one gives ``None``.

    The relation is the ``outward`` or ``inward`` text of the link type, depending on which side
    holds the other issue, falling back to the type name. ``done`` comes only from the status
    category of the linked issue, never from the name of its status.
    """
    link = _mapping(raw)
    side = next((name for name in LINKED_ISSUE_SIDES if f"{name}Issue" in link), None)
    if side is None:
        return None
    linked = _mapping(link[f"{side}Issue"])
    issue_key = linked.get("key")
    if not isinstance(issue_key, str) or not issue_key:
        return None
    link_type = _mapping(link.get("type"))
    fields = _mapping(linked.get("fields"))
    status = _mapping(fields.get("status"))
    category = _mapping(status.get("statusCategory"))
    return LinkedIssue(
        relation=_text(link_type.get(side)) or _text(link_type.get("name")),
        issue_key=issue_key,
        summary=_text(fields.get("summary")),
        status=_text(status.get("name")),
        done=category.get("key") == DONE_CATEGORY_KEY,
        link_type=_text(link_type.get("name")),
        side=side,
    )


def _parse_links(raw: Any) -> tuple[LinkedIssue, ...]:
    """Convert the raw ``issuelinks`` field, skipping unusable entries.

    Raises:
        JiraUnavailableError: If the field is present but is not a list.
    """
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise _unavailable(JIRA_MALFORMED_REASON)
    return tuple(link for link in map(_parse_link, raw) if link is not None)


def _collect_adf_text(node: Any, parts: list[str], depth: int = 0) -> None:
    """Append the text of an ADF node and its children to ``parts``.

    A node deeper than ``MAX_ADF_DEPTH`` is omitted without visiting its children, so a hostile
    body cannot exhaust the recursion limit.

    Text and mention nodes give their text, hard breaks and the end of paragraphs, headings and list
    items give a line break; images, tables and nodes without text are omitted.
    """
    if not isinstance(node, dict) or depth > MAX_ADF_DEPTH:
        return
    node_type = node.get("type")
    if node_type in OMITTED_NODES:
        return
    if node_type == TEXT_NODE:
        parts.append(_text(node.get("text")))
        return
    if node_type == MENTION_NODE:
        parts.append(_text(_mapping(node.get("attrs")).get("text")))
        return
    if node_type == HARD_BREAK_NODE:
        parts.append(LINE_BREAK)
        return
    children = node.get("content")
    if isinstance(children, list):
        for child in children:
            _collect_adf_text(child, parts, depth + 1)
    if node_type in BLOCK_NODES:
        parts.append(LINE_BREAK)


def adf_to_text(body: Any) -> str:
    """Convert an Atlassian Document Format body to plain text.

    Spaces are collapsed, blank lines dropped and the result is cut at ``MAX_COMMENT_TEXT``.
    Nodes nested deeper than ``MAX_ADF_DEPTH`` levels are omitted.

    Args:
        body: The ``body`` of a comment; anything that is not an ADF object gives an empty text.

    Returns:
        The plain text, possibly empty.
    """
    parts: list[str] = []
    _collect_adf_text(body, parts)
    lines = (" ".join(line.split()) for line in "".join(parts).splitlines())
    text = LINE_BREAK.join(line for line in lines if line)
    return text[:MAX_COMMENT_TEXT].rstrip()


def _parse_comment(raw: Any) -> LastComment | None:
    """Convert a raw comment keeping author, date and the plain text of the body.

    A comment that is not a JSON object or that comes from an ``app`` account is skipped.
    """
    if not isinstance(raw, dict):
        return None
    comment = raw
    author = _mapping(comment.get("author"))
    if author.get("accountType") == APP_ACCOUNT_TYPE:
        return None
    account_id = author.get("accountId")
    name = author.get("displayName")
    created = comment.get("created")
    return LastComment(
        author_account_id=account_id if isinstance(account_id, str) else None,
        author_name=name if isinstance(name, str) else None,
        created=created if isinstance(created, str) else None,
        text=adf_to_text(comment.get("body")),
    )


def _parse_last_comment(raw: Any) -> tuple[LastComment | None, bool]:
    """Pick the newest comment that is not from an ``app`` account.

    Jira lists comments from the oldest to the newest. If the list arrived cut short (``total``
    is larger than what was received) the newest one is unknown, so the result is ``None`` flagged
    as incomplete instead of a wrong "last" comment.

    Returns:
        The last comment (or ``None``) and whether the comment list was incomplete.
    """
    field = _mapping(raw)
    comments = field.get("comments")
    if not isinstance(comments, list):
        return None, False
    total = field.get("total")
    start = field.get("startAt", 0)
    if isinstance(total, int) and isinstance(start, int) and total > start + len(comments):
        return None, True
    for comment in reversed(comments):
        parsed = _parse_comment(comment)
        if parsed is not None:
            return parsed, False
    return None, False


def _parse_issue(raw: Any) -> JiraIssue:
    """Convert a raw Jira issue, raising ``JiraUnavailableError`` if it is malformed."""
    try:
        fields = raw["fields"]
        assignee = fields.get("assignee") or {}
        priority = fields.get("priority") or {}
        last_comment, comments_incomplete = _parse_last_comment(fields.get("comment"))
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
            links=_parse_links(fields.get("issuelinks")),
            last_comment=last_comment,
            comments_incomplete=comments_incomplete,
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
        self._account_id: str | None = None

    def _send(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
    ) -> httpx.Response:
        """Send one request on a fresh connection."""
        with httpx.Client(
            base_url=self._base_url,
            auth=self._auth,
            timeout=self._timeout,
            transport=self._transport,
        ) as http:
            return http.request(method, path, json=json)

    def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
    ) -> httpx.Response:
        """Send a request with at most one retry on network errors, ``5xx`` and ``429``.

        Args:
            method: HTTP method.
            path: Path below the Jira site.
            json: JSON body.

        Returns:
            The successful response.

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
                response = self._send(method, path, json=json)
            except httpx.RequestError as error:
                reason = JIRA_NETWORK_REASON
                cause: Exception = error
            else:
                if response.is_success:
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

    def current_account_id(self) -> str:
        """Return the ``accountId`` behind the API token (``GET /rest/api/3/myself``).

        It is a read. The answer is remembered by the instance; a failure is not remembered, so
        the next call asks again.

        Returns:
            The account id of the user the client logs in as.

        Raises:
            JiraAuthError: If Jira rejects the login.
            JiraUnavailableError: If Jira is unavailable or answers an unexpected format.
        """
        if self._account_id is None:
            data = _json_body(self._request("GET", MYSELF_PATH))
            account_id = _mapping(data).get("accountId")
            if not isinstance(account_id, str) or not account_id:
                raise _unavailable(JIRA_MALFORMED_REASON)
            self._account_id = account_id
        return self._account_id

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
