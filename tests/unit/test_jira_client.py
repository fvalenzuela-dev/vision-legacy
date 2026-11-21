import inspect
import json
import logging
from collections.abc import Callable
from typing import Any

import httpx
import pytest

import jira_fakes as shared_fakes
from radar_equipo.config import Settings
from radar_equipo.jira import client as jira_client
from radar_equipo.jira.client import JiraClient

TOKEN_VALUE = "super-secret-token-123"
BASE_URL = "https://acme.atlassian.net"
SEARCH_PATH = "/rest/api/3/search/jql"
PARSE_PATH = "/rest/api/3/jql/parse"
USERS_PATH = "/rest/api/3/user/search"
ASSIGNABLE_PATH = "/rest/api/3/user/assignable/search"
ALLOWED = {
    ("POST", SEARCH_PATH),
    ("POST", PARSE_PATH),
    ("GET", ASSIGNABLE_PATH),
}
JQL = "(project = OPS) AND statusCategory != Done ORDER BY priority DESC, created DESC"
EXPECTED_FIELDS = [
    "summary",
    "status",
    "assignee",
    "priority",
    "created",
    "updated",
    "resolutiondate",
]
MAX_PAGES = 20
PAGE_SIZE = 100
DEFAULT_WAIT = 2
RETRY_AFTER_CAP = 30
ASSIGNABLE_PAGE_SIZE = 100
MAX_USER_PAGES = 20
EMAIL_MAX_LENGTH = 254
PUBLIC_METHODS = {
    "search_issues",
    "validate_jql",
    "list_assignable_users",
    "list_project_assignees",
}
PEOPLE_JQL = 'project = "LLT" AND assignee IS NOT EMPTY AND updated >= -90d'
PEOPLE_FIELDS = ["assignee"]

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

    def __init__(self, replies: list[Reply] | Callable[[httpx.Request], Reply]):
        self.replies = replies
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert (request.method, request.url.path) in ALLOWED, (request.method, request.url.path)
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


def test_server_error_then_success_retries_once_waiting_the_default():
    waits: list[float] = []
    fake = FakeJira([httpx.Response(503), page(["OPS-1"])])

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


def test_unexpected_client_status_raises_unavailable_without_retry():
    waits: list[float] = []
    fake = FakeJira([httpx.Response(404)])

    with pytest.raises(jira_client.JiraUnavailableError):
        make_client(fake, waits).search_issues(JQL)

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


def test_validate_jql_reports_errors_from_the_parser():
    reply = httpx.Response(200, json={"queries": [{"query": JQL, "errors": ["Bad field"]}]})
    fake = FakeJira([reply])

    result = make_client(fake).validate_jql(JQL)

    assert result.valid is False
    assert result.errors == ["Bad field"]
    assert fake.requests[0].url.params["validation"] == "strict"
    assert fake.body(0) == {"queries": [JQL]}


def test_validate_jql_without_errors_is_valid():
    reply = httpx.Response(200, json={"queries": [{"query": JQL}]})

    result = make_client(FakeJira([reply])).validate_jql(JQL)

    assert result.valid is True
    assert result.errors == []


@pytest.mark.parametrize("status", [404, 405])
def test_validate_jql_falls_back_to_a_one_result_search(status: int):
    fake = FakeJira([httpx.Response(status), page(["OPS-1"])])

    result = make_client(fake).validate_jql(JQL)

    assert result.valid is True
    assert fake.requests[1].url.path == SEARCH_PATH
    assert fake.body(1)["maxResults"] == 1
    assert fake.body(1)["jql"] == JQL


def test_validate_jql_fallback_reports_jira_errors_as_invalid():
    reply = httpx.Response(400, json={"errorMessages": ["Bad jql"]})
    fake = FakeJira([httpx.Response(404), reply])

    result = make_client(fake).validate_jql(JQL)

    assert result.valid is False
    assert result.errors == ["Bad jql"]


def test_validate_jql_propagates_auth_errors():
    with pytest.raises(jira_client.JiraAuthError):
        make_client(FakeJira([httpx.Response(401)])).validate_jql(JQL)


@pytest.mark.parametrize(
    "reply",
    [
        httpx.Response(200, json={}),
        httpx.Response(200, json={"queries": []}),
        httpx.Response(200, json={"queries": ["x"]}),
        httpx.Response(200, content=b"nope"),
    ],
)
def test_validate_jql_malformed_response_raises_unavailable(reply: httpx.Response):
    with pytest.raises(jira_client.JiraUnavailableError):
        make_client(FakeJira([reply])).validate_jql(JQL)


def user_json(index: int, **overrides: Any) -> dict[str, Any]:
    raw: dict[str, Any] = {
        "accountId": f"acc-{index}",
        "displayName": f"User {index}",
        "accountType": "atlassian",
    }
    raw.update(overrides)
    return raw


def users_page(start: int, count: int) -> httpx.Response:
    return httpx.Response(200, json=[user_json(start + offset) for offset in range(count)])


def test_list_assignable_users_filters_non_atlassian_and_sends_a_get_with_params():
    reply = httpx.Response(
        200,
        json=[user_json(1), user_json(2), user_json(3, accountType="app")],
    )
    fake = FakeJira([reply])

    result = make_client(fake).list_assignable_users("OPS")

    assert [user.account_id for user in result.users] == ["acc-1", "acc-2"]
    assert result.truncated is False
    assert len(fake.requests) == 1
    request = fake.requests[0]
    assert request.method == "GET"
    assert request.url.path == ASSIGNABLE_PATH
    assert request.url.params["project"] == "OPS"
    assert request.url.params["startAt"] == "0"
    assert request.url.params["maxResults"] == "100"


def test_list_assignable_users_follows_pages_until_a_short_one():
    fake = FakeJira([users_page(0, ASSIGNABLE_PAGE_SIZE), users_page(ASSIGNABLE_PAGE_SIZE, 3)])

    result = make_client(fake).list_assignable_users("OPS")

    assert len(result.users) == ASSIGNABLE_PAGE_SIZE + 3
    assert result.truncated is False
    assert [request.url.params["startAt"] for request in fake.requests] == ["0", "100"]


def test_list_assignable_users_stops_after_an_empty_page_following_a_full_one():
    fake = FakeJira([users_page(0, ASSIGNABLE_PAGE_SIZE), httpx.Response(200, json=[])])

    result = make_client(fake).list_assignable_users("OPS")

    assert len(result.users) == ASSIGNABLE_PAGE_SIZE
    assert result.truncated is False
    assert len(fake.requests) == 2


def test_list_assignable_users_counts_raw_items_to_decide_the_next_page():
    full_of_apps = httpx.Response(
        200,
        json=[user_json(i, accountType="app") for i in range(ASSIGNABLE_PAGE_SIZE)],
    )
    fake = FakeJira([full_of_apps, users_page(500, 1)])

    result = make_client(fake).list_assignable_users("OPS")

    assert [user.account_id for user in result.users] == ["acc-500"]
    assert len(fake.requests) == 2


def test_list_assignable_users_removes_users_repeated_across_pages():
    first = users_page(0, ASSIGNABLE_PAGE_SIZE)
    second = httpx.Response(200, json=[user_json(0), user_json(1000)])
    fake = FakeJira([first, second])

    result = make_client(fake).list_assignable_users("OPS")

    ids = [user.account_id for user in result.users]
    assert ids.count("acc-0") == 1
    assert len(ids) == ASSIGNABLE_PAGE_SIZE + 1


def test_list_assignable_users_stops_at_the_page_cap_and_flags_truncation():
    counter = {"n": 0}

    def reply(request: httpx.Request) -> httpx.Response:
        start = counter["n"] * ASSIGNABLE_PAGE_SIZE
        counter["n"] += 1
        return users_page(start, ASSIGNABLE_PAGE_SIZE)

    fake = FakeJira(reply)

    result = make_client(fake).list_assignable_users("OPS")

    assert len(fake.requests) == MAX_USER_PAGES
    assert result.truncated is True
    assert len(result.users) == MAX_USER_PAGES * ASSIGNABLE_PAGE_SIZE


def test_list_assignable_users_with_a_short_last_page_at_the_cap_is_not_truncated():
    counter = {"n": 0}

    def reply(request: httpx.Request) -> httpx.Response:
        counter["n"] += 1
        count = 1 if counter["n"] == MAX_USER_PAGES else ASSIGNABLE_PAGE_SIZE
        return users_page(counter["n"] * 1000, count)

    result = make_client(FakeJira(reply)).list_assignable_users("OPS")

    assert result.truncated is False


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
def test_list_assignable_users_reads_the_optional_email(
    overrides: dict[str, Any], expected: str | None
):
    reply = httpx.Response(200, json=[user_json(1, **overrides)])

    result = make_client(FakeJira([reply])).list_assignable_users("OPS")

    assert result.users[0].email == expected


@pytest.mark.parametrize(
    "reply",
    [
        httpx.Response(200, json={"a": 1}),
        httpx.Response(200, json=["text"]),
        httpx.Response(200, json=[{"displayName": "x", "accountType": "atlassian"}]),
        httpx.Response(200, content=b"<html>"),
    ],
    ids=["not-a-list", "not-an-object", "no-account-id", "not-json"],
)
def test_list_assignable_users_malformed_response_raises_unavailable(reply: httpx.Response):
    with pytest.raises(jira_client.JiraUnavailableError):
        make_client(FakeJira([reply])).list_assignable_users("OPS")


def test_list_assignable_users_auth_failure_raises_without_retry():
    waits: list[float] = []
    fake = FakeJira([httpx.Response(401)])

    with pytest.raises(jira_client.JiraAuthError):
        make_client(fake, waits).list_assignable_users("OPS")

    assert waits == []


def test_list_assignable_users_two_server_errors_raise_unavailable_with_one_wait():
    waits: list[float] = []
    fake = FakeJira([httpx.Response(503), httpx.Response(503)])

    with pytest.raises(jira_client.JiraUnavailableError):
        make_client(fake, waits).list_assignable_users("OPS")

    assert waits == [DEFAULT_WAIT]


@pytest.mark.parametrize("key", ["ops", "OPS) OR 1=1", "", "A", "OPs", "_OPS"])
def test_list_assignable_users_rejects_an_invalid_key_without_requests(key: str):
    fake = FakeJira([])

    with pytest.raises(ValueError):
        make_client(fake).list_assignable_users(key)

    assert fake.requests == []


def test_token_never_leaks_from_list_assignable_users_errors(caplog: pytest.LogCaptureFixture):
    caplog.set_level(logging.DEBUG)
    client = make_client(FakeJira([httpx.Response(503), httpx.Response(503)]))

    with pytest.raises(jira_client.JiraUnavailableError) as caught:
        client.list_assignable_users("OPS")

    assert TOKEN_VALUE not in str(caught.value)
    assert TOKEN_VALUE not in repr(caught.value)
    assert TOKEN_VALUE not in caplog.text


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


def test_client_has_only_the_read_methods():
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
