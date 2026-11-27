import pytest

from radar_equipo import messages
from radar_equipo.jira import comment_text, ticket_actions
from radar_equipo.jira.client import JiraRequiredField, JiraTransition

FINISH = ticket_actions.TicketAction.FINISH
DISMISS = ticket_actions.TicketAction.DISMISS


def transition(transition_id: str, to_name: str, *required: str) -> JiraTransition:
    return JiraTransition(
        transition_id=transition_id,
        to_name=to_name,
        to_category="indeterminate",
        required_fields=tuple(JiraRequiredField(key=name, name=name) for name in required),
    )


def test_the_finish_action_has_a_fixed_value():
    assert ticket_actions.TicketAction.FINISH.value == "finish"


def test_the_dismiss_action_has_a_fixed_value():
    assert ticket_actions.TicketAction.DISMISS.value == "dismiss"


def test_there_are_only_two_actions():
    assert {action.value for action in ticket_actions.TicketAction} == {"finish", "dismiss"}


def test_finishing_targets_the_finalizado_status():
    assert ticket_actions.TARGET_STATUS_NAMES[FINISH] == "Finalizado"


def test_dismissing_targets_the_desestimado_status():
    assert ticket_actions.TARGET_STATUS_NAMES[DISMISS] == "Desestimado"


def test_only_the_two_actions_have_a_target():
    assert set(ticket_actions.TARGET_STATUS_NAMES) == {FINISH, DISMISS}


def test_the_origin_status_is_en_deploy_in_lowercase():
    assert ticket_actions.EN_DEPLOY_STATUS_NAME == "en deploy"


def test_the_finishable_statuses_are_only_en_deploy():
    assert ticket_actions.FINISHABLE_STATUS_NAMES == frozenset({"en deploy"})


@pytest.mark.parametrize("status", ["En Deploy", " en deploy ", "EN DEPLOY", "\ten Deploy\n"])
def test_a_ticket_in_en_deploy_can_be_finished_whatever_its_case_and_spaces(status: str):
    assert ticket_actions.can_finish(status) is True


@pytest.mark.parametrize("status", ["Deploy", "En Deploy QA", "En QA", "Finalizado", ""])
def test_any_other_status_cannot_be_finished(status: str):
    assert ticket_actions.can_finish(status) is False


@pytest.mark.parametrize("category", ["new", "indeterminate", ""])
def test_a_ticket_whose_category_is_not_done_can_be_dismissed(category: str):
    assert ticket_actions.can_dismiss(category) is True


def test_a_done_ticket_cannot_be_dismissed():
    assert ticket_actions.can_dismiss("done") is False


def test_a_ticket_already_in_desestimado_with_a_done_category_cannot_be_dismissed_again():
    assert ticket_actions.can_dismiss("done") is False


def test_finish_picks_the_transition_by_its_target_status_ignoring_case_and_spaces():
    transitions = (transition("11", "En curso"), transition("21", " finalizado "))

    found = ticket_actions.find_transition(transitions, FINISH)

    assert found == transitions[1]


def test_dismiss_finds_nothing_when_no_transition_targets_desestimado():
    transitions = (transition("11", "En curso"), transition("21", " finalizado "))

    assert ticket_actions.find_transition(transitions, DISMISS) is None


def test_with_two_transitions_to_the_same_target_the_first_one_wins():
    transitions = (
        transition("31", "Desestimado"),
        transition("41", "DESESTIMADO"),
    )

    found = ticket_actions.find_transition(transitions, DISMISS)

    assert found is not None
    assert found.transition_id == "31"


def test_without_transitions_nothing_is_found():
    assert ticket_actions.find_transition((), FINISH) is None
    assert ticket_actions.find_transition((), DISMISS) is None


def test_the_target_is_matched_exactly_and_never_as_a_substring():
    transitions = (transition("11", "Finalizado QA"), transition("12", "No finalizado"))

    assert ticket_actions.find_transition(transitions, FINISH) is None


def test_a_transition_with_required_fields_is_still_returned_for_the_caller_to_judge():
    transitions = (transition("21", "Finalizado", "resolution"),)

    found = ticket_actions.find_transition(transitions, FINISH)

    assert found is not None
    assert found.required_fields == (JiraRequiredField(key="resolution", name="resolution"),)


@pytest.mark.parametrize("cleaned", ["", "   "])
def test_dismissing_without_an_observation_is_rejected_as_empty(cleaned: str):
    with pytest.raises(comment_text.InvalidCommentError) as error:
        ticket_actions.require_observation(DISMISS, cleaned)

    assert error.value.reason == comment_text.CommentProblem.EMPTY


def test_the_empty_problem_has_a_fixed_value_and_its_own_message():
    error = comment_text.InvalidCommentError(comment_text.CommentProblem.EMPTY)

    assert comment_text.CommentProblem.EMPTY.value == "empty"
    assert str(error) == messages.COMMENT_EMPTY_MESSAGE


def test_dismissing_with_an_observation_returns_it():
    assert ticket_actions.require_observation(DISMISS, "x") == "x"


def test_finishing_without_an_observation_returns_the_empty_text():
    assert ticket_actions.require_observation(FINISH, "") == ""


def test_finishing_with_an_observation_returns_it():
    assert ticket_actions.require_observation(FINISH, "done") == "done"


def required(*pairs: tuple[str, str]) -> tuple[JiraRequiredField, ...]:
    return tuple(JiraRequiredField(key=key, name=name) for key, name in pairs)


SUMMARY_FIELD = ("summary", "Resumen")
RESOLUTION_FIELD = ("resolution", "Resolución")


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(None, id="none"),
        pytest.param("", id="empty-text"),
        pytest.param("   ", id="blank-text"),
        pytest.param([], id="empty-list"),
        pytest.param({}, id="empty-object"),
    ],
)
def test_an_empty_value_is_empty(value):
    assert ticket_actions.is_empty_field_value(value) is True


@pytest.mark.parametrize(
    "value",
    [
        pytest.param("Algo", id="text"),
        pytest.param({"id": "10000"}, id="object"),
        pytest.param(["v1"], id="list"),
        pytest.param(0, id="zero"),
        pytest.param(False, id="false"),
    ],
)
def test_a_filled_value_is_not_empty(value):
    assert ticket_actions.is_empty_field_value(value) is False


def test_only_the_empty_required_fields_are_missing():
    fields = required(SUMMARY_FIELD, RESOLUTION_FIELD)

    missing = ticket_actions.missing_required_fields(
        fields, {"summary": "Algo", "resolution": None}
    )

    assert missing == ("Resolución",)


def test_nothing_is_missing_when_every_required_field_is_filled():
    fields = required(SUMMARY_FIELD, RESOLUTION_FIELD)

    missing = ticket_actions.missing_required_fields(
        fields, {"summary": "Algo", "resolution": {"id": "10000"}}
    )

    assert missing == ()


def test_a_required_field_absent_from_the_values_is_missing():
    missing = ticket_actions.missing_required_fields(required(SUMMARY_FIELD), {})

    assert missing == ("Resumen",)


def test_the_missing_fields_keep_the_order_of_jira():
    fields = required(RESOLUTION_FIELD, SUMMARY_FIELD, ("labels", "Etiquetas"))

    missing = ticket_actions.missing_required_fields(
        fields, {"summary": "", "resolution": None, "labels": []}
    )

    assert missing == ("Resolución", "Resumen", "Etiquetas")


def test_a_required_field_with_an_unreadable_key_is_always_missing():
    fields = required(("a b", "Raro"))

    missing = ticket_actions.missing_required_fields(fields, {"a b": "Algo"})

    assert missing == ("Raro",)


def test_unreadable_keys_are_left_out_of_the_readable_ones_keeping_the_order():
    fields = required(("summary", "Resumen"), ("a b", "Raro"), ("resolution", "Resolución"))

    assert ticket_actions.readable_field_keys(fields) == ("summary", "resolution")


def test_no_required_fields_have_no_readable_keys():
    assert ticket_actions.readable_field_keys(()) == ()
