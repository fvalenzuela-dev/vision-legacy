import pytest

from radar_equipo.jira.connection import priority_error_text
from radar_equipo.jira.incidents import IncidentErrorKind, PriorityErrorKind, PriorityOutcome

NOT_AVAILABLE = "Marcar tickets priorizados no está disponible con esta configuración."
NOT_IN_VIEW = "El ticket no está en esta vista."
AUTH = "Revise `JIRA_EMAIL`/`JIRA_API_TOKEN`."
FORBIDDEN = "El usuario de Jira no tiene permiso para editar este ticket."
NOT_FOUND = "El ticket no existe o el usuario de Jira no puede verlo."
UNAVAILABLE = "Jira no está disponible; el cambio no se guardó."
REJECTED_UNKNOWN = "Jira rechazó el cambio sin dar detalles."
DETAILS = "Field 'labels' cannot be set"
VIEW_UNAVAILABLE = "Jira no respondió."


@pytest.mark.parametrize(
    ("kind", "text"),
    [
        (PriorityErrorKind.NOT_CONFIGURED, NOT_AVAILABLE),
        (PriorityErrorKind.NOT_IN_VIEW, NOT_IN_VIEW),
        (PriorityErrorKind.AUTH, AUTH),
        (PriorityErrorKind.FORBIDDEN, FORBIDDEN),
        (PriorityErrorKind.NOT_FOUND, NOT_FOUND),
        (PriorityErrorKind.UNAVAILABLE, UNAVAILABLE),
        (PriorityErrorKind.REJECTED, REJECTED_UNKNOWN),
    ],
)
def test_each_kind_has_its_spanish_text(kind: PriorityErrorKind, text: str):
    assert priority_error_text(PriorityOutcome(error_kind=kind)) == text


def test_a_rejected_outcome_with_details_quotes_them():
    outcome = PriorityOutcome(error_kind=PriorityErrorKind.REJECTED, error_message=DETAILS)

    assert priority_error_text(outcome) == f"Jira rechazó el cambio: {DETAILS}"


def test_a_view_error_uses_the_text_of_the_view_failure():
    outcome = PriorityOutcome(
        error_kind=PriorityErrorKind.VIEW_ERROR, view_error_kind=IncidentErrorKind.UNAVAILABLE
    )

    assert priority_error_text(outcome) == VIEW_UNAVAILABLE


def test_a_view_error_without_its_kind_falls_back_to_unavailable():
    outcome = PriorityOutcome(error_kind=PriorityErrorKind.VIEW_ERROR)

    assert priority_error_text(outcome) == UNAVAILABLE


def test_an_outcome_without_error_falls_back_to_unavailable():
    assert priority_error_text(PriorityOutcome()) == UNAVAILABLE
