"""Hybrid creatures: Morroblivion's own rigs, Morrowind's where Morroblivion reuses Oblivion's, Skyrim's skeleton."""

from types import SimpleNamespace

from asset_convert.havok import creature_pipeline
from asset_convert.havok.creature_split_morrowind import remove_stale_splits
from asset_convert.sources.hybrid_assets import read_creatures, write_borrowed
from tes4_export import morroblivion_hybrid_creatures as hybrid_creatures
from tes4_export.morroblivion_hybrid_creatures import _swap, morroblivion_rig
from tes5_import.actors import creature_races
from tes5_import.actors.creature_levels import health_and_level

BS = chr(92)


def _tree(tmp_path, owner, folder, files):
    """Write empty `files` into `owner`'s mesh tree under `folder`; that tree's root."""
    root = tmp_path / owner / 'meshes'
    (root / folder).mkdir(parents=True)
    for name in files:
        (root / folder / name).write_bytes(b'')
    return root


def _hybrid(tmp_path, owner, folder, files, keeps_own=False):
    """A HybridModels stand-in whose one Morroblivion creature sits in `owner`'s tree."""
    root = _tree(tmp_path, owner, folder, files)
    model = folder + BS + 'skeleton.nif'
    models = SimpleNamespace(creature=lambda path: (model, ['body.nif']) if path == 'r' + BS + 'guar.nif' else None)

    def owner_of(_part, rel):
        """The one tree, when it holds `rel`."""
        path = root / rel.replace(BS, '/')
        return (owner, path) if path.is_file() else None
    return SimpleNamespace(models=models, owner_of=owner_of, keeps_own=lambda p: keeps_own, creature_dirs={})


def test_a_morroblivion_rig_replaces_the_model_and_the_owner_lists_its_folder(tmp_path, monkeypatch):
    """The plugin owning the vanilla mesh converts the folder; the lines drop the Morrowind split."""
    monkeypatch.setattr(hybrid_creatures, 'keeps_its_corpse', lambda _s: True)
    hybrid = _hybrid(tmp_path, 'Morrowind_ob.esm', 'Guar', ['skeleton.nif', 'idle.kf', 'body.nif'])
    lines = ['EditorID=guar', 'Model.MODL=r' + BS * 2 + 'guar' + BS * 2 + 'skeleton.nif', 'NIFZCount=1',
             'NIFZ[0]=guar.nif', 'MorrowindModel=r' + BS * 2 + 'guar.nif']
    assert _swap(lines, 'r' + BS + 'guar.nif', hybrid) == 'morroblivion'
    assert lines == ['EditorID=guar', 'Model.MODL=Guar' + BS * 2 + 'skeleton.nif', 'NIFZCount=1', 'NIFZ[0]=body.nif']
    assert hybrid.creature_dirs == {'Guar': ('Morrowind_ob.esm', {'body.nif'})}
    dependent = ['Model.MODL=r' + BS * 2 + 'guar' + BS * 2 + 'skeleton.nif']
    hybrid.creature_dirs.clear()
    assert _swap(dependent, 'r' + BS + 'guar.nif', hybrid) == 'morroblivion' and hybrid.creature_dirs == {}


def test_an_oblivion_reuse_or_an_own_mesh_keeps_morrowinds_creature(tmp_path, monkeypatch):
    """A skeleton outside a Morroblivion tree, one with no animations, or a plugin's own mesh never swaps."""
    monkeypatch.setattr(hybrid_creatures, 'keeps_its_corpse', lambda _s: True)
    reuse = _hybrid(tmp_path / 'a', 'Oblivion.esm', 'Guar', ['skeleton.nif', 'idle.kf'])
    assert morroblivion_rig(reuse, 'r' + BS + 'guar.nif') is None
    still = _hybrid(tmp_path / 'b', 'Morrowind_ob.esm', 'Guar', ['skeleton.nif'])
    assert morroblivion_rig(still, 'r' + BS + 'guar.nif') is None
    own = _hybrid(tmp_path / 'c', 'Morrowind_ob.esm', 'Guar', ['skeleton.nif', 'idle.kf'], keeps_own=True)
    lines = ['MorrowindModel=r' + BS * 2 + 'guar.nif']
    assert _swap(lines, 'r' + BS + 'guar.nif', own) == '' and lines == ['MorrowindModel=r' + BS * 2 + 'guar.nif']


def test_a_variant_morroblivion_does_not_tell_apart_or_a_bodiless_record_keeps_morrowinds(tmp_path, monkeypatch):
    """The pack guar keeps its pack; a record listing no body parts (Morroblivion's scrib) stays Morrowind's."""
    monkeypatch.setattr(hybrid_creatures, 'keeps_its_corpse', lambda _s: True)
    hybrid = _hybrid(tmp_path, 'Morrowind_ob.esm', 'Guar', ['skeleton.nif', 'idle.kf'])
    model = 'Guar' + BS + 'skeleton.nif'
    hybrid.models.creature = lambda path: (model, ['body.nif'])
    assert morroblivion_rig(hybrid, 'r' + BS + 'guar_withpack.nif') is None
    assert morroblivion_rig(hybrid, 'r' + BS + 'guar.nif') is not None
    hybrid.models.creature = lambda path: (model, [])
    assert morroblivion_rig(hybrid, 'r' + BS + 'minescrib.nif') is None
    hybrid.models.creature = lambda path: (model, ['body.nif'])
    monkeypatch.setattr(hybrid_creatures, 'keeps_its_corpse', lambda _s: False)
    assert morroblivion_rig(hybrid, 'r' + BS + 'guar.nif') is None


def test_a_hybrid_split_no_record_names_is_removed(tmp_path):
    """Only a folder beside its source model, holding a skeleton and no longer named, goes."""
    meshes = _tree(tmp_path, 'Morrowind.esm', 'r/guar', ['skeleton.nif'])
    _tree(tmp_path, 'Morrowind.esm', 'r/rat', ['skeleton.nif'])
    _tree(tmp_path, 'Morrowind.esm', 'r/notasplit', ['x.kf'])
    for name in ('guar.nif', 'rat.nif', 'notasplit.nif'):
        (meshes / 'r' / name).write_bytes(b'')
    rec_dir = tmp_path / 'rec'
    assert remove_stale_splits(rec_dir, meshes, {'r/rat'}) == 0
    write_borrowed(rec_dir, {}, [])
    assert remove_stale_splits(rec_dir, meshes, {'r/rat'}, log=lambda _m: None) == 1
    assert not (meshes / 'r/guar').exists() and (meshes / 'r/rat').is_dir() and (meshes / 'r/notasplit').is_dir()


def test_morrowinds_skeleton_becomes_skyrims_skeleton_creature(tmp_path):
    """The export marks it, the importer maps it to SkeletonRace and solves health against that race's 20."""
    hybrid = _hybrid(tmp_path, 'Morrowind_ob.esm', 'Guar', [])
    lines = ['FormID=0x01000ABC', 'Model.MODL=r' + BS * 2 + 'skeleton' + BS * 2 + 'skeleton.nif',
             'MorrowindModel=r' + BS * 2 + 'skeleton.nif', 'DATA.Health=100', 'ACBS.Level=1']
    assert _swap(lines, 'r' + BS + 'skeleton.nif', hybrid) == 'skyrim'
    assert 'VanillaSwap=skeleton' in lines and not any(l.startswith('MorrowindModel') for l in lines)
    rec = dict(line.split('=', 1) for line in lines)
    creature_races._reset_tables()
    try:
        creature_races._map_vanilla_swaps({'CREA': [rec]})
        assert creature_races.get_creature_race(0xABC) == 0x000B7998
        assert creature_races._project_of(rec)[1] is None
        assert health_and_level(rec, creature_races.start_health(rec), False) == (80, 1)
    finally:
        creature_races._reset_tables()


def test_the_creature_stage_converts_the_listed_folders_from_their_owner(tmp_path, monkeypatch):
    """A listed folder is converted from the owner's tree under its own leaf name; a missing one is skipped."""
    _tree(tmp_path, 'Morrowind_ob.esm', 'Morroblivion/Creatures/Guar', ['skeleton.nif'])
    rec_dir = tmp_path / 'Morrowind.esm'
    write_borrowed(rec_dir, {}, [], creatures={'Morroblivion' + BS + 'Creatures' + BS + 'Guar': 'Morrowind_ob.esm',
                                               'Gone': 'Morrowind_ob.esm'})
    assert len(read_creatures(rec_dir)) == 2
    monkeypatch.setattr(creature_pipeline, 'export_root', lambda _d: str(tmp_path))
    monkeypatch.setattr(creature_pipeline, 'asset_root', lambda root, owner: tmp_path / owner)
    found = creature_pipeline._borrowed_creatures(str(rec_dir), None)
    assert [(name, ref) for _d, name, ref in found] == [('Guar', True)]
    assert creature_pipeline._borrowed_creatures(str(rec_dir), ['rat']) == []
