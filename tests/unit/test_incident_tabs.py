"""Tests for ``incidents.incident_tabs``: tabs of the incidents screen computed from a view."""

import re

import pytest

from radar_equipo.jira import incidents
from radar_equipo.jira.incidents import (
    IncidentsStatus,
    IncidentsView,
    IncidentTicket,
    OutsideAssignee,
    PersonIncidents,
)

SAFE_KEY = re.compile(r"[a-z0-9-]+")
ANA_ID = 7
BRUNO_ID = 12


def make_ticket(issue_key: str) -> IncidentTicket:
    return IncidentTicket(
        issue_key=issue_key,
        summary=f"Summary {issue_key}",
        status="Open",
        assignee_account_id=None,
        assignee_name=None,
        priority=None,
        created=None,
        updated=None,
        resolved=None,
        url=f"https://jira.example/browse/{issue_key}",
    )


def make_person(
    person_id: int, name: str, tickets: list[IncidentTicket], active: bool = True
) -> PersonIncidents:
    return PersonIncidents(person_id=person_id, name=name, active=active, tickets=tickets)


def make_view(
    people: list[PersonIncidents] | None = None,
    unassigned: list[IncidentTicket] | None = None,
    outside: list[OutsideAssignee] | None = None,
    status: IncidentsStatus = IncidentsStatus.OK,
) -> IncidentsView:
    return IncidentsView(
        status=status,
        people=people or [],
        unassigned=unassigned or [],
        outside=outside or [],
    )


def full_view() -> IncidentsView:
    return make_view(
        people=[
            make_person(ANA_ID, "Ana Gómez", [make_ticket("OPS-1"), make_ticket("OPS-2")]),
            make_person(BRUNO_ID, "Bruno", []),
        ],
        unassigned=[make_ticket("OPS-3")],
        outside=[
            OutsideAssignee(name="Yan", tickets=[make_ticket("OPS-4"), make_ticket("OPS-5")]),
            OutsideAssignee(name="Zoe", tickets=[make_ticket("OPS-6")]),
        ],
    )


def tab_keys(view: IncidentsView) -> list[str]:
    return [tab.key for tab in incidents.incident_tabs(view)]


def test_tabs_follow_people_then_unassigned_then_outside_with_counts():
    tabs = incidents.incident_tabs(full_view())

    assert [tab.key for tab in tabs] == [
        f"person-{ANA_ID}",
        f"person-{BRUNO_ID}",
        "unassigned",
        "outside",
    ]
    assert [tab.count for tab in tabs] == [2, 0, 1, 3]


def test_people_order_is_kept_as_it_comes():
    view = make_view(people=[make_person(2, "Zed", []), make_person(1, "Abe", [])])

    assert tab_keys(view) == ["person-2", "person-1", "unassigned"]


def test_no_outside_tab_without_outside_tickets_but_unassigned_stays():
    view = make_view(people=[make_person(ANA_ID, "Ana", [])])

    tabs = incidents.incident_tabs(view)

    assert [tab.key for tab in tabs] == [f"person-{ANA_ID}", "unassigned"]
    assert tabs[-1].count == 0


def test_without_people_first_tab_is_unassigned():
    assert tab_keys(make_view()) == ["unassigned"]


def test_person_tab_carries_kind_name_and_tickets():
    view = full_view()

    person_tab = incidents.incident_tabs(view)[0]

    assert person_tab.kind is incidents.IncidentTabKind.PERSON
    assert person_tab.name == "Ana Gómez"
    assert person_tab.tickets == view.people[0].tickets
    assert person_tab.groups == []


def test_unassigned_and_outside_tabs_have_empty_name():
    view = full_view()

    tabs = incidents.incident_tabs(view)

    unassigned_tab, outside_tab = tabs[-2], tabs[-1]
    assert unassigned_tab.kind is incidents.IncidentTabKind.UNASSIGNED
    assert unassigned_tab.name == ""
    assert unassigned_tab.tickets == view.unassigned
    assert outside_tab.kind is incidents.IncidentTabKind.OUTSIDE
    assert outside_tab.name == ""


def test_outside_tab_carries_groups_in_order_and_no_tickets():
    view = full_view()

    outside_tab = incidents.incident_tabs(view)[-1]

    assert outside_tab.groups == view.outside
    assert [group.name for group in outside_tab.groups] == ["Yan", "Zoe"]
    assert outside_tab.tickets == []


@pytest.mark.parametrize("status", [IncidentsStatus.NOT_CONFIGURED, IncidentsStatus.ERROR])
def test_not_ok_views_have_no_tabs(status):
    view = make_view(unassigned=[make_ticket("OPS-1")], status=status)

    assert incidents.incident_tabs(view) == []


def test_keys_are_safe_even_with_hostile_names():
    view = make_view(
        people=[make_person(ANA_ID, 'A "b" <script>alert(1)</script>', [])],
        outside=[OutsideAssignee(name="<script>", tickets=[make_ticket("OPS-1")])],
    )

    keys = tab_keys(view)

    assert keys
    assert all(SAFE_KEY.fullmatch(key) for key in keys)


def test_tabs_do_not_change_totals():
    view = full_view()
    total_before = incidents.ticket_total(view)
    tickets_before = incidents.all_tickets(view)

    tabs = incidents.incident_tabs(view)

    assert incidents.ticket_total(view) == total_before
    assert incidents.all_tickets(view) == tickets_before
    assert sum(tab.count for tab in tabs) == total_before


def test_inactive_person_with_tickets_has_no_tab_and_goes_to_outside_as_a_group():
    old_tickets = [make_ticket("OPS-1"), make_ticket("OPS-2")]
    view = make_view(
        people=[
            make_person(ANA_ID, "Ana", []),
            make_person(BRUNO_ID, "Beto Vega", old_tickets, False),
        ]
    )

    tabs = incidents.incident_tabs(view)

    assert [tab.key for tab in tabs] == [f"person-{ANA_ID}", "unassigned", "outside"]
    outside_tab = tabs[-1]
    assert outside_tab.kind is incidents.IncidentTabKind.OUTSIDE
    assert outside_tab.count == len(old_tickets)
    assert outside_tab.tickets == []
    assert outside_tab.groups == [OutsideAssignee(name="Beto Vega", tickets=old_tickets)]


def test_inactive_group_is_sorted_with_outside_groups_and_counts_are_added():
    view = make_view(
        people=[make_person(BRUNO_ID, "Mario", [make_ticket("OPS-1")], False)],
        outside=[
            OutsideAssignee(name="Ana", tickets=[make_ticket("OPS-2")]),
            OutsideAssignee(name="Zoe", tickets=[make_ticket("OPS-3"), make_ticket("OPS-4")]),
        ],
    )

    outside_tab = incidents.incident_tabs(view)[-1]

    assert [group.name for group in outside_tab.groups] == ["Ana", "Mario", "Zoe"]
    assert outside_tab.count == 4


def test_inactive_person_without_tickets_has_no_tab_and_no_outside_tab():
    view = make_view(people=[make_person(BRUNO_ID, "Beto", [], False)])

    assert tab_keys(view) == ["unassigned"]


def test_inactive_tickets_stay_in_the_view_and_the_tab_total():
    view = make_view(
        people=[make_person(BRUNO_ID, "Beto", [make_ticket("OPS-1")], False)],
        unassigned=[make_ticket("OPS-2")],
    )

    tabs = incidents.incident_tabs(view)

    assert len(view.people) == 1
    assert sum(tab.count for tab in tabs) == incidents.ticket_total(view)


def test_outside_groups_are_sorted_ignoring_case():
    view = make_view(
        outside=[
            OutsideAssignee(name="Zoe", tickets=[make_ticket("OPS-1")]),
            OutsideAssignee(name="alberto", tickets=[make_ticket("OPS-2")]),
            OutsideAssignee(name="Ana", tickets=[make_ticket("OPS-3")]),
        ]
    )

    outside_tab = incidents.incident_tabs(view)[-1]

    assert [group.name for group in outside_tab.groups] == ["alberto", "Ana", "Zoe"]


def test_ticket_actions_are_off_by_default():
    ticket = make_ticket("OPS-1")

    assert ticket.can_finish is False
    assert ticket.can_dismiss is False
