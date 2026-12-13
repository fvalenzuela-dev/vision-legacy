import inspect
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy.orm import sessionmaker

from radar_equipo import main

UPGRADE_TARGET = "radar_equipo.main.upgrade_to_head"
UVICORN_TARGET = "radar_equipo.main.uvicorn.run"
MIGRATION_ERROR_MESSAGE = "migration failed"


def test_run_binds_to_loopback_and_configured_port(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RADAR_PORT", "8123")

    with patch(UPGRADE_TARGET), patch(UVICORN_TARGET) as uvicorn_run:
        main.run()

    uvicorn_run.assert_called_once()
    assert uvicorn_run.call_args.kwargs["host"] == "127.0.0.1"
    assert uvicorn_run.call_args.kwargs["port"] == 8123


def test_run_has_no_parameter_to_change_the_host():
    assert not inspect.signature(main.run).parameters


def test_run_builds_the_app_without_a_port_and_serves_on_the_configured_one(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("RADAR_PORT", "8123")

    with (
        patch(UPGRADE_TARGET),
        patch(UVICORN_TARGET),
        patch("radar_equipo.main.create_app") as create_app,
    ):
        main.run()

    create_app.assert_called_once()
    assert "port" not in create_app.call_args.kwargs
    assert isinstance(create_app.call_args.kwargs["session_factory"], sessionmaker)


def test_run_migrates_the_configured_database_before_serving(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    db_path = tmp_path / "radar.db"
    monkeypatch.setenv("RADAR_DB_PATH", str(db_path))
    calls = MagicMock()

    with patch(UPGRADE_TARGET) as upgrade_to_head, patch(UVICORN_TARGET) as uvicorn_run:
        calls.attach_mock(upgrade_to_head, "upgrade_to_head")
        calls.attach_mock(uvicorn_run, "uvicorn_run")
        main.run()

    assert [call[0] for call in calls.mock_calls] == ["upgrade_to_head", "uvicorn_run"]
    upgrade_to_head.assert_called_once_with(db_path)


def test_run_does_not_serve_when_the_migration_fails():
    with (
        patch(UPGRADE_TARGET, side_effect=RuntimeError(MIGRATION_ERROR_MESSAGE)),
        patch(UVICORN_TARGET) as uvicorn_run,
        pytest.raises(RuntimeError),
    ):
        main.run()

    uvicorn_run.assert_not_called()


def test_run_binds_the_configured_host_and_allows_the_configured_names(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("RADAR_HOST", "0.0.0.0")
    monkeypatch.setenv("RADAR_ALLOWED_HOSTS", "192.168.1.24")

    with patch(UPGRADE_TARGET), patch(UVICORN_TARGET) as uvicorn_run:
        main.run()

    assert uvicorn_run.call_args.kwargs["host"] == "0.0.0.0"
    app = uvicorn_run.call_args.args[0]
    assert app.state.settings.allowed_hosts == ("192.168.1.24",)
