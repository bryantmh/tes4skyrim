"""Shared worn variants. See docs/commentary/asset_convert_armor.md#first-person-meshes."""
import io

import pytest

from asset_convert.character import wearable_plan as plan
from asset_convert.nif import wearable_variants as variants


@pytest.mark.parametrize('flags, suffixes', [
    ([64], ['']),
    ([124], ['_0', '_1']),
    ([64, 124], ['', '_0', '_1']),
    ([124, 64], ['', '_0', '_1']),
])
def test_shared_biped_mesh(tmp_path, monkeypatch, flags, suffixes):
    """A ground model alone does not request a plain first-person copy."""
    records = [f'---RECORD_BEGIN---\nSignature=CLOT\nBMDT.BipedFlags={bits}\n'
               'Male.BipedModel.MODL=shared.nif\nMale.WorldModel.MODL=shared.nif\n---RECORD_END---\n'
               for bits in flags]
    (tmp_path / 'CLOT.txt').write_text(''.join(records), encoding='utf8')
    requests = plan.build_plan(tmp_path)
    seen = []
    monkeypatch.setattr(variants, '_write_weight1', lambda *args: b'heavy')
    monkeypatch.setattr(variants, 'record_scan_alias', lambda *args: None)
    monkeypatch.setattr(variants, '_write_first_person', lambda root, ext, worn: seen.extend(worn))
    meshes = tmp_path / 'meshes'
    meshes.mkdir()
    path = meshes / 'shared.nif'
    variants.write_weight_variants(None, io.BytesIO(b'plain'), path, path, meshes, requests, False, None)
    assert seen == [(suffix, b'heavy' if suffix == '_1' else b'plain') for suffix in suffixes]
