"""Integrated split skins and outfits. See docs/commentary/asset_convert_armor.md#body-slot-layout."""
import struct
from types import SimpleNamespace

from asset_convert.sources import skyrim_assets
from output_layout import includes_body_slots
from tes5_import.base.tes5_reader import subrecords
from tes5_import.base.writer import (PluginWriter, pack_formid_subrecord, pack_record,
                                     pack_string_subrecord, pack_tes4_header, pack_top_group)
from tes5_import.pipeline_finalize import _embed_body_slots
from tools.creature import patch_body_slots as slots


def _vanilla(path):
    """A synthetic torso, a skin using it, a shirt and a race with first-person hands."""
    torso = pack_formid_subrecord('BOD2', 4)
    model = pack_string_subrecord('MOD2', 'malebody_1.nif')
    addon = pack_record('ARMA', 0x900, 0, pack_string_subrecord('EDID', 'Torso') + torso + model)
    skin = pack_record('ARMO', 0x901, 0, torso + pack_formid_subrecord('MODL', 0x900))
    shirt = pack_record('ARMO', 0x902, 0, torso)
    race = pack_record('RACE', 0x903, 0, pack_formid_subrecord('BOD2', 8) + pack_formid_subrecord('WNAM', 0x901))
    path.write_bytes(pack_tes4_header([], 7, author='Test') + pack_top_group('RACE', race)
                     + pack_top_group('ARMO', skin + shirt) + pack_top_group('ARMA', addon))


def _sample(tmp_path, monkeypatch):
    """Exercise the import phase with only Skyrim's mesh generation substituted."""
    _vanilla(tmp_path / 'Skyrim.esm')
    monkeypatch.setattr(skyrim_assets, 'find_skyrim_data', lambda: str(tmp_path))
    monkeypatch.setattr(slots, 'write_split_meshes', lambda root: [root])
    return SimpleNamespace(writer=PluginWriter(['Skyrim.esm']), plugin_out_dir=str(tmp_path),
                           by_type={'CLOT': [{}], 'ARMO': [{}]})


def test_master_owns_its_split_addons(tmp_path, monkeypatch):
    """Every new skin reference resolves to an addon in this master, never a patch."""
    st = _sample(tmp_path, monkeypatch)
    _embed_body_slots(st, str(tmp_path), True)
    records = {struct.unpack_from('<I', b, 12)[0]: b for b in st.writer.top_records()}
    links = {struct.unpack('<I', data)[0] for sig, data in subrecords(records[0x901][24:]) if sig == b'MODL'}
    assert len(links) == 3 and 0x900 in links
    assert all(records[fid][:4] == b'ARMA' and fid >> 24 == 1 for fid in links - {0x900})
    assert st.writer.masters == ['Skyrim.esm']
    assert pack_formid_subrecord('BOD2', 4 | (1 << 19)) in records[0x902]
    assert pack_formid_subrecord('BOD2', 8 | (7 << 27)) in records[0x903]
    assert not list(tmp_path.glob('*.esp'))


def test_children_and_other_formats_do_not_repeat_the_layout(tmp_path, monkeypatch):
    """A dependent plugin and a non-TES4 source both leave Skyrim alone."""
    st = _sample(tmp_path, monkeypatch)
    _embed_body_slots(st, str(tmp_path), False)
    st.writer = PluginWriter(['Skyrim.esm', 'Base.esm'])
    _embed_body_slots(st, str(tmp_path), True)
    assert not list(st.writer.top_records())
    st.writer = PluginWriter(['Skyrim.esm'])
    (tmp_path / '_HEADER.txt').write_text('Source=TES3\n', encoding='utf8')
    _embed_body_slots(st, str(tmp_path), True)
    assert not list(st.writer.top_records())


def test_embedded_mod_does_not_request_an_extra_plugin(tmp_path, monkeypatch):
    """Normal conversion and test builds agree even when an old patch remains on disk."""
    import convert_pipeline
    from tools.live import test_instance

    monkeypatch.setattr(test_instance, 'REPO', str(tmp_path))
    output = tmp_path / 'output'
    (output / test_instance.BODY_SLOTS_PATCH).mkdir(parents=True)
    mods = ['Oblivion.esm']
    run = SimpleNamespace(output_dir=output, export_dir=None)
    assert not convert_pipeline._embedded_slots(mods, run)
    assert test_instance.body_patch_mods(mods) == [test_instance.BODY_SLOTS_PATCH]

    folder = output / mods[0]
    mesh = folder / 'meshes/actors/character/character assets/tes4/malebodylegs_0.nif'
    mesh.parent.mkdir(parents=True)
    mesh.touch()
    assert includes_body_slots(folder)
    assert convert_pipeline._embedded_slots(mods, run)
    assert test_instance.body_patch_mods(mods) == []
