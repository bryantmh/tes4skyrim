"""The mods packed beside a converted game: their dummy plugin, their archives, and undoing both.

See: docs/commentary/asset_convert_bsa.md#shared-mods
"""
import struct

import pytest

import output_layout
from asset_convert.sources import mod_pack, output_files
from asset_convert.sources.bsa_extract import iter_bsa
from core.plugin_masters import get_masters_from_binary

MESH, TEXTURE = 'meshes/tes4/bowl.nif', 'textures/tes4/remaster/bowl.dds'


@pytest.fixture
def mod(tmp_path, monkeypatch):
    """A loose mod folder without a plugin."""
    monkeypatch.setattr(output_layout, 'LEDGER_EXPORT', tmp_path / 'ledger')
    folder = tmp_path / 'out' / 'Oblivion Remastered Items'
    for rel in (MESH, TEXTURE):
        (folder / rel).parent.mkdir(parents=True)
        (folder / rel).write_bytes(rel.encode() * 50)
    output_files.forget()
    return folder


def _names(folder):
    """Every file in the folder."""
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob('*') if p.is_file())


def test_a_mod_without_a_plugin_gets_a_light_one_after_its_game(mod):
    """Only the plugin and one archive holding every byte are left; the plugin has no records."""
    assert mod_pack.pack_remaster('oblivion.ESM', {}, mod.parent)
    assert _names(mod) == [f'{mod.name}.bsa', f'{mod.name}.esp']
    assert {p.replace(chr(92), '/'): raw for p, raw in iter_bsa(mod / f'{mod.name}.bsa')} == {
        rel: rel.encode() * 50 for rel in (MESH, TEXTURE)}
    plugin = mod / f'{mod.name}.esp'
    raw = plugin.read_bytes()
    size, flags = struct.unpack_from('<II', raw, 4)
    assert flags == mod_pack.LIGHT and len(raw) == 24 + size
    assert get_masters_from_binary(str(plugin)) == ['Skyrim.esm', 'Oblivion.esm']


def test_a_mod_waiting_for_its_own_plugin_stays_loose(mod):
    """Without masters no dummy is made: the overhaul's plugin comes with the import."""
    assert mod_pack.pack_mod(mod, {})
    assert _names(mod) == [MESH, TEXTURE]


def test_loose_copies_stay_when_the_config_keeps_them(mod):
    """`--keep-loose` holds for these mods too."""
    assert mod_pack.pack_mod(mod, {'deleteLooseAfterPack': False}, ['Skyrim.esm'])
    assert {MESH, TEXTURE, f'{mod.name}.bsa'} <= set(_names(mod))


def test_a_rebuilt_file_replaces_its_archived_copy_and_the_rest_is_kept(mod):
    """A later run writes only what changed, as the hybrid assets do."""
    mod_pack.pack_mod(mod, {}, ['Skyrim.esm'])
    (mod / MESH).parent.mkdir(parents=True)
    (mod / MESH).write_bytes(b'new')
    mod_pack.pack_mod(mod, {}, ['Skyrim.esm'])
    assert output_files.read_bytes(mod / MESH) == b'new'
    assert output_files.read_bytes(mod / TEXTURE) == TEXTURE.encode() * 50
    assert _names(mod) == [f'{mod.name}.bsa', f'{mod.name}.esp']


def test_unpacking_leaves_out_what_is_removed(mod):
    """The rest is loose again and no archive or record of one is left."""
    mod_pack.pack_mod(mod, {}, ['Skyrim.esm'])
    mod_pack.unpack_mod(mod, [mod / MESH])
    assert _names(mod) == [f'{mod.name}.esp', TEXTURE]
    assert not output_layout.ledger_file(mod, output_files.MANIFEST_NAME).exists()
