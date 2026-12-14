import datetime as dt
import inspect
import json
import logging
import re
from collections.abc import Callable
from typing import Any

import httpx
import pytest

import jira_fakes as shared_fakes
from radar_equipo import config, messages
from radar_equipo.config import Settings
from radar_equipo.jira import client as jira_client
from radar_equipo.jira import comment_text
from radar_equipo.jira.client import JiraClient

TOKEN_VALUE = "super-secret-token-123"
BASE_URL = "https://acme.atlassian.net"
SEARCH_PATH = "/rest/api/3/search/jql"
REMOVED_ROUTE = "/rest/api/3/jql/parse"
USERS_PATH = "/rest/api/3/user/search"
MYSELF_PATH = "/rest/api/3/myself"
ISSUE_KEY = "OPS-12"
ISSUE_PATH = f"/rest/api/3/issue/{ISSUE_KEY}"
TRANSITIONS_PATH = f"{ISSUE_PATH}/transitions"
TRANSITIONS_QUERY = b"expand=transitions.fields"
COMMENT_PATH = f"{ISSUE_PATH}/comment"
ASSIGNEE_PATH = f"{ISSUE_PATH}/assignee"
CLASSIC_ACCOUNT_ID = "5b10ac8d82e05b22cc7d4ef5"
ATLASSIAN_ACCOUNT_ID = "557058:abc-123"
MAX_ACCOUNT_ID_LENGTH = 128
LONGEST_ISSUE_KEY = "ABCDEFGHIJ-9999999999"
SHORTEST_ISSUE_KEY = "AB-1"
LABEL = "LLT_Priorizado"
ALLOWED = {
    ("POST", SEARCH_PATH),
    ("GET", MYSELF_PATH),
    ("PUT", ISSUE_PATH),
    ("PUT", ASSIGNEE_PATH),
    ("GET", ISSUE_PATH),
    ("GET", TRANSITIONS_PATH),
    ("POST", TRANSITIONS_PATH),
    ("PUT", f"/rest/api/3/issue/{LONGEST_ISSUE_KEY}"),
    ("PUT", f"/rest/api/3/issue/{SHORTEST_ISSUE_KEY}"),
}
INVALID_ISSUE_KEYS = [
    "ops-1",
    "OPS-0",
    "OPS-1/../x",
    "OPS-1?x=1",
    "",
    "A-1",
    "ABCDEFGHIJK-1",
    "OPS-1 ",
    "OPS-1\n",
    "OPS 1",
    "OPS-01",
    "OPS-12345678901",
]
INVALID_LABELS = ["con espacio", "", "x" * 256, "a\tb"]
LEAKY_BODY = "leaky-jira-body-detail"
RETRY_AFTER_SECONDS = 5
JQL = "(project = OPS) AND statusCategory != Done ORDER BY priority DESC, created DESC"
EXPECTED_FIELDS = [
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
MAX_PAGES = 20
PAGE_SIZE = 100
DEFAULT_WAIT = 2
RETRY_AFTER_CAP = 30
EMAIL_MAX_LENGTH = 254
PUBLIC_METHODS = {
    "search_issues",
    "list_project_assignees",
    "current_account_id",
    "set_label",
    "get_transitions",
    "get_issue_fields",
    "transition_issue",
    "assign_issue",
    "get_comments",
    "add_comment",
}
PEOPLE_JQL = 'project = "LLT" AND assignee IS NOT EMPTY AND updated >= -90d'
PEOPLE_FIELDS = ["assignee"]
SCRIPT_SUMMARY = "<script>alert(1)</script>"

type Reply = httpx.Response | Exception


def issue_json(issue_key: str, **overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "summary": f"Summary of {issue_key}",
        "status": {"name": "Open"},
        "assignee": {"accountId": "acc-1", "displayName": "Ana"},
        "priority": {"name": "High"},
        "created": "2026-11-01T10:00:00.000-0300",
        "updated": "2026-11-02T10:00:00.000-0300",
        "resolutiondate": None,
    }
    fields.update(overrides)
    return {"key": issue_key, "fields": fields}


def page(issue_keys: list[str], token: str | None = None) -> httpx.Response:
    body: dict[str, Any] = {"issues": [issue_json(issue_key) for issue_key in issue_keys]}
    if token is not None:
        body["nextPageToken"] = token
    return httpx.Response(200, json=body)


class FakeJira:
    """HTTP double: serves scripted replies and rejects anything outside the read whitelist."""

    def __init__(
        self,
        replies: list[Reply] | Callable[[httpx.Request], Reply],
        allowed: set[tuple[str, str]] = ALLOWED,
    ):
        self.replies = replies
        self.allowed = allowed
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert (request.method, request.url.path) in self.allowed, (
            request.method,
            request.url.path,
        )
        self.requests.append(request)
        if callable(self.replies):
            reply = self.replies(request)
        else:
            reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def body(self, index: int) -> dict[str, Any]:
        return json.loads(self.requests[index].content)


def make_client(fake: FakeJira, waits: list[float] | None = None) -> JiraClient:
    settings = Settings(
        _env_file=None,
        JIRA_BASE_URL=BASE_URL,
        JIRA_EMAIL="lead@acme.com",
        JIRA_API_TOKEN=TOKEN_VALUE,
        JIRA_JQL="project = OPS",
    )
    sink = waits if waits is not None else []
    return JiraClient(settings, transport=httpx.MockTransport(fake), sleep=sink.append)


def test_search_single_page_returns_issues_and_sends_expected_body():
    fake = FakeJira([page(["OPS-1", "OPS-2"])])

    result = make_client(fake).search_issues(JQL)

    assert [issue.issue_key for issue in result.issues] == ["OPS-1", "OPS-2"]
    assert result.truncated is False
    assert len(fake.requests) == 1
    assert fake.body(0) == {"jql": JQL, "fields": EXPECTED_FIELDS, "maxResults": 100}


def test_search_parses_every_issue_field():
    fake = FakeJira([page(["OPS-1"])])

    issue = make_client(fake).search_issues(JQL).issues[0]

    assert issue.issue_key == "OPS-1"
    assert issue.summary == "Summary of OPS-1"
    assert issue.status == "Open"
    assert issue.assignee_account_id == "acc-1"
    assert issue.assignee_name == "Ana"
    assert issue.priority == "High"
    assert issue.created == "2026-11-01T10:00:00.000-0300"
    assert issue.updated == "2026-11-02T10:00:00.000-0300"
    assert issue.resolved is None


def test_search_sends_basic_auth_to_the_configured_site():
    fake = FakeJira([page(["OPS-1"])])

    make_client(fake).search_issues(JQL)

    probe = httpx.Request("GET", BASE_URL)
    next(httpx.BasicAuth("lead@acme.com", TOKEN_VALUE).auth_flow(probe))
    assert fake.requests[0].headers["authorization"] == probe.headers["authorization"]
    assert str(fake.requests[0].url).startswith(BASE_URL)


def test_search_with_null_assignee_and_priority_parses_as_none():
    reply = httpx.Response(
        200,
        json={"issues": [issue_json("OPS-1", assignee=None, priority=None)]},
    )

    issue = make_client(FakeJira([reply])).search_issues(JQL).issues[0]

    assert issue.assignee_account_id is None
    assert issue.assignee_name is None
    assert issue.priority is None


def test_search_chains_pages_in_order_with_the_page_token():
    fake = FakeJira([page(["OPS-1"], "t1"), page(["OPS-2"], "t2"), page(["OPS-3"])])

    result = make_client(fake).search_issues(JQL)

    assert [issue.issue_key for issue in result.issues] == ["OPS-1", "OPS-2", "OPS-3"]
    assert result.truncated is False
    assert "nextPageToken" not in fake.body(0)
    assert fake.body(1)["nextPageToken"] == "t1"
    assert fake.body(2)["nextPageToken"] == "t2"


def test_search_stops_on_a_repeated_token_and_flags_truncation():
    fake = FakeJira([page(["OPS-1"], "a"), page(["OPS-2"], "b"), page(["OPS-3"], "a")])

    result = make_client(fake).search_issues(JQL)

    assert len(fake.requests) == 3
    assert result.truncated is True
    assert [issue.issue_key for issue in result.issues] == ["OPS-1", "OPS-2", "OPS-3"]


def test_search_stops_when_the_token_repeats_immediately():
    fake = FakeJira(lambda request: page(["OPS-1"], "same"))

    result = make_client(fake).search_issues(JQL)

    assert len(fake.requests) == 2
    assert result.truncated is True


def test_search_caps_at_twenty_pages():
    counter = {"n": 0}

    def reply(request: httpx.Request) -> httpx.Response:
        counter["n"] += 1
        return page([f"OPS-{counter['n']}"], f"token-{counter['n']}")

    fake = FakeJira(reply)

    result = make_client(fake).search_issues(JQL)

    assert len(fake.requests) == MAX_PAGES
    assert result.truncated is True
    assert len(result.issues) == MAX_PAGES


def test_search_with_exactly_twenty_pages_is_not_truncated():
    counter = {"n": 0}

    def reply(request: httpx.Request) -> httpx.Response:
        counter["n"] += 1
        last = counter["n"] == MAX_PAGES
        return page([f"OPS-{counter['n']}"], None if last else f"token-{counter['n']}")

    result = make_client(FakeJira(reply)).search_issues(JQL)

    assert len(result.issues) == MAX_PAGES
    assert result.truncated is False


def test_search_empty_result():
    result = make_client(FakeJira([httpx.Response(200, json={"issues": []})])).search_issues(JQL)

    assert result.issues == []
    assert result.truncated is False


@pytest.mark.parametrize("status", [500, 503])
def test_server_error_then_success_retries_once_waiting_the_default(status: int):
    waits: list[float] = []
    fake = FakeJira([httpx.Response(status), page(["OPS-1"])])

    result = make_client(fake, waits).search_issues(JQL)

    assert [issue.issue_key for issue in result.issues] == ["OPS-1"]
    assert waits == [DEFAULT_WAIT]
    assert len(fake.requests) == 2


@pytest.mark.parametrize(
    ("header", "expected_wait"),
    [("7", 7), ("120", RETRY_AFTER_CAP), ("0", 0), ("soon", DEFAULT_WAIT), ("-5", DEFAULT_WAIT)],
)
def test_rate_limit_respects_retry_after_with_a_cap(header: str, expected_wait: float):
    waits: list[float] = []
    fake = FakeJira([httpx.Response(429, headers={"Retry-After": header}), page(["OPS-1"])])

    make_client(fake, waits).search_issues(JQL)

    assert waits == [expected_wait]


def test_rate_limit_without_retry_after_waits_the_default():
    waits: list[float] = []
    fake = FakeJira([httpx.Response(429), page(["OPS-1"])])

    make_client(fake, waits).search_issues(JQL)

    assert waits == [DEFAULT_WAIT]


def test_two_server_errors_raise_unavailable():
    waits: list[float] = []
    fake = FakeJira([httpx.Response(503), httpx.Response(500)])

    with pytest.raises(jira_client.JiraUnavailableError):
        make_client(fake, waits).search_issues(JQL)

    assert len(fake.requests) == 2
    assert waits == [DEFAULT_WAIT]


def test_two_connection_errors_raise_unavailable():
    fake = FakeJira([httpx.ConnectError("boom"), httpx.ConnectError("boom")])

    with pytest.raises(jira_client.JiraUnavailableError):
        make_client(fake).search_issues(JQL)

    assert len(fake.requests) == 2


@pytest.mark.parametrize(
    "error",
    [httpx.TooManyRedirects("loop"), httpx.DecodingError("bad encoding")],
)
def test_non_transport_request_errors_raise_unavailable(error: httpx.RequestError):
    fake = FakeJira([error, error])

    with pytest.raises(jira_client.JiraUnavailableError):
        make_client(fake).search_issues(JQL)

    assert len(fake.requests) == 2


@pytest.mark.parametrize("token", [5, ["a"], {"a": 1}, True])
def test_non_string_page_token_raises_unavailable(token: Any):
    reply = httpx.Response(200, json={"issues": [], "nextPageToken": token})

    with pytest.raises(jira_client.JiraUnavailableError):
        make_client(FakeJira([reply])).search_issues(JQL)


def test_connection_error_then_success_is_retried():
    waits: list[float] = []
    fake = FakeJira([httpx.ReadTimeout("slow"), page(["OPS-1"])])

    result = make_client(fake, waits).search_issues(JQL)

    assert len(result.issues) == 1
    assert waits == [DEFAULT_WAIT]


@pytest.mark.parametrize("status", [401, 403])
def test_auth_failures_raise_without_retry(status: int):
    waits: list[float] = []
    fake = FakeJira([httpx.Response(status)])

    with pytest.raises(jira_client.JiraAuthError):
        make_client(fake, waits).search_issues(JQL)

    assert len(fake.requests) == 1
    assert waits == []


def test_bad_request_raises_query_error_with_jira_messages():
    reply = httpx.Response(
        400, json={"errorMessages": ["Field 'foo' does not exist"], "errors": {"jql": "bad"}}
    )

    with pytest.raises(jira_client.JiraQueryError) as caught:
        make_client(FakeJira([reply])).search_issues(JQL)

    assert "Field 'foo' does not exist" in str(caught.value)
    assert "bad" in str(caught.value)
    assert caught.value.messages == ("Field 'foo' does not exist", "bad")


@pytest.mark.parametrize("body", [b"not json", b"[1]", b"{}"])
def test_bad_request_without_usable_messages_has_a_generic_message(body: bytes):
    fake = FakeJira([httpx.Response(400, content=body)])

    with pytest.raises(jira_client.JiraQueryError) as caught:
        make_client(fake).search_issues(JQL)

    assert caught.value.messages == ()
    assert str(caught.value)


@pytest.mark.parametrize("status", [418, 422])
def test_unexpected_client_status_raises_unavailable_without_retry(status: int):
    waits: list[float] = []
    fake = FakeJira([httpx.Response(status)])

    with pytest.raises(jira_client.JiraUnavailableError) as caught:
        make_client(fake, waits).search_issues(JQL)

    assert not isinstance(caught.value, jira_client.JiraNotFoundError)
    assert len(fake.requests) == 1
    assert waits == []


@pytest.mark.parametrize(
    "reply",
    [
        httpx.Response(200, content=b"<html>"),
        httpx.Response(200, json=[1, 2]),
        httpx.Response(200, json={"issues": [{"key": "OPS-1"}]}),
        httpx.Response(200, json={"issues": ["text"]}),
        httpx.Response(200, json={"issues": [issue_json("OPS-1", status=None)]}),
        httpx.Response(200, json={"issues": [issue_json("OPS-1", summary=None)]}),
    ],
)
def test_malformed_search_responses_raise_unavailable(reply: httpx.Response):
    with pytest.raises(jira_client.JiraUnavailableError):
        make_client(FakeJira([reply])).search_issues(JQL)


def assignee_json(account_id: str, name: str, **overrides: Any) -> dict[str, Any]:
    raw: dict[str, Any] = {
        "accountId": account_id,
        "displayName": name,
        "accountType": "atlassian",
    }
    raw.update(overrides)
    return raw


def assigned_issue(assignee: dict[str, Any] | None, key: str = "LLT-1") -> dict[str, Any]:
    return {"key": key, "fields": {"assignee": assignee}}


def people_page(issues: list[dict[str, Any]], token: str | None = None) -> httpx.Response:
    body: dict[str, Any] = {"issues": issues}
    if token is not None:
        body["nextPageToken"] = token
    return httpx.Response(200, json=body)


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"emailAddress": "ana@acme.com"}, "ana@acme.com"),
        ({}, None),
        ({"emailAddress": ""}, None),
        ({"emailAddress": None}, None),
        ({"emailAddress": "a" * EMAIL_MAX_LENGTH}, "a" * EMAIL_MAX_LENGTH),
        ({"emailAddress": "a" * (EMAIL_MAX_LENGTH + 1)}, None),
    ],
    ids=["present", "absent", "empty", "null", "at-limit", "too-long"],
)
def test_list_project_assignees_reads_the_optional_email(
    overrides: dict[str, Any], expected: str | None
):
    ana = assignee_json("acc-ana", "Ana", **overrides)
    fake = FakeJira([people_page([assigned_issue(ana)])])

    result = make_client(fake).list_project_assignees("LLT")

    assert result.users[0].email == expected


def test_list_project_assignees_returns_distinct_people_and_posts_the_people_search():
    ana = assignee_json("acc-ana", "Ana", emailAddress="ana@acme.com")
    bea = assignee_json("acc-bea", "Bea")
    fake = FakeJira(
        [people_page([assigned_issue(ana), assigned_issue(bea, "LLT-2"), assigned_issue(None)])]
    )

    result = make_client(fake).list_project_assignees("LLT")

    assert [(user.account_id, user.email) for user in result.users] == [
        ("acc-ana", "ana@acme.com"),
        ("acc-bea", None),
    ]
    assert result.truncated is False
    assert len(fake.requests) == 1
    assert fake.requests[0].method == "POST"
    assert fake.requests[0].url.path == SEARCH_PATH
    assert fake.body(0)["jql"] == PEOPLE_JQL
    assert fake.body(0)["fields"] == PEOPLE_FIELDS


def test_list_project_assignees_keeps_one_entry_per_person_across_pages():
    ana = assignee_json("acc-ana", "Ana")
    bea = assignee_json("acc-bea", "Bea")
    fake = FakeJira(
        [
            people_page([assigned_issue(ana), assigned_issue(bea)], token="t1"),
            people_page([assigned_issue(ana, "LLT-3")]),
        ]
    )

    result = make_client(fake).list_project_assignees("LLT")

    assert [user.account_id for user in result.users] == ["acc-ana", "acc-bea"]
    assert result.truncated is False
    assert fake.body(1)["nextPageToken"] == "t1"


def test_list_project_assignees_keeps_the_first_occurrence_of_a_repeated_person():
    first = assignee_json("acc-ana", "Ana", emailAddress="ana@acme.com")
    again = assignee_json("acc-ana", "Ana Renamed", emailAddress="other@acme.com")
    fake = FakeJira([people_page([assigned_issue(first), assigned_issue(again, "LLT-2")])])

    result = make_client(fake).list_project_assignees("LLT")

    assert [(user.display_name, user.email) for user in result.users] == [("Ana", "ana@acme.com")]


def test_list_project_assignees_requests_pages_of_the_page_size():
    fake = FakeJira([people_page([])])

    make_client(fake).list_project_assignees("LLT")

    assert fake.body(0)["maxResults"] == PAGE_SIZE


@pytest.mark.parametrize("account_type", ["app", "customer"])
def test_list_project_assignees_ignores_non_atlassian_accounts(account_type: str):
    bot = assignee_json("acc-bot", "Bot", accountType=account_type)
    fake = FakeJira([people_page([assigned_issue(bot)])])

    result = make_client(fake).list_project_assignees("LLT")

    assert result.users == []


def test_list_project_assignees_ignores_an_assignee_without_account_type():
    raw = {"accountId": "acc-x", "displayName": "X"}
    fake = FakeJira([people_page([assigned_issue(raw)])])

    result = make_client(fake).list_project_assignees("LLT")

    assert result.users == []


def test_list_project_assignees_without_issues_is_empty():
    fake = FakeJira([people_page([])])

    result = make_client(fake).list_project_assignees("LLT")

    assert result.users == []
    assert result.truncated is False


def test_list_project_assignees_stops_at_the_page_cap_and_flags_truncation():
    ana = assignee_json("acc-ana", "Ana")
    fake = FakeJira(
        [people_page([assigned_issue(ana)], token=f"t{number}") for number in range(MAX_PAGES)]
    )

    result = make_client(fake).list_project_assignees("LLT")

    assert len(fake.requests) == MAX_PAGES
    assert result.truncated is True
    assert [user.account_id for user in result.users] == ["acc-ana"]


def test_list_project_assignees_flags_truncation_on_a_repeated_token():
    ana = assignee_json("acc-ana", "Ana")
    fake = FakeJira(
        [people_page([assigned_issue(ana)], token="same"), people_page([], token="same")]
    )

    result = make_client(fake).list_project_assignees("LLT")

    assert result.truncated is True
    assert len(fake.requests) == 2


@pytest.mark.parametrize(
    "issue",
    [
        {"key": "LLT-1"},
        assigned_issue(assignee_json("acc-x", "X", accountId=None)),
        assigned_issue({"accountType": "atlassian", "displayName": "No id"}),
    ],
)
def test_list_project_assignees_malformed_issue_raises_unavailable(issue: dict[str, Any]):
    fake = FakeJira([people_page([issue])])

    with pytest.raises(jira_client.JiraUnavailableError):
        make_client(fake).list_project_assignees("LLT")


def test_list_project_assignees_bad_request_raises_query_error_with_jira_messages():
    body = {"errorMessages": ["The value 'LLT' does not exist for the field 'project'."]}
    fake = FakeJira([httpx.Response(400, json=body)])

    with pytest.raises(jira_client.JiraQueryError) as caught:
        make_client(fake).list_project_assignees("LLT")

    assert caught.value.messages == tuple(body["errorMessages"])


def test_list_project_assignees_auth_failure_raises_without_retry():
    fake = FakeJira([httpx.Response(401)])

    with pytest.raises(jira_client.JiraAuthError):
        make_client(fake).list_project_assignees("LLT")

    assert len(fake.requests) == 1


def test_list_project_assignees_two_server_errors_raise_unavailable_with_one_wait():
    waits: list[float] = []
    fake = FakeJira([httpx.Response(503), httpx.Response(503)])

    with pytest.raises(jira_client.JiraUnavailableError):
        make_client(fake, waits).list_project_assignees("LLT")

    assert waits == [DEFAULT_WAIT]


@pytest.mark.parametrize("key", ["llt", 'LLT" OR "1"="1'])
def test_list_project_assignees_rejects_an_invalid_key_without_requests(key: str):
    fake = FakeJira([])

    with pytest.raises(ValueError):
        make_client(fake).list_project_assignees(key)

    assert fake.requests == []


def test_token_never_leaks_from_list_project_assignees_errors(caplog: pytest.LogCaptureFixture):
    caplog.set_level(logging.DEBUG)
    client = make_client(FakeJira([httpx.Response(503), httpx.Response(503)]))

    with pytest.raises(jira_client.JiraUnavailableError) as caught:
        client.list_project_assignees("LLT")

    assert TOKEN_VALUE not in str(caught.value)
    assert TOKEN_VALUE not in repr(caught.value)
    assert TOKEN_VALUE not in caplog.text


def test_token_never_appears_in_logs_errors_or_repr(caplog: pytest.LogCaptureFixture):
    caplog.set_level(logging.DEBUG)
    fake = FakeJira([httpx.Response(503), httpx.Response(503)])
    client = make_client(fake)

    with pytest.raises(jira_client.JiraUnavailableError) as caught:
        client.search_issues(JQL)

    assert TOKEN_VALUE not in str(caught.value)
    assert TOKEN_VALUE not in repr(caught.value)
    assert TOKEN_VALUE not in repr(client)
    assert TOKEN_VALUE not in caplog.text


def test_token_does_not_leak_through_auth_and_query_errors(caplog: pytest.LogCaptureFixture):
    caplog.set_level(logging.DEBUG)
    auth_client = make_client(FakeJira([httpx.Response(401)]))
    query_client = make_client(FakeJira([httpx.Response(400, json={"errorMessages": ["bad"]})]))

    with pytest.raises(jira_client.JiraAuthError) as auth_error:
        auth_client.search_issues(JQL)
    with pytest.raises(jira_client.JiraQueryError) as query_error:
        query_client.search_issues(JQL)

    assert TOKEN_VALUE not in str(auth_error.value)
    assert TOKEN_VALUE not in str(query_error.value)
    assert TOKEN_VALUE not in caplog.text


def test_client_public_methods_are_the_reads_and_the_four_bounded_writes():
    public = {
        name
        for name, member in inspect.getmembers(JiraClient)
        if not name.startswith("_") and callable(member)
    }

    assert public == PUBLIC_METHODS


def test_client_requires_a_configured_jira():
    settings = Settings(_env_file=None)

    with pytest.raises(ValueError):
        JiraClient(settings)


def test_errors_share_a_common_base():
    assert issubclass(jira_client.JiraAuthError, jira_client.JiraError)
    assert issubclass(jira_client.JiraQueryError, jira_client.JiraError)
    assert issubclass(jira_client.JiraUnavailableError, jira_client.JiraError)


def test_fake_jira_rejects_the_user_search_route():
    fake = FakeJira([httpx.Response(200, json=[])])

    with pytest.raises(AssertionError):
        fake(httpx.Request("GET", f"{BASE_URL}{USERS_PATH}"))


def test_shared_fake_jira_rejects_the_user_search_route():
    fake = shared_fakes.FakeJira()

    with pytest.raises(AssertionError):
        fake(httpx.Request("GET", f"{BASE_URL}{USERS_PATH}"))


def test_shared_fake_jira_rejects_the_jql_parse_route():
    fake = shared_fakes.FakeJira()

    with pytest.raises(AssertionError):
        fake(httpx.Request("POST", f"{BASE_URL}{REMOVED_ROUTE}"))


@pytest.mark.parametrize("name", ["list_assignable_users"])
def test_the_assignable_users_method_is_gone(name: str):
    assert not hasattr(JiraClient, name)


@pytest.mark.parametrize(
    "name", ["ASSIGNABLE_USERS_PATH", "ASSIGNABLE_PAGE_SIZE", "MAX_USER_PAGES"]
)
def test_the_assignable_users_constants_are_gone(name: str):
    assert not hasattr(jira_client, name)


def test_fake_jira_rejects_the_assignable_users_route():
    fake = FakeJira([httpx.Response(200, json=[])])

    with pytest.raises(AssertionError):
        fake(httpx.Request("GET", f"{BASE_URL}/rest/api/3/user/assignable/search"))


def test_fake_jira_rejects_the_jql_parse_route():
    fake = FakeJira([httpx.Response(200, json={})])

    with pytest.raises(AssertionError):
        fake(httpx.Request("POST", f"{BASE_URL}{REMOVED_ROUTE}"))


@pytest.mark.parametrize("name", ["validate_jql", "_validate_by_search"])
def test_the_jql_validation_methods_are_gone(name: str):
    assert not hasattr(JiraClient, name)


@pytest.mark.parametrize(
    "name",
    [
        "JqlValidation",
        "PARSE_PATH",
        "FALLBACK_PARSE_STATUSES",
        "VALIDATION_MODE",
        "PROBE_FIELDS",
        "PROBE_PAGE_SIZE",
    ],
)
def test_the_jql_validation_symbols_are_gone(name: str):
    assert not hasattr(jira_client, name)


def test_request_no_longer_accepts_extra_statuses():
    parameters = inspect.signature(JiraClient._request).parameters

    assert "accepted" not in parameters


@pytest.mark.parametrize("name", ["_request", "_send"])
def test_private_request_methods_take_no_params_argument(name: str):
    method = getattr(JiraClient, name)

    assert "params" not in inspect.signature(method).parameters


def link_json(
    side: str = "outwardIssue",
    issue_key: str = "OPS-9",
    status: dict[str, Any] | None = None,
    **type_overrides: Any,
) -> dict[str, Any]:
    link_type: dict[str, Any] = {"name": "Blocks", "inward": "is blocked by", "outward": "blocks"}
    link_type.update(type_overrides)
    linked: dict[str, Any] = {
        "key": issue_key,
        "fields": {
            "summary": f"Summary of {issue_key}",
            "status": status
            if status is not None
            else {"name": "In Progress", "statusCategory": {"key": "indeterminate"}},
        },
    }
    return {"type": link_type, side: linked}


def links_of(*links: Any, **fields: Any) -> tuple[Any, ...]:
    reply = httpx.Response(
        200, json={"issues": [issue_json("OPS-1", issuelinks=list(links), **fields)]}
    )
    issue = make_client(FakeJira([reply])).search_issues(JQL).issues[0]
    return tuple(issue.links)


def test_outward_link_becomes_a_linked_issue_with_the_outward_text():
    links = links_of(link_json("outwardIssue"))

    assert links == (
        jira_client.LinkedIssue(
            relation="blocks",
            issue_key="OPS-9",
            summary="Summary of OPS-9",
            status="In Progress",
            done=False,
            link_type="Blocks",
            side="outward",
        ),
    )


def test_a_link_keeps_the_type_name_and_the_side_of_the_other_issue():
    links = links_of(
        link_json("outwardIssue", "OPS-1", name="Duplicate"),
        link_json("inwardIssue", "OPS-2"),
    )

    assert [(link.link_type, link.side) for link in links] == [
        ("Duplicate", "outward"),
        ("Blocks", "inward"),
    ]


def test_a_type_without_name_gets_an_empty_link_type():
    links = links_of(link_json("outwardIssue", name=None))

    assert len(links) == 1
    assert links[0].link_type == ""
    assert links[0].side == "outward"


def test_a_linked_issue_of_the_previous_format_has_empty_type_and_side():
    old = {"relation": "blocks", "issue_key": "OPS-1", "summary": "s", "status": "x", "done": False}

    link = jira_client.LinkedIssue.model_validate(old)

    assert (link.link_type, link.side) == ("", "")


def test_inward_link_uses_the_inward_text():
    links = links_of(link_json("inwardIssue"))

    assert len(links) == 1
    assert links[0].relation == "is blocked by"
    assert links[0].issue_key == "OPS-9"


@pytest.mark.parametrize(
    ("category", "done"),
    [("done", True), ("new", False), ("indeterminate", False)],
)
def test_done_comes_from_the_status_category(category: str, done: bool):
    status = {"name": "Whatever", "statusCategory": {"key": category}}

    links = links_of(link_json(status=status))

    assert len(links) == 1
    assert links[0].done is done


def test_a_status_named_done_in_an_open_category_is_not_done():
    status = {"name": "Done", "statusCategory": {"key": "indeterminate"}}

    links = links_of(link_json(status=status))

    assert len(links) == 1
    assert links[0].status == "Done"
    assert links[0].done is False


@pytest.mark.parametrize(
    "overrides", [{"inward": None, "outward": None}, {"inward": "", "outward": ""}]
)
def test_a_type_without_direction_texts_falls_back_to_its_name(overrides: dict[str, Any]):
    links = links_of(link_json("outwardIssue", **overrides), link_json("inwardIssue", **overrides))

    assert [link.relation for link in links] == ["Blocks", "Blocks"]


@pytest.mark.parametrize("missing", ["absent", "null", "empty"])
def test_missing_null_or_empty_issuelinks_gives_no_links(missing: str):
    fields: dict[str, Any] = {}
    if missing == "null":
        fields["issuelinks"] = None
    reply_issue = issue_json("OPS-1", **fields)
    if missing == "empty":
        reply_issue["fields"]["issuelinks"] = []
    reply = httpx.Response(200, json={"issues": [reply_issue]})

    issue = make_client(FakeJira([reply])).search_issues(JQL).issues[0]

    assert issue.links == ()


@pytest.mark.parametrize("value", ["x", {"a": 1}, 5])
def test_issuelinks_that_is_not_a_list_raises_unavailable(value: Any):
    reply = httpx.Response(200, json={"issues": [issue_json("OPS-1", issuelinks=value)]})

    with pytest.raises(jira_client.JiraUnavailableError):
        make_client(FakeJira([reply])).search_issues(JQL)


def test_unusable_links_are_skipped_and_the_valid_one_is_kept():
    keyless = link_json("outwardIssue")
    del keyless["outwardIssue"]["key"]
    sideless = {"type": {"name": "Blocks"}}

    links = links_of(keyless, sideless, "text", link_json("inwardIssue", "OPS-7"))

    assert [link.issue_key for link in links] == ["OPS-7"]


def test_a_linked_issue_without_status_or_summary_gets_empty_values():
    link = link_json("outwardIssue")
    del link["outwardIssue"]["fields"]["status"]
    del link["outwardIssue"]["fields"]["summary"]

    links = links_of(link)

    assert len(links) == 1
    assert links[0].status == ""
    assert links[0].summary == ""
    assert links[0].done is False


def test_a_linked_issue_without_fields_gets_empty_values():
    link = link_json("outwardIssue")
    del link["outwardIssue"]["fields"]

    links = links_of(link)

    assert len(links) == 1
    assert links[0].summary == ""
    assert links[0].done is False


def test_a_linked_summary_is_stored_verbatim():
    link = link_json("outwardIssue")
    link["outwardIssue"]["fields"]["summary"] = SCRIPT_SUMMARY

    links = links_of(link)

    assert len(links) == 1
    assert links[0].summary == SCRIPT_SUMMARY


def test_an_issue_json_of_the_previous_format_still_validates():
    old = {
        "issue_key": "OPS-1",
        "summary": "s",
        "status": "Open",
        "assignee_account_id": None,
        "assignee_name": None,
        "priority": None,
        "created": None,
        "updated": None,
        "resolved": None,
    }

    issue = jira_client.JiraIssue.model_validate(old)

    assert issue.links == ()


COMMENT_BODY_TEXT = "private text of the comment"
LEAD_ACCOUNT = "acc-lead"


def comment_json(
    account_id: str | None = "acc-zoe",
    name: str = "Zoe",
    created: str = "2026-11-19T12:21:54.473-0300",
    account_type: str = "atlassian",
) -> dict[str, Any]:
    comment: dict[str, Any] = {
        "created": created,
        "body": {
            "type": "doc",
            "content": [
                {"type": "paragraph", "content": [{"type": "text", "text": COMMENT_BODY_TEXT}]}
            ],
        },
    }
    if account_id is not None:
        comment["author"] = {
            "accountId": account_id,
            "displayName": name,
            "accountType": account_type,
        }
    return comment


def comment_field(comments: list[dict[str, Any]], **overrides: Any) -> dict[str, Any]:
    field: dict[str, Any] = {
        "comments": comments,
        "total": len(comments),
        "startAt": 0,
        "maxResults": 20,
    }
    field.update(overrides)
    return field


def issue_with_comment(*comment: Any) -> jira_client.JiraIssue:
    fields = {"comment": comment[0]} if comment else {}
    reply = httpx.Response(200, json={"issues": [issue_json("OPS-1", **fields)]})
    return make_client(FakeJira([reply])).search_issues(JQL).issues[0]


def test_the_last_comment_is_the_newest_of_the_list():
    comments = [
        comment_json("acc-ana", "Ana", "2026-11-17T10:00:00.000-0300"),
        comment_json("acc-bea", "Bea", "2026-11-18T10:00:00.000-0300"),
        comment_json("acc-zoe", "Zoe", "2026-11-19T12:21:54.473-0300"),
    ]

    issue = issue_with_comment(comment_field(comments))

    assert issue.last_comment == jira_client.LastComment(
        author_account_id="acc-zoe",
        author_name="Zoe",
        created="2026-11-19T12:21:54.473-0300",
    )
    assert issue.comments_incomplete is False


def test_comments_of_app_accounts_are_skipped():
    comments = [
        comment_json("acc-ana", "Ana"),
        comment_json("acc-bot", "Bot", account_type="app"),
    ]

    issue = issue_with_comment(comment_field(comments))

    assert issue.last_comment is not None
    assert issue.last_comment.author_account_id == "acc-ana"


def test_a_list_made_only_of_app_comments_has_no_last_comment():
    comments = [comment_json("acc-bot", "Bot", account_type="app")] * 2

    issue = issue_with_comment(comment_field(comments))

    assert issue.last_comment is None
    assert issue.comments_incomplete is False


def test_a_comment_that_is_not_an_object_is_skipped_like_an_app_comment():
    comments = [comment_json("acc-ana", "Ana"), "not-an-object", None, 7]

    issue = issue_with_comment(comment_field(comments))

    assert issue.last_comment is not None
    assert issue.last_comment.author_account_id == "acc-ana"


def test_a_list_made_only_of_non_object_comments_has_no_last_comment():
    issue = issue_with_comment(comment_field(["not-an-object", None]))

    assert issue.last_comment is None
    assert issue.comments_incomplete is False


def test_a_customer_comment_counts_as_a_person():
    comments = [
        comment_json("acc-ana", "Ana"),
        comment_json("acc-cus", "Cliente", account_type="customer"),
    ]

    issue = issue_with_comment(comment_field(comments))

    assert issue.last_comment is not None
    assert issue.last_comment.author_account_id == "acc-cus"


@pytest.mark.parametrize(
    "field",
    [None, comment_field([]), {"total": 0}, "x"],
    ids=["null", "empty", "no-list", "not-an-object"],
)
def test_a_missing_or_empty_comment_field_has_no_last_comment(field: Any):
    issue = issue_with_comment(field)

    assert issue.last_comment is None
    assert issue.comments_incomplete is False


def test_an_absent_comment_field_has_no_last_comment():
    issue = issue_with_comment()

    assert issue.last_comment is None
    assert issue.comments_incomplete is False


def test_a_comment_without_author_keeps_the_date_with_no_author():
    issue = issue_with_comment(comment_field([comment_json(None)]))

    assert issue.last_comment == jira_client.LastComment(
        author_account_id=None,
        author_name=None,
        created="2026-11-19T12:21:54.473-0300",
    )


def test_a_cut_list_is_incomplete_and_never_gives_a_wrong_last_comment():
    comments = [comment_json() for _ in range(20)]

    issue = issue_with_comment(comment_field(comments, total=25))

    assert issue.last_comment is None
    assert issue.comments_incomplete is True


def test_a_list_with_the_total_received_is_complete():
    comments = [comment_json() for _ in range(20)]

    issue = issue_with_comment(comment_field(comments, total=20))

    assert issue.last_comment is not None
    assert issue.comments_incomplete is False


def comment_with_body(body: Any) -> dict[str, Any]:
    comment = comment_json()
    comment["body"] = body
    return comment


def test_a_comment_with_an_adf_body_keeps_only_author_account_and_date():
    older = comment_with_body(
        {"type": "doc", "content": [{"type": "text", "text": "older secret"}]}
    )
    newest = comment_json()

    issue = issue_with_comment(comment_field([older, newest]))

    assert issue.last_comment is not None
    assert issue.last_comment.model_dump() == {
        "author_account_id": "acc-zoe",
        "author_name": "Zoe",
        "created": "2026-11-19T12:21:54.473-0300",
    }
    dumped = json.dumps(issue.model_dump())
    assert COMMENT_BODY_TEXT not in dumped
    assert "older secret" not in dumped
    assert '"body"' not in dumped


def test_the_last_comment_has_no_text_field():
    assert "text" not in jira_client.LastComment.model_fields


@pytest.mark.parametrize("name", ["adf_to_text", "MAX_ADF_DEPTH", "MAX_COMMENT_TEXT"])
def test_the_client_no_longer_converts_comment_bodies(name: str):
    assert not hasattr(jira_client, name)


def test_the_search_does_not_ask_for_rendered_fields():
    fake = FakeJira([httpx.Response(200, json={"issues": []})])

    make_client(fake).search_issues(JQL)

    assert "expand" not in fake.body(0)
    assert "renderedFields" not in json.dumps(fake.body(0))


def test_a_comment_of_an_app_account_is_skipped_even_with_a_body():
    bot = comment_json("acc-bot", "Bot", account_type="app")
    person = comment_json("acc-ana", "Ana")

    issue = issue_with_comment(comment_field([person, bot]))

    assert issue.last_comment is not None
    assert issue.last_comment.author_account_id == "acc-ana"


def myself_reply(account_id: Any = LEAD_ACCOUNT) -> httpx.Response:
    return httpx.Response(200, json={"accountId": account_id, "accountType": "atlassian"})


def test_current_account_id_reads_myself_once_and_remembers_it():
    fake = FakeJira([myself_reply()])
    client = make_client(fake)

    first = client.current_account_id()
    second = client.current_account_id()

    assert first == second == LEAD_ACCOUNT
    assert len(fake.requests) == 1
    assert fake.requests[0].method == "GET"
    assert fake.requests[0].url.path == MYSELF_PATH


def test_current_account_id_with_a_rejected_login_raises_auth_error():
    fake = FakeJira([httpx.Response(401)])

    with pytest.raises(jira_client.JiraAuthError):
        make_client(fake).current_account_id()


def test_current_account_id_with_two_server_errors_raises_unavailable_after_one_wait():
    waits: list[float] = []
    fake = FakeJira([httpx.Response(500), httpx.Response(500)])

    with pytest.raises(jira_client.JiraUnavailableError):
        make_client(fake, waits).current_account_id()

    assert waits == [DEFAULT_WAIT]


@pytest.mark.parametrize("account_id", [None, "", 5], ids=["absent", "empty", "number"])
def test_current_account_id_without_a_usable_account_id_raises_unavailable(account_id: Any):
    body: dict[str, Any] = {} if account_id is None else {"accountId": account_id}
    fake = FakeJira([httpx.Response(200, json=body)])

    with pytest.raises(jira_client.JiraUnavailableError):
        make_client(fake).current_account_id()


@pytest.mark.parametrize(
    "reply", [httpx.Response(200, content=b"<html>"), httpx.Response(200, json=[1])]
)
def test_current_account_id_with_a_malformed_body_raises_unavailable(reply: httpx.Response):
    with pytest.raises(jira_client.JiraUnavailableError):
        make_client(FakeJira([reply])).current_account_id()


def test_a_failure_of_myself_is_not_remembered():
    fake = FakeJira([httpx.Response(401), myself_reply()])
    client = make_client(fake)

    with pytest.raises(jira_client.JiraAuthError):
        client.current_account_id()
    account_id = client.current_account_id()

    assert account_id == LEAD_ACCOUNT
    assert len(fake.requests) == 2


def test_the_fake_still_rejects_writes_to_myself():
    fake = FakeJira([myself_reply()])

    with pytest.raises(AssertionError):
        fake(httpx.Request("PUT", f"{BASE_URL}{MYSELF_PATH}"))


EPIC_PARENT = {
    "key": "LLT-10",
    "fields": {"summary": "Pagos", "issuetype": {"hierarchyLevel": 1}},
}


def parsed_issue(**fields: Any) -> Any:
    reply = httpx.Response(200, json={"issues": [issue_json("OPS-1", **fields)]})
    return make_client(FakeJira([reply])).search_issues(JQL).issues[0]


def test_status_category_and_epic_are_parsed_from_status_and_parent():
    status = {"name": "In progress", "statusCategory": {"key": "indeterminate"}}

    issue = parsed_issue(status=status, parent=EPIC_PARENT)

    assert issue.status_category == "indeterminate"
    assert issue.epic_key == "LLT-10"
    assert issue.epic_summary == "Pagos"


def test_a_parent_that_is_not_an_epic_leaves_the_epic_empty():
    parent = {"key": "LLT-11", "fields": {"summary": "Task", "issuetype": {"hierarchyLevel": 0}}}

    issue = parsed_issue(parent=parent)

    assert issue.epic_key is None
    assert issue.epic_summary is None


@pytest.mark.parametrize(
    "parent",
    [
        None,
        {"key": "LLT-10"},
        {"key": "LLT-10", "fields": {"summary": "Pagos"}},
        {"key": "LLT-10", "fields": {"summary": "Pagos", "issuetype": {"hierarchyLevel": "1"}}},
        {"key": "LLT-10", "fields": {"summary": "Pagos", "issuetype": {"hierarchyLevel": True}}},
        "unexpected",
    ],
    ids=["none", "no-fields", "no-type", "text-level", "bool-level", "not-a-mapping"],
)
def test_a_parent_without_a_usable_epic_level_gives_default_epic_values(parent: Any):
    issue = parsed_issue(parent=parent)

    assert issue.epic_key is None
    assert issue.epic_summary is None


def test_a_parent_above_the_epic_level_leaves_the_epic_empty():
    parent = {
        "key": "LLT-12",
        "fields": {"summary": "Initiative", "issuetype": {"hierarchyLevel": 2}},
    }

    issue = parsed_issue(parent=parent)

    assert issue.epic_key is None
    assert issue.epic_summary is None


@pytest.mark.parametrize(
    "parent",
    [
        {"fields": {"summary": "Pagos", "issuetype": {"hierarchyLevel": 1}}},
        {"key": "", "fields": {"summary": "Pagos", "issuetype": {"hierarchyLevel": 1}}},
    ],
    ids=["no-key", "empty-key"],
)
def test_an_epic_parent_without_a_usable_key_leaves_the_epic_empty(parent: Any):
    issue = parsed_issue(parent=parent)

    assert issue.epic_key is None
    assert issue.epic_summary is None


def test_an_epic_parent_without_summary_keeps_the_key_and_an_empty_summary():
    parent = {"key": "LLT-10", "fields": {"issuetype": {"hierarchyLevel": 1}}}

    issue = parsed_issue(parent=parent)

    assert issue.epic_key == "LLT-10"
    assert issue.epic_summary == ""


@pytest.mark.parametrize(
    "status",
    [
        {"name": "Open"},
        {"name": "Open", "statusCategory": None},
        {"name": "Open", "statusCategory": {}},
        {"name": "Open", "statusCategory": {"key": 5}},
    ],
    ids=["missing", "null", "no-key", "not-text"],
)
def test_a_status_without_category_key_gives_an_empty_category(status: dict[str, Any]):
    issue = parsed_issue(status=status)

    assert issue.status_category == ""


def test_a_stored_issue_without_the_new_fields_validates_with_defaults():
    stored = {
        "issue_key": "OPS-1",
        "summary": "Old",
        "status": "Open",
        "assignee_account_id": None,
        "assignee_name": None,
        "priority": None,
        "created": None,
        "updated": None,
        "resolved": None,
    }

    issue = jira_client.JiraIssue.model_validate(stored)

    assert issue.status_category == ""
    assert issue.epic_key is None
    assert issue.epic_summary is None


PRIORITY_LABEL = "LLT_Priorizado"


def test_the_search_asks_for_the_labels_field():
    fake = FakeJira([httpx.Response(200, json={"issues": []})])

    make_client(fake).search_issues(JQL)

    assert "labels" in fake.body(0)["fields"]


def test_labels_are_kept_in_the_order_jira_sends_them():
    issue = parsed_issue(labels=[PRIORITY_LABEL, "otra"])

    assert issue.labels == (PRIORITY_LABEL, "otra")


def test_an_issue_without_the_labels_field_has_no_labels():
    issue = parsed_issue()

    assert issue.labels == ()


@pytest.mark.parametrize(
    "labels",
    [PRIORITY_LABEL, {"a": 1}, 5],
    ids=["text", "mapping", "number"],
)
def test_labels_that_are_not_a_list_give_no_labels_and_no_error(labels: Any):
    issue = parsed_issue(labels=labels)

    assert issue.labels == ()


def test_a_null_labels_field_gives_no_labels_and_no_error():
    raw = issue_json("OPS-1")
    raw["fields"]["labels"] = None
    reply = httpx.Response(200, json={"issues": [raw]})

    issue = make_client(FakeJira([reply])).search_issues(JQL).issues[0]

    assert issue.labels == ()


def test_label_entries_that_are_not_non_empty_text_are_dropped():
    issue = parsed_issue(labels=[1, None, "", PRIORITY_LABEL])

    assert issue.labels == (PRIORITY_LABEL,)


def label_body(operation: str) -> dict[str, Any]:
    return {"update": {"labels": [{operation: LABEL}]}}


def set_label(fake: FakeJira, waits: list[float] | None = None, **overrides: Any) -> None:
    arguments: dict[str, Any] = {"issue_key": ISSUE_KEY, "label": LABEL, "present": True}
    arguments.update(overrides)
    make_client(fake, waits).set_label(**arguments)


def test_set_label_add_sends_one_put_with_the_exact_add_body():
    fake = FakeJira([httpx.Response(204)])

    set_label(fake)

    assert len(fake.requests) == 1
    request = fake.requests[0]
    assert request.method == "PUT"
    assert request.url.path == ISSUE_PATH
    assert request.url.query == b""
    assert fake.body(0) == label_body("add")


def test_set_label_remove_sends_the_exact_remove_body():
    fake = FakeJira([httpx.Response(204)])

    set_label(fake, present=False)

    assert fake.requests[0].method == "PUT"
    assert fake.body(0) == label_body("remove")


def test_set_label_sends_basic_auth_to_the_configured_site():
    fake = FakeJira([httpx.Response(204)])

    set_label(fake)

    request = fake.requests[0]
    expected = httpx.BasicAuth("lead@acme.com", TOKEN_VALUE)
    assert request.headers["Authorization"] == expected._auth_header
    assert request.url.host == "acme.atlassian.net"
    assert request.url.scheme == "https"


def test_set_label_returns_none_on_no_content_without_other_requests():
    fake = FakeJira([httpx.Response(204)])

    result = make_client(fake).set_label(ISSUE_KEY, LABEL, present=True)

    assert result is None
    assert len(fake.requests) == 1


@pytest.mark.parametrize("issue_key", [SHORTEST_ISSUE_KEY, LONGEST_ISSUE_KEY])
def test_set_label_accepts_the_edge_issue_keys(issue_key: str):
    fake = FakeJira([httpx.Response(204)])

    set_label(fake, issue_key=issue_key)

    assert fake.requests[0].url.path == f"/rest/api/3/issue/{issue_key}"


@pytest.mark.parametrize("issue_key", INVALID_ISSUE_KEYS)
def test_set_label_rejects_an_invalid_issue_key_without_any_request(issue_key: str):
    fake = FakeJira([])

    with pytest.raises(ValueError, match=re.escape(config.INVALID_ISSUE_KEY_MESSAGE)):
        set_label(fake, issue_key=issue_key)

    assert fake.requests == []


@pytest.mark.parametrize("label", INVALID_LABELS)
def test_set_label_rejects_an_invalid_label_without_any_request(label: str):
    fake = FakeJira([])

    with pytest.raises(ValueError, match=re.escape(config.INVALID_PRIORITY_LABEL_MESSAGE)):
        set_label(fake, label=label)

    assert fake.requests == []


def test_set_label_accepts_a_label_of_the_maximum_length():
    fake = FakeJira([httpx.Response(204)])

    set_label(fake, label="x" * 255)

    assert fake.body(0) == {"update": {"labels": [{"add": "x" * 255}]}}


def test_set_label_unauthorized_raises_auth_error_but_not_forbidden_without_retry():
    waits: list[float] = []
    fake = FakeJira([httpx.Response(401)])

    with pytest.raises(jira_client.JiraAuthError) as error:
        set_label(fake, waits)

    assert not isinstance(error.value, jira_client.JiraForbiddenError)
    assert len(fake.requests) == 1
    assert waits == []


def test_set_label_forbidden_raises_forbidden_error_with_its_message():
    waits: list[float] = []
    fake = FakeJira([httpx.Response(403, text=LEAKY_BODY)])

    with pytest.raises(jira_client.JiraForbiddenError) as error:
        set_label(fake, waits)

    assert isinstance(error.value, jira_client.JiraAuthError)
    assert str(error.value) == messages.JIRA_FORBIDDEN_MESSAGE
    assert len(fake.requests) == 1
    assert waits == []


def test_set_label_not_found_raises_not_found_error_with_its_message():
    waits: list[float] = []
    fake = FakeJira([httpx.Response(404, text=LEAKY_BODY)])

    with pytest.raises(jira_client.JiraNotFoundError) as error:
        set_label(fake, waits)

    assert isinstance(error.value, jira_client.JiraUnavailableError)
    assert str(error.value) == messages.JIRA_NOT_FOUND_MESSAGE
    assert len(fake.requests) == 1
    assert waits == []


def test_set_label_bad_request_raises_query_error_with_jira_details():
    fake = FakeJira(
        [httpx.Response(400, json={"errorMessages": ["Label is bad"], "errors": {"labels": "no"}})]
    )

    with pytest.raises(jira_client.JiraQueryError) as error:
        set_label(fake)

    assert error.value.messages == ("Label is bad", "no")
    assert len(fake.requests) == 1


def test_set_label_two_network_errors_raise_unavailable_after_one_sleep():
    waits: list[float] = []
    fake = FakeJira([httpx.ConnectError("down"), httpx.ConnectError("down")])

    with pytest.raises(jira_client.JiraUnavailableError) as error:
        set_label(fake, waits)

    assert messages.JIRA_NETWORK_REASON in str(error.value)
    assert len(fake.requests) == 2
    assert waits == [DEFAULT_WAIT]


def test_set_label_server_error_then_success_retries_the_same_put():
    waits: list[float] = []
    fake = FakeJira([httpx.Response(503), httpx.Response(204)])

    set_label(fake, waits)

    assert [request.method for request in fake.requests] == ["PUT", "PUT"]
    assert fake.body(0) == fake.body(1) == label_body("add")
    assert waits == [DEFAULT_WAIT]


def test_set_label_rate_limit_waits_for_retry_after_then_succeeds():
    waits: list[float] = []
    fake = FakeJira(
        [
            httpx.Response(429, headers={"Retry-After": str(RETRY_AFTER_SECONDS)}),
            httpx.Response(204),
        ]
    )

    set_label(fake, waits)

    assert waits == [RETRY_AFTER_SECONDS]
    assert len(fake.requests) == 2


@pytest.mark.parametrize(
    "replies",
    [
        [httpx.Response(401, text=LEAKY_BODY)],
        [httpx.Response(403, text=LEAKY_BODY)],
        [httpx.Response(404, text=LEAKY_BODY)],
        [httpx.Response(400, text=LEAKY_BODY)],
        [httpx.Response(503, text=LEAKY_BODY), httpx.Response(503, text=LEAKY_BODY)],
        [httpx.ConnectError(TOKEN_VALUE), httpx.ConnectError(TOKEN_VALUE)],
    ],
)
def test_set_label_errors_expose_neither_the_token_nor_the_response_body(replies: list[Reply]):
    with pytest.raises(jira_client.JiraError) as error:
        set_label(FakeJira(replies))

    assert TOKEN_VALUE not in str(error.value)
    assert LEAKY_BODY not in str(error.value)


def test_read_forbidden_raises_an_auth_error_classified_as_forbidden():
    fake = FakeJira([httpx.Response(403)])

    with pytest.raises(jira_client.JiraAuthError) as error:
        make_client(fake).search_issues(JQL)

    assert isinstance(error.value, jira_client.JiraForbiddenError)


def test_read_not_found_is_classified_as_not_found():
    fake = FakeJira([httpx.Response(404)])

    with pytest.raises(jira_client.JiraUnavailableError) as error:
        make_client(fake).search_issues(JQL)

    assert isinstance(error.value, jira_client.JiraNotFoundError)


def test_the_fake_rejects_a_write_outside_the_issue_whitelist():
    fake = FakeJira([httpx.Response(204)])

    for method, path in (("PUT", "/rest/api/3/issue/OPS-99"), ("DELETE", ISSUE_PATH)):
        with pytest.raises(AssertionError):
            fake(httpx.Request(method, f"{BASE_URL}{path}"))


def test_the_shared_fake_records_a_label_put_and_answers_with_its_configured_status():
    fake = shared_fakes.FakeJira()
    fake.label_status = 403
    fake.label_body = {"errorMessages": ["no"]}

    response = fake(httpx.Request("PUT", f"{BASE_URL}{ISSUE_PATH}", json=label_body("add")))

    assert response.status_code == 403
    assert response.json() == {"errorMessages": ["no"]}
    assert [request.url.path for request in fake.label_requests] == [ISSUE_PATH]
    assert fake.requests == []


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("PUT", "/rest/api/3/issue/OPS-12/comment"),
        ("PUT", "/rest/api/3/issue/ops-12"),
        ("PUT", "/rest/api/3/project/OPS"),
        ("DELETE", ISSUE_PATH),
        ("POST", ISSUE_PATH),
        ("GET", ISSUE_PATH),
    ],
)
def test_the_shared_fake_rejects_writes_outside_the_issue_label_whitelist(method: str, path: str):
    fake = shared_fakes.FakeJira()

    with pytest.raises(AssertionError):
        fake(httpx.Request(method, f"{BASE_URL}{path}"))

    assert fake.label_requests == []


def test_forbidden_message_is_neutral_and_differs_from_auth_message():
    assert "denied permission for this request" in messages.JIRA_FORBIDDEN_MESSAGE
    assert "edit" not in messages.JIRA_FORBIDDEN_MESSAGE
    assert messages.JIRA_FORBIDDEN_MESSAGE != messages.JIRA_AUTH_MESSAGE


def test_not_found_message_is_neutral():
    assert "requested Jira resource was not found" in messages.JIRA_NOT_FOUND_MESSAGE
    assert "not visible to the token" in messages.JIRA_NOT_FOUND_MESSAGE
    assert "issue" not in messages.JIRA_NOT_FOUND_MESSAGE


def resolution_field() -> Any:
    return jira_client.JiraRequiredField(key="resolution", name="Resolución")


def transition_json(
    transition_id: Any = "31",
    to_name: Any = "Finalizado",
    category: str | None = "done",
    fields: Any = None,
) -> dict[str, Any]:
    destination: dict[str, Any] = {}
    if to_name is not None:
        destination["name"] = to_name
    if category is not None:
        destination["statusCategory"] = {"key": category}
    raw: dict[str, Any] = {"to": destination}
    if transition_id is not None:
        raw["id"] = transition_id
    if fields is not None:
        raw["fields"] = fields
    return raw


def transitions_reply(*items: dict[str, Any]) -> httpx.Response:
    return httpx.Response(200, json={"transitions": list(items)})


def get_transitions(fake: FakeJira, waits: list[float] | None = None, key: str = ISSUE_KEY):
    return make_client(fake, waits).get_transitions(key)


def test_get_transitions_sends_one_get_to_the_fixed_route_with_the_expand_query():
    fake = FakeJira([transitions_reply()])

    get_transitions(fake)

    assert len(fake.requests) == 1
    assert fake.requests[0].method == "GET"
    assert fake.requests[0].url.path == TRANSITIONS_PATH
    assert fake.requests[0].url.query == TRANSITIONS_QUERY
    assert fake.requests[0].content == b""


def test_get_transitions_sends_basic_auth_to_the_configured_site():
    fake = FakeJira([transitions_reply()])

    get_transitions(fake)

    probe = httpx.Request("GET", BASE_URL)
    next(httpx.BasicAuth("lead@acme.com", TOKEN_VALUE).auth_flow(probe))
    assert fake.requests[0].headers["authorization"] == probe.headers["authorization"]
    assert str(fake.requests[0].url).startswith(BASE_URL)


def test_get_transitions_returns_each_transition_in_the_order_of_jira():
    fake = FakeJira(
        [
            transitions_reply(
                transition_json("31", "Finalizado", "done"),
                transition_json("41", "Desestimado", "done"),
                transition_json("11", "En curso", "indeterminate"),
            )
        ]
    )

    result = get_transitions(fake)

    assert [item.transition_id for item in result] == ["31", "41", "11"]
    assert [item.to_name for item in result] == ["Finalizado", "Desestimado", "En curso"]
    assert [item.to_category for item in result] == ["done", "done", "indeterminate"]


def test_get_transitions_returns_a_tuple_of_frozen_transitions():
    fake = FakeJira([transitions_reply(transition_json())])

    result = get_transitions(fake)

    assert isinstance(result, tuple)
    with pytest.raises(ValueError):
        result[0].to_name = "Other"


def test_get_transitions_without_status_category_gives_an_empty_category():
    fake = FakeJira([transitions_reply(transition_json(category=None))])

    result = get_transitions(fake)

    assert result[0].to_category == ""


def test_get_transitions_with_an_empty_list_returns_an_empty_tuple():
    result = get_transitions(FakeJira([transitions_reply()]))

    assert result == ()


def test_get_transitions_required_field_without_default_is_reported_by_name():
    fields = {"resolution": {"required": True, "hasDefaultValue": False, "name": "Resolución"}}
    fake = FakeJira([transitions_reply(transition_json(fields=fields))])

    result = get_transitions(fake)

    assert result[0].required_fields == (resolution_field(),)


def test_get_transitions_required_field_with_default_is_not_reported():
    fields = {"resolution": {"required": True, "hasDefaultValue": True, "name": "Resolución"}}
    fake = FakeJira([transitions_reply(transition_json(fields=fields))])

    result = get_transitions(fake)

    assert result[0].required_fields == ()


def test_get_transitions_required_field_without_default_flag_is_reported():
    fields = {"resolution": {"required": True, "name": "Resolución"}}
    fake = FakeJira([transitions_reply(transition_json(fields=fields))])

    result = get_transitions(fake)

    assert result[0].required_fields == (resolution_field(),)


def test_get_transitions_optional_field_is_not_reported():
    fields = {"comment": {"required": False, "hasDefaultValue": False, "name": "Comentario"}}
    fake = FakeJira([transitions_reply(transition_json(fields=fields))])

    result = get_transitions(fake)

    assert result[0].required_fields == ()


def test_get_transitions_without_fields_has_no_required_fields():
    fake = FakeJira([transitions_reply(transition_json(fields=None))])

    result = get_transitions(fake)

    assert result[0].required_fields == ()


def test_get_transitions_keeps_only_the_required_fields_in_the_order_of_jira():
    fields = {
        "resolution": {"required": True, "hasDefaultValue": False, "name": "Resolución"},
        "comment": {"required": False, "name": "Comentario"},
        "customfield_1": {"required": True, "hasDefaultValue": False, "name": "Responsable"},
        "customfield_2": {"required": True, "hasDefaultValue": True, "name": "Prioridad"},
    }
    fake = FakeJira([transitions_reply(transition_json(fields=fields))])

    result = get_transitions(fake)

    assert result[0].required_fields == (
        resolution_field(),
        jira_client.JiraRequiredField(key="customfield_1", name="Responsable"),
    )


def test_get_transitions_required_field_without_a_name_is_reported_by_its_key():
    fields = {"customfield_9": {"required": True, "hasDefaultValue": False}}
    fake = FakeJira([transitions_reply(transition_json(fields=fields))])

    result = get_transitions(fake)

    assert result[0].required_fields == (
        jira_client.JiraRequiredField(key="customfield_9", name="customfield_9"),
    )


@pytest.mark.parametrize("fields", [[], "text", 7, {"resolution": "text"}, {"resolution": None}])
def test_get_transitions_ignores_unusable_fields_without_error(fields: Any):
    fake = FakeJira([transitions_reply(transition_json(fields=fields))])

    result = get_transitions(fake)

    assert result[0].required_fields == ()


@pytest.mark.parametrize(
    "item",
    [
        transition_json(transition_id=None),
        transition_json(transition_id="31a"),
        transition_json(transition_id=""),
        transition_json(transition_id=31),
        transition_json(transition_id="12345678901"),
        transition_json(to_name=None),
        transition_json(to_name=""),
        transition_json(to_name=5),
        {"id": "31"},
        {"id": "31", "to": None},
        "text",
        None,
    ],
    ids=[
        "no-id",
        "non-numeric-id",
        "empty-id",
        "integer-id",
        "id-too-long",
        "no-to-name",
        "empty-to-name",
        "non-text-to-name",
        "no-to",
        "null-to",
        "entry-text",
        "entry-null",
    ],
)
def test_get_transitions_omits_an_unusable_transition_and_keeps_the_valid_one(item: Any):
    fake = FakeJira(
        [httpx.Response(200, json={"transitions": [item, transition_json("51", "En QA")]})]
    )

    result = get_transitions(fake)

    assert [entry.transition_id for entry in result] == ["51"]


def test_get_transitions_accepts_the_longest_numeric_id():
    fake = FakeJira([transitions_reply(transition_json(transition_id="1234567890"))])

    result = get_transitions(fake)

    assert [entry.transition_id for entry in result] == ["1234567890"]


@pytest.mark.parametrize(
    "reply",
    [
        httpx.Response(200, json={"transitions": "none"}),
        httpx.Response(200, json={"transitions": {"id": "31"}}),
        httpx.Response(200, json={"transitions": None}),
        httpx.Response(200, json={}),
        httpx.Response(200, json=[]),
        httpx.Response(200, content=b"not json"),
    ],
    ids=["text", "object", "null", "missing", "top-level-list", "not-json"],
)
def test_get_transitions_unexpected_shape_raises_unavailable_with_the_malformed_reason(
    reply: httpx.Response,
):
    with pytest.raises(jira_client.JiraUnavailableError) as error:
        get_transitions(FakeJira([reply]))

    assert messages.JIRA_MALFORMED_REASON in str(error.value)


@pytest.mark.parametrize("issue_key", ["ops-1", "OPS-1/../x", "OPS-1?x=1", "", *INVALID_ISSUE_KEYS])
def test_get_transitions_rejects_an_invalid_issue_key_without_any_request(issue_key: str):
    fake = FakeJira([transitions_reply()])

    with pytest.raises(ValueError, match=re.escape(config.INVALID_ISSUE_KEY_MESSAGE)):
        get_transitions(fake, key=issue_key)

    assert fake.requests == []


def test_get_transitions_server_error_then_success_retries_the_same_get():
    fake = FakeJira([httpx.Response(503), transitions_reply(transition_json())])
    waits: list[float] = []

    result = get_transitions(fake, waits)

    assert [entry.transition_id for entry in result] == ["31"]
    assert [(r.method, r.url.path, r.url.query) for r in fake.requests] == [
        ("GET", TRANSITIONS_PATH, TRANSITIONS_QUERY)
    ] * 2
    assert waits == [DEFAULT_WAIT]


def test_get_transitions_network_error_then_success_retries():
    fake = FakeJira([httpx.ConnectError("down"), transitions_reply(transition_json())])

    result = get_transitions(fake)

    assert len(result) == 1
    assert len(fake.requests) == 2


def test_get_transitions_two_network_errors_raise_unavailable_after_one_sleep():
    fake = FakeJira([httpx.ConnectError(TOKEN_VALUE), httpx.ConnectError(TOKEN_VALUE)])
    waits: list[float] = []

    with pytest.raises(jira_client.JiraUnavailableError) as error:
        get_transitions(fake, waits)

    assert TOKEN_VALUE not in str(error.value)
    assert len(fake.requests) == 2
    assert waits == [DEFAULT_WAIT]


def test_get_transitions_not_found_raises_not_found_error_without_retry():
    fake = FakeJira([httpx.Response(404)])

    with pytest.raises(jira_client.JiraNotFoundError):
        get_transitions(fake)

    assert len(fake.requests) == 1


def test_get_transitions_unauthorized_raises_auth_error_but_not_forbidden():
    fake = FakeJira([httpx.Response(401)])

    with pytest.raises(jira_client.JiraAuthError) as error:
        get_transitions(fake)

    assert not isinstance(error.value, jira_client.JiraForbiddenError)
    assert len(fake.requests) == 1


def test_get_transitions_forbidden_raises_forbidden_error():
    fake = FakeJira([httpx.Response(403)])

    with pytest.raises(jira_client.JiraForbiddenError):
        get_transitions(fake)

    assert len(fake.requests) == 1


def test_get_transitions_errors_expose_neither_the_token_nor_the_response_body():
    fake = FakeJira([httpx.Response(200, content=LEAKY_BODY.encode())])

    with pytest.raises(jira_client.JiraError) as error:
        get_transitions(fake)

    assert TOKEN_VALUE not in str(error.value)
    assert LEAKY_BODY not in str(error.value)


def test_the_fake_rejects_a_transitions_route_with_another_method():
    fake = FakeJira([httpx.Response(204)])

    with pytest.raises(AssertionError):
        fake(httpx.Request("DELETE", f"{BASE_URL}{TRANSITIONS_PATH}"))


def test_the_shared_fake_answers_the_transitions_get_and_records_the_request():
    fake = shared_fakes.FakeJira()
    fake.transitions_status = 200
    fake.transitions_body = {"transitions": []}

    response = fake(httpx.Request("GET", f"{BASE_URL}{TRANSITIONS_PATH}?expand=transitions.fields"))

    assert response.status_code == 200
    assert response.json() == {"transitions": []}
    assert [request.url.path for request in fake.transition_list_requests] == [TRANSITIONS_PATH]
    assert fake.requests == []
    assert fake.label_requests == []


def test_the_shared_fake_answers_the_transitions_get_with_the_configured_status():
    fake = shared_fakes.FakeJira()
    fake.transitions_status = 404

    response = fake(httpx.Request("GET", f"{BASE_URL}{TRANSITIONS_PATH}?expand=transitions.fields"))

    assert response.status_code == 404


@pytest.mark.parametrize(
    ("method", "url"),
    [
        ("GET", f"{BASE_URL}{TRANSITIONS_PATH}"),
        ("GET", f"{BASE_URL}{TRANSITIONS_PATH}?expand=other"),
        ("GET", f"{BASE_URL}{TRANSITIONS_PATH}?expand=transitions.fields&x=1"),
        ("DELETE", f"{BASE_URL}{TRANSITIONS_PATH}?expand=transitions.fields"),
        ("PUT", f"{BASE_URL}{TRANSITIONS_PATH}?expand=transitions.fields"),
        ("GET", f"{BASE_URL}/rest/api/3/issue/ops-12/transitions?expand=transitions.fields"),
    ],
)
def test_the_shared_fake_rejects_transitions_requests_outside_its_whitelist(method: str, url: str):
    fake = shared_fakes.FakeJira()

    with pytest.raises(AssertionError):
        fake(httpx.Request(method, url))

    assert fake.transition_list_requests == []


COMMENT_TEXT = "Listo"
SECRET_COMMENT = "observacion-secreta-xyz"
INVALID_TRANSITION_IDS = ["", "31a", "1/../2", "12345678901", " 31", "31\n", "-1", "3.1"]
NO_RETRY_REPLIES: list[Callable[[], list[Reply]]] = [
    lambda: [httpx.Response(503, text=LEAKY_BODY), httpx.Response(204)],
    lambda: [httpx.Response(500, text=LEAKY_BODY), httpx.Response(204)],
    lambda: [httpx.Response(429, headers={"Retry-After": "5"}), httpx.Response(204)],
    lambda: [httpx.ConnectError(TOKEN_VALUE), httpx.Response(204)],
]


def adf_of(text: str) -> dict[str, Any]:
    return {
        "type": "doc",
        "version": 1,
        "content": [{"type": "paragraph", "content": [{"type": "text", "text": text}]}],
    }


def transition_issue(
    fake: FakeJira,
    waits: list[float] | None = None,
    key: str = ISSUE_KEY,
    transition_id: str = "31",
    comment: str | None = None,
) -> None:
    client = make_client(fake, waits)
    if comment is None:
        client.transition_issue(key, transition_id)
    else:
        client.transition_issue(key, transition_id, comment=comment)


def test_transition_issue_sends_one_post_to_the_fixed_route_without_query():
    fake = FakeJira([httpx.Response(204)])

    transition_issue(fake)

    assert len(fake.requests) == 1
    assert fake.requests[0].method == "POST"
    assert fake.requests[0].url.path == TRANSITIONS_PATH
    assert fake.requests[0].url.query == b""


def test_transition_issue_sends_the_exact_body_and_nothing_else():
    fake = FakeJira([httpx.Response(204)])

    transition_issue(fake)

    assert fake.body(0) == {"transition": {"id": "31"}}


def test_transition_issue_sends_basic_auth_to_the_configured_site():
    fake = FakeJira([httpx.Response(204)])

    transition_issue(fake)

    probe = httpx.Request("GET", BASE_URL)
    next(httpx.BasicAuth("lead@acme.com", TOKEN_VALUE).auth_flow(probe))
    assert fake.requests[0].headers["authorization"] == probe.headers["authorization"]
    assert str(fake.requests[0].url).startswith(BASE_URL)


def test_transition_issue_returns_none_on_no_content():
    fake = FakeJira([httpx.Response(204)])

    assert make_client(fake).transition_issue(ISSUE_KEY, "31") is None


@pytest.mark.parametrize("transition_id", ["1", "0", "31", "1234567890"])
def test_transition_issue_accepts_numeric_ids_of_one_to_ten_digits(transition_id: str):
    fake = FakeJira([httpx.Response(204)])

    transition_issue(fake, transition_id=transition_id)

    assert fake.body(0) == {"transition": {"id": transition_id}}


@pytest.mark.parametrize("transition_id", INVALID_TRANSITION_IDS)
def test_transition_issue_rejects_an_invalid_id_without_any_request(transition_id: str):
    fake = FakeJira([])

    with pytest.raises(ValueError) as error:
        transition_issue(fake, transition_id=transition_id)

    assert str(error.value) == messages.INVALID_TRANSITION_ID_MESSAGE
    assert fake.requests == []


@pytest.mark.parametrize("issue_key", INVALID_ISSUE_KEYS)
def test_transition_issue_rejects_an_invalid_issue_key_without_any_request(issue_key: str):
    fake = FakeJira([])

    with pytest.raises(ValueError) as error:
        transition_issue(fake, key=issue_key)

    assert str(error.value) == config.INVALID_ISSUE_KEY_MESSAGE
    assert fake.requests == []


def test_transition_issue_checks_the_issue_key_before_the_transition_id():
    with pytest.raises(ValueError) as error:
        transition_issue(FakeJira([]), key="ops-1", transition_id="x")

    assert str(error.value) == config.INVALID_ISSUE_KEY_MESSAGE


@pytest.mark.parametrize("reply_factory", NO_RETRY_REPLIES)
def test_transition_issue_never_retries_and_never_sleeps(
    reply_factory: Callable[[], list[Reply]],
):
    waits: list[float] = []
    fake = FakeJira(reply_factory())

    with pytest.raises(jira_client.JiraUnavailableError):
        transition_issue(fake, waits)

    assert len(fake.requests) == 1
    assert waits == []


def test_transition_issue_network_error_raises_unavailable_with_the_network_reason():
    fake = FakeJira([httpx.ConnectError("down")])

    with pytest.raises(jira_client.JiraUnavailableError) as error:
        transition_issue(fake)

    assert messages.JIRA_NETWORK_REASON in str(error.value)


def test_transition_issue_unauthorized_raises_auth_error_but_not_forbidden():
    fake = FakeJira([httpx.Response(401)])

    with pytest.raises(jira_client.JiraAuthError) as error:
        transition_issue(fake)

    assert not isinstance(error.value, jira_client.JiraForbiddenError)


def test_transition_issue_forbidden_raises_forbidden_error_with_its_message():
    fake = FakeJira([httpx.Response(403, text=LEAKY_BODY)])

    with pytest.raises(jira_client.JiraForbiddenError) as error:
        transition_issue(fake)

    assert str(error.value) == messages.JIRA_FORBIDDEN_MESSAGE


def test_transition_issue_not_found_raises_not_found_error_with_its_message():
    fake = FakeJira([httpx.Response(404, text=LEAKY_BODY)])

    with pytest.raises(jira_client.JiraNotFoundError) as error:
        transition_issue(fake)

    assert str(error.value) == messages.JIRA_NOT_FOUND_MESSAGE


def test_transition_issue_bad_request_raises_query_error_with_jira_details():
    fake = FakeJira(
        [httpx.Response(400, json={"errorMessages": [], "errors": {"resolution": "required"}})]
    )

    with pytest.raises(jira_client.JiraQueryError) as error:
        transition_issue(fake)

    assert error.value.messages == ("required",)
    assert len(fake.requests) == 1


@pytest.mark.parametrize(
    "reply",
    [
        httpx.Response(401, text=LEAKY_BODY),
        httpx.Response(403, text=LEAKY_BODY),
        httpx.Response(404, text=LEAKY_BODY),
        httpx.Response(400, text=LEAKY_BODY),
        httpx.Response(503, text=LEAKY_BODY),
        httpx.ConnectError(TOKEN_VALUE),
    ],
)
def test_transition_issue_errors_expose_neither_the_token_nor_the_response_body(reply: Reply):
    with pytest.raises(jira_client.JiraError) as error:
        transition_issue(FakeJira([reply]))

    assert TOKEN_VALUE not in str(error.value)
    assert LEAKY_BODY not in str(error.value)


def comment_body_of(text: str) -> dict[str, Any]:
    return {"transition": {"id": "31"}, "update": {"comment": [{"add": {"body": adf_of(text)}}]}}


def test_transition_issue_with_comment_sends_one_post_with_transition_and_comment_only():
    fake = FakeJira([httpx.Response(204)])

    transition_issue(fake, comment=COMMENT_TEXT)

    assert len(fake.requests) == 1
    assert fake.requests[0].method == "POST"
    assert fake.requests[0].url.path == TRANSITIONS_PATH
    assert fake.requests[0].url.query == b""
    assert fake.body(0) == comment_body_of(COMMENT_TEXT)


def test_transition_issue_with_a_none_comment_sends_only_the_transition():
    fake = FakeJira([httpx.Response(204)])

    make_client(fake).transition_issue(ISSUE_KEY, "31", comment=None)

    assert fake.body(0) == {"transition": {"id": "31"}}


def test_transition_issue_without_comment_sends_only_the_transition():
    fake = FakeJira([httpx.Response(204)])

    transition_issue(fake)

    assert fake.body(0) == {"transition": {"id": "31"}}


def test_transition_issue_comment_has_one_paragraph_per_line():
    fake = FakeJira([httpx.Response(204)])

    transition_issue(fake, comment="uno\n\ndos")

    body = fake.body(0)["update"]["comment"][0]["add"]["body"]
    assert body["content"] == [
        {"type": "paragraph", "content": [{"type": "text", "text": "uno"}]},
        {"type": "paragraph", "content": []},
        {"type": "paragraph", "content": [{"type": "text", "text": "dos"}]},
    ]


def test_transition_issue_comment_never_interprets_markup_like_text():
    literal = "*negrita* [x|http://a]"
    fake = FakeJira([httpx.Response(204)])

    transition_issue(fake, comment=literal)

    assert fake.body(0) == comment_body_of(literal)


def test_transition_issue_comment_accepts_the_maximum_length():
    text = "x" * 2000
    fake = FakeJira([httpx.Response(204)])

    transition_issue(fake, comment=text)

    assert fake.body(0) == comment_body_of(text)


def test_transition_issue_rejects_an_empty_comment_with_the_invalid_comment_message():
    fake = FakeJira([])

    with pytest.raises(ValueError) as error:
        transition_issue(fake, comment="")

    assert str(error.value) == messages.INVALID_COMMENT_MESSAGE
    assert fake.requests == []


def test_transition_issue_rejects_an_unclean_comment_with_the_invalid_comment_message():
    fake = FakeJira([])

    with pytest.raises(ValueError) as error:
        transition_issue(fake, comment=" x")

    assert str(error.value) == messages.INVALID_COMMENT_MESSAGE
    assert fake.requests == []


def test_transition_issue_rejects_too_long_comment_with_the_too_long_error():
    fake = FakeJira([])

    with pytest.raises(ValueError) as error:
        transition_issue(fake, comment="x" * 2001)

    assert str(error.value) == messages.COMMENT_TOO_LONG_MESSAGE
    assert fake.requests == []


def test_transition_issue_rejects_a_control_character_comment_with_its_error():
    fake = FakeJira([])

    with pytest.raises(ValueError) as error:
        transition_issue(fake, comment="a\x00b")

    assert str(error.value) == messages.COMMENT_CONTROL_CHARACTER_MESSAGE
    assert fake.requests == []


def test_transition_issue_checks_the_key_before_an_invalid_comment():
    with pytest.raises(ValueError) as error:
        transition_issue(FakeJira([]), key="ops-1", comment="")

    assert str(error.value) == config.INVALID_ISSUE_KEY_MESSAGE


def test_transition_issue_checks_the_transition_id_before_an_invalid_comment():
    with pytest.raises(ValueError) as error:
        transition_issue(FakeJira([]), transition_id="x", comment="")

    assert str(error.value) == messages.INVALID_TRANSITION_ID_MESSAGE


@pytest.mark.parametrize("reply_factory", NO_RETRY_REPLIES)
def test_transition_issue_with_comment_never_retries_and_never_sleeps(
    reply_factory: Callable[[], list[Reply]],
):
    waits: list[float] = []
    fake = FakeJira(reply_factory())

    with pytest.raises(jira_client.JiraUnavailableError):
        transition_issue(fake, waits, comment=COMMENT_TEXT)

    assert len(fake.requests) == 1
    assert waits == []


def test_transition_issue_with_comment_bad_request_raises_query_error_with_jira_details():
    fake = FakeJira([httpx.Response(400, json={"errorMessages": ["Comment is required"]})])

    with pytest.raises(jira_client.JiraQueryError) as error:
        transition_issue(fake, comment=COMMENT_TEXT)

    assert error.value.messages == ("Comment is required",)
    assert len(fake.requests) == 1


@pytest.mark.parametrize(
    "reply",
    [
        httpx.Response(401, text=LEAKY_BODY),
        httpx.Response(403, text=LEAKY_BODY),
        httpx.Response(404, text=LEAKY_BODY),
        httpx.Response(400, text=LEAKY_BODY),
        httpx.Response(503, text=LEAKY_BODY),
        httpx.ConnectError(TOKEN_VALUE),
    ],
)
def test_transition_issue_with_comment_errors_expose_neither_token_body_nor_comment(reply: Reply):
    with pytest.raises(jira_client.JiraError) as error:
        transition_issue(FakeJira([reply]), comment=SECRET_COMMENT)

    assert TOKEN_VALUE not in str(error.value)
    assert LEAKY_BODY not in str(error.value)
    assert SECRET_COMMENT not in str(error.value)


def test_set_label_still_retries_once_on_server_error_after_the_retry_parameter():
    waits: list[float] = []
    fake = FakeJira([httpx.Response(503), httpx.Response(204)])

    set_label(fake, waits)

    assert len(fake.requests) == 2
    assert waits == [DEFAULT_WAIT]


def test_search_still_retries_once_on_server_error_after_the_retry_parameter():
    waits: list[float] = []
    fake = FakeJira([httpx.Response(503), page(["OPS-1"])])

    result = make_client(fake, waits).search_issues(JQL)

    assert [issue.issue_key for issue in result.issues] == ["OPS-1"]
    assert waits == [DEFAULT_WAIT]


def test_get_transitions_still_retries_once_on_network_error_after_the_retry_parameter():
    waits: list[float] = []
    fake = FakeJira([httpx.ConnectError("down"), transitions_reply()])

    assert make_client(fake, waits).get_transitions(ISSUE_KEY) == ()
    assert waits == [DEFAULT_WAIT]


def test_the_fake_rejects_a_post_to_the_comment_route():
    fake = FakeJira([httpx.Response(201)])

    with pytest.raises(AssertionError):
        fake(httpx.Request("POST", f"{BASE_URL}{COMMENT_PATH}"))


def test_the_fake_rejects_a_post_to_the_issue_itself():
    fake = FakeJira([httpx.Response(204)])

    with pytest.raises(AssertionError):
        fake(httpx.Request("POST", f"{BASE_URL}{ISSUE_PATH}"))


def test_the_shared_fake_records_the_transition_post_with_the_configured_status():
    fake = shared_fakes.FakeJira()
    fake.transition_post_status = 400
    fake.transition_post_body = {"errors": {"x": "y"}}
    request = httpx.Request(
        "POST", f"{BASE_URL}{TRANSITIONS_PATH}", json={"transition": {"id": "1"}}
    )

    response = fake(request)

    assert response.status_code == 400
    assert response.json() == {"errors": {"x": "y"}}
    assert [recorded.url.path for recorded in fake.transition_requests] == [TRANSITIONS_PATH]
    assert fake.transition_list_requests == []


def test_the_shared_fake_answers_the_transition_post_with_no_content_by_default():
    fake = shared_fakes.FakeJira()

    response = fake(httpx.Request("POST", f"{BASE_URL}{TRANSITIONS_PATH}"))

    assert response.status_code == 204


@pytest.mark.parametrize(
    ("method", "url"),
    [
        ("PUT", f"{BASE_URL}{COMMENT_PATH}"),
        ("GET", f"{BASE_URL}{COMMENT_PATH}"),
        ("DELETE", f"{BASE_URL}{COMMENT_PATH}"),
        ("POST", f"{BASE_URL}{COMMENT_PATH}?notifyUsers=false"),
        ("POST", f"{BASE_URL}{TRANSITIONS_PATH}?expand=transitions.fields"),
        ("POST", f"{BASE_URL}/rest/api/3/issue/ops-12/comment"),
        ("POST", f"{BASE_URL}{ISSUE_PATH}"),
    ],
)
def test_the_shared_fake_rejects_write_requests_outside_its_whitelist(method: str, url: str):
    fake = shared_fakes.FakeJira()

    with pytest.raises(AssertionError):
        fake(httpx.Request(method, url))

    assert fake.transition_requests == []


def test_the_shared_fake_answers_the_comment_post_and_records_it():
    fake = shared_fakes.FakeJira()
    fake.comment_post_body = shared_fakes.comment_json("7", "hola")

    response = fake(httpx.Request("POST", f"{BASE_URL}{COMMENT_PATH}"))

    assert response.status_code == 201
    assert response.json()["id"] == "7"
    assert [request.url.path for request in fake.comment_requests] == [COMMENT_PATH]


def test_the_shared_fake_answers_the_fixed_comment_listing():
    fake = shared_fakes.FakeJira()
    url = f"{BASE_URL}{COMMENT_PATH}?orderBy=-created&maxResults=10"

    response = fake(httpx.Request("GET", url))

    assert response.json() == {"comments": [], "total": 0}
    assert [request.url.path for request in fake.comment_list_requests] == [COMMENT_PATH]


def test_the_shared_fake_serves_transition_issue_with_a_comment_end_to_end():
    fake = shared_fakes.FakeJira()
    settings = Settings(
        _env_file=None,
        JIRA_BASE_URL=BASE_URL,
        JIRA_EMAIL="lead@acme.com",
        JIRA_API_TOKEN=TOKEN_VALUE,
        JIRA_JQL="project = OPS",
    )
    client = JiraClient(settings, transport=httpx.MockTransport(fake))

    client.transition_issue(ISSUE_KEY, "31", comment=COMMENT_TEXT)

    assert json.loads(fake.transition_requests[0].content) == {
        "transition": {"id": "31"},
        "update": {"comment": [{"add": {"body": adf_of(COMMENT_TEXT)}}]},
    }


def issue_fields_reply(fields: Any) -> httpx.Response:
    return httpx.Response(200, json={"key": ISSUE_KEY, "fields": fields})


def get_issue_fields(
    fake: FakeJira,
    keys: list[str] | None = None,
    waits: list[float] | None = None,
    issue_key: str = ISSUE_KEY,
) -> dict[str, Any]:
    field_keys = ["summary", "resolution"] if keys is None else keys
    return make_client(fake, waits).get_issue_fields(issue_key, field_keys)


def test_get_issue_fields_sends_one_get_with_only_the_fields_parameter():
    fake = FakeJira([issue_fields_reply({"summary": "Algo", "resolution": None})])

    result = get_issue_fields(fake)

    assert len(fake.requests) == 1
    request = fake.requests[0]
    assert (request.method, request.url.path) == ("GET", ISSUE_PATH)
    assert list(request.url.params.multi_items()) == [("fields", "summary,resolution")]
    assert request.content == b""
    assert result == {"summary": "Algo", "resolution": None}


def test_get_issue_fields_returns_only_the_requested_keys():
    fake = FakeJira([issue_fields_reply({"summary": "Algo", "labels": ["x"], "status": {}})])

    result = get_issue_fields(fake, ["summary", "resolution"])

    assert result == {"summary": "Algo"}


def test_get_issue_fields_accepts_the_longest_field_key():
    longest = "a" + "b" * 63
    fake = FakeJira([issue_fields_reply({longest: 1})])

    result = get_issue_fields(fake, [longest, "customfield_10010"])

    assert result == {longest: 1}


@pytest.mark.parametrize(
    "field_key",
    ["summary,labels", "a b", "../x", "1abc", "a" * 65, "", "_a", "a-b", "summary\n", "ñ"],
)
def test_get_issue_fields_rejects_an_invalid_field_key_without_any_request(field_key: str):
    fake = FakeJira([issue_fields_reply({})])

    with pytest.raises(ValueError, match=re.escape(messages.INVALID_FIELD_KEY_MESSAGE)):
        get_issue_fields(fake, ["summary", field_key])

    assert fake.requests == []


def test_get_issue_fields_rejects_an_empty_list_without_any_request():
    fake = FakeJira([issue_fields_reply({})])

    with pytest.raises(ValueError, match=re.escape(messages.INVALID_FIELD_KEY_MESSAGE)):
        get_issue_fields(fake, [])

    assert fake.requests == []


def test_field_key_pattern_matches_the_whole_key():
    assert jira_client.FIELD_KEY_PATTERN.fullmatch("customfield_10010")
    assert jira_client.FIELD_KEY_PATTERN.fullmatch("summary\n") is None


@pytest.mark.parametrize("issue_key", ["ops-1", "OPS-1/../x", "", *INVALID_ISSUE_KEYS])
def test_get_issue_fields_rejects_an_invalid_issue_key_without_any_request(issue_key: str):
    fake = FakeJira([issue_fields_reply({})])

    with pytest.raises(ValueError, match=re.escape(config.INVALID_ISSUE_KEY_MESSAGE)):
        get_issue_fields(fake, issue_key=issue_key)

    assert fake.requests == []


@pytest.mark.parametrize(
    "reply",
    [
        httpx.Response(200, json={}),
        httpx.Response(200, json={"fields": None}),
        httpx.Response(200, json={"fields": ["summary"]}),
        httpx.Response(200, json={"fields": "text"}),
        httpx.Response(200, json=[]),
        httpx.Response(200, content=b"not json"),
    ],
    ids=["missing", "null", "list", "text", "top-level-list", "not-json"],
)
def test_get_issue_fields_unexpected_shape_raises_unavailable_with_the_malformed_reason(
    reply: httpx.Response,
):
    with pytest.raises(jira_client.JiraUnavailableError) as error:
        get_issue_fields(FakeJira([reply]))

    assert messages.JIRA_MALFORMED_REASON in str(error.value)


def test_get_issue_fields_server_error_then_success_retries_the_same_get():
    fake = FakeJira([httpx.Response(503), issue_fields_reply({"summary": "Algo"})])
    waits: list[float] = []

    result = get_issue_fields(fake, waits=waits)

    assert result == {"summary": "Algo"}
    assert [(r.method, r.url.path) for r in fake.requests] == [("GET", ISSUE_PATH)] * 2
    assert waits == [DEFAULT_WAIT]


def test_get_issue_fields_two_server_errors_raise_unavailable():
    fake = FakeJira([httpx.Response(503), httpx.Response(503)])

    with pytest.raises(jira_client.JiraUnavailableError):
        get_issue_fields(fake)

    assert len(fake.requests) == 2


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (401, jira_client.JiraAuthError),
        (403, jira_client.JiraForbiddenError),
        (404, jira_client.JiraNotFoundError),
    ],
)
def test_get_issue_fields_maps_client_errors_without_retry(status: int, expected: type):
    fake = FakeJira([httpx.Response(status)])

    with pytest.raises(expected):
        get_issue_fields(fake)

    assert len(fake.requests) == 1


def test_jira_required_field_is_frozen():
    field = resolution_field()

    with pytest.raises(ValueError):
        field.name = "Other"


def test_jira_transition_has_no_required_fields_by_default():
    transition = jira_client.JiraTransition(
        transition_id="31", to_name="Finalizado", to_category="done"
    )

    assert transition.required_fields == ()


def assign_issue(fake: FakeJira, waits: list[float] | None = None, **overrides: Any) -> None:
    arguments: dict[str, Any] = {"issue_key": ISSUE_KEY, "account_id": ATLASSIAN_ACCOUNT_ID}
    arguments.update(overrides)
    make_client(fake, waits).assign_issue(**arguments)


def test_assign_issue_sends_one_put_with_the_exact_account_body():
    fake = FakeJira([httpx.Response(204)])

    assign_issue(fake)

    assert len(fake.requests) == 1
    request = fake.requests[0]
    assert request.method == "PUT"
    assert request.url.path == ASSIGNEE_PATH
    assert request.url.query == b""
    assert fake.body(0) == {"accountId": ATLASSIAN_ACCOUNT_ID}


@pytest.mark.parametrize(
    "account_id",
    [CLASSIC_ACCOUNT_ID, ATLASSIAN_ACCOUNT_ID, "x" * MAX_ACCOUNT_ID_LENGTH],
)
def test_assign_issue_accepts_valid_account_ids(account_id: str):
    fake = FakeJira([httpx.Response(204)])

    assign_issue(fake, account_id=account_id)

    assert fake.body(0) == {"accountId": account_id}


@pytest.mark.parametrize("issue_key", ["ops-1", "OPS-1/../x"])
def test_assign_issue_rejects_an_invalid_issue_key_without_any_request(issue_key: str):
    fake = FakeJira([])

    with pytest.raises(ValueError, match=re.escape(config.INVALID_ISSUE_KEY_MESSAGE)):
        assign_issue(fake, issue_key=issue_key)

    assert fake.requests == []


@pytest.mark.parametrize(
    "account_id",
    ["", "a b", "abc/def", "abc?x=1", "x" * (MAX_ACCOUNT_ID_LENGTH + 1)],
)
def test_assign_issue_rejects_an_invalid_account_id_without_any_request(account_id: str):
    fake = FakeJira([])

    with pytest.raises(ValueError, match=re.escape(messages.INVALID_ACCOUNT_ID_MESSAGE)):
        assign_issue(fake, account_id=account_id)

    assert fake.requests == []


def test_assign_issue_checks_the_issue_key_before_the_account_id():
    fake = FakeJira([])

    with pytest.raises(ValueError, match=re.escape(config.INVALID_ISSUE_KEY_MESSAGE)):
        assign_issue(fake, issue_key="ops-1", account_id="")

    assert fake.requests == []


def test_assign_issue_unauthorized_raises_auth_error_but_not_forbidden():
    fake = FakeJira([httpx.Response(401)])

    with pytest.raises(jira_client.JiraAuthError) as error:
        assign_issue(fake)

    assert not isinstance(error.value, jira_client.JiraForbiddenError)


def test_assign_issue_forbidden_raises_forbidden_error():
    fake = FakeJira([httpx.Response(403, text=LEAKY_BODY)])

    with pytest.raises(jira_client.JiraForbiddenError):
        assign_issue(fake)


def test_assign_issue_not_found_raises_not_found_error():
    fake = FakeJira([httpx.Response(404, text=LEAKY_BODY)])

    with pytest.raises(jira_client.JiraNotFoundError):
        assign_issue(fake)


def test_assign_issue_bad_request_raises_query_error_with_jira_details():
    fake = FakeJira([httpx.Response(400, json={"errorMessages": ["User is not assignable"]})])

    with pytest.raises(jira_client.JiraQueryError) as error:
        assign_issue(fake)

    assert error.value.messages == ("User is not assignable",)


def test_assign_issue_server_error_then_success_retries_the_same_put():
    waits: list[float] = []
    fake = FakeJira([httpx.Response(503), httpx.Response(204)])

    assign_issue(fake, waits)

    assert [request.method for request in fake.requests] == ["PUT", "PUT"]
    assert fake.body(0) == fake.body(1) == {"accountId": ATLASSIAN_ACCOUNT_ID}
    assert waits == [DEFAULT_WAIT]


def test_assign_issue_two_server_errors_raise_unavailable_after_two_attempts():
    waits: list[float] = []
    fake = FakeJira([httpx.Response(503), httpx.Response(503)])

    with pytest.raises(jira_client.JiraUnavailableError):
        assign_issue(fake, waits)

    assert len(fake.requests) == 2
    assert waits == [DEFAULT_WAIT]


@pytest.mark.parametrize(
    "replies",
    [
        [httpx.Response(401, text=LEAKY_BODY)],
        [httpx.Response(403, text=LEAKY_BODY)],
        [httpx.Response(404, text=LEAKY_BODY)],
        [httpx.Response(400, text=LEAKY_BODY)],
        [httpx.Response(503, text=LEAKY_BODY), httpx.Response(503, text=LEAKY_BODY)],
        [httpx.ConnectError(TOKEN_VALUE), httpx.ConnectError(TOKEN_VALUE)],
    ],
)
def test_assign_issue_errors_expose_neither_the_token_nor_the_response_body(replies: list[Reply]):
    with pytest.raises(jira_client.JiraError) as error:
        assign_issue(FakeJira(replies))

    assert TOKEN_VALUE not in str(error.value)
    assert LEAKY_BODY not in str(error.value)


def test_the_shared_fake_records_an_assignee_put_and_answers_with_its_configured_status():
    fake = shared_fakes.FakeJira()
    fake.assignee_status = 403

    response = fake(httpx.Request("PUT", f"{BASE_URL}{ASSIGNEE_PATH}", json={"accountId": "a"}))

    assert response.status_code == 403
    assert [request.url.path for request in fake.assignee_requests] == [ASSIGNEE_PATH]
    assert fake.label_requests == []


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", ASSIGNEE_PATH),
        ("POST", ASSIGNEE_PATH),
        ("DELETE", ASSIGNEE_PATH),
        ("PUT", "/rest/api/3/issue/ops-12/assignee"),
        ("PUT", "/rest/api/3/issue/OPS-12/assignee/extra"),
        ("PUT", f"{ASSIGNEE_PATH}?x=1"),
    ],
)
def test_the_shared_fake_rejects_anything_but_a_plain_assignee_put(method: str, path: str):
    fake = shared_fakes.FakeJira()

    with pytest.raises(AssertionError):
        fake(httpx.Request(method, f"{BASE_URL}{path}"))

    assert fake.assignee_requests == []


COMMENTS_ALLOWED = {("GET", COMMENT_PATH)}
COMMENTS_PAGE_SIZE = 10


def full_comment_json(comment_id: str = "1", **overrides: Any) -> dict[str, Any]:
    comment: dict[str, Any] = {
        "id": comment_id,
        "author": {"accountId": "acc-1", "displayName": "Ana", "accountType": "atlassian"},
        "created": "2026-12-02T10:15:00.000+0000",
        "body": {
            "type": "doc",
            "version": 1,
            "content": [{"type": "paragraph", "content": [{"type": "text", "text": "hola"}]}],
        },
    }
    comment.update(overrides)
    return comment


def comments_reply(comments: list[Any], **extra: Any) -> httpx.Response:
    return httpx.Response(200, json={"comments": comments, "total": len(comments), **extra})


def get_comments(
    fake: FakeJira, waits: list[float] | None = None, issue_key: str = ISSUE_KEY
) -> jira_client.CommentPage:
    return make_client(fake, waits).get_comments(issue_key)


def comments_fake(replies: list[Reply]) -> FakeJira:
    return FakeJira(replies, COMMENTS_ALLOWED)


def test_get_comments_sends_one_get_with_the_fixed_query_and_no_body():
    fake = comments_fake([comments_reply([])])

    get_comments(fake)

    assert len(fake.requests) == 1
    request = fake.requests[0]
    assert request.method == "GET"
    assert request.url.path == COMMENT_PATH
    assert dict(request.url.params) == {
        "orderBy": "-created",
        "maxResults": str(COMMENTS_PAGE_SIZE),
    }
    assert request.content == b""


def test_get_comments_page_size_constant_is_ten():
    assert jira_client.COMMENTS_PAGE_SIZE == COMMENTS_PAGE_SIZE


def test_get_comments_returns_the_comments_in_the_received_order_with_the_total():
    newest = full_comment_json("2", created="2026-12-02T11:00:00.000+0000")
    oldest = full_comment_json("1")
    fake = comments_fake([httpx.Response(200, json={"comments": [newest, oldest], "total": 25})])

    result = get_comments(fake)

    assert [comment.comment_id for comment in result.comments] == ["2", "1"]
    assert result.total == 25
    first = result.comments[0]
    assert first.author_account_id == "acc-1"
    assert first.author_name == "Ana"
    assert first.author_is_app is False
    assert first.created == "2026-12-02T11:00:00.000+0000"
    assert first.text == "hola"


def test_get_comments_keeps_the_comments_of_app_accounts_flagged():
    app_comment = full_comment_json(
        "3", author={"accountId": "bot", "displayName": "Bot", "accountType": "app"}
    )
    fake = comments_fake([comments_reply([app_comment])])

    result = get_comments(fake)

    assert len(result.comments) == 1
    assert result.comments[0].author_is_app is True
    assert result.comments[0].author_name == "Bot"


@pytest.mark.parametrize("author", [None, {}, {"accountId": "acc-1"}, "text"])
def test_get_comments_without_a_display_name_has_no_author_name(author: Any):
    fake = comments_fake([comments_reply([full_comment_json(author=author)])])

    result = get_comments(fake)

    assert result.comments[0].author_name is None


def test_get_comments_without_an_author_has_no_account_id():
    fake = comments_fake([comments_reply([full_comment_json(author=None)])])

    assert get_comments(fake).comments[0].author_account_id is None


@pytest.mark.parametrize("created", [None, 5, ["x"]])
def test_get_comments_with_a_non_text_created_has_none(created: Any):
    fake = comments_fake([comments_reply([full_comment_json(created=created)])])

    assert get_comments(fake).comments[0].created is None


def test_get_comments_skips_entries_that_are_not_objects():
    fake = comments_fake([comments_reply(["x", None, full_comment_json("7")])])

    result = get_comments(fake)

    assert [comment.comment_id for comment in result.comments] == ["7"]


@pytest.mark.parametrize("body", [{}, {"comments": None}, {"comments": "x"}, {"comments": {}}, []])
def test_get_comments_without_a_comment_list_raises_unavailable(body: Any):
    fake = comments_fake([httpx.Response(200, json=body)])

    with pytest.raises(jira_client.JiraUnavailableError):
        get_comments(fake)


def test_get_comments_with_invalid_json_raises_unavailable():
    fake = comments_fake([httpx.Response(200, text="not json")])

    with pytest.raises(jira_client.JiraUnavailableError):
        get_comments(fake)


@pytest.mark.parametrize("total", [None, "9", 1.5, True])
def test_get_comments_with_a_bad_total_falls_back_to_the_received_count(total: Any):
    fake = comments_fake(
        [
            httpx.Response(
                200,
                json={"comments": [full_comment_json("1"), full_comment_json("2")], "total": total},
            )
        ]
    )

    assert get_comments(fake).total == 2


def test_get_comments_without_total_falls_back_to_the_received_count():
    fake = comments_fake([httpx.Response(200, json={"comments": [full_comment_json("1")]})])

    assert get_comments(fake).total == 1


def test_get_comments_models_are_frozen():
    result = get_comments(comments_fake([comments_reply([full_comment_json()])]))

    with pytest.raises(ValueError):
        result.comments[0].text = "x"
    with pytest.raises(ValueError):
        result.total = 3


@pytest.mark.parametrize("issue_key", ["ops 1", "../x"])
def test_get_comments_rejects_an_invalid_issue_key_without_any_request(issue_key: str):
    fake = comments_fake([])

    with pytest.raises(ValueError, match=re.escape(config.INVALID_ISSUE_KEY_MESSAGE)):
        get_comments(fake, issue_key=issue_key)

    assert fake.requests == []


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (401, jira_client.JiraAuthError),
        (403, jira_client.JiraForbiddenError),
        (404, jira_client.JiraNotFoundError),
    ],
)
def test_get_comments_maps_client_errors_without_retry(status: int, expected: type):
    fake = comments_fake([httpx.Response(status, text=LEAKY_BODY)])

    with pytest.raises(expected) as error:
        get_comments(fake)

    assert len(fake.requests) == 1
    assert LEAKY_BODY not in str(error.value)
    assert TOKEN_VALUE not in str(error.value)


def test_get_comments_server_error_retries_once_then_raises_unavailable():
    waits: list[float] = []
    fake = comments_fake([httpx.Response(500), httpx.Response(500)])

    with pytest.raises(jira_client.JiraUnavailableError) as error:
        get_comments(fake, waits)

    assert len(fake.requests) == 2
    assert waits == [DEFAULT_WAIT]
    assert TOKEN_VALUE not in str(error.value)


def test_get_comments_server_error_then_success_returns_the_comments():
    fake = comments_fake([httpx.Response(500), comments_reply([full_comment_json("4")])])

    assert [c.comment_id for c in get_comments(fake).comments] == ["4"]


COMMENT_WRITE_ALLOWED = {("POST", COMMENT_PATH)}
SECRET_TEXT = "secret comment text"


def ana() -> comment_text.CommentMention:
    return comment_text.CommentMention(account_id="acc-ana", name="Ana")


def luis() -> comment_text.CommentMention:
    return comment_text.CommentMention(account_id="557058:luis", name="Luis")


def write_fake(replies: list[Reply]) -> FakeJira:
    return FakeJira(replies, COMMENT_WRITE_ALLOWED)


def add_comment(
    fake: FakeJira, waits: list[float] | None = None, **overrides: Any
) -> jira_client.JiraComment | None:
    arguments: dict[str, Any] = {"issue_key": ISSUE_KEY, "text": "hola"}
    arguments.update(overrides)
    return make_client(fake, waits).add_comment(**arguments)


def created_reply() -> httpx.Response:
    return httpx.Response(201, json=full_comment_json("99"))


def test_add_comment_sends_one_post_with_exactly_the_adf_body():
    fake = write_fake([created_reply()])

    created = add_comment(fake)

    assert len(fake.requests) == 1
    request = fake.requests[0]
    assert request.method == "POST"
    assert request.url.path == COMMENT_PATH
    assert request.url.query == b""
    assert fake.body(0) == {"body": comment_text.plain_text_adf("hola")}
    assert created is not None
    assert created.comment_id == "99"
    assert created.author_name == "Ana"
    assert created.text == "hola"


def test_add_comment_with_mentions_sends_the_mention_nodes_with_the_given_ids():
    fake = write_fake([created_reply()])

    add_comment(fake, text="hola", mentions=(ana(), luis()))

    assert fake.body(0) == {"body": comment_text.comment_adf("hola", (ana(), luis()))}
    nodes = fake.body(0)["body"]["content"][0]["content"]
    assert [node["attrs"]["id"] for node in nodes if node["type"] == "mention"] == [
        "acc-ana",
        "557058:luis",
    ]


def test_add_comment_keeps_markup_like_text_literal_in_the_body():
    fake = write_fake([created_reply()])

    add_comment(fake, text="*negrita* [a](b)")

    assert fake.body(0)["body"]["content"][0]["content"] == [
        {"type": "text", "text": "*negrita* [a](b)"}
    ]


@pytest.mark.parametrize("body", [b"", b"[]", b"null", b"not json", b'"x"'])
def test_add_comment_with_an_unreadable_response_returns_none_without_error(body: bytes):
    fake = write_fake([httpx.Response(201, content=body)])

    assert add_comment(fake) is None
    assert len(fake.requests) == 1


@pytest.mark.parametrize("issue_key", ["ops-1", "OPS-1/../x"])
def test_add_comment_rejects_an_invalid_issue_key_without_any_request(issue_key: str):
    fake = write_fake([])

    with pytest.raises(ValueError, match=re.escape(config.INVALID_ISSUE_KEY_MESSAGE)):
        add_comment(fake, issue_key=issue_key)

    assert fake.requests == []


@pytest.mark.parametrize("text", ["", " hola", "hola ", "a\x00b"])
def test_add_comment_rejects_an_invalid_text_without_any_request(text: str):
    fake = write_fake([])

    with pytest.raises(ValueError) as error:
        add_comment(fake, text=text)

    assert fake.requests == []
    assert text.strip() not in str(error.value) or text.strip() == ""


@pytest.mark.parametrize(
    ("account_id", "name"),
    [("", "Ana"), ("a b", "Ana"), ("x" * (MAX_ACCOUNT_ID_LENGTH + 1), "Ana"), ("acc-ana", "")],
)
def test_add_comment_rejects_an_invalid_mention_without_any_request(account_id: str, name: str):
    fake = write_fake([])
    mention = comment_text.CommentMention(account_id=account_id, name=name)

    with pytest.raises(ValueError, match=re.escape(messages.INVALID_MENTION_MESSAGE)):
        add_comment(fake, mentions=(ana(), mention))

    assert fake.requests == []


def test_add_comment_checks_the_key_then_the_text_then_the_mentions():
    fake = write_fake([])
    bad_mention = comment_text.CommentMention(account_id="", name="")

    with pytest.raises(ValueError, match=re.escape(config.INVALID_ISSUE_KEY_MESSAGE)):
        add_comment(fake, issue_key="ops-1", text="", mentions=(bad_mention,))
    with pytest.raises(ValueError, match=re.escape(messages.INVALID_COMMENT_MESSAGE)):
        add_comment(fake, text="", mentions=(bad_mention,))

    assert fake.requests == []


@pytest.mark.parametrize(
    "reply",
    [httpx.Response(500), httpx.Response(429), httpx.ConnectError("down")],
)
def test_add_comment_never_retries_on_server_rate_limit_or_network_errors(reply: Reply):
    waits: list[float] = []
    fake = write_fake([reply, created_reply()])

    with pytest.raises(jira_client.JiraUnavailableError):
        add_comment(fake, waits)

    assert len(fake.requests) == 1
    assert waits == []


def test_add_comment_bad_request_raises_query_error_with_the_jira_details():
    fake = write_fake([httpx.Response(400, json={"errorMessages": ["Comment is invalid"]})])

    with pytest.raises(jira_client.JiraQueryError) as error:
        add_comment(fake)

    assert error.value.messages == ("Comment is invalid",)


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (401, jira_client.JiraAuthError),
        (403, jira_client.JiraForbiddenError),
        (404, jira_client.JiraNotFoundError),
    ],
)
def test_add_comment_maps_client_errors(status: int, expected: type):
    fake = write_fake([httpx.Response(status, text=LEAKY_BODY)])

    with pytest.raises(expected) as error:
        add_comment(fake)

    assert len(fake.requests) == 1
    assert LEAKY_BODY not in str(error.value)


@pytest.mark.parametrize(
    "reply",
    [
        httpx.Response(500, text=SECRET_TEXT),
        httpx.Response(403, text=SECRET_TEXT),
        httpx.Response(400, json={"errorMessages": []}),
    ],
)
def test_add_comment_error_messages_never_contain_the_comment_or_the_token(reply: Reply):
    fake = write_fake([reply])

    with pytest.raises(jira_client.JiraError) as error:
        add_comment(fake, text=SECRET_TEXT)

    assert SECRET_TEXT not in str(error.value)
    assert TOKEN_VALUE not in str(error.value)


def test_add_comment_validation_errors_never_contain_the_comment_text():
    fake = write_fake([])
    bad_mention = comment_text.CommentMention(account_id="", name="Ana")

    with pytest.raises(ValueError) as error:
        add_comment(fake, text=SECRET_TEXT, mentions=(bad_mention,))

    assert SECRET_TEXT not in str(error.value)


REPORTER = {"accountId": "acc-9", "displayName": "Vicente Rojas", "accountType": "atlassian"}
NO_REPORTER = (None, None, None)


def reporter_fields(issue: Any) -> tuple[str | None, str | None, str | None]:
    return (issue.reporter_account_id, issue.reporter_name, issue.reporter_account_type)


def test_the_search_asks_for_the_reporter_field():
    fake = FakeJira([httpx.Response(200, json={"issues": []})])

    make_client(fake).search_issues(JQL)

    assert "reporter" in fake.body(0)["fields"]


def test_the_reporter_is_parsed_into_its_three_fields():
    issue = parsed_issue(reporter=REPORTER)

    assert reporter_fields(issue) == ("acc-9", "Vicente Rojas", "atlassian")


def test_an_app_reporter_is_kept_with_its_account_type():
    issue = parsed_issue(reporter={**REPORTER, "accountType": "app"})

    assert reporter_fields(issue) == ("acc-9", "Vicente Rojas", "app")


def test_an_issue_without_a_reporter_has_no_reporter_fields_and_keeps_the_rest():
    issue = parsed_issue()

    assert reporter_fields(issue) == NO_REPORTER
    assert issue.issue_key == "OPS-1"
    assert issue.assignee_name == "Ana"
    assert issue.labels == ()


def test_a_null_reporter_gives_no_reporter_fields_and_no_error():
    raw = issue_json("OPS-1")
    raw["fields"]["reporter"] = None
    reply = httpx.Response(200, json={"issues": [raw]})

    issue = make_client(FakeJira([reply])).search_issues(JQL).issues[0]

    assert reporter_fields(issue) == NO_REPORTER


@pytest.mark.parametrize(
    "reporter", [["a"], "Vicente", 5, {}], ids=["list", "text", "number", "empty"]
)
def test_a_reporter_that_is_not_a_usable_object_gives_no_reporter_fields(reporter: Any):
    issue = parsed_issue(reporter=reporter)

    assert reporter_fields(issue) == NO_REPORTER


@pytest.mark.parametrize(
    ("field", "value", "expected"),
    [
        ("accountId", 9, (None, "Vicente Rojas", "atlassian")),
        ("accountId", "", (None, "Vicente Rojas", "atlassian")),
        ("displayName", "", ("acc-9", None, "atlassian")),
        ("displayName", ["x"], ("acc-9", None, "atlassian")),
        ("accountType", None, ("acc-9", "Vicente Rojas", None)),
        ("accountType", 3, ("acc-9", "Vicente Rojas", None)),
    ],
)
def test_a_reporter_part_that_is_not_non_empty_text_is_none_and_the_others_are_kept(
    field: str, value: Any, expected: tuple[str | None, str | None, str | None]
):
    issue = parsed_issue(reporter={**REPORTER, field: value})

    assert reporter_fields(issue) == expected


DEPLOY_NEWER = "2026-12-03T10:00:00.000-0300"
DEPLOY_OLDER = "2026-12-01T09:00:00.000-0300"


def status_history(created: Any, to_string: str, field: str = "status") -> dict[str, Any]:
    return {"created": created, "items": [{"field": field, "toString": to_string}]}


def with_changelog(changelog: Any) -> httpx.Response:
    raw = issue_json("OPS-1")
    raw["changelog"] = changelog
    return httpx.Response(200, json={"issues": [raw]})


def deployed_of(changelog: Any) -> str | None:
    fake = FakeJira([with_changelog(changelog)])
    return make_client(fake).search_issues(JQL, with_changelog=True).issues[0].deployed


def test_search_without_the_changelog_flag_sends_no_expand():
    fake = FakeJira([page(["OPS-1"])])

    make_client(fake).search_issues(JQL)

    assert "expand" not in fake.body(0)


def test_search_with_the_changelog_flag_sends_expand_on_every_page():
    fake = FakeJira([page(["OPS-1"], token="t2"), page(["OPS-2"])])

    make_client(fake).search_issues(JQL, with_changelog=True)

    assert [fake.body(index)["expand"] for index in range(2)] == ["changelog", "changelog"]


def test_deployed_is_the_oldest_move_to_en_deploy_even_if_it_comes_second():
    histories = [
        status_history(DEPLOY_NEWER, "En Deploy"),
        status_history(DEPLOY_OLDER, "En Deploy"),
        status_history("2026-12-05T10:00:00.000-0300", "Finalizado"),
    ]

    assert deployed_of({"histories": histories}) == DEPLOY_OLDER


@pytest.mark.parametrize("oldest_index", [0, 1, 2])
def test_deployed_is_the_oldest_move_wherever_it_sits_in_the_list(oldest_index: int):
    moments = [
        "2026-12-04T10:00:00.000-0300",
        "2026-12-03T10:00:00.000-0300",
        "2026-12-05T10:00:00.000-0300",
    ]
    moments[oldest_index] = DEPLOY_OLDER
    histories = [status_history(moment, "En Deploy") for moment in moments]

    assert deployed_of({"histories": histories}) == DEPLOY_OLDER


def test_deployed_is_none_when_the_changelog_is_truncated_even_with_a_visible_deploy():
    changelog = {"total": 150, "histories": [status_history(DEPLOY_NEWER, "En Deploy")]}

    assert deployed_of(changelog) is None


def test_deployed_is_none_when_the_changelog_is_truncated_without_a_visible_deploy():
    changelog = {"total": 3, "histories": [status_history(DEPLOY_OLDER, "Finalizado")]}

    assert deployed_of(changelog) is None


def test_deployed_is_read_when_the_changelog_total_matches_the_histories_received():
    changelog = {
        "total": 1,
        "maxResults": 100,
        "histories": [status_history(DEPLOY_OLDER, "En Deploy")],
    }

    assert deployed_of(changelog) == DEPLOY_OLDER


def test_deployed_ignores_a_total_that_is_not_an_integer():
    changelog = {"total": "many", "histories": [status_history(DEPLOY_OLDER, "En Deploy")]}

    assert deployed_of(changelog) == DEPLOY_OLDER


@pytest.mark.parametrize("created", ["garbage", "2026-12-01T09:00:00"])
def test_deployed_skips_a_history_date_that_is_unparseable_or_has_no_time_zone(created: str):
    histories = [status_history(created, "En Deploy"), status_history(DEPLOY_NEWER, "En Deploy")]

    assert deployed_of({"histories": histories}) == DEPLOY_NEWER


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (None, None),
        ("", None),
        ("garbage", None),
        ("2026-12-01T09:00:00", None),
        (
            "2026-12-01T09:00:00-03:00",
            dt.datetime(2026, 12, 1, 9, tzinfo=dt.timezone(dt.timedelta(hours=-3))),
        ),
    ],
)
def test_aware_moment_parses_only_moments_with_a_time_zone(
    text: str | None, expected: dt.datetime | None
):
    assert jira_client.aware_moment(text) == expected


def test_deployed_only_counts_status_items_with_a_normalized_name():
    histories = [
        status_history("2026-12-02T10:00:00.000-0300", "En Deploy", field="assignee"),
        status_history(DEPLOY_NEWER, "  EN DEPLOY "),
    ]

    assert deployed_of({"histories": histories}) == DEPLOY_NEWER


@pytest.mark.parametrize(
    "changelog",
    [
        None,
        "text",
        {"histories": "x"},
        {},
        {"histories": [{"items": [{"field": "status", "toString": "En Deploy"}]}]},
        {"histories": [{"created": DEPLOY_OLDER}]},
        {"histories": ["x", {"created": DEPLOY_OLDER, "items": "x"}]},
        {"histories": [status_history(DEPLOY_OLDER, "Deploy")]},
        {"histories": [status_history(DEPLOY_OLDER, "Listo para deploy")]},
    ],
)
def test_deployed_is_none_for_a_missing_or_malformed_changelog(changelog: Any):
    assert deployed_of(changelog) is None
