"""FO3/FNV radiation: the export's fields, the stage abilities, the effects, conditions, scripts and the meter movie.

See: docs/commentary/tes_runtime_radiation.md
"""

import struct

import pytest
from PIL import Image

from script_convert import pipeline as script_pipeline
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from tes4_export.record_types import radiation_falloutnv as export_rad
from tes4_export.tes4_reader import Record, Subrecord
from tes5_import.actors import radiation_burst_falloutnv as burst
from tes5_import.actors import radiation_falloutnv as rad
from tes5_import.actors import radiation_water_falloutnv as water
from tes5_import.actors import water_source_falloutnv as source
from tes5_import.base import conditions
from tes5_import.record_types import world_falloutnv
from tools.generators.gen_fallout_rads_swf import rads_meter_movie


class _Writer:
    """Just enough PluginWriter: a fresh id per derive, and what was added."""

    def __init__(self):
        self.added = []

    def derive_formid(self, sig: str, edid: str) -> int:
        """A stand-in id per derive."""
        return 0x01000100 + len(self.added)

    def add_record(self, sig: str, data: bytes) -> None:
        """Keep what was written, by signature."""
        self.added.append((sig, data))


def _effect(i: int, efid: str, mag: int, av: int) -> dict:
    """One exported FO3/FNV effect slot."""
    return {f'Effect[{i}].EFID': efid, f'Effect[{i}].Magnitude': str(mag), f'Effect[{i}].ActorValue': str(av)}


#: The authored condition of Rad Child's healing: HasPerk(RadChild) == 1.
_HOLDS_RAD_CHILD = '000000000000803FC1010000FD561600000000000000000000000000'

#: FalloutNV.esm's radiation records, cut down: two stages, the effects they and the drinks use, a marker.
_EXPORT = {
    'MGEF': [{'EditorID': 'ReduceEndurance', 'DATA.Flags': '118', 'DATA.Archetype': '0', 'DATA.ActorValue': '7'},
             {'EditorID': 'DamageHealth', 'DATA.Flags': '5', 'DATA.Archetype': '0', 'DATA.ActorValue': '16'},
             {'EditorID': 'Regen', 'DATA.Flags': '16', 'DATA.Archetype': '0', 'DATA.ActorValue': '16'},
             {'EditorID': 'DamageRadiationLevel', 'DATA.Flags': '16777333', 'DATA.ResistValue': '20',
              'DATA.Archetype': '0', 'DATA.ActorValue': '54'},
             {'EditorID': 'RestoreRadiationLevel', 'DATA.Flags': '112', 'DATA.Archetype': '0',
              'DATA.ActorValue': '54'},
             {'EditorID': 'IncreaseRadiationResistance', 'DATA.Flags': '114', 'DATA.Archetype': '0',
              'DATA.ActorValue': '20'}],
    'SPEL': [{'FormID': '00032DEE', 'FULL': 'Minor Rad Poison.', 'EffectCount': '2',
              **_effect(0, 'ReduceEndurance', 1, 7), **_effect(1, 'Regen', 2, 16),
              'Effect[1].ConditionCount': '1', 'Effect[1].Condition[0].Raw': _HOLDS_RAD_CHILD},
             {'FormID': '00033597', 'FULL': 'Fatal Rad Poison.', 'EffectCount': '1',
              **_effect(0, 'DamageHealth', 10000, 16)}],
    'RADS': [{'EditorID': 'Rad5', 'DATA.Threshold': '1000', 'DATA.ActorEffect': '00033597'},
             {'EditorID': 'Rad1', 'DATA.Threshold': '200', 'DATA.ActorEffect': '00032DEE'}],
    'GMST': [{'EditorID': 'fAVDHealthEnduranceMult', 'DATA.Value': '20.0'},
             {'EditorID': 'fRadiationAccumulationRate', 'DATA.Value': '1.0'}],
    'REFR': [{'FormID': '0001AAAA', 'XRAD.Radiation': '5.0', 'XRDS.Radius': '1000.0'},
             {'FormID': '0001BBBB', 'XRDS.Radius': '300.0'}],
}


@pytest.fixture
def made():
    """The radiation records of `_EXPORT` as a FO3/FNV source, and the writer holding them."""
    world_falloutnv.register_fallout_source({'TERM': [1]})
    writer = _Writer()
    yield rad.create_radiation_records(writer, None, _EXPORT, None, fallout=True), writer
    rad.create_radiation_records(_Writer(), None, {}, None, fallout=False)
    world_falloutnv.register_fallout_source({})


def test_export_reads_stages_effects_and_placed_radiation():
    """RADS threshold and spell, an MGEF's archetype and actor value, a reference's XRAD."""
    stage = Record('RADS', 0, 0, 1, [Subrecord('EDID', b'Rad1\x00'), Subrecord('DATA', struct.pack('<II', 200, 0x32DEE))])
    assert export_rad.export_RADIATION_STAGE(stage)[1:] == ['DATA.Threshold=200', 'DATA.ActorEffect=00032DEE']
    mgef, refr = [], []
    export_rad.emit_mgef_deltas(mgef, Record('MGEF', 0, 0, 1, [Subrecord('DATA', bytes(64) + struct.pack('<Ii', 0, 54))]))
    export_rad.emit_radiation(refr, Record('REFR', 0, 0, 1, [Subrecord('XRAD', struct.pack('<f', 5.0))]))
    assert mgef == ['DATA.Archetype=0', 'DATA.ActorValue=54'] and refr == ['XRAD.Radiation=5.0']


def test_each_stage_is_an_ability_cutting_health_by_its_endurance_loss(made):
    """Minor Rad Poison's -1 Endurance is -20 max health (fAVDHealthEnduranceMult 20); Fatal's 10000 Health damage.

    See: docs/commentary/tes_runtime_radiation.md#design
    """
    globals_, writer = made
    assert sorted(globals_) == ['TES4RadExposure', 'TES4RadResist', 'TES4Rads']
    spells = [data for sig, data in writer.added if sig == 'SPEL']
    assert len(spells) == 2 and b'Minor Rad Poison.' in spells[0] and b'Fatal Rad Poison.' in spells[1]
    assert struct.pack('<fII', 20.0, 0, 0) in spells[0] and struct.pack('<fII', 10000.0, 0, 0) in spells[1]
    side = rad.radiation_sidecar(_EXPORT, lambda fid: {'id': f'{fid & 0xFFFFFF:06X}', 'file': 'FalloutNV.esm'})
    assert [(s['threshold'], s['health']) for s in side['stages']] == [(200, 20.0), (1000, 0.0)]
    assert side['markers'] == [{'id': '01AAAA', 'file': 'FalloutNV.esm', 'level': 5.0, 'radius': 1000.0}]
    assert side['accumulation'] == 1.0 and side['texts']['sRadiationSick'] == 'You are now sick with'


def test_rad_child_heals_in_a_stage_and_nobody_else(made):
    """The first stage gives 2 Health a second back on its authored condition, HasPerk(RadChild); Fatal gives none."""
    spells = [data for sig, data in made[1].added if sig == 'SPEL']
    effect = spells[0][spells[0].index(struct.pack('<fII', 2.0, 0, 0)):]
    assert struct.unpack_from('<H', effect, 12 + 14)[0] == 448
    assert struct.unpack_from('<I', effect, 12 + 18)[0] & 0xFFFFFF == 0x1656FD
    assert b'CTDA' not in spells[1]


def test_rad_effects_move_their_global(made, monkeypatch):
    """Damage Rads adds (resisted), RadAway takes away, Rad-X raises resistance until it ends.

    See: docs/commentary/tes_runtime_radiation.md#effects
    """
    globals_, _ = made
    seen = []
    monkeypatch.setattr(script_pipeline, 'build_vmad_object_script', lambda *args: seen.append(args) or b'V')
    for rec in _EXPORT['MGEF']:
        vmad = rad.effect_vmad(rec)
        assert not vmad or vmad[:4] == b'VMAD'
    got = {args[1]['Value']: [] for args in seen}
    for name, objects, values in seen:
        got[objects['Value']].append((values['Sign'][1], bool(values['Recover'][1]), values['Resisted'][1]))
    assert got[globals_['TES4Rads']] == [(1.0, False, True), (-1.0, False, False)]
    assert got[globals_['TES4RadResist']] == [(1.0, True, False)]


def test_an_instant_rad_effect_lasts_a_second(made):
    """Dirty Water's 0-second Damage Rads lasts 1 s; a lasting one, a Constant one and other effects keep theirs."""
    assert rad.effect_duration('DamageRadiationLevel', 0, 1) == 1
    assert rad.effect_duration('DamageRadiationLevel', 3, 1) == 3
    assert rad.effect_duration('IncreaseRadiationResistance', 0, 0) == 0
    assert rad.effect_duration('DamageHealth', 0, 1) == 0


def test_a_rad_level_condition_reads_the_players_global(made):
    """`GetActorValue RadiationRads >= 400` (MS03PerkMutation) is `GetGlobalValue TES4Rads >= 400`."""
    globals_, _ = made
    raw = struct.pack('<B3xf', 0x60, 400.0) + struct.pack('<HHIIII', 14, 0, 54, 0, 0, 0)
    out = conditions.convert_ctda(raw, offset=0)
    assert struct.unpack_from('<H2xI', out, 8) == (conditions.FUNC_GET_GLOBAL_VALUE, globals_['TES4Rads'])
    assert struct.unpack_from('<f', out, 4)[0] == 400.0


def test_scripts_read_and_cure_the_players_rads():
    """`player.GetAV RadiationRads` reads TES4Rads; RestoreAV takes rads away; another actor's stays inert.

    See: docs/commentary/tes_runtime_radiation.md#scripts-and-conditions
    """
    body = ('scn T\nfloat r\nref who\nbegin GameMode\nset r to player.getav RadiationRads\n'
            'player.RestoreAV RadiationRads 1000\nRestoreAv RadiationRads r\nset r to who.GetAV RadiationRads\nend\n')
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', body, 'Actor', 'T')
    assert 'GlobalVariable Property TES4Rads Auto' in out and 'r = TES4Rads.GetValue()' in out
    assert 'TES4Rads.Mod(-(1000))' in out and 'TES4Rads.Mod(-(r))' in out
    assert 'who.GetActorValue' not in out and out.count('TES4Rads.GetValue()') == 1


def test_the_meter_movie_names_what_the_runtime_sets():
    """The runtime writes Meter.Pointer._x, Meter._alpha, Meter.Label.text and Meter.Gain.text."""
    raw = rads_meter_movie(Image.new('RGBA', (512, 128), (255, 255, 255, 255)),
                           Image.new('RGBA', (64, 32), (255, 255, 255, 255))).serialize(compress=False)
    assert raw[:3] == b'FWS' and all(name in raw for name in (b'Meter\x00', b'Pointer\x00', b'Gain\x00', b'Label\x00'))


def test_the_players_endurance_gives_base_resistance():
    """`(Endurance - 1) x 2`: FalloutNV.esm's Player (Endurance 5) starts at 8% rad resistance.

    See: docs/commentary/tes_runtime_radiation.md#settings
    """
    settings = {'fAVDRadResistEnduranceOffset': -1.0, 'fAVDRadResistEnduranceMult': 2.0}
    player = {'NPC_': [{'FormID': '00000007', 'DATA.Endurance': '5'}, {'FormID': '00000123', 'DATA.Endurance': '9'}]}
    assert rad.base_resistance(player, None, settings) == 8.0
    assert rad.base_resistance({}, None, settings) == 0.0


def test_get_radiation_level_reads_the_exposure_global(made):
    """Condition 503 and the script command both read TES4RadExposure, which the runtime writes each tick.

    See: docs/commentary/tes_runtime_radiation.md#scripts-and-conditions
    """
    globals_, _ = made
    raw = struct.pack('<B3xf', 0x20, 1.0) + struct.pack('<HHIIII', 503, 0, 0, 0, 0, 0)
    out = conditions.convert_ctda(raw, offset=0)
    assert struct.unpack_from('<H2xI', out, 8) == (conditions.FUNC_GET_GLOBAL_VALUE, globals_['TES4RadExposure'])
    body = 'scn T\nfloat r\nbegin GameMode\nset r to player.GetRadiationLevel\nend\n'
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', body, 'Actor', 'T')
    assert 'r = TES4RadExposure.GetValue()' in out


def test_radioactive_water_lists_where_it_lies():
    """A water irradiates by its actor effect; a worldspace, an own-water cell and a placed volume of it are listed.

    See: docs/commentary/tes_runtime_radiation.md#water
    """
    export = {'MGEF': _EXPORT['MGEF'],
              'SPEL': [{'FormID': '00000AAA', 'EffectCount': '1', **_effect(0, 'DamageRadiationLevel', 10, 54)}],
              'WATR': [{'FormID': '00000B01', 'XNAM.ActorEffect': '00000AAA'}, {'FormID': '00000B02'}],
              'WRLD': [{'FormID': '00000C01', 'NAM2.Water': '00000B01', 'DNAM.DefaultWaterHeight': '-100.0'}],
              'CELL': [{'FormID': '00000D01', 'DATA.Flags': '2', 'ParentWRLD': '00000C01', 'XCWT.Water': '00000B02'},
                       {'FormID': '00000D02', 'DATA.Flags': '3', 'XCWT.Water': '00000B01', 'XCLW.WaterHeight': '5.0'},
                       {'FormID': '00000D03', 'DATA.Flags': '2', 'ParentWRLD': '00000C01',
                        'XCLW.WaterHeight': '3.4028234663852886e+38'}],
              'ACTI': [{'FormID': '00000E02', 'WNAM.WaterType': '00000B01'}],
              'PWAT': [{'FormID': '00000E01', 'DNAM.Water': '00000B01', 'OBND.X1': '-10', 'OBND.Y1': '-10',
                        'OBND.Z1': '-5', 'OBND.X2': '10', 'OBND.Y2': '10', 'OBND.Z2': '5'}],
              'REFR': [{'FormID': '00000F01', 'NAME': '00000E01', 'XSCL.Scale': '2.0'},
                       {'FormID': '00000F02', 'NAME': '00000E02'}]}
    form = lambda fid: {'id': f'{fid & 0xFFFFFF:06X}'}
    side = water.water_sidecar(export, None, {'fSwimRadiationDamageMult': 0.5, 'fWadeRadiationDamageMult': 0.1}, form)
    assert side['worlds'] == [{'id': '000C01', 'rads': 10, 'height': -100.0}]
    assert side['cells'] == [{'id': '000D01', 'rads': 0, 'height': -100.0}, {'id': '000D02', 'rads': 10, 'height': 5.0}]
    assert side['volumes'] == [{'id': '000F01', 'rads': 10, 'box': [-20.0, -20.0, -10.0, 20.0, 20.0, 10.0]}]


def test_an_explosion_with_radiation_places_its_burst(monkeypatch):
    """The EXPL's placed object is a model-less ACTI carrying TES4_RadiationBurst with the blast's radiation.

    See: docs/commentary/tes_runtime_radiation.md#explosions
    """
    seen = []
    monkeypatch.setattr(burst, 'build_vmad_object_script', lambda *args: seen.append(args) or b'V')
    writer = _Writer()
    rec = {'FormID': '00012345', 'EditorID': 'NukeExplosion', 'DATA.RadiationLevel': '300.0',
           'DATA.RadiationDissipation': '30.0', 'DATA.RadiationRadius': '2000.0'}
    fid = burst.burst_object(writer, rec)
    assert fid and [sig for sig, _ in writer.added] == ['ACTI'] and b'TES4RadBurstNukeExplosion' in writer.added[0][1]
    assert seen[0][0] == 'TES4_RadiationBurst' and seen[0][2]['Level'] == ('float', 300.0)
    assert burst.burst_object(writer, {**rec, 'DATA.RadiationLevel': '0'}) == 0


def test_a_water_source_drinks_its_waters_spell(monkeypatch):
    """A sink (ACTI with a water type) gets TES4_WaterSource with its water's actor effect; a plain activator none.

    See: docs/commentary/tes_runtime_radiation.md#drinking
    """
    added = []
    monkeypatch.setattr(source, 'add_object_script', lambda *args: added.append(args))
    export = {'WATR': [{'FormID': '00000B01', 'XNAM.ActorEffect': '00000AAA'}],
              'ACTI': [{'FormID': '00000E01', 'WNAM.WaterType': '00000B01'}, {'FormID': '00000E02'}]}
    assert source.attach_water_sources(export, None) == 1
    assert added == [(0xE01, 'TES4_WaterSource', {'Drink': 0xAAA})]
