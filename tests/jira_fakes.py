"""Doubles and builders for the Jira-backed web tests."""

import datetime as dt
import json
import re
from typing import Any

import httpx

from radar_equipo.config import Settings

JIRA_URL = "https://acme.atlassian.net"
JIRA_TOKEN = "secret-token-xyz"
JIRA_EMAIL = "lead@acme.com"
BASE_JQL = "project = OPS"
NOW = dt.datetime(2026, 11, 20, 15, 0)
SEARCH_PATH = "/rest/api/3/search/jql"
MYSELF_PATH = "/rest/api/3/myself"
JIRA_ROUTES = {SEARCH_PATH, MYSELF_PATH}
ISSUE_PATH_PREFIX = "/rest/api/3/issue/"
ISSUE_KEY_ROUTE = re.compile(r"/rest/api/3/issue/[A-Z][A-Z0-9_]{1,9}-[1-9][0-9]{0,9}")
TRANSITIONS_ROUTE = re.compile(r"/rest/api/3/issue/[A-Z][A-Z0-9_]{1,9}-[1-9][0-9]{0,9}/transitions")
ASSIGNEE_ROUTE = re.compile(r"/rest/api/3/issue/[A-Z][A-Z0-9_]{1,9}-[1-9][0-9]{0,9}/assignee")
COMMENTS_ROUTE = re.compile(r"/rest/api/3/issue/[A-Z][A-Z0-9_]{1,9}-[1-9][0-9]{0,9}/comment")
TRANSITIONS_QUERY = b"expand=transitions.fields"
COMMENTS_QUERY = b"orderBy=-created&maxResults=10"
LEAD_ACCOUNT = "acc-lead"
ANA_ACCOUNT = "acc-ana"
ZOE_ACCOUNT = "acc-zoe"


def issue_json(
    issue_key: str,
    account_id: str | None = ANA_ACCOUNT,
    name: str = "Ana",
    summary: str | None = None,
    account_type: str | None = "atlassian",
    email: str | None = None,
    links: list[dict[str, Any]] | None = None,
    comment: dict[str, Any] | None = None,
    status: str = "Open",
    status_category: str = "new",
    resolved: str | None = None,
    parent: dict[str, Any] | None = None,
    labels: Any = None,
    reporter: Any = None,
    deployed: str | None = None,
) -> dict[str, Any]:
    """Build a Jira issue as returned by the search endpoint.

    ``account_type`` and ``email`` are left out of the assignee when they are ``None``; ``links``,
    ``comment``, ``parent``, ``labels`` and ``reporter`` are the raw ``issuelinks``, ``comment``,
    ``parent``, ``labels`` and ``reporter`` fields, left out when ``None``. ``status_category`` is
    the key of the status category (``new``, ``indeterminate`` or ``done``) and ``resolved`` the
    raw ``resolutiondate``. ``deployed`` adds a changelog with one move to «En Deploy» created at
    that moment (no changelog when ``None``).
    """
    assignee: dict[str, Any] | None = None
    if account_id is not None:
        assignee = {"accountId": account_id, "displayName": name}
        if account_type is not None:
            assignee["accountType"] = account_type
        if email is not None:
            assignee["emailAddress"] = email
    fields: dict[str, Any] = {
        "summary": summary or f"Summary of {issue_key}",
        "status": {"name": status, "statusCategory": {"key": status_category}},
        "assignee": assignee,
        "priority": {"name": "High"},
        "created": "2026-11-01T10:00:00.000-0300",
        "updated": "2026-11-02T10:00:00.000-0300",
        "resolutiondate": resolved,
    }
    if parent is not None:
        fields["parent"] = parent
    if labels is not None:
        fields["labels"] = labels
    if reporter is not None:
        fields["reporter"] = reporter
    if links is not None:
        fields["issuelinks"] = links
    if comment is not None:
        fields["comment"] = comment
    raw: dict[str, Any] = {"key": issue_key, "fields": fields}
    if deployed is not None:
        raw["changelog"] = {
            "histories": [
                {"created": deployed, "items": [{"field": "status", "toString": "En Deploy"}]}
            ]
        }
    return raw


def comment_json(
    comment_id: str,
    text: str,
    account_id: str | None = LEAD_ACCOUNT,
    name: str | None = "Lead",
    created: str = "2026-12-02T10:15:00.000+0000",
    account_type: str = "atlassian",
) -> dict[str, Any]:
    """Build a Jira comment with a one-paragraph ADF body, as the comment endpoint returns it."""
    author: dict[str, Any] = {"accountType": account_type}
    if account_id is not None:
        author["accountId"] = account_id
    if name is not None:
        author["displayName"] = name
    return {
        "id": comment_id,
        "author": author,
        "created": created,
        "body": {
            "type": "doc",
            "version": 1,
            "content": [{"type": "paragraph", "content": [{"type": "text", "text": text}]}],
        },
    }


def _reply(status: int, body: Any) -> httpx.Response:
    """Build a response with a JSON body, or an empty one when ``body`` is ``None``."""
    if body is None:
        return httpx.Response(status)
    return httpx.Response(status, json=body)


class FakeJira:
    """HTTP double of the read endpoints, the label ``PUT`` and the issue sub-resources.

    ``GET /issue/{key}`` is accepted only with the ``fields`` parameter (``issue_requests``,
    ``issue_status`` and ``issue_body``).

    The comment route accepts the fixed listing ``GET`` (``comment_list_requests``, answered with
    ``comments_status`` and ``comments_body``) and the ``POST`` without query
    (``comment_requests``, answered with ``comment_post_status`` and ``comment_post_body``).

    The transitions route accepts the listing ``GET`` and the transition ``POST``. The assignee
    route accepts only a ``PUT`` without query (``assignee_requests``, answered with
    ``assignee_status``, ``204`` by default). Every other method or path fails the test.

    ``requests`` only holds the searches: ``GET /myself`` is answered apart and recorded in
    ``myself_requests``. ``search_by_jql`` maps a fragment of the JQL to the reply of the searches
    that contain it (a body, or a whole ``httpx.Response``); the first matching fragment wins and
    it takes precedence over ``search_pages`` and ``search_body``.
    """

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.myself_requests: list[httpx.Request] = []
        self.search_status = 200
        self.search_body: Any = {
            "issues": [
                issue_json("OPS-1"),
                issue_json("OPS-2", account_id=None),
                issue_json("OPS-3", ZOE_ACCOUNT, "Zoe"),
            ]
        }
        self.search_pages: list[Any] = []
        self.search_by_jql: dict[str, Any] = {}
        self.label_requests: list[httpx.Request] = []
        self.label_status = 204
        self.issue_requests: list[httpx.Request] = []
        self.issue_status = 200
        self.issue_body: Any = {"fields": {}}
        self.label_body: Any = None
        self.transition_list_requests: list[httpx.Request] = []
        self.transitions_status = 200
        self.transitions_body: Any = {"transitions": []}
        self.assignee_requests: list[httpx.Request] = []
        self.assignee_status = 204
        self.transition_requests: list[httpx.Request] = []
        self.transition_post_status = 204
        self.transition_post_body: Any = None
        self.comment_list_requests: list[httpx.Request] = []
        self.comments_status = 200
        self.comments_body: Any = {"comments": [], "total": 0}
        self.comment_requests: list[httpx.Request] = []
        self.comment_post_status = 201
        self.comment_post_body: Any = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if TRANSITIONS_ROUTE.fullmatch(request.url.path):
            assert request.method in {"GET", "POST"}, (request.method, request.url.path)
            if request.method == "POST":
                assert request.url.query == b"", request.url.query
                self.transition_requests.append(request)
                return _reply(self.transition_post_status, self.transition_post_body)
            assert request.url.query == TRANSITIONS_QUERY, request.url.query
            self.transition_list_requests.append(request)
            return httpx.Response(self.transitions_status, json=self.transitions_body)
        if COMMENTS_ROUTE.fullmatch(request.url.path):
            assert request.method in {"GET", "POST"}, (request.method, request.url.path)
            if request.method == "POST":
                assert request.url.query == b"", request.url.query
                self.comment_requests.append(request)
                return _reply(self.comment_post_status, self.comment_post_body)
            assert request.url.query == COMMENTS_QUERY, request.url.query
            assert request.content == b"", request.content
            self.comment_list_requests.append(request)
            return httpx.Response(self.comments_status, json=self.comments_body)
        if ASSIGNEE_ROUTE.fullmatch(request.url.path):
            assert request.method == "PUT", (request.method, request.url.path)
            assert request.url.query == b"", request.url.query
            self.assignee_requests.append(request)
            return httpx.Response(self.assignee_status)
        if request.url.path.startswith(ISSUE_PATH_PREFIX):
            assert request.method in {"GET", "PUT"}, (request.method, request.url.path)
            assert ISSUE_KEY_ROUTE.fullmatch(request.url.path), request.url.path
            if request.method == "GET":
                assert list(request.url.params.keys()) == ["fields"], request.url.query
                assert request.content == b"", request.content
                self.issue_requests.append(request)
                return httpx.Response(self.issue_status, json=self.issue_body)
            self.label_requests.append(request)
            if self.label_body is None:
                return httpx.Response(self.label_status)
            return httpx.Response(self.label_status, json=self.label_body)
        assert request.url.path in JIRA_ROUTES, request.url.path
        if request.url.path == MYSELF_PATH:
            assert request.method == "GET"
            self.myself_requests.append(request)
            return httpx.Response(200, json={"accountId": LEAD_ACCOUNT, "accountType": "atlassian"})
        self.requests.append(request)
        jql = json.loads(request.content)["jql"]
        for fragment, reply in self.search_by_jql.items():
            if fragment in jql:
                if isinstance(reply, httpx.Response):
                    return reply
                return httpx.Response(self.search_status, json=reply)
        if self.search_pages:
            return httpx.Response(self.search_status, json=self.search_pages.pop(0))
        return httpx.Response(self.search_status, json=self.search_body)

    def count(self, path: str) -> int:
        """Number of requests received on ``path``."""
        return sum(1 for request in self.requests if request.url.path == path)

    def jqls(self) -> list[str]:
        """JQL of every search request, in order."""
        return [
            json.loads(request.content)["jql"]
            for request in self.requests
            if request.url.path == SEARCH_PATH
        ]


def jira_settings(configured: bool = True, **overrides: Any) -> Settings:
    """Settings with a complete Jira configuration, or with none."""
    values: dict[str, Any] = {}
    if configured:
        values = {
            "JIRA_BASE_URL": JIRA_URL,
            "JIRA_EMAIL": JIRA_EMAIL,
            "JIRA_API_TOKEN": JIRA_TOKEN,
            "JIRA_JQL": BASE_JQL,
        }
    return Settings(_env_file=None, **{**values, **overrides})
