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
    ],
    ids=["option", "comments", "outcome"],
)
def test_the_result_types_are_immutable(instance: object, field: str):
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(instance, field, None)
