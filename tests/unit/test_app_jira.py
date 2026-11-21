import pytest

from radar_equipo import app as app_module
from radar_equipo.config import Settings
from radar_equipo.jira import connection
from radar_equipo.jira.client import JiraClient

JIRA_VALUES = {
    "JIRA_BASE_URL": "https://acme.atlassian.net",
    "JIRA_EMAIL": "lead@acme.com",
    "JIRA_API_TOKEN": "secret-token-xyz",
    "JIRA_JQL": "project = OPS",
}


def test_create_app_builds_a_jira_client_when_jira_is_configured():
    settings = Settings(_env_file=None, **JIRA_VALUES)

    app = app_module.create_app(settings=settings)

    assert isinstance(app.state.jira_client, JiraClient)


def test_create_app_has_no_jira_client_when_jira_is_not_configured():
    app = app_module.create_app(settings=Settings(_env_file=None))

    assert app.state.jira_client is None


def test_create_app_does_not_keep_a_jira_connection_state():
    settings = Settings(_env_file=None, **JIRA_VALUES)

    app = app_module.create_app(settings=settings)

    assert not hasattr(app.state, "jira_connection")


@pytest.mark.parametrize(
    "name",
    [
        "ConnectionState",
        "JiraConnection",
        "initial_connection",
        "check_connection",
        "ERROR_SEPARATOR",
    ],
)
def test_connection_module_no_longer_has_the_startup_check(name: str):
    assert not hasattr(connection, name)


def test_connection_module_keeps_error_text():
    assert callable(connection.error_text)
