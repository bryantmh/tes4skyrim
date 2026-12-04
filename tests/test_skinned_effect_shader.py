"""A skinned shape drawn with BSEffectShaderProperty must carry SLSF1_Skinned, or it renders in bind pose.

See: docs/commentary/asset_convert_shader.md#skinned-effect-shapes
"""
from pathlib import Path

import pytest

from asset_convert.nif.nif_converter import convert_nif
from asset_convert.nif.sse_nif import NifFormat

FLAME_ATRONACH = Path('export/Oblivion.esm/meshes/creatures/flameatronach/flameatronach.nif')


def test_flame_atronach_effect_shape_is_skinned(tmp_path):
    """Every skinned shape of the converted flame atronach body sets SLSF1_Skinned, its fire layer included."""
    if not FLAME_ATRONACH.exists():
        pytest.skip(f'{FLAME_ATRONACH} not found')
    dst = tmp_path / 'flameatronach.nif'
    assert convert_nif(str(FLAME_ATRONACH), str(dst), creature=True)['error'] is None
    data = NifFormat.Data()
    with open(dst, 'rb') as f:
        data.read(f)
    shaders = [b.bs_properties[0] for b in data.blocks
               if isinstance(b, NifFormat.NiGeometry) and b.skin_instance]
    assert any(isinstance(s, NifFormat.BSEffectShaderProperty) for s in shaders)
    assert all(s.shader_flags_1.slsf_1_skinned == 1 for s in shaders)
