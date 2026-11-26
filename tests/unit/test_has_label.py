"""Tests for ``incidents.has_label``: the one comparison of Jira labels with the priority label."""

import pytest

from radar_equipo.jira import incidents

LABEL = "LLT_Priorizado"


@pytest.mark.parametrize(
    "labels",
    [
        ("LLT_Priorizado",),
        (" llt_priorizado ",),
        ("other", "LLT_PRIORIZADO"),
        ("\tLLT_Priorizado\n",),
    ],
)
def test_has_label_is_true_when_a_label_matches_after_strip_and_casefold(labels: tuple[str, ...]):
    assert incidents.has_label(labels, LABEL) is True


@pytest.mark.parametrize(
    "labels",
    [
        ("LLT_Priorizado_viejo",),
        ("viejo_LLT_Priorizado",),
        ("LLT",),
        ("other",),
        (),
    ],
)
def test_has_label_is_false_without_an_exact_match(labels: tuple[str, ...]):
    assert incidents.has_label(labels, LABEL) is False


def test_has_label_normalizes_the_wanted_label_too():
    assert incidents.has_label(("LLT_Priorizado",), "  llt_PRIORIZADO ") is True
