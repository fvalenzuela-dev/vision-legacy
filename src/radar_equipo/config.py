"""Application settings loaded from environment variables and an optional dotenv file."""

import ipaddress
import logging
import re
import stat
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import Field, SecretStr, ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

DEFAULT_ENV_FILE = Path(".env")
DEFAULT_PORT = 8000
DEFAULT_HOST = "127.0.0.1"
ALLOWED_HOSTS_SEPARATOR = ","
HOST_NAME_PATTERN = re.compile(
    r"(?=.{1,253}$)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*"
)
DEFAULT_DB_PATH = Path("data/radar.db")
DEFAULT_CACHE_TTL_MIN = 5
DEFAULT_TIMEOUT_S = 10
HTTPS_PREFIX = "https://"
ORDER_BY_PATTERN = re.compile(r"\border\s+by\b", re.IGNORECASE)
OPEN_PERMISSIONS_MASK = stat.S_IRWXG | stat.S_IRWXO

JIRA_BASE_URL_VAR = "JIRA_BASE_URL"
JIRA_EMAIL_VAR = "JIRA_EMAIL"
JIRA_API_TOKEN_VAR = "JIRA_API_TOKEN"
JIRA_JQL_VAR = "JIRA_JQL"
JIRA_JQL_HISTORY_VAR = "JIRA_JQL_HISTORY"
JIRA_PROJECT_VAR = "JIRA_PROJECT"
PROJECT_KEY_PATTERN = re.compile(r"[A-Z][A-Z0-9_]{1,9}")
ISSUE_KEY_PATTERN = re.compile(r"[A-Z][A-Z0-9_]{1,9}-[1-9][0-9]{0,9}")
JIRA_PRIORITY_LABEL_VAR = "JIRA_PRIORITY_LABEL"
JIRA_AGENT_LABEL_VAR = "JIRA_AGENT_LABEL"
LABEL_PATTERN = re.compile(r"\S{1,255}")

INVALID_HOST_MESSAGE = "RADAR_HOST must be an IP address, such as 127.0.0.1 or 0.0.0.0"
INVALID_ALLOWED_HOST_MESSAGE = (
    "RADAR_ALLOWED_HOSTS must be a comma-separated list of host names or IPv4 addresses, "
    "without scheme, port or path"
)
INVALID_BASE_URL_MESSAGE = "JIRA_BASE_URL must start with https://"
INVALID_PROJECT_KEY_MESSAGE = (
    "JIRA_PROJECT must be a Jira project key: an uppercase letter followed by 1 to 9 uppercase "
    "letters, digits or underscores"
)
INVALID_ISSUE_KEY_MESSAGE = (
    "The Jira issue key must be a project key followed by a hyphen and a positive number, "
    "such as OPS-12"
)
INVALID_PRIORITY_LABEL_MESSAGE = (
    "JIRA_PRIORITY_LABEL must be a Jira label: 1 to 255 characters without whitespace"
)
INVALID_AGENT_LABEL_MESSAGE = (
    "JIRA_AGENT_LABEL must be a Jira label: 1 to 255 characters without whitespace"
)
LABEL_MESSAGES = {
    "jira_priority_label": INVALID_PRIORITY_LABEL_MESSAGE,
    "jira_agent_label": INVALID_AGENT_LABEL_MESSAGE,
}
BLANK_JQL_MESSAGE = "{name} must not be blank"
ORDER_BY_MESSAGE = "{name} must not contain ORDER BY; the application adds its own ordering"
MISSING_JIRA_VARS_MESSAGE = "Incomplete Jira configuration, missing: {names}"
OPEN_PERMISSIONS_MESSAGE = (
    "File %s has permissions %s; it should be readable only by its owner (chmod 600)"
)

JQL_VARS = {"jira_jql": JIRA_JQL_VAR, "jira_jql_history": JIRA_JQL_HISTORY_VAR}

JiraDateField = Literal["created", "updated", "resolutiondate"]


class Settings(BaseSettings):
    """Runtime configuration. Jira is optional, but if any part is set it must be complete."""

    model_config = SettingsConfigDict(
        env_file=DEFAULT_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=False,
        hide_input_in_errors=True,
    )

    port: int = Field(default=DEFAULT_PORT, validation_alias="RADAR_PORT", ge=1, le=65535)
    host: str = Field(default=DEFAULT_HOST, validation_alias="RADAR_HOST")
    allowed_hosts_text: str = Field(default="", validation_alias="RADAR_ALLOWED_HOSTS")
    db_path: Path = Field(default=DEFAULT_DB_PATH, validation_alias="RADAR_DB_PATH")
    jira_base_url: str | None = Field(default=None, validation_alias=JIRA_BASE_URL_VAR)
    jira_email: str | None = Field(default=None, validation_alias=JIRA_EMAIL_VAR)
    jira_api_token: SecretStr | None = Field(default=None, validation_alias=JIRA_API_TOKEN_VAR)
    jira_jql: str | None = Field(default=None, validation_alias=JIRA_JQL_VAR)
    jira_jql_history: str | None = Field(default=None, validation_alias=JIRA_JQL_HISTORY_VAR)
    jira_project: str | None = Field(default=None, validation_alias=JIRA_PROJECT_VAR)
    jira_priority_label: str | None = Field(default=None, validation_alias=JIRA_PRIORITY_LABEL_VAR)
    jira_agent_label: str | None = Field(default=None, validation_alias=JIRA_AGENT_LABEL_VAR)
    jira_date_field: JiraDateField = Field(default="created", validation_alias="JIRA_CAMPO_FECHA")
    jira_cache_ttl_min: Annotated[int, Field(gt=0)] = Field(
        default=DEFAULT_CACHE_TTL_MIN, validation_alias="JIRA_CACHE_TTL_MIN"
    )
    jira_timeout_s: Annotated[int, Field(gt=0)] = Field(
        default=DEFAULT_TIMEOUT_S, validation_alias="JIRA_TIMEOUT_S"
    )

    @field_validator("host")
    @classmethod
    def _validate_host(cls, value: str) -> str:
        """Require the bind address to be an IP address."""
        try:
            ipaddress.ip_address(value)
        except ValueError:
            raise ValueError(INVALID_HOST_MESSAGE) from None
        return value

    @field_validator("allowed_hosts_text")
    @classmethod
    def _validate_allowed_hosts(cls, value: str) -> str:
        """Normalize the extra host list to lowercase names and reject anything else."""
        names = _split_hosts(value)
        if any(not HOST_NAME_PATTERN.fullmatch(name) for name in names):
            raise ValueError(INVALID_ALLOWED_HOST_MESSAGE)
        return ALLOWED_HOSTS_SEPARATOR.join(names)

    @field_validator("jira_base_url")
    @classmethod
    def _validate_base_url(cls, value: str | None) -> str | None:
        """Require an HTTPS Jira site URL."""
        if value is not None and not value.startswith(HTTPS_PREFIX):
            raise ValueError(INVALID_BASE_URL_MESSAGE)
        return value

    @field_validator("jira_jql", "jira_jql_history")
    @classmethod
    def _validate_jql(cls, value: str | None, info: ValidationInfo) -> str | None:
        """Reject blank JQL and JQL that carries its own ``ORDER BY``.

        The error names the environment variable of the field being validated.
        """
        if value is None:
            return value
        name = JQL_VARS[info.field_name or ""]
        if not value.strip():
            raise ValueError(BLANK_JQL_MESSAGE.format(name=name))
        if ORDER_BY_PATTERN.search(value):
            raise ValueError(ORDER_BY_MESSAGE.format(name=name))
        return value

    @field_validator("jira_project")
    @classmethod
    def _validate_project_key(cls, value: str | None) -> str | None:
        """Require a Jira project key exactly as written, without case conversion."""
        if value is not None and not PROJECT_KEY_PATTERN.fullmatch(value):
            raise ValueError(INVALID_PROJECT_KEY_MESSAGE)
        return value

    @field_validator("jira_priority_label", "jira_agent_label")
    @classmethod
    def _validate_label(cls, value: str | None, info: ValidationInfo) -> str | None:
        """Require a Jira label exactly as written: no whitespace, 1 to 255 characters.

        The error names the environment variable of the field being validated.
        """
        if value is not None and not LABEL_PATTERN.fullmatch(value):
            raise ValueError(LABEL_MESSAGES[info.field_name or ""])
        return value

    @model_validator(mode="after")
    def _validate_jira_completeness(self) -> Self:
        """Require all Jira variables when at least one of them is defined."""
        required = {
            JIRA_BASE_URL_VAR: self.jira_base_url,
            JIRA_EMAIL_VAR: self.jira_email,
            JIRA_API_TOKEN_VAR: self.jira_api_token,
            JIRA_JQL_VAR: self.jira_jql,
        }
        missing = [name for name, value in required.items() if value is None]
        if missing and len(missing) < len(required):
            raise ValueError(MISSING_JIRA_VARS_MESSAGE.format(names=", ".join(missing)))
        return self

    @property
    def jira_configured(self) -> bool:
        """Whether every Jira variable is defined."""
        return self.jira_base_url is not None and self.jira_jql is not None

    @property
    def allowed_hosts(self) -> tuple[str, ...]:
        """Extra host names the Host and Origin checks accept besides the loopback names."""
        return _split_hosts(self.allowed_hosts_text)


def _split_hosts(text: str) -> tuple[str, ...]:
    """Split a comma-separated host list into lowercase, stripped, non-empty names."""
    return tuple(
        name
        for name in (part.strip().lower() for part in text.split(ALLOWED_HOSTS_SEPARATOR))
        if name
    )


def warn_if_file_too_open(path: Path) -> None:
    """Log a warning when the file is accessible to its group or to others.

    Args:
        path: File to inspect; nothing happens if it does not exist.
    """
    if not path.is_file():
        return
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & OPEN_PERMISSIONS_MASK:
        logger.warning(OPEN_PERMISSIONS_MESSAGE, path, oct(mode))


def load_settings(env_file: Path = DEFAULT_ENV_FILE) -> Settings:
    """Load the settings, warning if the dotenv file has overly open permissions.

    Args:
        env_file: Path of the dotenv file to read.

    Returns:
        The validated settings.
    """
    warn_if_file_too_open(env_file)
    return Settings(_env_file=env_file)  # type: ignore[call-arg]
