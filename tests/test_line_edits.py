"""A plugin's edits of a master's dialogue line: conditions, flags and choices.

See: docs/commentary/tes5_import_override.md#edited-lines-conditions
"""

import struct

from tes5_import.base.conditions import FUNC_GET_IS_ID, FUNC_GET_IS_VOICE_TYPE
from tes5_import.base.writer import pack_formid_subrecord, pack_record, pack_string_subrecord, pack_subrecord
from tes5_import.overrides.builder import split_subrecords
from tes5_import.overrides.line_edits import edited_conditions, with_edits
from tes5_import.packages.converter import authored_condition_pairs

_GET_STAGE, _GET_DEAD = 58, 46


def _test(func: int, param: int = 0, joined: bool = False) -> tuple:
    """One (CTDA, trailing subrecords) pair, `joined` to the next by OR."""
    return struct.pack('<B3xfHHIIIIi', int(joined), 1.0, func, 0, param, 0, 0, 0, -1), b''


def test_only_the_authors_groups_change():
    """The gate the conversion added stays; the group the plugin dropped goes and its new one comes."""
    gate, stage, dead = _test(_GET_STAGE, 0xAA), _test(_GET_STAGE, 0xBB), _test(_GET_DEAD)
    assert set(edited_conditions([gate, stage], [dead], [stage], False)) == {gate, dead}


def test_a_group_moves_whole():
    """An OR group that loses a member is another group."""
    first, second, alone = _test(_GET_STAGE, 1, True), _test(_GET_STAGE, 2), _test(_GET_STAGE, 1)
    assert edited_conditions([first, second], [alone], [first, second], False) == [alone]


def test_a_new_speaker_ends_the_old_voice_gate():
    """The voice gate came from the old speaker, so it would silence the new one; other edits keep it."""
    voice, old, new = _test(FUNC_GET_IS_VOICE_TYPE, 7), _test(FUNC_GET_IS_ID, 1), _test(FUNC_GET_IS_ID, 2)
    assert edited_conditions([voice, old], [new], [old], True) == [new]
    assert voice in edited_conditions([voice, old], [old, _test(_GET_DEAD)], [old], True)


def _line(flags: int, *choices, reply: bytes = b'') -> bytes:
    """A converted line with `flags` and `choices`."""
    links = b''.join(pack_formid_subrecord('TCLT', fid) for fid in choices)
    return pack_record('INFO', 0x01000A01, 0, pack_subrecord('ENAM', struct.pack('<HH', flags, 0))
                       + pack_subrecord('CNAM', b'\0') + links + pack_string_subrecord('NAM1', 'Hello.') + reply)


def _source(flags: int, *choices) -> dict:
    """The exported line."""
    return {'Signature': 'INFO', 'FormID': '00000A01', 'DATA.Flags': str(flags), 'ChoiceCount': str(len(choices)),
            **{f'Choice[{i}]': f'{fid:08X}' for i, fid in enumerate(choices)}}


def test_flags_switch_one_by_one():
    """Say Once, which a global replaced in the master's conversion, is not brought back by an edit of Goodbye."""
    edited = with_edits(_line(0x02), _source(0x07), _source(0x06), {'DATA.Flags'}, {})
    assert edited == _line(0x03)


def test_choices_follow_the_author():
    """A new choice joins; one the master's conversion dropped stays out; a line that leads on keeps its link."""
    before, after = _source(0, 0xB01, 0xB02), _source(0, 0xB01, 0xB02, 0xB03)
    assert with_edits(_line(0, 0xB01), after, before, {'Choice[]'}, {}) == _line(0, 0xB01, 0xB03)
    assert with_edits(_line(0, 0xFFF), after, before, {'Choice[]'}, {}) == _line(0, 0xFFF)


def test_a_line_without_conditions_gets_them_after_its_words():
    """The first condition goes before the prompt, where Skyrim keeps it."""
    prompt = pack_string_subrecord('RNAM', 'Hi')
    raw = struct.pack('<B3xfHxxIIII', 0, 1.0, _GET_DEAD, 0, 0, 0, 0).hex()
    after = {**_source(0), 'ConditionCount': '1', 'Condition[0].Raw': raw}
    edited = with_edits(_line(0, reply=prompt), after, _source(0), {'Condition[]'}, {})
    assert [sig for sig, _p in split_subrecords(edited)] == [b'ENAM', b'CNAM', b'NAM1', b'CTDA', b'RNAM']


def test_a_packages_conditions_follow_the_author():
    """The package's own gate gives way to the edit's; its latch and its procedure tree's test stay."""
    latch, tree = (pack_subrecord('CTDA', _test(func)[0]) for func in (74, 60))
    old, new = ({'Signature': 'PACK', 'FormID': '00000A02', 'ConditionCount': '1', 'Condition[0].Raw': raw.hex()}
                for raw in (struct.pack('<B3xfHHIIII', 0, 1.0, func, 0, 0, 0, 0, 0) for func in (_GET_DEAD, 170)))
    gates = [b''.join(pack_subrecord('CTDA', ctda) + extra for ctda, extra in authored_condition_pairs(rec, {}))
             for rec in (old, new)]
    built = [pack_record('PACK', 0x01000A02, 0, pack_subrecord('PSDT', bytes(12)) + latch + gate
                         + pack_subrecord('PKCU', bytes(12)) + tree) for gate in gates]
    assert gates[0] != gates[1] and with_edits(built[0], new, old, {'Condition[]'}, {}) == built[1]
