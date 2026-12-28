"""A say-once line of a quest that starts late is retired by a saved global (docs/commentary/tes5_import_dialogue.md)."""
import pytest

from script_convert.pipeline import _said_once_lines
from tes5_import.dialogue.unlocks import build_unlock_plan, said_late_global


@pytest.mark.parametrize('quest_flags, info_flags, marked', [('0', '4', True), ('1', '4', False), ('0', '0', False)])
def test_only_a_late_quests_say_once_line_gets_a_global(quest_flags, info_flags, marked):
    """The engine keeps the mark of a line whose quest starts with the game."""
    plan = build_unlock_plan({
        'QUST': [{'FormID': '01000900', 'EditorID': 'Q', 'DATA.Flags': quest_flags}],
        'DIAL': [{'FormID': '01000901', 'EditorID': 'T'}],
        'INFO': [{'FormID': '01000902', 'ParentDIAL': '01000901', 'QSTI.Quest': '01000900', 'DATA.Flags': info_flags}]})
    name = said_late_global(0x902)
    assert (plan['said_once'].get(0x902) == name) is marked
    assert (name in plan['info_reveals'].get(0x902, ())) is marked


def test_the_line_retires_itself_as_it_begins():
    """No answer has to come, unlike a line with choices."""
    assert _said_once_lines(0x902, [said_late_global(0x902)]) == ['  TES4SaidOnce_Late_000902.SetValue(2)']
