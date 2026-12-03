"""``comment_error_text``: the Spanish text of a comment that was not saved."""

import pytest

from radar_equipo.jira import connection
from radar_equipo.jira.incidents import IncidentErrorKind
from radar_equipo.jira.ticket_comments import CommentErrorKind, CommentOutcome

KIND = CommentErrorKind
NOT_SAVED = " No se guardó el comentario."
AUTH = "Revise `JIRA_EMAIL`/`JIRA_API_TOKEN`."
FORBIDDEN = "El usuario de Jira no tiene permiso para comentar este ticket."
NOT_FOUND = "El ticket no existe o el usuario de Jira no puede verlo."
REJECTED_UNKNOWN = "Jira rechazó el cambio sin dar detalles."
DETAILS = "Comment is too long"
UNKNOWN = (
    "Jira no respondió al guardar el comentario; puede haberse guardado. "
    "Revise el ticket antes de reintentar."
)
NOT_IN_VIEW = "El ticket ya no está disponible en esta vista."
NOT_AVAILABLE = "Los comentarios de tickets no están disponibles con esta configuración."
VIEW_UNAVAILABLE = "Jira no respondió."
SECRET_DETAILS = "secret-token-xyz"


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        (KIND.FORBIDDEN, FORBIDDEN + NOT_SAVED),
        (KIND.NOT_FOUND, NOT_FOUND + NOT_SAVED),
        (KIND.AUTH, AUTH + NOT_SAVED),
        (KIND.REJECTED, REJECTED_UNKNOWN + NOT_SAVED),
        (KIND.UNAVAILABLE, UNKNOWN),
        (KIND.NOT_IN_VIEW, NOT_IN_VIEW),
        (KIND.NOT_CONFIGURED, NOT_AVAILABLE),
    ],
)
def test_each_kind_has_its_own_text(kind: CommentErrorKind, expected: str):
    assert connection.comment_error_text(CommentOutcome(error_kind=kind)) == expected


def test_a_rejection_with_details_shows_them_and_says_nothing_was_saved():
    outcome = CommentOutcome(error_kind=KIND.REJECTED, error_message=DETAILS)

    assert connection.comment_error_text(outcome) == f"Jira rechazó el cambio: {DETAILS}{NOT_SAVED}"


def test_a_failed_view_shows_the_text_of_the_view_error():
    outcome = CommentOutcome(
        error_kind=KIND.VIEW_ERROR, view_error_kind=IncidentErrorKind.UNAVAILABLE
    )

    assert connection.comment_error_text(outcome) == VIEW_UNAVAILABLE


def test_a_failed_view_with_an_auth_error_shows_the_auth_text():
    outcome = CommentOutcome(error_kind=KIND.VIEW_ERROR, view_error_kind=IncidentErrorKind.AUTH)

    assert connection.comment_error_text(outcome) == AUTH


def test_a_failed_view_without_its_kind_falls_back_to_unavailable():
    outcome = CommentOutcome(error_kind=KIND.VIEW_ERROR)

    assert connection.comment_error_text(outcome) == VIEW_UNAVAILABLE


@pytest.mark.parametrize("kind", [KIND.FORBIDDEN, KIND.AUTH, KIND.NOT_FOUND, KIND.UNAVAILABLE])
def test_details_of_jira_are_only_shown_for_a_rejection(kind: CommentErrorKind):
    outcome = CommentOutcome(error_kind=kind, error_message=SECRET_DETAILS)

    assert SECRET_DETAILS not in connection.comment_error_text(outcome)


def test_a_successful_outcome_has_the_unknown_result_text():
    assert connection.comment_error_text(CommentOutcome()) == UNKNOWN
