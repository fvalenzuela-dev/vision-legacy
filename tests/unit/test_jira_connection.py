import httpx
import pytest

from jira_fakes import FakeJira, jira_settings
from radar_equipo.jira.client import JiraClient
from radar_equipo.jira.connection import ConnectionState, check_connection

BAD_REQUEST_STATUS = 400
JQL_ERROR_TEXT = "Field foo does not exist"
NO_DETAILS_TEXT = "Jira rechazó la consulta sin dar detalles."


@pytest.fixture
def fake_jira() -> FakeJira:
    return FakeJira()


def build_client(fake_jira: FakeJira) -> JiraClient:
    return JiraClient(
        jira_settings(), transport=httpx.MockTransport(fake_jira), sleep=lambda seconds: None
    )


def test_check_connection_without_a_client_is_not_configured(fake_jira: FakeJira):
    result = check_connection(jira_settings(configured=False), None)

    assert result.state is ConnectionState.NOT_CONFIGURED
    assert fake_jira.requests == []


def test_check_connection_keeps_the_details_of_a_rejected_query(fake_jira: FakeJira):
    fake_jira.parse_status = BAD_REQUEST_STATUS
    fake_jira.parse_body = {"errorMessages": [JQL_ERROR_TEXT]}

    result = check_connection(jira_settings(), build_client(fake_jira))

    assert result.state is ConnectionState.INVALID_JQL
    assert result.detail == JQL_ERROR_TEXT


def test_check_connection_names_a_rejection_without_details(fake_jira: FakeJira):
    fake_jira.parse_status = BAD_REQUEST_STATUS
    fake_jira.parse_body = {}

    result = check_connection(jira_settings(), build_client(fake_jira))

    assert result.state is ConnectionState.INVALID_JQL
    assert result.detail == NO_DETAILS_TEXT
