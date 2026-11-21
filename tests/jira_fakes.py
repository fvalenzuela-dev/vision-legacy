"""Doubles and builders for the Jira-backed web tests."""

import datetime as dt
import json
from typing import Any

import httpx

from radar_equipo.config import Settings

JIRA_URL = "https://acme.atlassian.net"
JIRA_TOKEN = "secret-token-xyz"
JIRA_EMAIL = "lead@acme.com"
BASE_JQL = "project = OPS"
NOW = dt.datetime(2026, 11, 20, 15, 0)
SEARCH_PATH = "/rest/api/3/search/jql"
PARSE_PATH = "/rest/api/3/jql/parse"
USERS_PATH = "/rest/api/3/user/search"
ASSIGNABLE_USERS_PATH = "/rest/api/3/user/assignable/search"
JIRA_ROUTES = {SEARCH_PATH, PARSE_PATH, USERS_PATH, ASSIGNABLE_USERS_PATH}
ANA_ACCOUNT = "acc-ana"
ZOE_ACCOUNT = "acc-zoe"
VALID_PARSE_BODY = {"queries": [{"errors": []}]}


def issue_json(
    issue_key: str,
    account_id: str | None = ANA_ACCOUNT,
    name: str = "Ana",
    summary: str | None = None,
) -> dict[str, Any]:
    """Build a Jira issue as returned by the search endpoint."""
    assignee = None if account_id is None else {"accountId": account_id, "displayName": name}
    return {
        "key": issue_key,
        "fields": {
            "summary": summary or f"Summary of {issue_key}",
            "status": {"name": "Open"},
            "assignee": assignee,
            "priority": {"name": "High"},
            "created": "2026-11-01T10:00:00.000-0300",
            "updated": "2026-11-02T10:00:00.000-0300",
            "resolutiondate": None,
        },
    }


class FakeJira:
    """HTTP double of the read endpoints; anything else fails the test."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.search_status = 200
        self.search_body: Any = {
            "issues": [
                issue_json("OPS-1"),
                issue_json("OPS-2", account_id=None),
                issue_json("OPS-3", ZOE_ACCOUNT, "Zoe"),
            ]
        }
        self.search_pages: list[Any] = []
        self.parse_status = 200
        self.parse_body: Any = VALID_PARSE_BODY
        self.assignable_status = 200
        self.assignable_pages: list[Any] = []
        self.assignable_body: Any = [
            {"accountId": "acc-bea", "displayName": "Bea Ruiz", "accountType": "atlassian"},
            {"accountId": ANA_ACCOUNT, "displayName": "Ana Gómez", "accountType": "atlassian"},
            {"accountId": "app-1", "displayName": "Some Bot", "accountType": "app"},
        ]
        self.users_status = 200
        self.users_body: Any = [
            {"accountId": ANA_ACCOUNT, "displayName": "Ana Gómez", "accountType": "atlassian"},
            {"accountId": "app-1", "displayName": "Some Bot", "accountType": "app"},
        ]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.url.path in JIRA_ROUTES, request.url.path
        self.requests.append(request)
        if request.url.path == SEARCH_PATH:
            if self.search_pages:
                return httpx.Response(self.search_status, json=self.search_pages.pop(0))
            return httpx.Response(self.search_status, json=self.search_body)
        if request.url.path == PARSE_PATH:
            return httpx.Response(self.parse_status, json=self.parse_body)
        if request.url.path == ASSIGNABLE_USERS_PATH:
            if self.assignable_pages:
                return httpx.Response(self.assignable_status, json=self.assignable_pages.pop(0))
            return httpx.Response(self.assignable_status, json=self.assignable_body)
        return httpx.Response(self.users_status, json=self.users_body)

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
