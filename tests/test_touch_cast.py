"""An actor a script tells to cast a touch spell walks up to its target first.

See: docs/commentary/script_convert.md#a-scripted-touch-cast-walks-to-its-target
"""

import struct

import pytest

from script_convert.converter import ScriptConverter
from tests.test_packages import _PoolWriter, _first, _subrecords
from tests.test_script_converter import conv_lines, converter, xref
from tes5_import.packages.touch_cast_calls import build_touch_cast_slots
from tes5_import.packages.touch_cast_command import write_touch_cast_quest

LINE = 'MerzulRef.Cast MerzulTor, SealedDoorRef'
SPELLS = [{'EditorID': 'MerzulTor', 'FormID': '000000A1', 'EffectCount': '1', 'Effect[0].Type': 'Touch'},
          {'EditorID': 'FireBall', 'FormID': '000000A2', 'EffectCount': '1', 'Effect[0].Type': 'Target'}]
ACTORS = [{'EditorID': 'MerzulRef', 'FormID': '000000B1'}]
SLOTS = {'merzulref|merzultor|sealeddoorref': (0, 1)}

__all__ = ['converter', 'xref']


@pytest.mark.parametrize('line, expected', [
    (LINE, SLOTS),
    ('Cast MerzulTor SealedDoorRef', {'|merzultor|sealeddoorref': (0, 1)}),
    ('MerzulRef.Cast FireBall SealedDoorRef', {}),
    ('Cast MerzulTor aim', {}),
    ('SparkMarker.Cast MerzulTor SealedDoorRef', {}),
    ('; MerzulRef.Cast MerzulTor SealedDoorRef', {})])
def test_only_an_actors_touch_cast_gets_a_slot(line, expected):
    """A target spell, a casting object, a target in a variable and a commented call have none."""
    by_type = {'SCPT': [{'FormID': '000000D1', 'SCTX': f'ref aim\\r\\nbegin GameMode\\r\\n{line}\\r\\nend'}],
               'NPC_': [{'SCRI': '000000D1'}]}
    assert build_touch_cast_slots(by_type, SPELLS, ACTORS) == expected


@pytest.mark.parametrize('line, extends, walks', [
    (LINE, 'Quest', True), ('Cast MerzulTor SealedDoorRef', 'Actor', True),
    ('Cast MerzulTor SealedDoorRef', 'ObjectReference', False), ('SparkMarker.Cast MerzulTor SealedDoorRef', 'Quest', False)])
def test_the_call_walks_when_an_actor_casts(converter, monkeypatch, line, extends, walks):
    """The converted call takes the pool for an actor and stays Spell.Cast for an object."""
    monkeypatch.setattr(ScriptConverter, 'touch_cast_slots', {**SLOTS, '|merzultor|sealeddoorref': (1, 1)})
    result = conv_lines(converter, line, extends)
    assert result.startswith('TES4Polyfill.CastTouch(TES4TouchCasts, ' if walks else 'MerzulTor.Cast(')
    assert result.endswith('MerzulTor, SealedDoorRef)' if walks else ', SealedDoorRef)')


def test_the_slots_package_travels_to_the_target():
    """A Travel to within 128 of the target, one alias per slot."""
    writer = _PoolWriter()
    write_touch_cast_quest(writer, SLOTS, {'SPEL': SPELLS, 'REFR': [{'EditorID': 'SealedDoorRef', 'FormID': '000000C1'}]})
    (pack_sig, pack), (quest_sig, quest) = writer.records
    assert (pack_sig, quest_sig) == ('PACK', 'QUST')
    subs = _subrecords(pack)
    place = struct.unpack('<iIi', _first(subs, 'PLDT'))
    assert (place[0], place[1] & 0xFFFFFF, place[2]) == (0, 0xC1, 200)
    assert b'TES4_TouchCast' in _first(subs, 'VMAD')
    assert [s for s, _ in _subrecords(quest)].count('ALST') == 1


def test_an_objects_own_cast_gets_no_slot():
    """A script on no actor cannot walk."""
    by_type = {'SCPT': [{'FormID': '000000D1', 'SCTX': 'Cast MerzulTor SealedDoorRef'}]}
    assert build_touch_cast_slots(by_type, SPELLS, ACTORS) == {}
