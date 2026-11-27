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

FINISH = TicketAction.FINISH
DISMISS = TicketAction.DISMISS
KIND = TicketActionErrorKind
STEP = ActionStep
NOTHING_WRITTEN = " No se hizo ningún cambio en Jira."
COMMENT_ADDED = "El comentario se agregó, pero el estado del ticket no cambió. "
COMMENT_ADDED_UNKNOWN = "El comentario se agregó. "
AUTH = "Revise `JIRA_EMAIL`/`JIRA_API_TOKEN`."
COMMENT_FORBIDDEN = "El usuario de Jira no tiene permiso para comentar en este ticket."
TRANSITION_FORBIDDEN = "El usuario de Jira no tiene permiso para cambiar el estado de este ticket."
NOT_FOUND = "El ticket no existe o el usuario de Jira no puede verlo."
REJECTED_UNKNOWN = "Jira rechazó el cambio sin dar detalles."
DETAILS = "Transition is not valid"
COMMENT_UNKNOWN = (
    "Jira no respondió al agregar el comentario; revise el ticket antes de reintentar."
)
TRANSITION_UNKNOWN = "Jira no respondió al cambiar el estado; revise el ticket antes de reintentar."
VIEW_UNAVAILABLE = "Jira no respondió."


def outcome(
    kind: TicketActionErrorKind,
    step: ActionStep | None = None,
    comment_added: bool = False,
    **extra: object,
) -> TicketActionOutcome:
    return TicketActionOutcome(
        error_kind=kind,
        failed_step=step,
        comment_added=comment_added,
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
            outcome(KIND.AUTH, STEP.COMMENT),
            FINISH,
            AUTH + NOTHING_WRITTEN,
            id="auth-comment",
        ),
        pytest.param(
            outcome(KIND.FORBIDDEN, STEP.COMMENT),
            FINISH,
            COMMENT_FORBIDDEN + NOTHING_WRITTEN,
            id="forbidden-comment",
        ),
        pytest.param(
            outcome(KIND.NOT_FOUND, STEP.COMMENT),
            DISMISS,
            NOT_FOUND + NOTHING_WRITTEN,
            id="not-found-comment",
        ),
        pytest.param(
            outcome(KIND.REJECTED, STEP.COMMENT, error_message=DETAILS),
            DISMISS,
            f"Jira rechazó el cambio: {DETAILS}" + NOTHING_WRITTEN,
            id="rejected-comment",
        ),
        pytest.param(
            outcome(KIND.UNAVAILABLE, STEP.COMMENT),
            FINISH,
            COMMENT_UNKNOWN,
            id="unavailable-comment",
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
        pytest.param(
            outcome(KIND.REJECTED, STEP.TRANSITION, comment_added=True, error_message=DETAILS),
            DISMISS,
            COMMENT_ADDED + f"Jira rechazó el cambio: {DETAILS}",
            id="rejected-transition-after-comment",
        ),
        pytest.param(
            outcome(KIND.UNAVAILABLE, STEP.TRANSITION, comment_added=True),
            FINISH,
            COMMENT_ADDED_UNKNOWN + TRANSITION_UNKNOWN,
            id="unavailable-transition-after-comment",
        ),
        pytest.param(
            outcome(KIND.FORBIDDEN, STEP.TRANSITION, comment_added=True),
            FINISH,
            COMMENT_ADDED + TRANSITION_FORBIDDEN,
            id="forbidden-transition-after-comment",
        ),
        pytest.param(
            outcome(KIND.NOT_FOUND, STEP.TRANSITION, comment_added=True),
            FINISH,
            COMMENT_ADDED + NOT_FOUND,
            id="not-found-transition-after-comment",
        ),
        pytest.param(
            outcome(KIND.AUTH, STEP.TRANSITION, comment_added=True),
            FINISH,
            COMMENT_ADDED + AUTH,
            id="auth-transition-after-comment",
        ),
    ],
)
def test_each_kind_and_step_has_its_spanish_text(
    result: TicketActionOutcome, action: TicketAction, text: str
):
    assert action_error_text(result, action) == text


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
