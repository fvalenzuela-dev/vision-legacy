"""Tests for ``incidents.link_state``: the state of a linked issue computed by the domain."""

import pytest

import radar_equipo.jira.incidents as incidents
from radar_equipo.jira.client import LinkedIssue

REJECTED_NAME = "Rechazado"


def make_link(status: str, done: bool) -> LinkedIssue:
    return LinkedIssue(
        relation="blocks", issue_key="OPS-10", summary="Summary", status=status, done=done
    )


@pytest.mark.parametrize(
    ("status", "done", "expected"),
    [
        ("Rechazado", True, "rejected"),
        ("rechazado", False, "rejected"),
        ("  RECHAZADO  ", False, "rejected"),
        ("Finalizado", True, "done"),
        ("", True, "done"),
        ("En curso", False, "other"),
        ("", False, "other"),
        ("Rechazada", True, "done"),
        ("No rechazado", False, "other"),
    ],
)
def test_link_state_follows_the_status_name_first_and_the_category_second(
    status: str, done: bool, expected: str
):
    state = incidents.link_state(make_link(status, done))

    assert state == incidents.LinkState(expected)


def test_rejected_status_names_is_a_closed_normalized_frozenset():
    names = incidents.REJECTED_STATUS_NAMES

    assert isinstance(names, frozenset)
    assert REJECTED_NAME.casefold() in names
    assert all(name == name.strip().casefold() for name in names)


def test_link_state_values_are_done_rejected_and_other():
    values = {state.value for state in incidents.LinkState}

    assert values == {"done", "rejected", "other"}
