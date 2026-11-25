"""Tests for ``routes_incidents.selected_tab_key``: the tab to mark among the ones of a response."""

import pytest

from radar_equipo.web import routes_incidents

ITEMS = [
    ("person-3", "Ana (1)", None),
    ("unassigned", "Sin asignar (0)", None),
    ("outside", "Otros (1)", None),
]
FIRST_KEY = "person-3"


@pytest.mark.parametrize("raw_tab", ["unassigned", "person-3", "outside"])
def test_selected_tab_key_returns_the_requested_key_when_it_exists(raw_tab: str):
    key = routes_incidents.selected_tab_key(ITEMS, raw_tab)

    assert key == raw_tab


@pytest.mark.parametrize("raw_tab", ["unknown", "", "person-99", "UNASSIGNED", " unassigned"])
def test_selected_tab_key_falls_back_to_the_first_key(raw_tab: str):
    key = routes_incidents.selected_tab_key(ITEMS, raw_tab)

    assert key == FIRST_KEY


def test_selected_tab_key_without_items_is_none():
    key = routes_incidents.selected_tab_key([], "unassigned")

    assert key is None
