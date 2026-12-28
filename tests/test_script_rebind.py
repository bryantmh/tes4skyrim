"""A plugin's edit of a master's script gets its new properties on the master's records that run it.

See: docs/commentary/tes5_import_override.md#an-edited-scripts-new-properties
"""
import struct

import pytest

from script_convert.pipeline import build_vmad_object_script, build_vmad_quest_script
from tes5_import.base.writer import PluginWriter, pack_record, pack_string_subrecord, pack_subrecord
from tes5_import.overrides.builder import split_subrecords
from tes5_import.overrides.master_index import MasterIndex
from tes5_import.overrides.script_rebind import ScriptRebind
from tools.dialog.quest_walkthrough import parse_vmad

BOBBLE, OTHER, QUEST = 0x01000801, 0x01000802, 0x01000803
SCRIPT = 'TES4_BobbleScript'


def _scripted(sig: str, fid: int, vmad: bytes) -> bytes:
    """A record of `sig` with an EditorID and `vmad`."""
    return pack_record(sig, fid, 0, pack_string_subrecord('EDID', f'E{fid:X}') + pack_subrecord('VMAD', vmad))


@pytest.fixture
def master(tmp_path):
    """A converted master: an activator and a quest alias on SCRIPT, and an activator on another script."""
    writer = PluginWriter(['Skyrim.esm'], True)
    alias = [(0, [(SCRIPT, {})])]
    writer.add_record('ACTI', _scripted('ACTI', BOBBLE, build_vmad_object_script(SCRIPT, {'BH01': 0x01000900})))
    writer.add_record('ACTI', _scripted('ACTI', OTHER, build_vmad_object_script(SCRIPT + 'Two', {'BH01': 0x01000900})))
    writer.add_record('QUST', _scripted('QUST', QUEST, build_vmad_quest_script('TES4_Q', {}, alias, QUEST)))
    path = tmp_path / 'Master.esm'
    writer.write(str(path))
    return MasterIndex(str(path))


def _bound(record: bytes) -> dict:
    """{property: FormID} of the first script in a record's VMAD."""
    vmad = next(p for s, p in split_subrecords(record) if s == b'VMAD')
    return {name: value for name, (_kind, value) in parse_vmad(vmad)[0][0][1].items()}


def test_a_new_property_is_bound_beside_the_masters_own(master):
    """The master's own bindings stay as they are."""
    rebind = ScriptRebind(master, {SCRIPT: {'BH01': 0x01000AAA, 'Count': 0x02000800, 'TES4_SelfBase': 0}})
    assert _bound(rebind.records[BOBBLE]) == {'bh01': 0x01000900, 'count': 0x02000800, 'tes4_selfbase': BOBBLE}
    assert OTHER not in rebind.records
    assert master.record(BOBBLE) == rebind.records[BOBBLE]


def test_a_quests_alias_script_is_bound(master):
    """The alias's entry sits behind the quest's fragments."""
    record = ScriptRebind(master, {SCRIPT: {'Count': 0x02000800}}).records[QUEST]
    assert struct.pack('<H', 5) + b'Count' + struct.pack('<BBHhI', 1, 1, 0, -1, 0x02000800) in record


def test_a_script_that_adds_nothing_overrides_nothing(master):
    """An edit of a script's body alone leaves the master's records alone."""
    assert not ScriptRebind(master, {SCRIPT: {'BH01': 0x01000900}}).records.keys() & {BOBBLE, OTHER}


def test_an_override_already_written_gets_the_property(master):
    """One record, never two with the same FormID."""
    rebind = ScriptRebind(master, {SCRIPT: {'Count': 0x02000800}})
    writer = PluginWriter(['Skyrim.esm', 'Master.esm'], True)
    writer.add_record('ACTI', _scripted('ACTI', BOBBLE, build_vmad_object_script(SCRIPT, {'BH01': 0x01000900})))
    rebind.add_top_records(writer)
    written = [r for r in writer.records_of('ACTI') if struct.unpack_from('<I', r, 12)[0] == BOBBLE]
    assert len(written) == 1 and _bound(written[0])['count'] == 0x02000800
