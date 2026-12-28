"""The source view: a plugin's assets read where the game reads them.

See: docs/plans/source_view.md
"""

import multiprocessing
import os
import shutil
import struct
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from asset_convert.nif import nif_converter_morrowind
from tests.test_bsa_extract_parallel import build_v104
from asset_convert.sources import (asset_refs, export_sources, mod_ingest, shared_index, source_files,
                                   source_registry, source_view)

BS = chr(92)


def _tes3_bsa(path: Path, files: dict) -> None:
    """Write a Morrowind-format archive holding `files` {stored path: bytes}."""
    names = list(files)
    blobs = [files[n] for n in names]
    name_block = b''.join(n.encode('cp1252') + b'\x00' for n in names)
    name_offsets, pos = [], 0
    for n in names:
        name_offsets.append(pos)
        pos += len(n) + 1
    hash_offset = len(names) * 12 + len(name_block)
    table, data_pos = b'', 0
    for blob in blobs:
        table += struct.pack('<II', len(blob), data_pos)
        data_pos += len(blob)
    body = (table + b''.join(struct.pack('<I', o) for o in name_offsets) + name_block
            + b'\x00' * (8 * len(names)) + b''.join(blobs))
    path.write_bytes(struct.pack('<III', 0x100, hash_offset, len(names)) + body)


def _setup(tmp_path):
    """A Data folder with a plugin, its archive and a loose override; an export naming one loose file."""
    data, export = tmp_path / 'Data', tmp_path / 'export'
    data.mkdir()
    (data / 'Mod.esm').write_bytes(b'TES3' + b'\x00' * 12)
    _tes3_bsa(data / 'Mod.bsa', {'meshes\\A.nif': b'archived a', 'meshes\\B.nif': b'archived b'})
    for rel, body in (('Meshes/a.nif', b'loose a'), ('Meshes/c.nif', b'loose c'), ('Meshes/d.nif', b'nobody')):
        path = data.joinpath(*rel.split('/'))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    (export / 'Mod.esm').mkdir(parents=True)
    (export / 'Mod.esm' / '_HEADER.txt').write_text('Flags=1\n', encoding='utf-8')
    asset_refs.write(export / 'Mod.esm', ['c.nif'])
    return data, export


def _view(data, export):
    """The view of Mod.esm with `data` as its Data folder."""
    own = source_view.own_sources('Mod.esm', data, export)
    return source_view.SourceView('Mod.esm', own, [])


def test_loose_overrides_archive_and_named_loose_files_join(tmp_path):
    """Archive entries, a loose file over one of them, and a loose file the plugin names."""
    view = _view(*_setup(tmp_path))
    assert view.read_bytes('Meshes/A.NIF') == b'loose a'
    assert view.read_bytes('meshes' + BS + 'b.nif') == b'archived b'
    assert view.read_bytes('meshes' + BS + 'c.nif') == b'loose c'
    assert not view.exists('meshes' + BS + 'd.nif'), 'a loose file nobody names is not the plugin\'s'
    assert view.iter_owned('meshes', ('.nif',)) == [BS.join(('meshes', n)) for n in ('a.nif', 'b.nif', 'c.nif')]


def test_an_archives_only_view_reads_what_a_vanilla_install_reads(tmp_path, monkeypatch):
    """The archived entry beats its loose override, and a loose-only file is absent.

    See: docs/commentary/tes5_import_navmesh.md#published-cache-is-vanilla
    """
    data, export = _setup(tmp_path)
    _view(data, export)
    assert source_view.loose_overrides('Mod.esm', data, export, 'meshes' + BS) == (
        ['meshes' + BS + 'a.nif'], ['meshes' + BS + 'c.nif'])
    monkeypatch.setenv(source_view.ARCHIVES_ONLY_ENV, '1')
    view = _view(data, export)
    assert view.read_bytes('meshes' + BS + 'a.nif') == b'archived a'
    assert not view.exists('meshes' + BS + 'c.nif')


def test_materialize_writes_archived_entries_and_returns_loose_paths(tmp_path):
    """A subprocess gets a real file: the loose one itself, or a copy of the archived bytes."""
    data, export = _setup(tmp_path)
    view = _view(data, export)
    scratch = tmp_path / 'scratch'
    assert view.materialize('meshes' + BS + 'a.nif', scratch) == data / 'Meshes' / 'a.nif'
    copy = view.materialize('meshes' + BS + 'b.nif', scratch)
    assert copy.read_bytes() == b'archived b' and scratch in copy.parents


def test_masters_answer_lookups_but_are_never_owned(tmp_path):
    """A dependent reads a master's file, while `owner` and `iter_owned` keep it the master's."""
    data, export = _setup(tmp_path)
    master = _view(data, export)
    child = source_view.SourceView('Child.esp', {}, [master])
    assert child.read_bytes('meshes' + BS + 'b.nif') == b'archived b'
    assert child.owner('meshes' + BS + 'b.nif') == 'Mod.esm'
    assert child.iter_owned('meshes') == []


def test_digest_changes_when_a_source_changes(tmp_path):
    """The stamp input follows the sources, so a changed loose file reruns the stage."""
    data, export = _setup(tmp_path)
    before = _view(data, export).digest('meshes')
    (data / 'Meshes' / 'c.nif').write_bytes(b'loose c, edited')
    assert _view(data, export).digest('meshes') != before


def _registered(tmp_path):
    """`_setup`, with the Data folder registered so paths under the export resolve through the view."""
    data, export = _setup(tmp_path)
    source_registry.add_directory(export, str(data))
    source_files.forget()
    return data, export


def test_a_path_under_the_asset_root_reads_through_the_view(tmp_path):
    """An unextracted path answers from the loose file or the archive, case ignored."""
    _data, export = _registered(tmp_path)
    root = export / 'Mod.esm'
    assert source_files.read_bytes(root / 'meshes' / 'A.nif') == b'loose a'
    assert source_files.read_bytes(root / 'MESHES' / 'b.nif') == b'archived b'
    assert not source_files.exists(root / 'meshes' / 'd.nif')
    source_files.forget()


def test_a_real_file_under_the_asset_root_wins_and_listings_merge(tmp_path):
    """A file a stage wrote is the top layer; `files_under` lists it with the view's own files."""
    _data, export = _registered(tmp_path)
    meshes = export / 'Mod.esm' / 'meshes'
    meshes.mkdir()
    (meshes / 'b.nif').write_bytes(b'derived b')
    (meshes / 'e.nif').write_bytes(b'derived e')
    assert source_files.read_bytes(meshes / 'b.nif') == b'derived b'
    assert sorted(source_files.files_under(meshes, '.nif')) == ['a.nif', 'b.nif', 'c.nif', 'e.nif']
    assert source_files.is_dir(meshes) and not source_files.is_dir(export / 'Mod.esm' / 'textures')
    source_files.forget()


def test_export_clears_copies_and_settles_ownership(tmp_path):
    """The Export step deletes copies and old bookkeeping, then keeps the loose files the records own."""
    data, export = _setup(tmp_path)
    meshes = export / 'Mod.esm' / 'meshes'
    meshes.mkdir()
    (meshes / 'b.nif').write_bytes(b'archived b')
    (export / 'Mod.esm' / '.bsa_extract_manifest.json').write_text('{}', encoding='utf-8')
    export_sources.clear_sources('Mod.esm', export)
    assert not meshes.exists() and not (export / 'Mod.esm' / '.bsa_extract_manifest.json').exists()
    stats = export_sources.settle_sources('Mod.esm', data, export, tes3=False)
    assert stats['loose'] == 2
    assert source_view.read_owned(export / 'Mod.esm') == {'meshes' + BS + 'a.nif', 'meshes' + BS + 'c.nif'}
    source_files.forget()


def test_pointers_and_generated_files_read_through_the_view(tmp_path):
    """An alias reads its archive entry or loose file; a generated file sits above every source."""
    data, export = _registered(tmp_path)
    rec = export / 'Mod.esm'
    source_view.add_aliases(rec, {'meshes' + BS + 'x.nif': (str(data / 'Mod.bsa'), 'meshes' + BS + 'b.nif')})
    source_view.add_aliases(rec, {'sound' + BS + 'v.wav': (str(data / 'Meshes' / 'd.nif'), '')})
    generated = rec / source_view.GENERATED / 'meshes' / 'a.nif'
    generated.parent.mkdir(parents=True)
    generated.write_bytes(b'generated a')
    source_files.forget()
    assert source_files.read_bytes(rec / 'meshes' / 'X.nif') == b'archived b'
    assert source_files.read_bytes(rec / 'sound' / 'v.wav') == b'nobody'
    assert source_files.read_bytes(rec / 'meshes' / 'a.nif') == b'generated a'
    export_sources.clear_sources('Mod.esm', export)
    assert not source_files.exists(rec / 'sound' / 'v.wav')
    source_files.forget()


def test_own_files_lists_every_layer_without_building_a_view(tmp_path):
    """Archived, owned loose, aliased, generated and real files under the folder; nobody's loose file and others not."""
    data, export = _registered(tmp_path)
    rec = export / 'Mod.esm'
    source_view.write_owned(rec, ['meshes' + BS + 'a.nif', 'meshes' + BS + 'c.nif'])
    source_view.add_aliases(rec, {'meshes' + BS + 'x.nif': (str(data / 'Mod.bsa'), 'meshes' + BS + 'b.nif'),
                                  'sound' + BS + 'v.wav': (str(data / 'Meshes' / 'd.nif'), '')})
    for path in (rec / source_view.GENERATED / 'meshes' / 'Sub' / 'g.nif', rec / 'meshes' / 'R.nif'):
        path.parent.mkdir(parents=True)
        path.write_bytes(b'made')
    source_files.forget()
    listed = source_files.own_files(rec, ('meshes', 'textures'))
    got = {folder: set(files) for folder, files in listed.items()}
    assert source_view.SNAPSHOT_ENV not in os.environ
    assert got == {'meshes': {'a.nif', 'b.nif', 'c.nif', 'x.nif', 'r.nif', 'sub' + BS + 'g.nif'}, 'textures': set()}
    assert source_files.read_source(listed['meshes']['b.nif']) == b'archived b'
    assert got['meshes'] == {name.lower() for name in source_files.files_under(rec / 'meshes')}
    source_files.forget()


def test_listings_keep_the_case_the_source_spells(tmp_path):
    """An archived name keeps its stored case and a loose override its real one, as extraction wrote them."""
    _data, export = _registered(tmp_path)
    meshes = export / 'Mod.esm' / 'meshes'
    assert sorted(source_files.files_under(meshes, '.nif')) == ['B.nif', 'a.nif', 'c.nif']
    assert {str(p) for p in source_files.relative_paths(meshes)} == {'B.nif', 'a.nif', 'c.nif'}
    source_files.forget()


def _worker_view(export_dir):
    """In a worker: the view's bytes of `a.nif` and the snapshot named after looking it up."""
    data = source_view.view_for(export_dir, 'Mod.esm').read_bytes('meshes' + BS + 'a.nif')
    return data, os.environ.get(source_view.SNAPSHOT_ENV)


def test_spawned_workers_take_the_parents_views(tmp_path):
    """A worker loads the views its parent built instead of building them again."""
    _data, export = _registered(tmp_path)
    source_view.view_for(export, 'Mod.esm')
    parent = os.environ[source_view.SNAPSHOT_ENV]
    with ProcessPoolExecutor(1, mp_context=multiprocessing.get_context('spawn')) as pool:
        assert pool.submit(_worker_view, export).result() == (b'loose a', parent)
    source_files.forget()
    assert source_view.SNAPSHOT_ENV not in os.environ and not os.path.exists(parent)


def test_morrowind_animation_kf_is_found_unextracted(tmp_path):
    """`x<model>.kf` beside a named model is owned by the naming rule and seen by the mesh stage."""
    data, export = _setup(tmp_path)
    (data / 'Meshes' / 'xc.kf').write_bytes(b'kf')
    source_registry.add_directory(export, str(data))
    source_files.forget()
    meshes = export / 'Mod.esm' / 'meshes'
    assert nif_converter_morrowind.has_animation_kf(str(meshes / 'c.nif'))
    assert not nif_converter_morrowind.has_animation_kf(str(meshes / 'b.nif'))
    source_files.forget()


def test_a_base_seeds_a_stack_from_its_sources(tmp_path):
    """With nothing extracted, seeding still lays down the base's loose and archived files."""
    _data, export = _registered(tmp_path)
    assert mod_ingest.seed_from_export(export, 'Mod.esm', 'Stack') == 3
    meshes = export / 'Stack' / 'meshes'
    assert {p.name: p.read_bytes() for p in meshes.iterdir()} == {
        'a.nif': b'loose a', 'B.nif': b'archived b', 'c.nif': b'loose c'}
    source_files.forget()


def test_an_entry_that_does_not_decompress_is_not_a_source(tmp_path):
    """Extraction always dropped a damaged entry; the view leaves it out too, and keeps the check."""
    bsa = tmp_path / 'Mod.bsa'
    build_v104(bsa, {'meshes' + BS + 'good.nif': b'good' * 40, 'meshes' + BS + 'bad.nif': b'bad' * 40}, True)
    bad = source_view.archive_members(bsa)['meshes' + BS + 'bad.nif']
    raw = bytearray(bsa.read_bytes())
    raw[bad.offset + bad.size - 1] ^= 0xFF
    bsa.write_bytes(bytes(raw))
    assert source_view.archive_defects([bsa], tmp_path) == {'meshes' + BS + 'bad.nif'}
    kept = (tmp_path / source_view.DEFECTS_NAME).read_text(encoding='utf-8')
    assert source_view.archive_defects([bsa], tmp_path) == {'meshes' + BS + 'bad.nif'}
    assert (tmp_path / source_view.DEFECTS_NAME).read_text(encoding='utf-8') == kept


def test_a_first_export_keeps_the_check_in_a_new_folder(tmp_path):
    """A plugin's first export checks its archives before its export folder exists."""
    bsa = tmp_path / 'Mod.bsa'
    build_v104(bsa, {'meshes' + BS + 'good.nif': b'good' * 40}, True)
    folder = tmp_path / 'export' / 'Mod.esm'
    assert source_view.archive_defects([bsa], folder) == set()
    assert (folder / source_view.DEFECTS_NAME).is_file()


def test_a_first_export_without_archives_builds_its_view(tmp_path):
    """A plugin claiming no archive, viewed mid first export (no folder yet), keeps its ownership in a new folder."""
    data, export = _setup(tmp_path)
    (data / 'Mod.bsa').unlink()
    shutil.rmtree(export / 'Mod.esm')
    own = source_view.own_sources('Mod.esm', data, export)
    assert own == {}
    assert (export / 'Mod.esm' / source_view.OWNED_NAME).is_file()


def test_warm_builds_the_views_a_pool_will_read(tmp_path):
    """`warm` builds the view behind a root here, and leaves the snapshot workers take."""
    _data, export = _registered(tmp_path)
    source_files.warm([export / 'Mod.esm' / 'meshes'])
    held = shared_index.read(os.environ[source_view.SNAPSHOT_ENV], source_view.SourceView)
    assert [view.plugin for view in held.values()] == ['Mod.esm']
    source_files.forget()


def test_a_path_splits_at_its_asset_root(tmp_path):
    """`split_asset_path` names the asset root and the parts below it; a path outside one gives ('', [])."""
    _data, export = _registered(tmp_path)
    root, parts = source_files.split_asset_path(export / 'Mod.esm' / 'trees' / 'a' / 'b.spt')
    assert Path(root) == export / 'Mod.esm' and parts == ['trees', 'a', 'b.spt']
    assert source_files.split_asset_path(tmp_path / 'x.spt') == ('', [])
    source_files.forget()


def test_each_real_path_copy_of_an_archived_source_is_its_own_file(tmp_path):
    """Two jobs reading one archived source at once get separate copies, never one file rewritten under the other."""
    _data, export = _registered(tmp_path)
    path = export / 'Mod.esm' / 'meshes' / 'b.nif'
    first, second = (source_files.real_path(path, tmp_path / 'scratch') for _ in range(2))
    assert first != second and first.read_bytes() == second.read_bytes() == b'archived b'
    source_files.forget()


def test_a_shipped_file_passes_over_its_loose_replacer():
    """`source` gives the mod's file, `shipped` the archive's; a master's archive is found the same way."""
    master = source_view.SourceView('Base.esm', {'meshes\\head.tri': 'loose'}, [], None, {'meshes\\head.tri': 'archived'})
    view = source_view.SourceView('Add.esp', {}, [master])
    assert (view.source('meshes/head.tri'), view.shipped('meshes/head.tri')) == ('loose', 'archived')
    assert view.shipped('meshes/other.tri') is None


def test_the_first_pointer_makes_the_record_folder(tmp_path):
    """The Morroblivion patch writes its pointers before any record; without the folder its first build crashed."""
    source_view.add_aliases(tmp_path / 'New.esp', {'meshes' + BS + 'x.nif': ('Morrowind.bsa', 'meshes' + BS + 'x.nif')})
    assert (tmp_path / 'New.esp' / source_view.ALIASES_NAME).is_file()


def test_a_folder_listing_is_the_scan_of_every_key_in_the_same_order():
    """The sorted listing gives what testing each key gives, a key added since the last listing included."""
    names = ['sound' + BS + 'b' + BS + '2.wav', 'sound' + BS + 'a.wav', 'sounds' + BS + 'x.wav', 'meshes' + BS + 'a.nif',
             'sound' + BS + 'b' + BS + '1.wav']
    held = source_view.SourceView('Mod.esm', dict.fromkeys(names, 'loose'), []).own
    for lead in ('', 'sound' + BS, 'sound' + BS + 'b' + BS, 'none' + BS):
        assert held.under(lead) == [k for k in names if k.startswith(lead)]
    held['sound' + BS + '0.wav'] = 'loose'
    assert held.under('sound' + BS) == [k for k in held if k.startswith('sound' + BS)]
