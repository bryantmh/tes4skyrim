"""Fallout regions: written for the conditions that name them, listed on cells, and watched for scripts.

See: docs/commentary/tes5_import_conditions.md#fallout-player-in-region
"""

import struct

import pytest

from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from tes5_import.base.region_watch_falloutnv import create_region_watch
from tes5_import.dialogue.player_quests import create_load_counter
from tes5_import.generated.ctda_fnv_remap import FNV_FUNC_REMAP
from tes5_import.overrides.builder import split_subrecords
from tes5_import.record_types import world_falloutnv
from tes5_import.record_types.region import convert_REGN

_MAP = {'Signature': 'REGN', 'FormID': '00000A01', 'EditorID': 'vMapTown', 'RegionDataCount': '1',
        'RegionData[0].Type': '4', 'AreaCount': '1', 'Area[0].EdgeFalloff': '1024', 'Area[0].PointsHex': '00' * 24}


class _Writer:
    """Keeps what is written."""

    def __init__(self):
        """Nothing yet."""
        self.records, self.ids = {}, {}

    def derive_formid(self, site, key):
        """One id per site and key."""
        return self.ids.setdefault((site, key), 0x01F00001 + len(self.ids))

    def add_record(self, sig, blob):
        """Keep `blob`."""
        self.records.setdefault(sig, []).append(blob)


def test_the_condition_has_skyrims_number():
    """PlayerInRegion is IsPlayerInRegion under another name."""
    assert FNV_FUNC_REMAP[612] == 117


@pytest.mark.parametrize('fallout', [True, False])
def test_a_map_region_is_written_for_fallout(fallout, monkeypatch):
    """Conditions name regions with neither weather nor music."""
    monkeypatch.setattr(world_falloutnv, '_IS_FALLOUT_SOURCE', [True] if fallout else [])
    assert bool(convert_REGN(_MAP)) is fallout


def test_a_region_a_script_asks_about_is_watched():
    """One effect per region, on by the engine's own condition; an unasked or commented region has none."""
    script = {'FormID': '00000B01', 'SCTX': 'if player.IsPlayerInRegion vmaptown == 1' + chr(10) + '; IsPlayerInRegion Other'}
    writer = _Writer()
    props, spell = create_region_watch(writer, None, {'SCPT': [script], 'REGN': [_MAP, {**_MAP, 'FormID': '00000A02',
                                                                                       'EditorID': 'Other'}]}, None)
    assert list(props) == ['TES4InRegionvMapTown'] and spell
    (ability,) = writer.records['SPEL']
    tests = [p for sig, p in split_subrecords(ability) if sig == b'CTDA']
    assert [(struct.unpack_from('<H', p, 8)[0], struct.unpack_from('<I', p, 12)[0]) for p in tests] == [(117, 0xA01)]


def test_a_script_reads_the_regions_global():
    """The name is spelled as the record is, so the global binds."""
    xref = CrossRefGraph()
    xref.edid_to_formid['vmaptown'], xref.formid_to_edid['00000A01'] = '00000A01', 'vMapTown'
    out = ScriptConverter(xref).convert_standalone('T', """ScriptName T
Begin GameMode
if IsPlayerInRegion vmaptown == 1
  Enable
endif
End""", 'Quest', 'T')
    assert 'TES4InRegionvMapTown.GetValueInt() == 1' in str(out)


def test_the_load_counter_binds_its_global():
    """A script asking for a loaded game gets the global and the player quest whose script counts in it."""
    writer = _Writer()
    props = create_load_counter(writer, None, {'SCPT': [{'SCTX': 'if GetGameLoaded'}]})
    (quest,), (fid,) = writer.records['QUST'], props.values()
    assert b'TES4_GameLoads' in quest and struct.pack('<hI', -1, fid) in quest
