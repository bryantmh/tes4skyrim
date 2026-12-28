"""A Fallout plugin with masters has its masters' voice types and its own.

See: docs/commentary/tes5_import_dialogue.md#the-voice-types-of-a-fallout-dependent
"""

import struct
from types import SimpleNamespace

import pytest

from tes5_import.base import voice_types_falloutnv
from tes5_import.base.master_export import MasterExport
from tes5_import.base.owned_records import FALLOUT_VTYP_BY_SOURCE
from tes5_import.base.text_reader import get_formid
from tes5_import.base.writer import PluginWriter, pack_record, pack_subrecord
from tes5_import.dialogue.converter import build_npc_to_vtyp_map
from tes5_import.dialogue.template_voices import converted_voice

MASTER_VOICE, MASTER_ACTOR = 0x01AB0001, 0x01000A00


class _Index:
    """A converted master holding one voice type and one actor who speaks with it."""

    actor = pack_record('NPC_', MASTER_ACTOR, 0, pack_subrecord('VTCK', struct.pack('<I', MASTER_VOICE)))

    def find_by_edid(self, sig, edid):
        """The master's MaleAdult01, nothing else."""
        return MASTER_VOICE if (sig, edid) == (b'VTYP', 'MaleAdult01') else 0

    def __contains__(self, fid):
        """Whether it is the master's actor."""
        return fid == MASTER_ACTOR

    def signature(self, fid):
        """The actor's signature."""
        return b'NPC_'

    def record(self, fid):
        """The converted actor."""
        return self.actor


@pytest.fixture
def bound():
    """A dependent plugin's writer after the binding."""
    writer = PluginWriter(masters=['Skyrim.esm', 'FalloutNV.esm'])
    own = [{'FormID': '01000500', 'EditorID': 'NVDLC01FemaleUniqueChristine'}]
    export = MasterExport({'00000400': {'Signature': 'VTYP', 'EditorID': 'MaleAdult01'}})
    counts = voice_types_falloutnv.bind_voice_types(writer, _Index(), {'VTYP': own}, export)
    yield SimpleNamespace(writer=writer, counts=counts)
    FALLOUT_VTYP_BY_SOURCE.clear()


def test_masters_voice_is_bound_and_own_voice_written(bound):
    """Both source ids answer with a converted VTYP: the master's record, and one this plugin writes."""
    assert bound.counts == (1, 1)
    assert FALLOUT_VTYP_BY_SOURCE[get_formid({'FormID': '00000400'}, 'FormID')] == MASTER_VOICE
    own = FALLOUT_VTYP_BY_SOURCE[get_formid({'FormID': '01000500'}, 'FormID')]
    assert own == bound.writer.derive_formid('VTYP', 'NVDLC01FemaleUniqueChristine')


def test_masters_actor_speaks_with_his_converted_voice():
    """The export's own field is in the master's numbering, so the converted record answers."""
    assert converted_voice(MASTER_ACTOR, _Index()) == MASTER_VOICE
    export = MasterExport({'00000A00': {'Signature': 'NPC_', 'VTCK.Voice': '05000400', 'FormID': '00000A00'}})
    assert build_npc_to_vtyp_map({}, 1, export, _Index()) == {MASTER_ACTOR: MASTER_VOICE}
