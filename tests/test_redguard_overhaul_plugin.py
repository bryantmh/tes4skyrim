"""The overhaul's plugin on a converted Redguard.esm.

See: docs/commentary/assets_redguard_visual_overhaul.md#overhaul-plugin
"""
import json
import struct
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from core.plugin_masters import get_masters_from_binary
from tes4_export.redguard_overhaul import placed
from tes4_export.redguard_overhaul_plugin import CHANGES, OverhaulPlugin
from tes4_export.redguard_scenery import SCENERY, STREAM, WATER, export_scenery
from tes5_import.base.tes5_reader import records, walk
from tes5_import.base.text_reader import parse_export_directory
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


def island(folder: Path) -> Path:
    """A converted Redguard.esm of one worldspace cell with its land and a palm in it."""
    def group(kind: int, label: bytes, body: bytes) -> bytes:
        """A GRUP of `body`."""
        return b'GRUP' + struct.pack('<I4sII4x', 24 + len(body), label, kind, 0) + body

    palm = pack_record('REFR', 0x01000813, 0, pack_subrecord('NAME', form(0x01000810)) + pack_subrecord('DATA', bytes(24)))
    cell = pack_record('CELL', 0x01000812, 0, pack_subrecord('XCLC', bytes(12)))
    land = pack_record('LAND', 0x01000814, 0, pack_subrecord('VHGT', bytes(1096)) + pack_subrecord('BTXT', bytes(8)), compress=True)
    cell += group(6, form(0x01000812), group(9, form(0x01000812), land + palm))
    world = pack_record('WRLD', 0x01000811, 0, pack_string_subrecord('EDID', 'RGISLAND'))
    world += group(1, form(0x01000811), group(4, bytes(4), group(5, bytes(4), cell)))
    writer = PluginWriter(masters=['Skyrim.esm'], is_esm=True, description='')
    writer.add_record('STAT', pack_record('STAT', 0x01000810, 0x8000, pack_string_subrecord('EDID', 'RGPalm') + pack_subrecord('OBND', bytes(12))
                                          + pack_string_subrecord('MODL', 'redguard/palm.nif') + pack_subrecord('DNAM', bytes(8))))
    for i, name in enumerate(json.loads(SCENERY.read_text('utf-8'))['water']):
        writer.add_record('ACTI', pack_record('ACTI', 0x01000820 + i, 0, pack_string_subrecord('EDID', name) + pack_string_subrecord('MODL', 'redguard/old.nif')))
    writer.add_raw_group('WRLD', world)
    (folder / 'Redguard.esm').mkdir()
    writer.write(str(folder / 'Redguard.esm' / 'Redguard.esm'))
    return folder / 'Redguard.esm' / 'Redguard.esm'


def test_scenery_stands_in_redguards_cells_and_palms_become_trees(tmp_path):
    """Every placement is a reference in its cell, aloe gives the game's ingredient, a palm's reference names a TREE
    in its model, the moat's water its wider models, and the ground takes its new shape."""
    ids = iter(range(0x900, 0x4000))
    waters = json.loads(SCENERY.read_text('utf-8'))['water']
    streams = [(f'{0x820 + i:08X}', [f'EditorID={name.replace(WATER, STREAM)}']) for i, name in enumerate(waters)]
    run = SimpleNamespace(masters=[], form_id=lambda key: f'{next(ids):08X}', out={'ACTI': streams, 'INGR': [('00000820', ['EditorID=RGItem44Aloe'])],
                               'LAND': [('00000814', ['ParentCELL=00000812'])]},
                          statics={('ISLAND', 'PALMTR01'): '00000810', ('ISLAND', 'ROCK1'): '00000899'})
    run.library = SimpleNamespace(scene=lambda name: SimpleNamespace(walk_maps=[([(0, 0, 0), (100, 0, 0)], {(0, 1)})]))
    run.out['PGRD'] = []
    run.overhaul = OverhaulPlugin(run)
    export_scenery(run, SimpleNamespace(cell_at=lambda at: '00000812', land=np.zeros((513, 513)), offset=(0, 0, 0), reach=0, world='00000811',
                                        ground=lambda heights, bare, x, y: ['DATA.Flags=29', f'VHGT={"01" * 1096}', 'ParentCELL=00000812']))
    folder = tmp_path / 'export' / 'Redguard.esm'
    folder.mkdir(parents=True)
    (folder / '_HEADER.txt').write_text('IsESM=1\n', 'utf-8')
    run.overhaul.write(folder, 'Redguard.esm')
    out = tmp_path / 'made.esp'
    import_overhaul(folder / 'Redguard Visual Overhaul.esp', island(tmp_path), out, tmp_path)
    found = [(rec, stack.cell) for rec, stack in walk(out.read_bytes(), b'REFR', b'TREE', b'FLOR', b'STAT', b'LAND', b'ACTI')]
    shown = [rec.string(b'MODL') for rec, _ in found if rec.sig == b'ACTI']
    assert shown == [f'redguard{chr(92)}scenery{chr(92)}{name}.nif' for name in waters]
    tree = next(rec for rec, _ in found if rec.sig == b'TREE')
    refs = {rec.form_id: (rec, cell) for rec, cell in found if rec.sig == b'REFR'}
    assert refs[0x01000813][0].sub(b'NAME') == form(tree.form_id) and tree.string(b'MODL') == 'redguard/palm.nif'
    land = next(rec for rec, _ in found if rec.sig == b'LAND')
    assert land.form_id == 0x01000814 and land.sub(b'VHGT') == bytes([1]) * 1096
    paths = parse_export_directory(str(folder / 'Redguard Visual Overhaul.esp'), type_filter={'PGRD'})
    assert len(paths) == 1 and int(paths[0]['DATA.PointCount']) == 2 + len(json.loads(SCENERY.read_text('utf-8'))['walk']['points'])
    assert len(refs) == 1 + len(json.loads(SCENERY.read_text('utf-8'))['placed'])
    assert {cell for _, cell in refs.values()} == {0x01000812}
    assert {rec.sub(b'PFIG') for rec, _ in found if rec.sig == b'FLOR'} == {form(0x01000820)}


def test_the_scenerys_models_keep_their_own_paths(tmp_path):
    """No scene of Redguard's holds them, so the pack's paths are where they go."""
    assert placed(['meshes/redguard/scenery/aloe01.nif'], tmp_path) == {'meshes/redguard/scenery/aloe01.nif': 'meshes/redguard/scenery/aloe01.nif'}


def test_a_person_redguard_lacks_is_an_error(tmp_path):
    """A plugin exported from another version of Redguard than the converted one is refused."""
    with pytest.raises(ValueError, match='00000899|01000899'):
        import_overhaul(exported(tmp_path, '00000899'), redguard(tmp_path), tmp_path / 'made.esp', tmp_path)


def test_the_changes_are_a_file(tmp_path):
    """Whom the plugin dresses is written beside its records."""
    assert json.loads((exported(tmp_path) / CHANGES).read_text('utf-8'))['outfits'] == {'00000801': ['01000900']}
