import logging
import os
import re
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from radar_equipo import config

TOKEN_VALUE = "super-secret-token-123"
PROJECT_KEY = "OPS"
MAX_LABEL_LENGTH = 255
ENV_FILE_NAME = ".env"
VALID_JIRA = {
    "JIRA_BASE_URL": "https://acme.atlassian.net",
    "JIRA_EMAIL": "lead@acme.com",
    "JIRA_API_TOKEN": TOKEN_VALUE,
    "JIRA_JQL": "project = OPS AND type = Incident",
}


def build(**overrides: Any) -> config.Settings:
    values: dict[str, Any] = {**VALID_JIRA, **overrides}
    return config.Settings(_env_file=None, **values)


def test_defaults_without_any_jira_variable():
    settings = config.Settings(_env_file=None)

    assert settings.jira_configured is False
    assert settings.jira_date_field == "created"
    assert settings.jira_cache_ttl_min == 5
    assert settings.jira_timeout_s == 10
    assert settings.port == 8000
    assert settings.db_path == Path("data/radar.db")


def test_all_jira_variables_valid_marks_configured():
    settings = build()

    assert settings.jira_configured is True


@pytest.mark.parametrize("field", ["updated", "resolutiondate"])
def test_accepts_allowed_date_fields(field: str):
    settings = build(JIRA_CAMPO_FECHA=field)

    assert settings.jira_date_field == field


def test_rejects_unknown_date_field():
    with pytest.raises(ValidationError):
        build(JIRA_CAMPO_FECHA="duedate")


@pytest.mark.parametrize("jql", ["project = X ORDER BY created", "a order by b", "a Order  By b"])
def test_rejects_jql_with_order_by(jql: str):
    with pytest.raises(ValidationError, match="ORDER BY"):
        build(JIRA_JQL=jql)


@pytest.mark.parametrize("jql", ["", "   "])
def test_rejects_blank_jql(jql: str):
    with pytest.raises(ValidationError):
        build(JIRA_JQL=jql)


HISTORY_JQL = "project = LLT AND issuetype = Story"


def test_history_jql_is_read_from_the_environment():
    settings = build(JIRA_JQL_HISTORY=HISTORY_JQL)

    assert settings.jira_jql_history == HISTORY_JQL


def test_history_jql_defaults_to_none_and_does_not_change_jira_configured():
    settings = build()

    assert settings.jira_jql_history is None
    assert settings.jira_configured is True


@pytest.mark.parametrize("jql", ["", "   "])
def test_rejects_blank_history_jql(jql: str):
    with pytest.raises(ValidationError, match="JIRA_JQL_HISTORY must not be blank"):
        build(JIRA_JQL_HISTORY=jql)


@pytest.mark.parametrize("jql", ["project = X ORDER BY created", "a order by b", "a Order  By b"])
def test_rejects_history_jql_with_order_by(jql: str):
    with pytest.raises(ValidationError, match="JIRA_JQL_HISTORY must not contain ORDER BY"):
        build(JIRA_JQL_HISTORY=jql)


def test_history_jql_alone_is_not_a_partial_jira_configuration():
    settings = config.Settings(_env_file=None, JIRA_JQL_HISTORY=HISTORY_JQL)

    assert settings.jira_jql_history == HISTORY_JQL
    assert settings.jira_configured is False


def test_jql_messages_keep_their_exact_text():
    with pytest.raises(ValidationError, match="JIRA_JQL must not be blank"):
        build(JIRA_JQL=" ")
    with pytest.raises(
        ValidationError,
        match=re.escape(
            "JIRA_JQL must not contain ORDER BY; the application adds its own ordering"
        ),
    ):
        build(JIRA_JQL="a order by b")


def test_rejects_partial_jira_configuration_naming_missing_variable():
    values: dict[str, Any] = {
        key: value for key, value in VALID_JIRA.items() if key != "JIRA_API_TOKEN"
    }

    with pytest.raises(ValidationError, match="JIRA_API_TOKEN"):
        config.Settings(_env_file=None, **values)


@pytest.mark.parametrize(
    "overrides", [{"JIRA_CACHE_TTL_MIN": 0}, {"JIRA_TIMEOUT_S": -1}], ids=["ttl", "timeout"]
)
def test_rejects_non_positive_numbers(overrides: dict[str, int]):
    with pytest.raises(ValidationError):
        build(**overrides)


def test_rejects_base_url_without_https():
    with pytest.raises(ValidationError, match="https://"):
        build(JIRA_BASE_URL="http://acme.atlassian.net")


def test_token_is_not_exposed_in_repr_or_json():
    settings = build()

    assert TOKEN_VALUE not in repr(settings)
    assert TOKEN_VALUE not in settings.model_dump_json()
    assert settings.jira_api_token is not None
    assert settings.jira_api_token.get_secret_value() == TOKEN_VALUE


def test_settings_read_values_from_dotenv_file(tmp_path: Path):
    dotenv_file = tmp_path / ENV_FILE_NAME
    dotenv_file.write_text("RADAR_PORT=9123\n")

    settings = config.Settings(_env_file=dotenv_file)

    assert settings.port == 9123


def test_load_settings_warns_when_file_is_too_open(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
):
    dotenv_file = tmp_path / ENV_FILE_NAME
    dotenv_file.write_text(f"JIRA_API_TOKEN={TOKEN_VALUE}\n")
    os.chmod(dotenv_file, 0o644)

    with caplog.at_level(logging.WARNING):
        with pytest.raises(ValidationError):
            config.load_settings(dotenv_file)

    assert "permissions" in caplog.text
    assert TOKEN_VALUE not in caplog.text


def test_load_settings_does_not_warn_with_mode_600(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
):
    dotenv_file = tmp_path / ENV_FILE_NAME
    dotenv_file.write_text("RADAR_PORT=9000\n")
    os.chmod(dotenv_file, 0o600)

    with caplog.at_level(logging.WARNING):
        settings = config.load_settings(dotenv_file)

    assert caplog.text == ""
    assert settings.port == 9000


def test_load_settings_without_file_uses_defaults(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    with caplog.at_level(logging.WARNING):
        settings = config.load_settings(tmp_path / "missing.env")

    assert caplog.text == ""
    assert settings.port == 8000


def test_validation_error_does_not_leak_token_value():
    with pytest.raises(ValidationError) as error_info:
        config.Settings(_env_file=None, JIRA_API_TOKEN=TOKEN_VALUE)

    assert TOKEN_VALUE not in str(error_info.value)


def test_jira_project_is_read_from_the_variable():
    settings = config.Settings(_env_file=None, JIRA_PROJECT=PROJECT_KEY)

    assert settings.jira_project == PROJECT_KEY


def test_jira_project_defaults_to_none_and_keeps_full_jira_valid():
    settings = build()

    assert settings.jira_project is None
    assert settings.jira_configured is True


@pytest.mark.parametrize("key", ["AB", "A1", "A_B", "ABCDEFGHIJ"])
def test_accepts_project_keys_at_the_format_limits(key: str):
    settings = config.Settings(_env_file=None, JIRA_PROJECT=key)

    assert settings.jira_project == key


@pytest.mark.parametrize(
    "key",
    ["ops", "1OPS", "A", "ABCDEFGHIJK", "OPS-1", "OPS) OR (1=1", "", " OPS", "OPs", "_OPS"],
    ids=[
        "lowercase",
        "digit-first",
        "too-short",
        "too-long",
        "dash",
        "injection",
        "empty",
        "space",
        "lowercase-inside",
        "underscore-first",
    ],
)
def test_rejects_invalid_project_keys(key: str):
    with pytest.raises(ValidationError, match=re.escape(config.INVALID_PROJECT_KEY_MESSAGE)):
        config.Settings(_env_file=None, JIRA_PROJECT=key)


def test_jira_project_alone_is_valid_and_does_not_configure_jira():
    settings = config.Settings(_env_file=None, JIRA_PROJECT=PROJECT_KEY)

    assert settings.jira_configured is False
    assert settings.jira_project == PROJECT_KEY


PRIORITY_LABEL = "LLT_Priorizado"


def test_priority_label_constants_are_fixed():
    assert config.JIRA_PRIORITY_LABEL_VAR == "JIRA_PRIORITY_LABEL"
    assert config.LABEL_PATTERN.pattern == r"\S{1,255}"
    assert "JIRA_PRIORITY_LABEL" in config.INVALID_PRIORITY_LABEL_MESSAGE


def test_priority_label_defaults_to_none():
    settings = config.Settings(_env_file=None)

    assert settings.jira_priority_label is None


def test_priority_label_is_kept_without_changing_case():
    settings = build(JIRA_PRIORITY_LABEL=PRIORITY_LABEL)

    assert settings.jira_priority_label == PRIORITY_LABEL


@pytest.mark.parametrize(
    "label",
    [
        "LLT Priorizado",
        "",
        "   ",
        "LLT\tPriorizado",
        "LLT\nPriorizado",
        " LLT_Priorizado",
        "LLT_Priorizado ",
        "x" * (MAX_LABEL_LENGTH + 1),
    ],
    ids=[
        "inner-space",
        "empty",
        "blank",
        "tab",
        "newline",
        "leading-space",
        "trailing-space",
        "too-long",
    ],
)
def test_rejects_invalid_priority_labels(label: str):
    with pytest.raises(ValidationError, match=re.escape(config.INVALID_PRIORITY_LABEL_MESSAGE)):
        build(JIRA_PRIORITY_LABEL=label)


def test_accepts_priority_label_at_the_length_limit():
    label = "x" * MAX_LABEL_LENGTH

    settings = build(JIRA_PRIORITY_LABEL=label)

    assert settings.jira_priority_label == label


def test_priority_label_alone_is_valid_and_does_not_configure_jira():
    settings = config.Settings(_env_file=None, JIRA_PRIORITY_LABEL=PRIORITY_LABEL)

    assert settings.jira_configured is False
    assert settings.jira_priority_label == PRIORITY_LABEL


def test_priority_label_error_does_not_leak_the_rejected_value():
    rejected = "secret label"

    with pytest.raises(ValidationError) as error_info:
        build(JIRA_PRIORITY_LABEL=rejected)

    assert rejected not in str(error_info.value)


def test_host_and_allowed_hosts_default_to_loopback_only():
    settings = config.Settings(_env_file=None)

    assert settings.host == "127.0.0.1"
    assert settings.allowed_hosts == ()


@pytest.mark.parametrize("host", ["0.0.0.0", "127.0.0.1", "192.168.1.24", "::"])
def test_host_accepts_ip_addresses(host: str):
    assert config.Settings(_env_file=None, RADAR_HOST=host).host == host


@pytest.mark.parametrize("host", ["localhost", "", "0.0.0.0:8000", "http://0.0.0.0", "256.1.1.1"])
def test_host_rejects_anything_but_an_ip_address(host: str):
    with pytest.raises(ValidationError, match="RADAR_HOST must be an IP address"):
        config.Settings(_env_file=None, RADAR_HOST=host)


def test_allowed_hosts_are_split_stripped_and_lowercased():
    settings = config.Settings(
        _env_file=None, RADAR_ALLOWED_HOSTS=" 192.168.1.24 , Radar-PC ,,radar.example.cl"
    )

    assert settings.allowed_hosts == ("192.168.1.24", "radar-pc", "radar.example.cl")


@pytest.mark.parametrize(
    "value",
    [
        "192.168.1.24:8000",
        "http://192.168.1.24",
        "192.168.1.24/records",
        "radar pc",
        "*",
        "-radar",
        "radar_pc",
        "[::1]",
    ],
)
def test_allowed_hosts_reject_scheme_port_path_and_odd_names(value: str):
    with pytest.raises(ValidationError, match="RADAR_ALLOWED_HOSTS must be"):
        config.Settings(_env_file=None, RADAR_ALLOWED_HOSTS=value)


ISSUE_KEY_VALID = ["OPS-1", "AB-1", "ABCDEFGHIJ-9999999999", "A1_B-10", "OPS-1234567890"]
ISSUE_KEY_INVALID = [
    "ops-1",
    "OPS-0",
    "A-1",
    "ABCDEFGHIJK-1",
    "OPS-01",
    "OPS-1/../x",
    "OPS-1\n",
    "",
]


def test_issue_key_constants_are_fixed():
    assert config.ISSUE_KEY_PATTERN.pattern == r"[A-Z][A-Z0-9_]{1,9}-[1-9][0-9]{0,9}"
    assert "issue key" in config.INVALID_ISSUE_KEY_MESSAGE


@pytest.mark.parametrize("key", ISSUE_KEY_VALID)
def test_issue_key_pattern_accepts_valid_keys(key: str):
    assert config.ISSUE_KEY_PATTERN.fullmatch(key)


@pytest.mark.parametrize("key", ISSUE_KEY_INVALID)
def test_issue_key_pattern_rejects_invalid_keys(key: str):
    assert config.ISSUE_KEY_PATTERN.fullmatch(key) is None


AGENT_LABEL = "LLT_Agent_Resolved"


def test_agent_label_constants_are_fixed():
    assert config.JIRA_AGENT_LABEL_VAR == "JIRA_AGENT_LABEL"
    assert "JIRA_AGENT_LABEL" in config.INVALID_AGENT_LABEL_MESSAGE


def test_agent_label_defaults_to_none():
    settings = config.Settings(_env_file=None)

    assert settings.jira_agent_label is None


def test_agent_label_is_kept_without_changing_case():
    settings = build(JIRA_AGENT_LABEL=AGENT_LABEL)

    assert settings.jira_agent_label == AGENT_LABEL


def test_agent_label_alone_is_valid_and_does_not_configure_jira():
    settings = config.Settings(_env_file=None, JIRA_AGENT_LABEL=AGENT_LABEL)

    assert settings.jira_configured is False
    assert settings.jira_agent_label == AGENT_LABEL


@pytest.mark.parametrize(
    "label",
    [
        "LLT Agent",
        "",
        "   ",
        "LLT\nAgent",
        "x" * (MAX_LABEL_LENGTH + 1),
    ],
    ids=["inner-space", "empty", "blank", "newline", "too-long"],
)
def test_rejects_invalid_agent_labels(label: str):
    with pytest.raises(ValidationError, match=re.escape(config.INVALID_AGENT_LABEL_MESSAGE)):
        build(JIRA_AGENT_LABEL=label)


@pytest.mark.parametrize("label", ["x", "x" * MAX_LABEL_LENGTH], ids=["one-char", "at-limit"])
def test_accepts_agent_labels_at_the_length_bounds(label: str):
    settings = build(JIRA_AGENT_LABEL=label)

    assert settings.jira_agent_label == label


def test_invalid_priority_label_keeps_its_own_message():
    with pytest.raises(ValidationError) as error_info:
        build(JIRA_PRIORITY_LABEL="bad label", JIRA_AGENT_LABEL=AGENT_LABEL)

    assert config.INVALID_PRIORITY_LABEL_MESSAGE in str(error_info.value)
    assert config.INVALID_AGENT_LABEL_MESSAGE not in str(error_info.value)


def test_invalid_agent_label_does_not_use_the_priority_message():
    with pytest.raises(ValidationError) as error_info:
        build(JIRA_PRIORITY_LABEL=PRIORITY_LABEL, JIRA_AGENT_LABEL="bad label")

    assert config.INVALID_AGENT_LABEL_MESSAGE in str(error_info.value)
    assert config.INVALID_PRIORITY_LABEL_MESSAGE not in str(error_info.value)


def test_both_labels_may_share_the_same_value():
    settings = build(JIRA_PRIORITY_LABEL=AGENT_LABEL, JIRA_AGENT_LABEL=AGENT_LABEL)

    assert settings.jira_priority_label == AGENT_LABEL
    assert settings.jira_agent_label == AGENT_LABEL
