import datetime as dt
from collections.abc import Callable

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from jira_fakes import NOW, FakeJira, jira_settings
from radar_equipo import app as app_module
from radar_equipo.jira.client import JiraClient
from radar_equipo.web import deps

PORT = 8000
APP_URL = "http://127.0.0.1:8000"

type ClientFactory = Callable[[], TestClient]


@pytest.fixture
def app_url() -> str:
    """Base URL (and valid ``Origin``) of the application under test."""
    return APP_URL


@pytest.fixture
def new_client(session: Session) -> ClientFactory:
    """Factory of clients of an app backed by the temporary database of ``session``."""
    factory = sessionmaker(bind=session.get_bind())

    def build() -> TestClient:
        app = app_module.create_app(port=PORT, session_factory=factory)
        return TestClient(app, base_url=APP_URL)

    return build


type JiraClientFactory = Callable[..., TestClient]


@pytest.fixture
def fake_jira() -> FakeJira:
    """Double of the Jira API shared by the app under test."""
    return FakeJira()


@pytest.fixture
def new_jira_client(session: Session, fake_jira: FakeJira) -> JiraClientFactory:
    """Factory of clients whose app talks to ``fake_jira`` and whose clock is fixed.

    Use the client as a context manager to run the application lifespan.
    """
    factory = sessionmaker(bind=session.get_bind())

    def build(
        configured: bool = True,
        now: dt.datetime = NOW,
        project: str | None = "OPS",
        history_jql: str | None = None,
        priority_label: str | None = None,
        agent_label: str | None = None,
    ) -> TestClient:
        overrides = {} if project is None else {"JIRA_PROJECT": project}
        if priority_label is not None:
            overrides["JIRA_PRIORITY_LABEL"] = priority_label
        if agent_label is not None:
            overrides["JIRA_AGENT_LABEL"] = agent_label
        if history_jql is not None:
            overrides["JIRA_JQL_HISTORY"] = history_jql
        settings = jira_settings(configured, **overrides)
        jira_client = (
            JiraClient(settings, transport=httpx.MockTransport(fake_jira), sleep=lambda s: None)
            if configured
            else None
        )
        app = app_module.create_app(
            port=PORT, session_factory=factory, settings=settings, jira_client=jira_client
        )
        app.dependency_overrides[deps.get_clock] = lambda: lambda: now
        return TestClient(app, base_url=APP_URL)

    return build
