"""Jira Cloud client: reads, plus four bounded writes.

The client reads (searches, the lookup of the account behind the API token, the transitions
available for an issue and its newest comments) and has four writes (decisions of 2026-11-26,
2026-11-27 and 2026-12-02):
``JiraClient.set_label`` adds or removes one validated label on one issue,
``JiraClient.transition_issue`` moves one issue through a transition, optionally with a
plain-text comment in the same request, and ``JiraClient.assign_issue`` assigns one issue to one
account, and ``JiraClient.add_comment`` adds one plain-text comment with optional mentions. The
transition and the comment are never retried. The API token is never logged, shown in an error
message or included in a ``repr``.
"""

import datetime as dt
import logging
import re
import time
from collections.abc import Callable
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError

from radar_equipo.config import (
    INVALID_ISSUE_KEY_MESSAGE,
    INVALID_PRIORITY_LABEL_MESSAGE,
    ISSUE_KEY_PATTERN,
    LABEL_PATTERN,
    Settings,
)
from radar_equipo.jira.comment_text import (
    CommentMention,
    adf_plain_text,
    clean_comment_text,
    comment_adf,
    plain_text_adf,
)
from radar_equipo.jira.jql import build_project_assignees_jql
from radar_equipo.messages import (
    INVALID_ACCOUNT_ID_MESSAGE,
    INVALID_COMMENT_MESSAGE,
    INVALID_FIELD_KEY_MESSAGE,
    INVALID_MENTION_MESSAGE,
    INVALID_TRANSITION_ID_MESSAGE,
    JIRA_AUTH_MESSAGE,
    JIRA_FORBIDDEN_MESSAGE,
    JIRA_MALFORMED_REASON,
    JIRA_NETWORK_REASON,
    JIRA_NOT_CONFIGURED_MESSAGE,
    JIRA_NOT_FOUND_MESSAGE,
    JIRA_QUERY_MESSAGE,
    JIRA_QUERY_UNKNOWN_MESSAGE,
    JIRA_STATUS_REASON,
    JIRA_UNAVAILABLE_MESSAGE,
)
from radar_equipo.models import EMAIL_MAX_LENGTH

logger = logging.getLogger(__name__)

SEARCH_PATH = "/rest/api/3/search/jql"
MYSELF_PATH = "/rest/api/3/myself"
ISSUE_PATH = "/rest/api/3/issue/{issue_key}"
ISSUE_TRANSITIONS_PATH = "/rest/api/3/issue/{issue_key}/transitions?expand=transitions.fields"
ISSUE_FIELDS_PATH = "/rest/api/3/issue/{issue_key}?fields={fields}"
ISSUE_TRANSITION_PATH = "/rest/api/3/issue/{issue_key}/transitions"
ISSUE_ASSIGNEE_PATH = "/rest/api/3/issue/{issue_key}/assignee"
ISSUE_COMMENT_PATH = "/rest/api/3/issue/{issue_key}/comment"
ISSUE_COMMENTS_PATH = "/rest/api/3/issue/{issue_key}/comment?orderBy=-created&maxResults={size}"
COMMENTS_PAGE_SIZE = 10
ACCOUNT_ID_PATTERN = re.compile(r"[A-Za-z0-9:_-]{1,128}")
TRANSITION_ID_PATTERN = re.compile(r"[0-9]{1,10}")
FIELD_KEY_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}")
FIELD_KEYS_SEPARATOR = ","
LABEL_ADD_OPERATION = "add"
LABEL_REMOVE_OPERATION = "remove"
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
    "parent",
    "labels",
    "reporter",
]
ASSIGNEE_FIELDS = ["assignee"]
PAGE_SIZE = 100
CHANGELOG_EXPAND = "changelog"
STATUS_FIELD_NAME = "status"
EN_DEPLOY_STATUS_NAME = "en deploy"
MAX_PAGES = 20
ATLASSIAN_ACCOUNT_TYPE = "atlassian"
APP_ACCOUNT_TYPE = "app"
DONE_CATEGORY_KEY = "done"
EPIC_HIERARCHY_LEVEL = 1
OUTWARD_SIDE = "outward"
INWARD_SIDE = "inward"
LINKED_ISSUE_SIDES = (OUTWARD_SIDE, INWARD_SIDE)
BLOCKS_LINK_TYPE = "Blocks"
MAX_ATTEMPTS = 2
DEFAULT_RETRY_WAIT_S = 2
MAX_RETRY_WAIT_S = 30
RETRY_AFTER_HEADER = "Retry-After"
RATE_LIMIT_STATUS = 429
SERVER_ERROR_STATUS = 500
BAD_REQUEST_STATUS = 400
UNAUTHORIZED_STATUS = 401
FORBIDDEN_STATUS = 403
NOT_FOUND_STATUS = 404
RETRY_LOG_MESSAGE = "Jira request failed (%s); retrying once"

type Sleep = Callable[[float], None]


class JiraError(Exception):
    """Base class of every Jira client error."""


class JiraAuthError(JiraError):
    """Raised when Jira rejects the login (``401``).

    A ``403`` arrives as the subclass ``JiraForbiddenError``.
    """


class JiraForbiddenError(JiraAuthError):
    """Raised when Jira denies permission (``403``) although the login itself works."""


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


class JiraNotFoundError(JiraUnavailableError):
    """Raised when Jira answers ``404``: the resource does not exist or is not visible."""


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
    """Author and date of the last comment of an issue.

    The body of the comment is never read nor kept. A stored snapshot that still carries a
    ``text`` key is read without it.
    """

    model_config = ConfigDict(frozen=True)

    author_account_id: str | None
    author_name: str | None
    created: str | None


class JiraComment(BaseModel):
    """One comment read from Jira with its text flattened by ``adf_plain_text``.

    Unlike ``LastComment``, comments of ``app`` accounts are kept and flagged.
    """

    model_config = ConfigDict(frozen=True)

    comment_id: str
    author_account_id: str | None
    author_name: str | None
    author_is_app: bool
    created: str | None
    text: str


class CommentPage(BaseModel):
    """Comments of an issue, newest first, and how many the issue has in total."""

    model_config = ConfigDict(frozen=True)

    comments: tuple[JiraComment, ...]
    total: int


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
    status_category: str = ""
    epic_key: str | None = None
    epic_summary: str | None = None
    labels: tuple[str, ...] = ()
    reporter_account_id: str | None = None
    reporter_name: str | None = None
    reporter_account_type: str | None = None
    deployed: str | None = None


class JiraUser(BaseModel):
    """Jira account returned by a user search."""

    model_config = ConfigDict(frozen=True)

    account_id: str
    display_name: str
    email: str | None = None


class JiraRequiredField(BaseModel):
    """Field Jira requires on a transition screen.

    ``key`` is the field key (``resolution``, ``customfield_10010``) and ``name`` its display
    name, or the key when Jira gives no name.
    """

    model_config = ConfigDict(frozen=True)

    key: str
    name: str


class JiraTransition(BaseModel):
    """Workflow transition an issue can take now.

    ``required_fields`` holds the fields Jira requires on the transition screen and for which it
    has no default value, in Jira's order.
    """

    model_config = ConfigDict(frozen=True)

    transition_id: str
    to_name: str
    to_category: str
    required_fields: tuple[JiraRequiredField, ...] = ()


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


def _require_clean_comment(text: str) -> None:
    """Check that a comment is not empty and already cleaned by ``clean_comment_text``.

    Args:
        text: Comment text to check.

    Raises:
        ValueError: If ``text`` is empty or changes when cleaned; the message never contains
            the text.
    """
    if not text or clean_comment_text(text) != text:
        raise ValueError(INVALID_COMMENT_MESSAGE)


def _require_valid_mention(mention: CommentMention) -> None:
    """Check that a mention has a valid account id and a non-empty name.

    Raises:
        ValueError: If the account id does not match ``ACCOUNT_ID_PATTERN`` or the name is empty.
    """
    if not ACCOUNT_ID_PATTERN.fullmatch(mention.account_id) or not mention.name:
        raise ValueError(INVALID_MENTION_MESSAGE)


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


def _optional_text(value: Any) -> str | None:
    """Return ``value`` if it is text, otherwise ``None``."""
    return value if isinstance(value, str) else None


def _comment_parts(comment: dict[str, Any]) -> tuple[str | None, str | None, str | None, bool]:
    """Read the author account id, author name, date and ``app`` flag of a raw comment."""
    author = _mapping(comment.get("author"))
    return (
        _optional_text(author.get("accountId")),
        _optional_text(author.get("displayName")),
        _optional_text(comment.get("created")),
        author.get("accountType") == APP_ACCOUNT_TYPE,
    )


def _parse_comment(raw: Any) -> LastComment | None:
    """Convert a raw comment keeping only its author and date.

    A comment that is not a JSON object or that comes from an ``app`` account is skipped.
    """
    if not isinstance(raw, dict):
        return None
    account_id, name, created, is_app = _comment_parts(raw)
    if is_app:
        return None
    return LastComment(author_account_id=account_id, author_name=name, created=created)


def _parse_full_comment(raw: Any) -> JiraComment | None:
    """Convert a raw comment keeping its author, date and plain text; a non-object gives ``None``.

    Comments of ``app`` accounts are kept, flagged by ``author_is_app``.
    """
    if not isinstance(raw, dict):
        return None
    account_id, name, created, is_app = _comment_parts(raw)
    return JiraComment(
        comment_id=_text(raw.get("id")),
        author_account_id=account_id,
        author_name=name,
        author_is_app=is_app,
        created=created,
        text=adf_plain_text(raw.get("body")),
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


def _parse_epic(raw: Any) -> tuple[str | None, str | None]:
    """Return the key and summary of a ``parent`` that is an epic, else ``(None, None)``.

    The parent is an epic only when its issue type has ``hierarchyLevel`` equal to
    ``EPIC_HIERARCHY_LEVEL``; any missing or malformed part gives no epic.
    """
    parent = _mapping(raw)
    fields = _mapping(parent.get("fields"))
    level = _mapping(fields.get("issuetype")).get("hierarchyLevel")
    key = parent.get("key")
    is_epic = type(level) is int and level == EPIC_HIERARCHY_LEVEL
    if not is_epic or not isinstance(key, str) or not key:
        return None, None
    return key, _text(fields.get("summary"))


def _parse_labels(raw: Any) -> tuple[str, ...]:
    """Return the non-empty text entries of a ``labels`` list, or ``()`` if it is not a list."""
    if not isinstance(raw, list):
        return ()
    return tuple(label for label in raw if isinstance(label, str) and label)


def _status_moved_to_deploy(history: Any) -> str | None:
    """Return the ``created`` text of a changelog history that moves the status to deploy."""
    if not isinstance(history, dict):
        return None
    created = history.get("created")
    items = history.get("items")
    if not isinstance(created, str) or not isinstance(items, list):
        return None
    for item in items:
        if (
            isinstance(item, dict)
            and item.get("field") == STATUS_FIELD_NAME
            and isinstance(item.get("toString"), str)
            and item["toString"].strip().casefold() == EN_DEPLOY_STATUS_NAME
        ):
            return created
    return None


def aware_moment(text: str | None) -> dt.datetime | None:
    """Parse an ISO moment with a time zone; ``None`` if it is missing or unusable."""
    if not text:
        return None
    try:
        moment = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else None


def _changelog_is_truncated(raw: dict[str, Any], received: int) -> bool:
    """Tell whether Jira reports more histories (``total``) than the ones it sent."""
    total = raw.get("total")
    return isinstance(total, int) and not isinstance(total, bool) and total > received


def _parse_changelog_deployed(raw: Any) -> str | None:
    """Return the oldest moment the status moved to «En Deploy», or ``None`` if there is none.

    Only the ``created`` text of that history is kept, never the rest of the changelog. A
    missing, malformed or truncated changelog (``total`` above the histories received, so the
    first move may be missing) gives ``None`` without an error.
    """
    if not isinstance(raw, dict) or not isinstance(raw.get("histories"), list):
        return None
    if _changelog_is_truncated(raw, len(raw["histories"])):
        return None
    moments = []
    for history in raw["histories"]:
        created = _status_moved_to_deploy(history)
        moment = aware_moment(created)
        if created is not None and moment is not None:
            moments.append((moment, created))
    return min(moments)[1] if moments else None


def _non_empty_text(value: Any) -> str | None:
    """Return ``value`` if it is non-empty text, otherwise ``None``."""
    text = _optional_text(value)
    return text or None


def _parse_reporter(raw: Any) -> tuple[str | None, str | None, str | None]:
    """Read the account id, display name and account type of a raw ``reporter``.

    The reporter is optional and is stored without judging it: a missing or odd shape, or a part
    that is not non-empty text, gives ``None`` for that part and never an error.
    """
    reporter = _mapping(raw)
    return (
        _non_empty_text(reporter.get("accountId")),
        _non_empty_text(reporter.get("displayName")),
        _non_empty_text(reporter.get("accountType")),
    )


def _parse_issue(raw: Any) -> JiraIssue:
    """Convert a raw Jira issue, raising ``JiraUnavailableError`` if it is malformed."""
    try:
        fields = raw["fields"]
        assignee = fields.get("assignee") or {}
        priority = fields.get("priority") or {}
        last_comment, comments_incomplete = _parse_last_comment(fields.get("comment"))
        epic_key, epic_summary = _parse_epic(fields.get("parent"))
        category = _mapping(fields["status"].get("statusCategory"))
        reporter_account_id, reporter_name, reporter_account_type = _parse_reporter(
            fields.get("reporter")
        )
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
            status_category=_text(category.get("key")),
            epic_key=epic_key,
            epic_summary=epic_summary,
            labels=_parse_labels(fields.get("labels")),
            reporter_account_id=reporter_account_id,
            reporter_name=reporter_name,
            reporter_account_type=reporter_account_type,
            deployed=_parse_changelog_deployed(raw.get("changelog")),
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


def _parse_required_fields(raw: Any) -> tuple[JiraRequiredField, ...]:
    """Return the required fields without a default value, in Jira's order.

    A field without ``name`` is named after its key. Anything that is not an object is ignored.
    """
    required: list[JiraRequiredField] = []
    for key, field in _mapping(raw).items():
        details = _mapping(field)
        if details.get("required") is True and details.get("hasDefaultValue") is not True:
            required.append(JiraRequiredField(key=key, name=_text(details.get("name")) or key))
    return tuple(required)


def _parse_transition(raw: Any) -> JiraTransition | None:
    """Convert a raw transition; one without a valid id or destination name gives ``None``."""
    entry = _mapping(raw)
    transition_id = entry.get("id")
    destination = _mapping(entry.get("to"))
    to_name = _text(destination.get("name"))
    if (
        not isinstance(transition_id, str)
        or not TRANSITION_ID_PATTERN.fullmatch(transition_id)
        or not to_name
    ):
        return None
    return JiraTransition(
        transition_id=transition_id,
        to_name=to_name,
        to_category=_text(_mapping(destination.get("statusCategory")).get("key")),
        required_fields=_parse_required_fields(entry.get("fields")),
    )


class JiraClient:
    """Client of the Jira Cloud REST API v3: reads, plus three bounded writes."""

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
        retry: bool = True,
    ) -> httpx.Response:
        """Send a request, retrying once by default on network errors, ``5xx`` and ``429``.

        Args:
            method: HTTP method.
            path: Path below the Jira site.
            json: JSON body.
            retry: ``False`` for writes that are not idempotent: the first failure is final.

        Returns:
            The successful response.

        Raises:
            JiraAuthError: On ``401``.
            JiraForbiddenError: On ``403``.
            JiraQueryError: On ``400``.
            JiraNotFoundError: On ``404``.
            JiraUnavailableError: If the request keeps failing or the status is unexpected.
        """
        max_attempts = MAX_ATTEMPTS if retry else 1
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
                if response.status_code == UNAUTHORIZED_STATUS:
                    raise JiraAuthError(JIRA_AUTH_MESSAGE)
                if response.status_code == FORBIDDEN_STATUS:
                    raise JiraForbiddenError(JIRA_FORBIDDEN_MESSAGE)
                if response.status_code == NOT_FOUND_STATUS:
                    raise JiraNotFoundError(JIRA_NOT_FOUND_MESSAGE)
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
            if attempt >= max_attempts:
                raise _unavailable(reason) from cause
            logger.warning(RETRY_LOG_MESSAGE, reason)
            self._sleep(_retry_wait(response))

    def search_issues(self, jql: str, *, with_changelog: bool = False) -> SearchResult:
        """Search issues, following ``nextPageToken`` up to ``MAX_PAGES`` pages.

        Args:
            jql: Final JQL composed by the application.
            with_changelog: Ask Jira to expand the changelog so ``JiraIssue.deployed`` is read.

        Returns:
            The issues found; ``truncated`` is true if the page cap was reached or a page token
            repeated.

        Raises:
            JiraAuthError: If Jira rejects the login.
            JiraQueryError: If Jira rejects the query.
            JiraUnavailableError: If Jira is unavailable or answers an unexpected format.
        """
        body: dict[str, Any] = {"jql": jql, "fields": SEARCH_FIELDS, "maxResults": PAGE_SIZE}
        if with_changelog:
            body["expand"] = CHANGELOG_EXPAND
        issues, truncated = self._search_pages(body, _parse_issue)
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

    def set_label(self, issue_key: str, label: str, *, present: bool) -> None:
        """Add or remove one label on one issue (``PUT /rest/api/3/issue/{issue_key}``).

        Both values are validated before the URL is built,
        and the body holds a single ``add`` or ``remove`` operation on ``labels``. Adding a label
        that is already there or removing one that is not changes nothing, so the single retry of
        ``_request`` cannot leave a state different from the requested one.

        Args:
            issue_key: Key of the issue; must match ``ISSUE_KEY_PATTERN``.
            label: Label to add or remove; must match ``LABEL_PATTERN``.
            present: ``True`` to add the label, ``False`` to remove it.

        Raises:
            ValueError: If ``issue_key`` or ``label`` is invalid (no request is made).
            JiraAuthError: If Jira rejects the login.
            JiraForbiddenError: If Jira denies permission to edit the issue.
            JiraNotFoundError: If the issue does not exist or is not visible.
            JiraQueryError: If Jira rejects the update.
            JiraUnavailableError: If Jira is unavailable or answers an unexpected status.
        """
        if not ISSUE_KEY_PATTERN.fullmatch(issue_key):
            raise ValueError(INVALID_ISSUE_KEY_MESSAGE)
        if not LABEL_PATTERN.fullmatch(label):
            raise ValueError(INVALID_PRIORITY_LABEL_MESSAGE)
        operation = LABEL_ADD_OPERATION if present else LABEL_REMOVE_OPERATION
        self._request(
            "PUT",
            ISSUE_PATH.format(issue_key=issue_key),
            json={"update": {"labels": [{operation: label}]}},
        )

    def get_transitions(self, issue_key: str) -> tuple[JiraTransition, ...]:
        """List the transitions an issue can take now (``GET .../transitions``).

        It is a read, so it uses the normal retry. Transitions without a valid id or destination
        name are left out.

        Args:
            issue_key: Key of the issue; must match ``ISSUE_KEY_PATTERN``.

        Returns:
            The transitions in the order Jira reports them; empty if there are none.

        Raises:
            ValueError: If ``issue_key`` is invalid (no request is made).
            JiraAuthError: If Jira rejects the login.
            JiraForbiddenError: If Jira denies permission.
            JiraNotFoundError: If the issue does not exist or is not visible.
            JiraUnavailableError: If Jira is unavailable or answers an unexpected format.
        """
        if not ISSUE_KEY_PATTERN.fullmatch(issue_key):
            raise ValueError(INVALID_ISSUE_KEY_MESSAGE)
        data = _json_body(self._request("GET", ISSUE_TRANSITIONS_PATH.format(issue_key=issue_key)))
        try:
            items = data["transitions"]
        except (KeyError, TypeError) as error:
            raise _unavailable(JIRA_MALFORMED_REASON) from error
        if not isinstance(items, list):
            raise _unavailable(JIRA_MALFORMED_REASON)
        parsed = (_parse_transition(item) for item in items)
        return tuple(transition for transition in parsed if transition is not None)

    def get_issue_fields(self, issue_key: str, field_keys: list[str]) -> dict[str, Any]:
        """Read some fields of an issue (``GET /rest/api/3/issue/{issue_key}?fields=...``).

        It is a read, so it uses the normal retry. Every key is validated before the URL is built.

        Args:
            issue_key: Key of the issue; must match ``ISSUE_KEY_PATTERN``.
            field_keys: Keys of the fields to read; a non-empty list, each matching
                ``FIELD_KEY_PATTERN``.

        Returns:
            The requested fields Jira returned; a requested field Jira omitted is absent.

        Raises:
            ValueError: If ``issue_key`` or any field key is invalid, or the list is empty (no
                request is made).
            JiraAuthError: If Jira rejects the login.
            JiraForbiddenError: If Jira denies permission.
            JiraNotFoundError: If the issue does not exist or is not visible.
            JiraUnavailableError: If Jira is unavailable or answers an unexpected format.
        """
        if not ISSUE_KEY_PATTERN.fullmatch(issue_key):
            raise ValueError(INVALID_ISSUE_KEY_MESSAGE)
        if not field_keys or not all(FIELD_KEY_PATTERN.fullmatch(key) for key in field_keys):
            raise ValueError(INVALID_FIELD_KEY_MESSAGE)
        path = ISSUE_FIELDS_PATH.format(
            issue_key=issue_key, fields=FIELD_KEYS_SEPARATOR.join(field_keys)
        )
        data = _json_body(self._request("GET", path))
        try:
            fields = data["fields"]
        except (KeyError, TypeError) as error:
            raise _unavailable(JIRA_MALFORMED_REASON) from error
        if not isinstance(fields, dict):
            raise _unavailable(JIRA_MALFORMED_REASON)
        return {key: fields[key] for key in field_keys if key in fields}

    def get_comments(self, issue_key: str) -> CommentPage:
        """Read the newest comments of an issue (``GET .../comment``, one request).

        It is a read, so it uses the normal retry. The query is fixed: newest first and at most
        ``COMMENTS_PAGE_SIZE`` comments. Comments of ``app`` accounts are included.

        Args:
            issue_key: Key of the issue; must match ``ISSUE_KEY_PATTERN``.

        Returns:
            The comments in the order Jira reports them and the total the issue has (the number
            received when Jira gives no usable total).

        Raises:
            ValueError: If ``issue_key`` is invalid (no request is made).
            JiraAuthError: If Jira rejects the login.
            JiraForbiddenError: If Jira denies permission.
            JiraNotFoundError: If the issue does not exist or is not visible.
            JiraUnavailableError: If Jira is unavailable or answers an unexpected format.
        """
        if not ISSUE_KEY_PATTERN.fullmatch(issue_key):
            raise ValueError(INVALID_ISSUE_KEY_MESSAGE)
        path = ISSUE_COMMENTS_PATH.format(issue_key=issue_key, size=COMMENTS_PAGE_SIZE)
        data = _json_body(self._request("GET", path))
        raw_comments = data.get("comments") if isinstance(data, dict) else None
        if not isinstance(raw_comments, list):
            raise _unavailable(JIRA_MALFORMED_REASON)
        parsed = (_parse_full_comment(raw) for raw in raw_comments)
        comments = tuple(comment for comment in parsed if comment is not None)
        total = data.get("total")
        usable_total = isinstance(total, int) and not isinstance(total, bool)
        return CommentPage(comments=comments, total=total if usable_total else len(comments))

    def transition_issue(
        self, issue_key: str, transition_id: str, *, comment: str | None = None
    ) -> None:
        """Move an issue through one transition (``POST .../transitions``).

        The body names the transition and, when ``comment`` is given, adds it under
        ``update.comment`` as an ADF document built by ``plain_text_adf`` (never read as markup),
        so the comment and the status change travel in one request. The request is not retried:
        repeating an applied transition fails with a misleading ``400``, and after a network
        error or a ``5xx`` it is unknown whether Jira applied it.

        Args:
            issue_key: Key of the issue; must match ``ISSUE_KEY_PATTERN``.
            transition_id: Id of the transition; must match ``TRANSITION_ID_PATTERN``.
            comment: Optional comment text already cleaned with ``clean_comment_text`` and not
                empty; ``None`` sends the transition alone.

        Raises:
            ValueError: If ``issue_key``, ``transition_id`` or ``comment`` is invalid, checked in
                that order (no request is made); the message never contains the comment.
            JiraAuthError: If Jira rejects the login.
            JiraForbiddenError: If Jira denies permission to transition the issue.
            JiraNotFoundError: If the issue does not exist or is not visible.
            JiraQueryError: If Jira rejects the transition (for example, a required field).
            JiraUnavailableError: If Jira is unavailable or answers an unexpected status.
        """
        if not ISSUE_KEY_PATTERN.fullmatch(issue_key):
            raise ValueError(INVALID_ISSUE_KEY_MESSAGE)
        if not TRANSITION_ID_PATTERN.fullmatch(transition_id):
            raise ValueError(INVALID_TRANSITION_ID_MESSAGE)
        body: dict[str, Any] = {"transition": {"id": transition_id}}
        if comment is not None:
            _require_clean_comment(comment)
            body["update"] = {"comment": [{"add": {"body": plain_text_adf(comment)}}]}
        self._request(
            "POST",
            ISSUE_TRANSITION_PATH.format(issue_key=issue_key),
            json=body,
            retry=False,
        )

    def assign_issue(self, issue_key: str, account_id: str) -> None:
        """Assign one issue to one account (``PUT /rest/api/3/issue/{issue_key}/assignee``).

        Both values are validated before the URL is built and the body holds only the account id.
        Assigning the same account twice leaves the same state, so the normal retry of
        ``_request`` is safe.

        Args:
            issue_key: Key of the issue; must match ``ISSUE_KEY_PATTERN``.
            account_id: Atlassian account id; must match ``ACCOUNT_ID_PATTERN``.

        Raises:
            ValueError: If ``issue_key`` or ``account_id`` is invalid (no request is made).
            JiraAuthError: If Jira rejects the login.
            JiraForbiddenError: If Jira denies permission to assign the issue.
            JiraNotFoundError: If the issue does not exist or is not visible.
            JiraQueryError: If Jira rejects the assignment (for example a non-assignable user).
            JiraUnavailableError: If Jira is unavailable or answers an unexpected status.
        """
        if not ISSUE_KEY_PATTERN.fullmatch(issue_key):
            raise ValueError(INVALID_ISSUE_KEY_MESSAGE)
        if not ACCOUNT_ID_PATTERN.fullmatch(account_id):
            raise ValueError(INVALID_ACCOUNT_ID_MESSAGE)
        self._request(
            "PUT",
            ISSUE_ASSIGNEE_PATH.format(issue_key=issue_key),
            json={"accountId": account_id},
        )

    def add_comment(
        self, issue_key: str, text: str, mentions: tuple[CommentMention, ...] = ()
    ) -> JiraComment | None:
        """Add one comment to an issue (``POST /rest/api/3/issue/{issue_key}/comment``).

        The body is only ``{"body": <ADF>}`` built by ``comment_adf``: the text is never read as
        markup and the mentions use exactly the account ids given. The request is not retried:
        repeating it could duplicate the comment, and after a network error or a ``5xx`` it is
        unknown whether Jira saved it.

        Args:
            issue_key: Key of the issue; must match ``ISSUE_KEY_PATTERN``.
            text: Comment text already cleaned with ``clean_comment_text`` and not empty.
            mentions: People to mention; each needs an account id matching
                ``ACCOUNT_ID_PATTERN`` and a non-empty name.

        Returns:
            The comment Jira created, or ``None`` if the response cannot be read (the comment
            was saved anyway).

        Raises:
            ValueError: If ``issue_key``, ``text`` or any mention is invalid, checked in that
                order (no request is made); the message never contains the text.
            JiraAuthError: If Jira rejects the login.
            JiraForbiddenError: If Jira denies permission to comment.
            JiraNotFoundError: If the issue does not exist or is not visible.
            JiraQueryError: If Jira rejects the comment.
            JiraUnavailableError: If Jira is unavailable or answers an unexpected status.
        """
        if not ISSUE_KEY_PATTERN.fullmatch(issue_key):
            raise ValueError(INVALID_ISSUE_KEY_MESSAGE)
        _require_clean_comment(text)
        for mention in mentions:
            _require_valid_mention(mention)
        response = self._request(
            "POST",
            ISSUE_COMMENT_PATH.format(issue_key=issue_key),
            json={"body": comment_adf(text, mentions)},
            retry=False,
        )
        try:
            return _parse_full_comment(response.json())
        except ValueError:
            return None
