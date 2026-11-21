import inspect
from unittest.mock import patch

import pytest

from radar_equipo import main


def test_run_binds_to_loopback_and_configured_port(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RADAR_PORT", "8123")

    with patch("radar_equipo.main.uvicorn.run") as uvicorn_run:
        main.run()

    uvicorn_run.assert_called_once()
    assert uvicorn_run.call_args.kwargs["host"] == "127.0.0.1"
    assert uvicorn_run.call_args.kwargs["port"] == 8123


def test_run_has_no_parameter_to_change_the_host():
    assert not inspect.signature(main.run).parameters


def test_run_builds_the_app_with_the_configured_port(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RADAR_PORT", "8123")

    with (
        patch("radar_equipo.main.uvicorn.run"),
        patch("radar_equipo.main.create_app") as create_app,
    ):
        main.run()

    create_app.assert_called_once_with(port=8123)
