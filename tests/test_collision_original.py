"""latch_original: which converting mesh has a Morrowind original to look up."""

import time
from pathlib import Path

if not hasattr(time, 'clock'):
    time.clock = time.perf_counter

from asset_convert.collision import collision_original
from asset_convert.sources import source_files, source_view


def test_mesh_under_root_latches_its_relative_path():
    """A mesh inside the meshes root latches its path relative to it, any case."""
    collision_original.latch_original('H:/mod/Oblivion.esm/meshes/characters/hair/a.nif',
                                      'h:/mod/oblivion.esm/meshes')
    assert collision_original._CURRENT[0] == 'characters\\hair\\a.nif'


def test_staged_mesh_on_another_drive_latches_none():
    """A staged temp mesh on another drive (the hair bake) latches None, no ValueError."""
    collision_original.latch_original('C:/Temp/tes4hair_1/hair.nif', 'H:/mod/meshes')
    assert collision_original._CURRENT[0] is None


def test_a_masters_mesh_is_not_morroblivions(tmp_path, monkeypatch):
    """A mesh Morroblivion's tree only reaches through its master stays Oblivion's; one it owns is its own.

    See: docs/commentary/asset_convert_collision.md#two-sided-collision
    """
    paths = {name: tmp_path / name for name in ('master.nif', 'own.nif')}
    for name, path in paths.items():
        path.write_bytes(name.encode())
    root = tmp_path / 'Morrowind_ob.esm' / 'meshes'
    master = source_view.SourceView('Oblivion.esm', {source_view.key_of(['meshes', 'master.nif']): str(paths['master.nif'])}, [])
    view = source_view.SourceView('Morrowind_ob.esm', {source_view.key_of(['meshes', 'own.nif']): str(paths['own.nif'])}, [master])
    monkeypatch.setattr(source_files, 'locate', lambda path: ((view,), source_view.key_of(['meshes', Path(path).name])))
    monkeypatch.setattr(collision_original, 'morroblivion_roots', lambda: [root])
    monkeypatch.setattr(collision_original, '_CURRENT', [None, None, None])
    for name, expected in (('master.nif', False), ('own.nif', True)):
        collision_original.latch_original(str(paths[name]), str(tmp_path))
        assert collision_original.is_morroblivion_mesh() is expected
