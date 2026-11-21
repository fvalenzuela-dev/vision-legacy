import pytest

from radar_equipo import messages


@pytest.mark.parametrize("name", ["INVALID_ISSUE_KEY_MESSAGE", "DUPLICATE_ISSUE_KEY_MESSAGE"])
def test_messages_no_longer_define_issue_key_messages(name: str):
    assert not hasattr(messages, name)
