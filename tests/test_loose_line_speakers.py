"""Who a dialogue line that names no speaker is given to.

See: docs/commentary/tes5_import_dialogue.md#a-loose-lines-speakers
"""
import struct
from collections import defaultdict

import pytest

from tes5_import.base import class_copies
from tes5_import.base.cell_family import expand_cell_families
from tes5_import.base.conditions import FUNC_GET_IN_FACTION, FUNC_GET_IS_ID, build_ctda, read_getisid_fids
from tes5_import.dialogue import audience, talking_as_falloutnv
from tes5_import.dialogue.converter import engine_topics
from tes5_import.dialogue.groups import _topic_owner
from tes5_import.dialogue.say_topics import ENGINE_TARGET, build_say_topic_dispositions

_NAMED, _OTHER, _QUEST, _VOICE, _OTHER_VOICE = 0x01000100, 0x01000200, 0x01000300, 0x01000A00, 0x01000B00


def _is_id(npc: int, on_target: bool = False, size: int = 24) -> str:
    """A source `GetIsID(npc) == 1`, as an export writes it: 24 bytes in TES4, 28 with Fallout's Run On field."""
    head = struct.pack('<B3xfHHII', 2 if on_target and size == 24 else 0, 1.0, FUNC_GET_IS_ID, 0, npc, 0)
    return (head + struct.pack('<I', 1 if on_target else 0)).ljust(size, bytes(1))[:size].hex()


@pytest.mark.parametrize('size', [24, 28])
def test_the_listener_is_not_a_speaker(size):
    """A GetIsID run on the target names who is spoken to."""
    rec = {'Condition[0].Raw': _is_id(7, on_target=True, size=size), 'Condition[1].Raw': _is_id(0x100, size=size)}
    assert read_getisid_fids(rec, offset=0) == {0x100}


def _context(quest_pairs=(), recorded=()) -> dict:
    """A conversation topic whose other lines name one NPC, in a quest with one more."""
    return dict(topic_npc_fids={_NAMED}, is_bark=False, orig_quest_fid=_QUEST, quest_dialog_ctdas={_QUEST: list(quest_pairs)},
                npc_to_vtyp={_NAMED: _VOICE, _OTHER: _OTHER_VOICE}, quest_npc_fids={_QUEST: {_NAMED, _OTHER}})


def test_a_loose_line_takes_the_speakers_its_topic_names(monkeypatch):
    """With nothing else to go by; a voice only another NPC of the quest has gives the line to that one."""
    monkeypatch.setattr(audience, 'recorded_vtyps', lambda rec: set())
    assert audience.loose_line_speakers({}, _context()) == {_NAMED}
    monkeypatch.setattr(audience, 'recorded_vtyps', lambda rec: {_OTHER_VOICE})
    assert audience.loose_line_speakers({}, _context()) == {_OTHER}


def test_a_quest_that_names_its_speakers_limits_the_line_alone(monkeypatch):
    """TGInfo speaks to the whole Thieves Guild."""
    monkeypatch.setattr(audience, 'recorded_vtyps', lambda rec: set())
    assert audience.loose_line_speakers({}, _context([(build_ctda(FUNC_GET_IN_FACTION, 0x01024164), b'')])) == set()


def test_a_topic_of_several_quests_belongs_to_none_of_them():
    """Lines kept for after the quest play once it is stopped."""
    dial = {'FormID': '0001D235', 'Quest[0]': '0001D000', 'QuestCount': '1'}
    after = {'QSTI.Quest': '0001D111'}
    own = {'QSTI.Quest': '0001D000'}
    generic = 0x01FFFFFF
    assert _topic_owner(dial, generic, False, [own, after])[1] == generic
    assert _topic_owner(dial, generic, False, [own])[1] != generic


def test_only_the_player_may_be_an_engine_topics_one_target():
    """A script that says HELLO to one person does not make every HELLO ask about that person."""
    by_type = {'DIAL': [{'FormID': '000000D2', 'EditorID': 'HELLO', 'DATA.Type': '1'}],
               'ACHR': [{'FormID': '000FE245', 'EditorID': 'JackLoveInterestRef'}],
               'SCPT': [{'SCTX': 'JackRef.StartConversation JackLoveInterestRef Hello'}]}
    assert engine_topics(by_type) == {0xD2}
    assert build_say_topic_dispositions(by_type, engine_topics(by_type)) == {0xD2: ENGINE_TARGET}
    by_type['SCPT'] = [{'SCTX': 'JackRef.StartConversation player Hello'}]
    assert build_say_topic_dispositions(by_type, engine_topics(by_type)) == {0xD2: ('ref', 0x14)}


def _facts(pairs: list) -> list:
    """(function, first parameter, compared value, joined by OR) of converted conditions."""
    return [(struct.unpack_from('<H', c, 8)[0], struct.unpack_from('<I', c, 12)[0], struct.unpack_from('<f', c, 4)[0], c[0] & 1)
            for c, _extra in pairs]


def test_a_line_for_the_intercom_refuses_the_actor_in_person(monkeypatch):
    """The formlist holds both, so each kind of line keeps its own half."""
    actor, listed, in_list = 0x01000C00, 0x01000D00, 372
    monkeypatch.setitem(talking_as_falloutnv.TALKING_LIST, actor, listed)
    pairs = [(build_ctda(FUNC_GET_IS_ID, actor), b'')]
    either = talking_as_falloutnv.talking_as(pairs)
    assert _facts(either) == [(FUNC_GET_IS_ID, actor, 1.0, 1), (in_list, listed, 1.0, 0)]
    assert _facts(talking_as_falloutnv.talking_as(pairs, through=False)) == [(FUNC_GET_IS_ID, actor, 1.0, 0)]
    assert _facts(talking_as_falloutnv.talking_as(pairs, through=True)) == [
        (FUNC_GET_IS_ID, actor, 0.0, 0), (in_list, listed, 1.0, 0)]


def test_a_class_test_also_asks_for_the_trainers_copies(monkeypatch):
    """`== 1` passes for any of them, `== 0` for none."""
    source, copy = 0x01024162, 0x01ABCDEF
    monkeypatch.setitem(class_copies.CLASS_COPIES, source, {copy})
    func = class_copies.FUNC_GET_IS_CLASS
    assert _facts(expand_cell_families([(build_ctda(func, source), None)])) == [(func, source, 1.0, 1), (func, copy, 1.0, 0)]
    assert _facts(expand_cell_families([(build_ctda(func, source, comp_value=0.0), None)])) == [
        (func, source, 0.0, 0), (func, copy, 0.0, 0)]


def test_no_gate_is_added_for_a_bark(monkeypatch):
    """Barks have their own sibling gate."""
    monkeypatch.setattr(audience, 'recorded_vtyps', lambda rec: set())
    assert audience.loose_line_speakers({}, {**_context(), 'is_bark': True}) == set()
    assert audience.topic_audience([{'Condition[0].Raw': _is_id(0x100)}], True, None, _QUEST, 0, defaultdict(set), {},
                                   said=True)['topic_npc_fids'] == set()
