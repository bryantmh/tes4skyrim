"""Fallout 3 intro fixes: corpses on the base, the aggro radius, authored refraction and clamp.

See: docs/commentary/tes5_import_actors.md#fallout-starts-dead
"""

import struct

import pytest

from asset_convert.nif import nif_converter
from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.geometry_shader import _effect_emissive, _set_emissive
from asset_convert.nif.shaders import collect_shader_inputs
from asset_convert.nif.uv_transform import apply_static_uv
from tes5_import.actors import starts_dead as sd
from tes5_import.record_types import equipment, race_falloutnv as rf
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


def _emissive(mult, animated=False):
    """A material of emissive 0.05 with `mult`, its multiplier animated or not."""
    mat = NifFormat.NiMaterialProperty()
    mat.emissive_color.r = mat.emissive_color.g = mat.emissive_color.b = 0.05
    mat.emit_multi = mult
    if animated:
        mat.controller = NifFormat.BSMaterialEmittanceMultController()
    return collect_shader_inputs(_strips(mat), [])


def test_fallout_emissive_multiplier_scales_the_glow():
    """Victor's face is 0.05 x 30 on either shader; a still 0 means no glow, an animated one rests lit."""
    lit, unlit = NifFormat.BSLightingShaderProperty(), NifFormat.BSEffectShaderProperty()
    si = _emissive(30.0)
    _set_emissive(lit, lit.shader_flags_1, si)
    assert lit.shader_flags_1.slsf_1_own_emit == 1 and lit.emissive_multiple == 30.0
    assert _effect_emissive(unlit, si) == pytest.approx((0.05, 0.05, 0.05))
    _set_emissive(lit, lit.shader_flags_1, _emissive(0.0))
    assert lit.shader_flags_1.slsf_1_own_emit == 0
    assert _effect_emissive(unlit, _emissive(0.0)) is None and unlit.emissive_color.r == 1.0
    assert _emissive(0.0, animated=True).emissive_mult == 1.0
    assert collect_shader_inputs(_strips(NifFormat.NiMaterialProperty()), []).emissive_mult == 1.0


def test_fallout_child_race_and_its_clothing(fallout):
    """A race with Fallout's child flag copies Skyrim's child race; every armature fits children and elders."""
    rf.register_races({'RACE': [{'FormID': '000042C4', 'DATA.Flags': '4', 'MalePart[0].Model': 'HeadChild.NIF'},
                                {'FormID': '000038E5', 'DATA.Flags': '1', 'MalePart[0].Model': 'HeadHuman.NIF'}]}, None)
    kinds = sorted(race.vanilla for race in rf.races().values())
    assert kinds == sorted((rf.NORD, rf.NORD_CHILD))
    worn = equipment._arma_races(None, False)
    assert all(struct.pack('<I', child) in worn for child in rf.WEARER_RACES)


def test_fallout_npc_health_formula():
    """Base Health + Endurance x 5 + (Level - 1) x 5; a PC Level Mult NPC takes no level term."""
    assert npc_health({'DATA.BaseHealth': '10', 'DATA.Endurance': '6', 'ACBS.Level': '5', 'ACBS.Flags': '0'}) == 60
    assert npc_health({'DATA.BaseHealth': '100', 'DATA.Endurance': '4', 'ACBS.Level': '1000',
                       'ACBS.Flags': str(0x80)}) == 120


@pytest.mark.parametrize('name, expected', [
    (b'refractF 40 10', (True, True)), (b'Refract', (True, False)), (b'Refraction', (False, True))])
def test_tes4_refraction_reads_the_first_word_of_the_material(name, expected):
    """`Refract` and `RefractF` mark the surface whatever follows the space; other names do not."""
    material = NifFormat.NiMaterialProperty()
    material.name = name
    si = collect_shader_inputs(_strips(material), [])
    assert (si.is_refraction, si.fire_refraction) == expected
