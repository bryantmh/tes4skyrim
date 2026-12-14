"""Loose-file ownership: what a plugin names, overrides and textures it reaches.

See: docs/commentary/asset_convert_loose_files.md
"""

import struct
from pathlib import Path

from asset_convert.sources import asset_refs, loose_assets
from tes4_export.tes4_reader import Record, Subrecord

BS = chr(92)


def _write(root: Path, rel: str, data: bytes = b'x') -> Path:
    """Write `data` at `root`/`rel` (forward slashes) and return the path."""
    path = root.joinpath(*rel.split('/'))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _export(export_dir: Path, plugin: str, refs, masters=()) -> None:
    """A minimal export of `plugin`: its header and its asset references."""
    folder = export_dir / plugin
    folder.mkdir(parents=True, exist_ok=True)
    lines = [f'Master[{i}]={m}' for i, m in enumerate(masters)] + ['Flags=0']
    (folder / '_HEADER.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    asset_refs.write(folder, refs)


def _plugin(data: Path, name: str) -> None:
    """A TES4-family plugin file in `data` (only its magic is read)."""
    _write(data, name, b'TES4' + b'\x00' * 20)


def test_strings_in_reads_paths_from_subrecords_and_script_text():
    """A NUL-terminated path, a quoted script path and an unquoted one after a command."""
    got = set(asset_refs.strings_in('Meshes/Foo/Bar.NIF\x00'))
    got |= set(asset_refs.strings_in('begin x\nSay "Vo/a b.mp3" "hi"\nStreamMusic Special/c.mp3\nend'))
    assert 'meshes' + BS + 'foo' + BS + 'bar.nif' in got
    assert 'vo' + BS + 'a b.mp3' in got
    assert 'special' + BS + 'c.mp3' in got


def test_record_keys_joins_bare_names_to_the_model_folder_and_keeps_sound_folders():
    """Creature parts are relative to the model; an extensionless SOUN FNAM names a folder."""
    crea = Record('CREA', 0, 0, 1, [Subrecord('MODL', b'Creatures\\Wolf\\Skeleton.nif\x00'),
                                    Subrecord('NIFZ', b'Wolf.nif\x00Tail.nif\x00')])
    soun = Record('SOUN', 0, 0, 2, [Subrecord('FNAM', b'fx\\npc\\injured\\\x00')])
    decode = lambda data: data.decode('cp1252')
    keys = asset_refs.record_keys(crea, decode)
    assert BS.join(('creatures', 'wolf', 'tail.nif')) in keys
    assert asset_refs.record_keys(soun, decode) == {BS.join(('fx', 'npc', 'injured', ''))}


def test_naming_rules_add_morrowind_x_files_and_tes4_siblings():
    """Morrowind loads xname.nif/.kf; TES4 loads _far.nif and _n/_g maps; .tga resolves as .dds."""
    tes3 = asset_refs.variants('r' + BS + 'mount.nif', tes3=True)
    assert 'r' + BS + 'xmount.kf' in tes3
    tes4 = asset_refs.variants('rock.nif', tes3=False) + asset_refs.variants('a.tga', tes3=False)
    assert {'rock_far.nif', 'a.dds', 'a_n.dds', 'a_g.dds'} <= set(tes4)


def test_ownership_names_overrides_voices_and_masters(tmp_path):
    """Named by the plugin and no master; claimed-archive overrides; its own voice folder."""
    data, export = tmp_path / 'Data', tmp_path / 'export'
    _plugin(data, 'Master.esm')
    _plugin(data, 'Mine.esp')
    for rel in ('Meshes/shared.nif', 'Meshes/Mine/new.nif', 'Meshes/Mine/new_far.nif',
                'Textures/other_mod.dds', 'Sound/Voice/Mine.esp/Imperial/a.mp3',
                'Sound/Voice/Other.esp/b.mp3'):
        _write(data, rel)
    _export(export, 'Master.esm', ['shared.nif'])
    _export(export, 'Mine.esp', ['shared.nif', 'mine' + BS + 'new.nif'], ['Master.esm'])
    index = loose_assets.loose_index(data)
    masters = loose_assets.master_claims(str(export / 'Mine.esp'), export, False)
    claimed = {BS.join(('textures', 'other_mod.dds')): 'Mine.bsa'}
    owned = loose_assets.owned_keys('Mine.esp', index, claimed, masters, False,
                                    asset_refs.read(export / 'Mine.esp'))
    assert owned == {BS.join(('meshes', 'mine', 'new.nif')), BS.join(('meshes', 'mine', 'new_far.nif')),
                     BS.join(('textures', 'other_mod.dds')),
                     BS.join(('sound', 'voice', 'mine.esp', 'imperial', 'a.mp3'))}


def _tes3_record(sig: bytes, *subs) -> bytes:
    """One TES3 record: header, then (sig, data) subrecords."""
    body = b''.join(s + struct.pack('<I', len(d)) + d for s, d in subs)
    return sig + struct.pack('<III', len(body), 0, 0) + body


def test_ensure_collects_from_the_binary_once_when_the_export_predates_it(tmp_path):
    """A master exported before the collection is read from its binary, and the result kept."""
    binary = tmp_path / 'Old.esm'
    binary.write_bytes(_tes3_record(b'TES3', (b'HEDR', b'\x00' * 300))
                       + _tes3_record(b'STAT', (b'NAME', b'rock\x00'), (b'MODL', b'Ex\\Rock.NIF\x00')))
    folder = tmp_path / 'export' / 'Old.esm'
    folder.mkdir(parents=True)
    assert asset_refs.ensure(folder, str(binary)) == {'ex' + BS + 'rock.nif'}
    binary.unlink()
    assert asset_refs.read(folder) == {'ex' + BS + 'rock.nif'}, 'kept for later runs'


def test_index_keys_are_case_folded_but_files_keep_their_real_names(tmp_path):
    """A lookup never depends on the filesystem folding case."""
    real = _write(tmp_path, 'MESHES/Foo/BAR.Nif')
    _write(tmp_path, 'Sound/Voice/X.esp/__folder_managed_by_vortex')
    _write(tmp_path, 'Sound/Voice/X.esp/a.lip')
    index = loose_assets.loose_index(tmp_path)
    assert index == {BS.join(('meshes', 'foo', 'bar.nif')): real}, 'no mod-manager marker, no .lip'


def test_texture_closure_finds_textures_inside_owned_meshes():
    """A length-prefixed texture path in mesh bytes claims a free loose texture."""
    mesh = b'\x00\x15\x00\x00\x00textures\\rock\\a.dds\x00' + b'Atextures\\b.dds'
    free = {BS.join(('textures', 'rock', 'a.dds')), BS.join(('textures', 'b.dds')), BS.join(('textures', 'c.dds'))}
    assert loose_assets.texture_closure([mesh], free, tes3=False) == free - {BS.join(('textures', 'c.dds'))}


def test_loose_music_belongs_to_the_masterless_plugin_only(tmp_path):
    """No record names a music file; the game's own masterless plugin owns the folder."""
    _write(tmp_path, 'Music/Explore/a.mp3')
    index = loose_assets.loose_index(tmp_path)
    music = {BS.join(('music', 'explore', 'a.mp3'))}
    assert loose_assets.owned_keys('Game.esm', index, {}, None, False, set()) == music
    assert loose_assets.owned_keys('Addon.esp', index, {}, set(), False, set()) == set()
