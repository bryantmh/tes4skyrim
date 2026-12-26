"""The overhaul's plugin on a converted Redguard.esm.

See: docs/commentary/assets_redguard_visual_overhaul.md#overhaul-plugin
"""
import json
import struct
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.plugin_masters import get_masters_from_binary
from tes4_export.redguard_overhaul_plugin import CHANGES, OverhaulPlugin
from tes5_import.base.tes5_reader import records
from tes5_import.base.writer import PluginWriter, pack_record, pack_string_subrecord, pack_subrecord
from tes5_import.redguard_overhaul_import import import_overhaul


def form(fid: int) -> bytes:
    """A FormID as a subrecord holds it."""
    return struct.pack('<I', fid)


def redguard(folder: Path) -> Path:
    """A converted Redguard.esm of one person, one chest and one form list."""
    writer = PluginWriter(masters=['Skyrim.esm'], is_esm=True, description='')
    writer.add_record('NPC_', pack_record('NPC_', 0x01000801, 0, pack_string_subrecord('EDID', 'RGDRAM') + pack_subrecord('DOFT', form(0xAD23E))
                                          + pack_subrecord('NAM5', b'zz')))
    writer.add_record('CONT', pack_record('CONT', 0x01000802, 0, pack_string_subrecord('EDID', 'RGChest') + pack_subrecord('COCT', form(1))
                                          + pack_subrecord('CNTO', form(0xF) + form(5)) + pack_subrecord('DATA', b'z')))
    writer.add_record('FLST', pack_record('FLST', 0x01000803, 0, pack_string_subrecord('EDID', 'RGStartClothes') + pack_subrecord('LNAM', form(0x5B6A1))))
    (folder / 'Redguard.esm').mkdir()
    writer.write(str(folder / 'Redguard.esm' / 'Redguard.esm'))
    return folder / 'Redguard.esm' / 'Redguard.esm'


def exported(folder: Path, person: str = '00000801') -> Path:
    """The export of a plugin with one garment, worn by `person`, sold and started with."""
    made = OverhaulPlugin(SimpleNamespace(masters=[], form_id=lambda key: '00000900'))
    fid = made.form_id('clothes:hat')
    made.out['CLOT'].append((fid, ['EditorID=RGClothes_hat', 'FULL=Hat', 'BMDT.BipedFlags=1', 'BMDT.GeneralFlags=0', 'DATA.Value=3', 'DATA.Weight=1',
                                    'Male.WorldModel.MODL=worn\\\\hat_gnd.nif']))
    made.outfits, made.stock, made.lists = {person: [fid]}, {'00000802': {fid: 2}}, {'00000803': [fid]}
    records = folder / 'export' / 'Redguard.esm'
    records.mkdir(parents=True)
    (records / '_HEADER.txt').write_text('IsESM=1\n', 'utf-8')
    made.write(records, 'Redguard.esm')
    return records / 'Redguard Visual Overhaul.esp'


def test_only_the_changed_field_differs(tmp_path):
    """The person's outfit, the chest's contents and the list are the garment's; every other byte is Redguard.esm's."""
    out = tmp_path / 'made.esp'
    import_overhaul(exported(tmp_path), redguard(tmp_path), out, tmp_path)
    raw = out.read_bytes()
    assert get_masters_from_binary(str(out)) == ['Skyrim.esm', 'Redguard.esm']
    found = {rec.sig: rec for rec in records(raw, b'NPC_', b'CONT', b'FLST', b'OTFT', b'ARMO')}
    hat = form(found[b'ARMO'].form_id)
    assert found[b'ARMO'].string(b'MOD2').lower().startswith('redguard')
    assert found[b'ARMO'].form_id == 0x02000900
    assert found[b'NPC_'].form_id == 0x01000801 and found[b'OTFT'].sub(b'INAM') == hat
    assert list(found[b'NPC_'].subs())[1:] == [(b'DOFT', form(found[b'OTFT'].form_id)), (b'NAM5', b'zz')]
    assert list(found[b'CONT'].subs())[1:] == [(b'COCT', form(2)), (b'CNTO', form(0xF) + form(5)), (b'CNTO', hat + form(2)), (b'DATA', b'z')]
    assert list(found[b'FLST'].subs())[1:] == [(b'LNAM', hat)]


def test_a_person_redguard_lacks_is_an_error(tmp_path):
    """A plugin exported from another version of Redguard than the converted one is refused."""
    with pytest.raises(ValueError, match='00000899|01000899'):
        import_overhaul(exported(tmp_path, '00000899'), redguard(tmp_path), tmp_path / 'made.esp', tmp_path)


def test_the_changes_are_a_file(tmp_path):
    """Whom the plugin dresses is written beside its records."""
    assert json.loads((exported(tmp_path) / CHANGES).read_text('utf-8'))['outfits'] == {'00000801': ['01000900']}
