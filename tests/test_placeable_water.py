"""FO3/FNV placeable water (PWAT) converts as a vanilla water activator over a water-shaded mesh.

See: docs/commentary/tes4_export_falloutnv.md#placeable-water
See: docs/commentary/asset_convert_shader.md#placeable-water
"""
import struct
from pathlib import Path

import pytest

from asset_convert.nif.nif_converter import convert_nif
from asset_convert.nif.sse_nif import NifFormat
from tes4_export.record_types.falloutnv import export_PLACEABLE_WATER
from tes4_export.tes4_reader import Record, Subrecord
from tes5_import.record_types.items import convert_ACTI

PUDDLE = Path('export/FalloutNV.esm/meshes/water_placeable/waterp1x1.nif')


def _subrecord_sigs(record: bytes) -> list:
    """The subrecord signatures of one packed TES5 record, in order."""
    sigs, pos = [], 24
    while pos < len(record):
        sig, size = struct.unpack_from('<4sH', record, pos)
        sigs.append(sig.decode())
        pos += 6 + size
    return sigs


def test_pwat_exports_its_water_and_flags():
    """DNAM's flags and WATR survive the export alongside the model."""
    subs = [Subrecord('EDID', b'NVCleanWater1x1\0'), Subrecord('MODL', b'Water_Placeable\\WaterP1x1.NIF\0'),
            Subrecord('DNAM', struct.pack('<II', 0x200, 0x1234))]
    lines = export_PLACEABLE_WATER(Record('PWAT', 0, 0, 0x11B9C6, subs))
    assert 'DNAM.Flags=512' in lines and 'DNAM.Water=00001234' in lines


def test_pwat_imports_as_a_water_activator():
    """PNAM WNAM FNAM in vanilla order; an activator without a water gets none of them."""
    rec = {'Signature': 'PWAT', 'FormID': '0011B9C6', 'EditorID': 'NVCleanWater1x1',
           'Model.MODL': 'Water_Placeable\\WaterP1x1.NIF', 'DNAM.Water': '00001234'}
    sigs = _subrecord_sigs(convert_ACTI(rec))
    assert sigs[-3:] == ['PNAM', 'WNAM', 'FNAM'] and 'FULL' not in sigs
    plain = _subrecord_sigs(convert_ACTI(dict(rec, Signature='ACTI', **{'DNAM.Water': None})))
    assert not {'PNAM', 'WNAM', 'FNAM'} & set(plain)


def test_puddle_mesh_gets_the_water_shader(tmp_path):
    """The FNV puddle's WaterShaderProperty becomes the shader every vanilla Water*.nif plane carries."""
    if not PUDDLE.exists():
        pytest.skip(f'{PUDDLE} not found')
    dst = tmp_path / 'waterp1x1.nif'
    assert convert_nif(str(PUDDLE), str(dst))['error'] is None
    data = NifFormat.Data()
    with open(dst, 'rb') as f:
        data.read(f)
    shaders = [b.bs_properties[0] for b in data.blocks if isinstance(b, NifFormat.NiGeometry)]
    assert shaders and all(isinstance(s, NifFormat.BSWaterShaderProperty) for s in shaders)
    water = shaders[0]
    assert water.water_shader_flags.swsf_1_water_toggle == 1 and water.water_direction == 0
    assert (water.uv_scale.u, water.uv_scale.v) == (1.0, 1.0)
