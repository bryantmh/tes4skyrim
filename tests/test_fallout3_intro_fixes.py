"""Fallout 3 intro fixes: corpses on the base, the aggro radius, authored refraction and clamp.

See: docs/commentary/tes5_import_actors.md#fallout-starts-dead
"""

import struct

import pytest

from asset_convert.nif import nif_converter
from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.shaders import collect_shader_inputs
from asset_convert.nif.uv_transform import apply_static_uv
from tes5_import.actors import starts_dead as sd
from tes5_import.record_types import race_falloutnv as rf
from tes5_import.record_types.actor_common import build_aidt
from tes5_import.record_types.actors_falloutnv import npc_health
from tes5_import.record_types.world import convert_ACHR
from tes5_import.record_types.world_falloutnv import register_fallout_source

assert nif_converter


@pytest.fixture
def fallout():
    """Mark this run's source as FO3/FNV, and clear it afterwards."""
    register_fallout_source({'TERM': [{}]})
    yield
    register_fallout_source({})


def test_fallout_dead_base_places_a_corpse(fallout):
    """A base with record flag 0x80000 puts Starts Dead on its placement; health is not read."""
    by_type = {'NPC_': [{'Signature': 'NPC_', 'FormID': '00000D2F', 'RecordFlags': str(0x80000),
                         'DATA.Health': '50'}],
               'ACHR': [{'Signature': 'ACHR', 'FormID': '00000D40', 'NAME': '00000D2F',
                         'RecordFlags': '1024', 'PosX': '0', 'PosY': '0', 'PosZ': '0',
                         'RotX': '0', 'RotY': '0', 'RotZ': '0'}]}
    sd.index_starts_dead(by_type, {})
    flags = struct.unpack_from('<I', convert_ACHR(by_type['ACHR'][0]), 8)[0]
    assert flags == 1024 | sd.STARTS_DEAD_FLAG


def test_fallout_aggro_radius_fills_all_three(fallout):
    """An Unaggressive radroach with the aggro flag and 256 units attacks on entry."""
    aidt = build_aidt({'AIDT.Aggression': '0', 'AIDT.Confidence': '1', 'AIDT.Assistance': '0',
                       'AIDT.AggroRadiusBehavior': '1', 'AIDT.AggroRadius': '256'})
    assert aidt[5] == 0 and aidt[6] == 1
    assert struct.unpack_from('<III', aidt, 8) == (256, 256, 256)


def _strips(*props):
    """A strips shape carrying `props`."""
    shape = NifFormat.NiTriStrips()
    shape.num_properties = len(props)
    shape.properties.update_size()
    for i, p in enumerate(props):
        shape.properties[i] = p
    return shape


def test_fallout_refraction_and_clamp_are_authored():
    """sf_refraction marks the surface with its own strength; the shader's clamp beats NiTexturing's."""
    pp = NifFormat.BSShaderPPLightingProperty()
    pp.shader_flags.sf_refraction = 1
    pp.refraction_strength = 0.04
    pp.texture_clamp_mode = 3
    pp.texture_set = NifFormat.BSShaderTextureSet()
    si = collect_shader_inputs(_strips(pp), [])
    assert si.is_refraction and si.refraction_strength == pytest.approx(0.04)
    assert si.clamp_mode == 3

    tex = NifFormat.NiTexturingProperty()
    tex.has_base_texture = True
    tex.base_texture.clamp_mode = 0
    shader = NifFormat.BSEffectShaderProperty()
    apply_static_uv(shader, tex.base_texture, si.clamp_mode)
    assert int(shader.texture_clamp_mode) & 0xFF == 3
    apply_static_uv(shader, tex.base_texture)
    assert int(shader.texture_clamp_mode) & 0xFF == 0


def test_fallout_child_race_and_its_clothing(fallout):
    """A Fallout child race takes its ethnicity's Skyrim child race; what children carry fits them."""
    assert rf.fallout_child_race(0x000042C4) == rf.SKYRIM_CHILD_RACES['Imperial']
    assert rf.fallout_child_race(0x000042C2) == rf.SKYRIM_CHILD_RACES['Nord']
    assert rf.fallout_child_race(0x000038E5) is None
    rf.register_child_wear({'NPC_': [{'RNAM.Race': '000042C4', 'ItemCount': '1', 'Item[0].FormID': '000A1B2C'}]})
    assert rf.child_wears({'FormID': '000A1B2C'}) and not rf.child_wears({'FormID': '000A1B2D'})


def test_fallout_npc_health_formula():
    """Base Health + Endurance x 5 + (Level - 1) x 5; a PC Level Mult NPC takes no level term."""
    assert npc_health({'DATA.BaseHealth': '10', 'DATA.Endurance': '6', 'ACBS.Level': '5', 'ACBS.Flags': '0'}) == 60
    assert npc_health({'DATA.BaseHealth': '100', 'DATA.Endurance': '4', 'ACBS.Level': '1000',
                       'ACBS.Flags': str(0x80)}) == 120
