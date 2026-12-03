"""Unit tests of the pure rules of the ticket comments (mentions, results, cache patch)."""

import dataclasses

import pytest

from radar_equipo import messages
from radar_equipo.jira import ticket_comments
from radar_equipo.jira.client import (
    JiraAuthError,
    JiraComment,
    JiraError,
    JiraForbiddenError,
    JiraIssue,
    JiraNotFoundError,
    JiraQueryError,
    JiraUnavailableError,
    LastComment,
)
from radar_equipo.jira.comment_text import CommentMention
from radar_equipo.models import Person

JIRA_DETAILS = "Comment is not valid"


def person(person_id: int, name: str, account_id: str | None, active: bool = True) -> Person:
    return Person(id=person_id, name=name, jira_account_id=account_id, active=active)


PEOPLE = [
    person(1, "Ana", "acc-ana"),
    person(2, "Bea", "acc-bea", active=False),
    person(3, "Cris", None),
    person(4, "Dan", ""),
    person(5, "Eva", "acc-eva"),
]


def comment(comment_id: str = "10", text: str = "hola") -> JiraComment:
    return JiraComment(
        comment_id=comment_id,
        author_account_id="acc-lead",
        author_name="Lead",
        author_is_app=False,
        created="2026-12-02T10:15:00.000+0000",
        text=text,
    )


def issue() -> JiraIssue:
    return JiraIssue(
        issue_key="OPS-1",
        summary="Summary",
        status="Open",
        assignee_account_id="acc-ana",
        assignee_name="Ana",
        priority="High",
        created="2026-11-01T10:00:00.000-0300",
        updated="2026-11-02T10:00:00.000-0300",
        resolved=None,
        labels=("keep",),
        last_comment=LastComment(
            author_account_id="acc-old", author_name="Old", created="2026-11-30T10:00:00.000+0000"
        ),
        comments_incomplete=True,
    )


def test_only_active_people_with_an_account_are_offered_in_catalog_order():
    options = ticket_comments.mention_options(PEOPLE)

    assert options == (
        ticket_comments.MentionOption(person_id=1, name="Ana"),
        ticket_comments.MentionOption(person_id=5, name="Eva"),
    )


def test_no_people_means_no_options():
    assert ticket_comments.mention_options([]) == ()


def test_an_option_never_carries_the_account_id():
    option = ticket_comments.mention_options(PEOPLE)[0]

    assert "acc-ana" not in repr(option)
    assert {field.name for field in dataclasses.fields(option)} == {"person_id", "name"}


def test_person_ids_become_mentions_in_the_order_sent():
    mentions = ticket_comments.resolve_mentions(PEOPLE, ["5", "1"])

    assert mentions == (CommentMention("acc-eva", "Eva"), CommentMention("acc-ana", "Ana"))


def test_a_repeated_id_is_mentioned_once_at_its_first_place():
    mentions = ticket_comments.resolve_mentions(PEOPLE, ["5", "1", "5"])

    assert mentions == (CommentMention("acc-eva", "Eva"), CommentMention("acc-ana", "Ana"))


def test_no_ids_give_no_mentions():
    assert ticket_comments.resolve_mentions(PEOPLE, []) == ()


def test_a_valid_id_after_an_invalid_one_is_not_enough():
    with pytest.raises(ticket_comments.InvalidMentionError):
        ticket_comments.resolve_mentions(PEOPLE, ["1", "99"])


@pytest.mark.parametrize(
    "raw_id",
    ["x", "", "-1", "1.0", " 1", "1 ", "+1", "١", "2", "3", "4", "99", "0"],
)
def test_an_id_that_is_not_an_offered_person_is_rejected(raw_id: str):
    with pytest.raises(ticket_comments.InvalidMentionError) as error:
        ticket_comments.resolve_mentions(PEOPLE, [raw_id])

    assert str(error.value) == messages.INVALID_MENTION_PERSON_MESSAGE


def test_an_id_of_the_maximum_digits_is_accepted_and_one_more_digit_is_rejected():
    longest = int("9" * ticket_comments.MAX_PERSON_ID_DIGITS)
    too_long = int("1" + "0" * ticket_comments.MAX_PERSON_ID_DIGITS)
    people = [person(longest, "Big", "acc-big"), person(too_long, "Huge", "acc-huge")]

    accepted = ticket_comments.resolve_mentions(people, [str(longest)])

    assert accepted == (CommentMention(account_id="acc-big", name="Big"),)
    with pytest.raises(ticket_comments.InvalidMentionError):
        ticket_comments.resolve_mentions(people, [str(too_long)])


@pytest.mark.parametrize("digits", [4301, 5000])
def test_an_id_too_long_to_convert_is_an_invalid_mention_not_a_value_error(digits: int):
    with pytest.raises(ticket_comments.InvalidMentionError) as error:
        ticket_comments.resolve_mentions(PEOPLE, ["1" * digits])

    assert str(error.value) == messages.INVALID_MENTION_PERSON_MESSAGE


def test_the_invalid_mention_error_is_a_value_error():
    assert issubclass(ticket_comments.InvalidMentionError, ValueError)


@pytest.mark.parametrize(
    ("total", "received", "has_more"),
    [(10, 10, False), (11, 10, True), (0, 0, False), (5, 10, False), (25, 10, True)],
)
def test_there_are_more_comments_only_when_the_total_exceeds_the_received(
    total: int, received: int, has_more: bool
):
    result = ticket_comments.TicketComments(
        comments=tuple(comment(str(number)) for number in range(received)), total=total
    )

    assert result.has_more is has_more


def test_a_result_without_data_has_every_field_empty():
    result = ticket_comments.TicketComments()

    assert result.ticket is None
    assert result.comments == ()
    assert result.total == 0
    assert result.error_kind is None
    assert result.error_message is None
    assert result.view_error_kind is None
    assert result.view_error_message is None
    assert result.read_error_kind is None
    assert result.ok is True


def test_a_result_with_an_error_kind_is_not_ok():
    result = ticket_comments.TicketComments(
        error_kind=ticket_comments.CommentsErrorKind.NOT_IN_VIEW
    )

    assert result.ok is False


def test_the_read_error_kinds_have_fixed_values():
    kinds = {kind.name: kind.value for kind in ticket_comments.CommentsErrorKind}

    assert kinds == {
        "NOT_CONFIGURED": "not_configured",
        "NOT_IN_VIEW": "not_in_view",
        "VIEW_ERROR": "view_error",
        "READ_ERROR": "read_error",
    }


def test_the_write_error_kinds_have_fixed_values():
    kinds = {kind.name: kind.value for kind in ticket_comments.CommentErrorKind}

    assert kinds == {
        "NOT_CONFIGURED": "not_configured",
        "NOT_IN_VIEW": "not_in_view",
        "VIEW_ERROR": "view_error",
        "FORBIDDEN": "forbidden",
        "AUTH": "auth",
        "NOT_FOUND": "not_found",
        "REJECTED": "rejected",
        "UNAVAILABLE": "unavailable",
    }


def test_an_outcome_without_a_result_is_ok_with_the_cache_updated():
    outcome = ticket_comments.CommentOutcome()

    assert outcome.ok is True
    assert outcome.error_kind is None
    assert outcome.error_message is None
    assert outcome.view_error_kind is None
    assert outcome.view_error_message is None
    assert outcome.cache_updated is True


def test_an_outcome_with_an_error_kind_is_not_ok():
    outcome = ticket_comments.CommentOutcome(error_kind=ticket_comments.CommentErrorKind.AUTH)

    assert outcome.ok is False


@pytest.mark.parametrize(
    ("error", "kind"),
    [
        (JiraForbiddenError("x"), "forbidden"),
        (JiraAuthError("x"), "auth"),
        (JiraNotFoundError("x"), "not_found"),
        (JiraUnavailableError("x"), "unavailable"),
    ],
)
def test_a_jira_failure_is_classified_without_a_message(error: JiraError, kind: str):
    outcome = ticket_comments.classify_comment_error(error)

    assert outcome.error_kind == kind
    assert outcome.error_message is None
    assert outcome.ok is False


def test_a_rejected_comment_keeps_the_details_of_jira():
    outcome = ticket_comments.classify_comment_error(JiraQueryError((JIRA_DETAILS,)))

    assert outcome.error_kind == "rejected"
    assert outcome.error_message == JIRA_DETAILS


def test_a_new_comment_replaces_the_last_comment_of_the_ticket():
    patched = ticket_comments.with_new_comment(issue(), comment())

    assert patched.last_comment == LastComment(
        author_account_id="acc-lead", author_name="Lead", created="2026-12-02T10:15:00.000+0000"
    )
    assert patched.comments_incomplete is False


def test_a_new_comment_changes_nothing_else_of_the_ticket():
    original = issue()

    patched = ticket_comments.with_new_comment(original, comment())

    assert (
        patched.model_copy(
            update={"last_comment": original.last_comment, "comments_incomplete": True}
        )
        == original
    )
    assert original.comments_incomplete is True


@pytest.mark.parametrize(
    ("instance", "field"),
    [
        (ticket_comments.MentionOption(person_id=1, name="Ana"), "name"),
        (ticket_comments.TicketComments(), "total"),
        (ticket_comments.CommentOutcome(), "cache_updated"),
        (ticket_comments.MentionChoices(people=(), reporter=None), "reporter"),
        (ticket_comments.MentionRequest(people=(), reporter=False), "reporter"),
    ],
    ids=["option", "comments", "outcome", "choices", "request"],
)
def test_the_result_types_are_immutable(instance: object, field: str):
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(instance, field, None)


ACCOUNT_ID_MAX_LENGTH = 128
CREATOR = CommentMention(account_id="acc-vicente", name="Vicente Rojas")


def with_reporter(
    account_id: str | None = "acc-vicente",
    name: str | None = "Vicente Rojas",
    account_type: str | None = "atlassian",
) -> JiraIssue:
    return issue().model_copy(
        update={
            "reporter_account_id": account_id,
            "reporter_name": name,
            "reporter_account_type": account_type,
        }
    )


def test_reporter_marker_is_the_closed_value_reporter():
    assert ticket_comments.REPORTER_MENTION_VALUE == "reporter"


def test_atlassian_reporter_is_mentioned_with_the_jira_name_as_is():
    mention = ticket_comments.reporter_mention(with_reporter(name=" Vicente  Rojas "))

    assert mention == CommentMention(account_id="acc-vicente", name=" Vicente  Rojas ")


@pytest.mark.parametrize("account_type", ["app", "customer", None, "Atlassian", "", "atlassian "])
def test_reporter_that_is_not_an_atlassian_account_is_not_mentionable(account_type):
    assert ticket_comments.reporter_mention(with_reporter(account_type=account_type)) is None


@pytest.mark.parametrize(
    "account_id",
    [None, "", "acc vicente", "acc/vicente", "a" * (ACCOUNT_ID_MAX_LENGTH + 1), "acc\n"],
)
def test_reporter_with_an_invalid_account_id_is_not_mentionable(account_id):
    assert ticket_comments.reporter_mention(with_reporter(account_id=account_id)) is None


def test_reporter_with_the_longest_valid_account_id_is_mentionable():
    account_id = "a" * ACCOUNT_ID_MAX_LENGTH

    mention = ticket_comments.reporter_mention(with_reporter(account_id=account_id))

    assert mention == CommentMention(account_id=account_id, name="Vicente Rojas")


@pytest.mark.parametrize("name", [None, "", "   ", "\t\n"])
def test_reporter_without_a_name_is_not_mentionable(name):
    assert ticket_comments.reporter_mention(with_reporter(name=name)) is None


def test_issue_without_reporter_data_has_no_mentionable_reporter():
    assert ticket_comments.reporter_mention(issue()) is None


def test_reporter_outside_the_catalog_is_offered():
    assert ticket_comments.offered_reporter(PEOPLE, with_reporter()) == CREATOR


def test_reporter_that_is_an_active_person_of_the_catalog_is_not_offered_again():
    assert ticket_comments.offered_reporter(PEOPLE, with_reporter("acc-ana", "Ana")) is None


def test_reporter_that_is_an_inactive_person_is_offered():
    assert ticket_comments.offered_reporter(PEOPLE, with_reporter("acc-bea", "Bea")) == (
        CommentMention(account_id="acc-bea", name="Bea")
    )


def test_reporter_is_offered_when_there_is_no_catalog():
    assert ticket_comments.offered_reporter([], with_reporter()) == CREATOR


def test_reporter_that_is_not_mentionable_is_not_offered():
    assert ticket_comments.offered_reporter(PEOPLE, with_reporter(account_type="app")) is None


def test_choices_hold_the_catalog_options_and_the_offered_reporter():
    choices = ticket_comments.mention_choices(PEOPLE, with_reporter())

    assert choices == ticket_comments.MentionChoices(
        people=ticket_comments.mention_options(PEOPLE), reporter=CREATOR
    )
    assert [option.person_id for option in choices.people] == [1, 5]


def test_choices_without_a_ticket_have_no_reporter():
    choices = ticket_comments.mention_choices(PEOPLE, None)

    assert choices.reporter is None
    assert choices.people == ticket_comments.mention_options(PEOPLE)


def test_choices_skip_a_reporter_already_in_the_catalog():
    assert ticket_comments.mention_choices(PEOPLE, with_reporter("acc-eva", "Eva")).reporter is None


def test_request_with_only_the_marker_asks_for_the_reporter():
    request = ticket_comments.parse_mention_values(PEOPLE, ["reporter"])

    assert request == ticket_comments.MentionRequest(people=(), reporter=True)


def test_request_without_values_asks_for_nobody():
    request = ticket_comments.parse_mention_values(PEOPLE, [])

    assert request == ticket_comments.MentionRequest(people=(), reporter=False)


def test_request_separates_the_marker_and_keeps_each_person_once():
    request = ticket_comments.parse_mention_values(PEOPLE, ["5", "reporter", "5", "reporter", "1"])

    assert request.reporter is True
    assert request.people == (
        CommentMention(account_id="acc-eva", name="Eva"),
        CommentMention(account_id="acc-ana", name="Ana"),
    )


@pytest.mark.parametrize(
    "raw", ["Reporter", " reporter", "reporter ", "reporter\x00", "", "reporter,1", "REPORTER"]
)
def test_marker_variants_are_invalid_mentions(raw):
    with pytest.raises(ticket_comments.InvalidMentionError):
        ticket_comments.parse_mention_values(PEOPLE, [raw])


@pytest.mark.parametrize("bad_id", ["99", "2", "3", "x"])
def test_invalid_person_id_next_to_the_marker_is_still_rejected(bad_id):
    with pytest.raises(ticket_comments.InvalidMentionError):
        ticket_comments.parse_mention_values(PEOPLE, ["reporter", bad_id])


def test_many_repetitions_collapse_to_one_mention_of_each():
    request = ticket_comments.parse_mention_values(PEOPLE, ["reporter", "1"] * 1000)

    assert request == ticket_comments.MentionRequest(
        people=(CommentMention(account_id="acc-ana", name="Ana"),), reporter=True
    )


ANA = CommentMention(account_id="acc-ana", name="Ana")


def test_final_mentions_put_the_reporter_last():
    request = ticket_comments.MentionRequest(people=(ANA,), reporter=True)

    assert ticket_comments.final_mentions(request, CREATOR) == (ANA, CREATOR)


def test_final_mentions_reject_a_requested_reporter_that_is_missing():
    request = ticket_comments.MentionRequest(people=(ANA,), reporter=True)

    with pytest.raises(ticket_comments.InvalidMentionError) as error:
        ticket_comments.final_mentions(request, None)

    assert str(error.value) == messages.INVALID_REPORTER_MENTION_MESSAGE
    assert "acc-" not in str(error.value)


def test_final_mentions_without_the_reporter_keep_only_the_people():
    request = ticket_comments.MentionRequest(people=(ANA,), reporter=False)

    assert ticket_comments.final_mentions(request, None) == (ANA,)


def test_final_mentions_do_not_add_a_reporter_nobody_marked():
    request = ticket_comments.MentionRequest(people=(), reporter=False)

    assert ticket_comments.final_mentions(request, CREATOR) == ()


def test_final_mentions_mention_an_account_only_once():
    request = ticket_comments.MentionRequest(people=(ANA,), reporter=True)
    reporter_is_ana = CommentMention(account_id="acc-ana", name="Ana Jira")

    assert ticket_comments.final_mentions(request, reporter_is_ana) == (ANA,)


def test_reporter_message_is_plain_english_text():
    assert messages.INVALID_REPORTER_MENTION_MESSAGE
    assert messages.INVALID_REPORTER_MENTION_MESSAGE.isascii()
