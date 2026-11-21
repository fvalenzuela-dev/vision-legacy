import pytest

CONFIG_ENV_VARS = (
    "RADAR_PORT",
    "RADAR_DB_PATH",
    "JIRA_BASE_URL",
    "JIRA_EMAIL",
    "JIRA_API_TOKEN",
    "JIRA_JQL",
    "JIRA_CAMPO_FECHA",
    "JIRA_CACHE_TTL_MIN",
    "JIRA_TIMEOUT_S",
)


@pytest.fixture(autouse=True)
def clean_config_env(monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory):
    """Remove machine-level config variables so tests never read the real environment."""
    for name in CONFIG_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path_factory.mktemp("cwd"))
