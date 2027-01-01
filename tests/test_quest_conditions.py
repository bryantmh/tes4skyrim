"""A quest's own conditions on its lines, and a plugin's edits of them.

See: docs/commentary/tes5_import_override.md#an-edited-quests-conditions
"""

import struct

import pytest

from tes5_import.base.conditions import (
    CTDA_OR, FUNC_GET_IN_FACTION, FUNC_GET_IS_ID, NON_ACTOR_SPEAKER_DROP, convert_ctda)
from tes5_import.base.owned_records import REALM_PROPERTY, WELL_KNOWN_PROPERTIES
from tes5_import.base.writer import pack_formid_subrecord, pack_record, pack_string_subrecord, pack_subrecord
from tes5_import.dialogue.converter import line_condition_pairs
from tes5_import.dialogue.quest_conditions import conditions_by_quest, line_quest_pairs, packed_pairs
from tes5_import.overrides.line_edits import with_edits
from tes5_import.overrides.quest_gates import QuestGates

_QUEST, _LINE, _WESTSIDE, _TENPENNY = 0x00000A10, 0x00000A01, 0x00000F01, 0x00000F02
_GET_DEAD = 46
_ORIGIN = struct.pack('<B3xfHHIIIIi', 0, 1.0, FUNC_GET_IN_FACTION, 0, 0x01000FFF, 0, 0, 0, -1), b''


def _raw(func: int, param: int, value: float = 1.0) -> str:
    """One exported condition."""
    return struct.pack('<B3xfHHIIII', 0, value, func, 0, param, 0, 0, 0).hex()


def _record(sig: str, fid: int, *conditions, **fields) -> dict:
    """An exported record."""
    return {'Signature': sig, 'FormID': f'{fid:08X}', 'ConditionCount': str(len(conditions)), **fields,
            **{f'Condition[{i}].Raw': raw for i, raw in enumerate(conditions)}}


def _built(*gates) -> bytes:
    """A converted line with these condition pairs."""
    return pack_record('INFO', 0x01000A01, 0, pack_subrecord('ENAM', bytes(4)) + pack_subrecord('CNAM', bytes(1))
                       + pack_string_subrecord('NAM1', 'Hello.') + packed_pairs(gates)
                       + pack_formid_subrecord('ANAM', 0x01000A02))


def _line(*conditions) -> dict:
    """An exported line of the quest."""
    return _record('INFO', _LINE, *conditions, **{'QSTI.Quest': f'{_QUEST:08X}'})


def test_an_edited_line_keeps_its_quests_faction():
    """Leaving one more person out of a line does not open it to everyone."""
    before, after = _line(_raw(FUNC_GET_IS_ID, 5, 0.0)), _line(_raw(FUNC_GET_IS_ID, 5, 0.0), _raw(FUNC_GET_IS_ID, 6, 0.0))
    quest = _record('QUST', _QUEST, _raw(FUNC_GET_IN_FACTION, _WESTSIDE))
    gates = QuestGates({}, {quest['FormID']: quest}, {}).of(before, after)
    base = _built(*gates[0], *line_condition_pairs(before, {}))
    edited = with_edits(base, after, before, {'Condition[]'}, {}, gates)
    assert gates[0] and edited == _built(*gates[0], *line_condition_pairs(after, {}))


class _Masters:
    """The converted masters: one line."""

    def __init__(self, record: bytes):
        """Hold it, with the export and manifest a plugin's context has."""
        self.line, self.master_index, self.master_manifest = record, self, {}

    def record(self, fid: int) -> bytes:
        """The line, whatever its id."""
        return self.line

    def group_path(self, fid: int) -> tuple:
        """Its place."""
        return ((0, b'DIAL'),)


def test_an_edited_quest_reaches_its_untouched_lines(monkeypatch):
    """The line takes the quest's new speakers, and loses the gate the conversion put on its old ones."""
    monkeypatch.setattr('tes5_import.overrides.quest_gates.master_output_formid', lambda key, _manifest: int(key, 16))
    old, new = (_record('QUST', _QUEST, _raw(FUNC_GET_IN_FACTION, fact)) for fact in (_WESTSIDE, _TENPENNY))
    line = _line(_raw(_GET_DEAD, 0, 0.0))
    export = {old['FormID']: old, line['FormID']: line}
    gates = QuestGates({'QUST': [new]}, export, {})
    own = line_condition_pairs(line, {})
    masters = _Masters(_built(_ORIGIN, *gates.before[_QUEST], *own))
    masters.master_export = export
    assert gates.lines(masters, set()) == [(_LINE, _built(*own, *gates.after[_QUEST]), ((0, b'DIAL'),))]
    assert gates.lines(masters, {_LINE}) == []
    assert QuestGates({}, export, {}).lines(masters, set()) == []


def test_a_quest_left_without_conditions_gates_nothing():
    """An edit that empties the quest's conditions takes the master's away."""
    old = _record('QUST', _QUEST, _raw(FUNC_GET_IN_FACTION, _WESTSIDE))
    assert QuestGates({'QUST': [_record('QUST', _QUEST)]}, {old['FormID']: old}, {}).after == {}


def test_a_speak_as_line_drops_what_only_an_actor_answers(monkeypatch):
    """Its speaker is no actor; the OR that then ends the block is cleared, and a dropped test takes its string along."""
    monkeypatch.setattr('tes5_import.dialogue.quest_conditions.is_speak_as_record', lambda line: 'speak' in line)
    drop, keep = sorted(NON_ACTOR_SPEAKER_DROP)[0], max(NON_ACTOR_SPEAKER_DROP) + 1
    pairs = [(struct.pack('<B3xfHHIIIIi', flag, 1.0, func, 0, 0, 0, 0, 0, -1), extra)
             for flag, func, extra in ((CTDA_OR, keep, b''), (0, drop, b'name'))]
    kept = line_quest_pairs({'speak': 1}, pairs)
    assert [(ctda[0], extra) for ctda, extra in kept] == [(0, b'')] and line_quest_pairs({}, pairs) == pairs
    assert line_quest_pairs({'speak': 1}, pairs[1:]) == []


def test_the_last_record_of_a_quest_wins():
    """Two records of one quest: the later one's conditions."""
    first, last = (_record('QUST', _QUEST, _raw(FUNC_GET_IN_FACTION, fact)) for fact in (_WESTSIDE, _TENPENNY))
    assert conditions_by_quest([first, last], {}) == conditions_by_quest([last], {})


@pytest.mark.parametrize('operator', [0x00, 0x01, 0x20])
def test_the_isles_test_reads_the_players_flag(monkeypatch, operator):
    """GetPlayerInSEWorld asks whether the player's base is in the realm list, whoever speaks."""
    realms = 0x01ABCDEF
    monkeypatch.setitem(WELL_KNOWN_PROPERTIES, REALM_PROPERTY, realms)
    raw = struct.pack('<B3xfHHII', operator, 1.0, 365, 0, 0, 0).ljust(24, bytes(1))
    ctda = convert_ctda(raw, 1)
    assert (ctda[0], *struct.unpack_from('<fHxxIIII', ctda, 4)) == (operator, 1.0, 372, realms, 0, 2, 0x14)


def test_fallouts_is_child_is_not_the_isles_test(monkeypatch):
    """365 is IsChild in Fallout, which asks about the speaker."""
    monkeypatch.setitem(WELL_KNOWN_PROPERTIES, REALM_PROPERTY, 0x01ABCDEF)
    ctda = convert_ctda(struct.pack('<B3xfHHIIII', 0, 1.0, 365, 0, 0, 0, 0, 0), 1)
    assert ctda is None or struct.unpack_from('<H', ctda, 8)[0] == 365
