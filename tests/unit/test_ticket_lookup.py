"""``incidents.find_in_view`` and ``incidents.ticket_accepts``: the shared lookup and action rule."""

import pytest

from radar_equipo.jira import incidents
from radar_equipo.jira.incidents import (
    IncidentsStatus,
    IncidentsView,
    IncidentTicket,
    OutsideAssignee,
    PersonIncidents,
)
from radar_equipo.jira.ticket_actions import TicketAction

PERSON_ID = 3


def make_ticket(
    issue_key: str, can_finish: bool = False, can_dismiss: bool = False
) -> IncidentTicket:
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
        can_finish=can_finish,
        can_dismiss=can_dismiss,
    )


def make_view() -> IncidentsView:
    return IncidentsView(
        status=IncidentsStatus.OK,
        unassigned=[make_ticket("OPS-1")],
        people=[
            PersonIncidents(
                person_id=PERSON_ID, name="Ana", active=True, tickets=[make_ticket("OPS-2")]
            )
        ],
        outside=[OutsideAssignee(name="Out", tickets=[make_ticket("OPS-3")])],
    )


@pytest.mark.parametrize("issue_key", ["OPS-1", "OPS-2", "OPS-3"])
def test_find_in_view_returns_the_ticket_of_any_section(issue_key: str):
    ticket = incidents.find_in_view(make_view(), issue_key)

    assert ticket is not None
    assert ticket.issue_key == issue_key


def test_find_in_view_returns_none_for_a_key_that_is_not_shown():
    assert incidents.find_in_view(make_view(), "OPS-99") is None


@pytest.mark.parametrize(
    ("can_finish", "can_dismiss", "action", "expected"),
    [
        (True, False, TicketAction.FINISH, True),
        (False, True, TicketAction.FINISH, False),
        (False, True, TicketAction.DISMISS, True),
        (True, False, TicketAction.DISMISS, False),
        (False, False, TicketAction.FINISH, False),
        (False, False, TicketAction.DISMISS, False),
    ],
)
def test_ticket_accepts_reads_the_flag_of_the_action(
    can_finish: bool, can_dismiss: bool, action: TicketAction, expected: bool
):
    ticket = make_ticket("OPS-1", can_finish, can_dismiss)

    assert incidents.ticket_accepts(ticket, action) is expected
