"""A Fallout radio topic is no choice of the player's.

See: docs/commentary/tes5_import_radio_falloutnv.md#playing
"""

from tes5_import.dialogue import groups

PLAN = {'gated': (), 'listed': (0x19A09,)}


def _linked(kind: str) -> bool:
    """Whether a listed topic of type `kind` is kept off the menu."""
    topic = {'FormID': '00019A09', 'EditorID': 'RadioGoodbye', 'DATA.Type': kind}
    return groups._branch_is_linked(topic, 0x01019A09, set(), set(), PLAN)


def test_a_radio_topic_is_never_top_level():
    """Type 7 stays off the menu; the same topic as an ordinary one (0) is offered."""
    assert _linked('7')
    assert not _linked('0')
