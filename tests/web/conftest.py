from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from radar_equipo import app as app_module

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
