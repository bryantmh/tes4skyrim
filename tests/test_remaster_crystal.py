"""Oblivion Remastered's crystals as Skyrim draws them. See: docs/commentary/asset_convert_remaster.md#crystal"""
from pathlib import Path

import numpy as np
import pytest

from asset_convert.nif.shape_export import lighting
from asset_convert.remaster import bake, crystal_paint
from asset_convert.remaster.crystal import Crystal, crystal
from asset_convert.remaster.materials import srgb

#: One layer that covers the surface with ColorB wherever its noise is white, seen straight on.
LAYER = {'FirstLayer_TilingOffset': (2.0, 2.0, 0.0, 0.0), 'FirstLayerMap_Channel': (1.0, 0.0, 0.0, 0.0),
         'FirstLayer_ColorA': (0.0, 0.2, 0.0, 1.0), 'FirstLayer_ColorB': (0.0, 0.6, 0.0, 1.0), 'FirstLayer_Intensity': (1.0,),
         'FirstLayer_FresnelExponent': (1.0,), 'FirstLayer_HeightRatioInput': (0.2,), 'FirstLayer_BumpHeight': (0.0,)}
#: The textures of a crystal, by setting.
MAPS = {'BaseColor Map': 'a/T_gem_D', 'NNR Map': 'a/T_gem_NNR', 'EmissiveLayerMap_Override': 'T_noise'}


def _gem(monkeypatch, noise: float) -> Crystal:
    """A gem of dark red, with LAYER over it whose noise is `noise` everywhere."""
    values = {'a/t_gem_d': (0.2, 0.0, 0.0, 1.0), 'a/t_gem_nnr': (0.5, 0.5, 0.25, 0.0), 't_noise': (noise,) * 4}
    monkeypatch.setattr(crystal_paint, 'sampled', lambda file, places, step: np.tile(np.float32(values[file]), (len(places), 1)))
    return crystal(MAPS, LAYER, b'EmissiveLayerMap_Override')


def test_skyrims_mix_shows_what_the_game_draws(monkeypatch):
    """Green inside seen straight on, more of the red surface toward the edge, on the line nearest to the game's colors."""
    look = _gem(monkeypatch, 1.0)
    files = {name.lower(): name.lower() for name in look.textures}
    painter = crystal_paint.Painter(look, files, 4, slice(0, 4))
    outer, bumps, rough, mirror, inner = crystal_paint.crystal_pages(look, files, 4)
    assert outer.shape == inner.shape == (4, 4, 4) and np.allclose(rough, 0.25) and np.allclose(mirror, 1)
    assert np.allclose(bumps[0, 0], [127.5, 127.5, 255], atol=0.01)
    for facing in (0.3, 0.6, 0.9):
        share = facing * (1 - outer[0, 0, 3] / 255)
        drawn = outer[0, 0, :3] * (1 - share) + inner[0, 0, :3] * share
        assert np.abs(drawn - srgb(painter.seen(facing)[0][0, 0]) * 255).max() < 20
    assert inner[0, 0, 1] > 150 > outer[0, 0, 1]


def test_an_empty_layer_leaves_the_surface(monkeypatch):
    """Without noise there is nothing inside: the gem is its own color from everywhere."""
    look = _gem(monkeypatch, 0.0)
    files = {name.lower(): name.lower() for name in look.textures}
    outer, *_, inner = crystal_paint.crystal_pages(look, files, 4)
    red = float(srgb(np.array(0.2)) * 255)
    assert np.allclose(outer[..., :3], [red, 0, 0], atol=0.5) and np.allclose(inner[..., :3], [red, 0, 0], atol=0.5)


def test_a_stone_that_flickers_or_names_no_noise_is_refused():
    """Skyrim cannot flicker a crystal, and a layer without its noise would be a guess."""
    with pytest.raises(ValueError, match='flickers'):
        crystal(MAPS, {**LAYER, 'CustomEmissiveIntensity': (1.0,)}, b'EmissiveLayerMap_Override')
    with pytest.raises(ValueError, match='textures'):
        crystal(MAPS, LAYER, b'')


def test_a_crystal_is_set_up_as_vanillas(monkeypatch):
    """The inner layer lies as deep as the game's deepest, 0.2 * 0.5 over two repeats."""
    look = _gem(monkeypatch, 1.0)
    folder = Path('textures') / 'remaster'
    shader = crystal_paint.layered(lighting(folder, 'gem', False, 60.0, 1.0), folder, 'gem', crystal_paint.thickness(look))
    assert shader.skyrim_shader_type == 11 and shader.shader_flags_2.slsf_2_multi_layer_parallax
    assert np.isclose(shader.parallax_inner_layer_thickness * crystal_paint.SKYRIM_SHIFT, 0.05)
    assert bytes(shader.texture_set.textures[6]).endswith(b'gem_i.dds')
    assert bake.contrasted(np.array([0.5]), 3.0)[0] == 0.5
