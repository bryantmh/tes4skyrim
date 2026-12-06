"""A script's `Say Greeting` says its speaker's quest's greeting; activator lines need no talked-to gate.

See: docs/commentary/tes5_import_dialogue.md#scripted-greetings
"""

import struct
from types import SimpleNamespace

from tes5_import.dialogue import scripted_greetings as sg
from tes5_import.dialogue.converter import in_dialogue_gate

#: FO3's GetIsID MQ05Intercom01 (0001E7B3) == 1, as exported on INFO 0001E859.
_IS_INTERCOM = '000000000000803f48000000b3e70100000000000000000000000000'


def _index(**extra):
    """An index over one GREETING line per quest naming the intercom: MQ05 (priority 60) and a priority-10 quest."""
    by_type = {
        'DIAL': [{'FormID': '000000C8', 'EditorID': 'GREETING'}],
        'INFO': [{'FormID': '0001E859', 'ParentDIAL': '000000C8', 'QSTI.Quest': '00014E8B',
                  'Condition[0].Raw': _IS_INTERCOM},
                 {'FormID': '00099999', 'ParentDIAL': '000000C8', 'QSTI.Quest': '00011111',
                  'Condition[0].Raw': _IS_INTERCOM}],
        'QUST': [{'FormID': '00014E8B', 'EditorID': 'MQ05', 'DATA.Priority': '60'},
                 {'FormID': '00011111', 'EditorID': 'Ambient', 'DATA.Priority': '10'}],
        **extra}
    return sg.GreetingIndex(by_type)


def test_receivers_of_say_and_sayto():
    """Both spellings name their receiver; the script's own object is ''; a comment is not code."""
    src = 'MQ05IntercomPumpRef.SayTo Player Greeting\nsay greeting\n; RedRef.Say Greeting'
    assert sg.say_greeting_receivers(src) == {'mq05intercompumpref', ''}


def test_quest_is_the_callers_own_else_the_top_priority():
    """The calling quest wins when it owns lines; otherwise the highest-priority owner."""
    index = _index()
    assert index.quest_for(0x0001E7B3) == 'MQ05'
    assert index.quest_for(0x0001E7B3, own_quests=[0x00011111]) == 'Ambient'
    assert index.quest_for(0x00012345) == ''


def test_activator_line_has_no_talked_to_gate():
    """A line only a talking activator says: the engine picks its greeting before it is in dialogue."""
    ctx = {'xref': SimpleNamespace(greetings=_index(TACT=[{'FormID': '0001E7B3'}])), 'well_known_props': {}}
    line = {'Condition[0].Raw': _IS_INTERCOM}
    assert sg.greeting_gate(line, ctx, 1.0) == b''
    assert sg.greeting_gate(line, ctx, 0.0) == in_dialogue_gate(0.0)


def test_scripted_speaker_line_also_passes_while_the_global_is_set():
    """An actor's line a script says: talked to OR TES4ScriptedGreeting == 1 (two CTDAs, the first ORed)."""
    index = _index()
    index.speakers = {0x0001E7B3}
    ctx = {'xref': SimpleNamespace(greetings=index), 'well_known_props': {sg.SCRIPTED_GREETING_GLOBAL: 0x01AABEBE}}
    gate = sg.greeting_gate({'Condition[0].Raw': _IS_INTERCOM}, ctx, 1.0)
    assert gate.count(b'CTDA') == 2 and gate[6] & 0x01
    assert sg.greeting_gate({}, ctx, 1.0) == in_dialogue_gate(1.0)


def test_placeholder_is_rebound_to_the_quests_topic():
    """A TES4Greeting_<Quest> Object property holding the quest's FormID binds the quest's GREETING topic."""
    sg._PLACEHOLDERS.clear()
    sg._PLACEHOLDERS[0x01014E8B] = 'MQ05'
    name = b'TES4Greeting_MQ05'
    prop = struct.pack('<H', len(name)) + name + b'\x01\x01' + struct.pack('<HhI', 0, -1, 0x01014E8B)
    writer = SimpleNamespace(_top_groups={'ACTI': [b'header' + prop + b'tail']})
    assert sg.patch_scripted_greetings(writer, {0x01014E8B: 0x01C4C980}) == (1, 0)
    assert struct.pack('<HhI', 0, -1, 0x01C4C980) in writer._top_groups['ACTI'][0]
    sg._PLACEHOLDERS.clear()
