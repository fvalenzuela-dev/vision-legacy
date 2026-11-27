"""``action_error_text``: the Spanish text of a finish or dismiss that did not complete."""

import pytest

from radar_equipo.jira.connection import action_error_text
from radar_equipo.jira.incidents import (
    ActionStep,
    IncidentErrorKind,
    TicketActionErrorKind,
    TicketActionOutcome,
)
from radar_equipo.jira.ticket_actions import TicketAction
from radar_equipo.web import ui_messages

FINISH = TicketAction.FINISH
DISMISS = TicketAction.DISMISS
KIND = TicketActionErrorKind
STEP = ActionStep
NOTHING_WRITTEN = " No se hizo ningún cambio en Jira."
COMMENT_ADDED_MARK = "El comentario se agregó"
AUTH = "Revise `JIRA_EMAIL`/`JIRA_API_TOKEN`."
TRANSITION_FORBIDDEN = "El usuario de Jira no tiene permiso para cambiar el estado de este ticket."
NOT_FOUND = "El ticket no existe o el usuario de Jira no puede verlo."
REJECTED_UNKNOWN = "Jira rechazó el cambio sin dar detalles."
DETAILS = "Transition is not valid"
TRANSITION_UNKNOWN = "Jira no respondió al cambiar el estado; revise el ticket antes de reintentar."
VIEW_UNAVAILABLE = "Jira no respondió."
ASSIGN_FORBIDDEN = "El usuario de Jira no tiene permiso para asignarse este ticket."
ASSIGN_UNKNOWN = (
    "Jira no respondió al asignar el ticket; su estado no cambió. "
    "Revise el ticket antes de reintentar."
)
ASSIGNED_SUFFIX = " El ticket quedó asignado a la cuenta del token."
TOKEN = "secret-token-xyz"
OBSERVATION = "texto privado de la observación"


def outcome(
    kind: TicketActionErrorKind,
    step: ActionStep | None = None,
    **extra: object,
) -> TicketActionOutcome:
    return TicketActionOutcome(
        error_kind=kind,
        failed_step=step,
        **extra,  # type: ignore[arg-type]
    )


@pytest.mark.parametrize(
    ("result", "action", "text"),
    [
        pytest.param(
            outcome(KIND.NOT_CONFIGURED),
            FINISH,
            "Finalizar y desestimar tickets no está disponible con esta configuración.",
            id="not-configured",
        ),
        pytest.param(
            outcome(KIND.NOT_IN_VIEW),
            FINISH,
            "El ticket ya no está disponible en esta vista.",
            id="not-in-view",
        ),
        pytest.param(
            outcome(KIND.NOT_ALLOWED),
            FINISH,
            "El ticket ya no está en «En Deploy»; no se puede finalizar.",
            id="not-allowed-finish",
        ),
        pytest.param(
            outcome(KIND.NOT_ALLOWED),
            DISMISS,
            "El ticket ya está cerrado; no se puede desestimar.",
            id="not-allowed-dismiss",
        ),
        pytest.param(
            outcome(KIND.TRANSITION_UNAVAILABLE, STEP.TRANSITIONS),
            FINISH,
            "Jira no ofrece pasar este ticket a «Finalizado»." + NOTHING_WRITTEN,
            id="transition-unavailable-finish",
        ),
        pytest.param(
            outcome(KIND.TRANSITION_UNAVAILABLE, STEP.TRANSITIONS),
            DISMISS,
            "Jira no ofrece pasar este ticket a «Desestimado»." + NOTHING_WRITTEN,
            id="transition-unavailable-dismiss",
        ),
        pytest.param(
            outcome(KIND.NEEDS_FIELDS, STEP.TRANSITIONS, required_fields=("Resolución", "Nota")),
            FINISH,
            "Jira pide completar campos para pasar este ticket a «Finalizado» (Resolución, Nota), "
            "y la aplicación no puede enviarlos." + NOTHING_WRITTEN,
            id="needs-fields",
        ),
        pytest.param(
            outcome(KIND.AUTH, STEP.TRANSITIONS),
            FINISH,
            AUTH + NOTHING_WRITTEN,
            id="auth-transitions",
        ),
        pytest.param(
            outcome(KIND.FORBIDDEN, STEP.TRANSITIONS),
            FINISH,
            TRANSITION_FORBIDDEN + NOTHING_WRITTEN,
            id="forbidden-transitions",
        ),
        pytest.param(
            outcome(KIND.NOT_FOUND, STEP.TRANSITIONS),
            FINISH,
            NOT_FOUND + NOTHING_WRITTEN,
            id="not-found-transitions",
        ),
        pytest.param(
            outcome(KIND.UNAVAILABLE, STEP.TRANSITIONS),
            FINISH,
            "Jira no está disponible." + NOTHING_WRITTEN,
            id="unavailable-transitions",
        ),
        pytest.param(
            outcome(KIND.AUTH, STEP.TRANSITION),
            FINISH,
            AUTH + NOTHING_WRITTEN,
            id="auth-transition",
        ),
        pytest.param(
            outcome(KIND.FORBIDDEN, STEP.TRANSITION),
            FINISH,
            TRANSITION_FORBIDDEN + NOTHING_WRITTEN,
            id="forbidden-transition",
        ),
        pytest.param(
            outcome(KIND.REJECTED, STEP.TRANSITION),
            FINISH,
            REJECTED_UNKNOWN + NOTHING_WRITTEN,
            id="rejected-transition-without-details",
        ),
        pytest.param(
            outcome(KIND.UNAVAILABLE, STEP.TRANSITION),
            FINISH,
            TRANSITION_UNKNOWN,
            id="unavailable-transition",
        ),
    ],
)
def test_each_kind_and_step_has_its_spanish_text(
    result: TicketActionOutcome, action: TicketAction, text: str
):
    assert action_error_text(result, action) == text


@pytest.mark.parametrize(
    ("result", "text"),
    [
        pytest.param(
            outcome(KIND.FORBIDDEN, STEP.ASSIGN),
            ASSIGN_FORBIDDEN + NOTHING_WRITTEN,
            id="forbidden-assign",
        ),
        pytest.param(
            outcome(KIND.REJECTED, STEP.ASSIGN),
            REJECTED_UNKNOWN + NOTHING_WRITTEN,
            id="rejected-assign-without-details",
        ),
        pytest.param(
            outcome(KIND.REJECTED, STEP.ASSIGN, error_message=DETAILS),
            f"Jira rechazó el cambio: {DETAILS}" + NOTHING_WRITTEN,
            id="rejected-assign-with-details",
        ),
        pytest.param(outcome(KIND.AUTH, STEP.ASSIGN), AUTH + NOTHING_WRITTEN, id="auth-assign"),
        pytest.param(
            outcome(KIND.NOT_FOUND, STEP.ASSIGN), NOT_FOUND + NOTHING_WRITTEN, id="not-found-assign"
        ),
        pytest.param(
            outcome(KIND.UNAVAILABLE, STEP.ASSIGN), ASSIGN_UNKNOWN, id="unavailable-assign"
        ),
        pytest.param(
            outcome(KIND.FORBIDDEN, STEP.TRANSITION, assigned=True),
            TRANSITION_FORBIDDEN + ASSIGNED_SUFFIX,
            id="forbidden-transition-after-assign",
        ),
        pytest.param(
            outcome(KIND.UNAVAILABLE, STEP.TRANSITION, assigned=True),
            TRANSITION_UNKNOWN + ASSIGNED_SUFFIX,
            id="unavailable-transition-after-assign",
        ),
        pytest.param(
            outcome(KIND.REJECTED, STEP.TRANSITION, error_message=DETAILS, assigned=True),
            f"Jira rechazó el cambio: {DETAILS}" + ASSIGNED_SUFFIX,
            id="rejected-transition-after-assign",
        ),
        pytest.param(
            outcome(KIND.REJECTED, STEP.TRANSITION, assigned=False),
            REJECTED_UNKNOWN + NOTHING_WRITTEN,
            id="rejected-transition-without-assign",
        ),
    ],
)
def test_the_texts_of_the_assignment_say_what_was_written(result: TicketActionOutcome, text: str):
    assert action_error_text(result, DISMISS) == text


def test_an_assigned_ticket_never_gets_the_nothing_written_note():
    texts = [
        action_error_text(outcome(kind, STEP.TRANSITION, assigned=True), DISMISS) for kind in KIND
    ]

    assert all(NOTHING_WRITTEN not in text for text in texts)


def test_no_assignment_text_carries_the_token_or_the_observation():
    texts = [
        action_error_text(outcome(kind, step, assigned=assigned), DISMISS)
        for kind in KIND
        for step in (*STEP, None)
        for assigned in (True, False)
    ]

    assert all(TOKEN not in text and OBSERVATION not in text for text in texts)


def test_a_rejected_transition_quotes_jira_and_says_nothing_was_written():
    result = outcome(KIND.REJECTED, STEP.TRANSITION, error_message=DETAILS)

    assert (
        action_error_text(result, DISMISS) == f"Jira rechazó el cambio: {DETAILS}" + NOTHING_WRITTEN
    )


def test_no_failure_text_mentions_a_comment_that_stayed():
    texts = [
        action_error_text(outcome(kind, step, error_message=DETAILS), action)
        for kind in KIND
        for step in (*STEP, None)
        for action in (FINISH, DISMISS)
    ]

    assert all(COMMENT_ADDED_MARK not in text for text in texts)


def test_the_failed_steps_are_reading_assigning_and_transitioning():
    assert [step.value for step in STEP] == ["transitions", "assign", "transition"]


def test_the_comment_texts_of_the_old_two_step_flow_are_gone_from_the_messages():
    names = [name for name in dir(ui_messages) if name.startswith("ACTION_COMMENT_")]

    assert names == []


def test_a_view_error_uses_the_text_of_the_view_failure():
    result = outcome(
        KIND.VIEW_ERROR, view_error_kind=IncidentErrorKind.UNAVAILABLE, view_error_message=None
    )

    assert action_error_text(result, FINISH) == VIEW_UNAVAILABLE


def test_an_outcome_without_error_falls_back_to_the_unavailable_text():
    assert action_error_text(TicketActionOutcome(), FINISH) == "Jira no está disponible."


def test_a_view_error_without_the_view_failure_kind_falls_back_to_the_unavailable_text():
    result = outcome(KIND.VIEW_ERROR)

    assert action_error_text(result, FINISH) == "Jira no está disponible."
