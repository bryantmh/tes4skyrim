"""Redguard's grass: which grounds it is planted on, and what the export does without its pack."""

import importlib.util
import json
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from asset_convert.nif.grass_profile import grass_model_dest, load_grass_model_paths
from tes4_export import redguard_grass
from tes4_export.export_morrowind import write_export
from tes4_export.morrowind_grass import MAX_GRASSES_PER_TEXTURE
from tes4_export.redguard_cover import covered_vertices, split_covered
from tes4_export.redguard_ground import WATER_TILES

PLANTS = Path(__file__).resolve().parents[1] / 'assets' / 'redguard' / 'grass' / 'plants.json'


class _Run:
    """An export run with one LTEX a tile."""

    def __init__(self, *grounds):
        """`grounds`: the (palette, tile) pairs laid."""
        self.out = defaultdict(list)
        self.out['LTEX'] = [(f'{i:08X}', [f'EditorID=RGLand{palette}{tile}', 'SNAM.Specular=30'])
                            for i, (palette, tile) in enumerate(grounds)]

    @staticmethod
    def form_id(key):
        """The key itself, so a test can read it."""
        return key


def _pack_module(name):
    """One of the pack's own modules, loaded from its folder."""
    spec = importlib.util.spec_from_file_location(f'grass_{name}', PLANTS.with_name(f'{name}.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _plan():
    """The shipped plants and grounds."""
    return json.loads(PLANTS.read_text('utf-8'))


def test_meadow_grows_grass_and_rock_does_not():
    """A green ground lists its grasses; rock and another world's palette keep their record as it was."""
    run = _Run(('ISLAND', 2), ('ISLAND', 4), ('HIDEOUT', 2), ('ISLAND', '2Bare'))
    assert redguard_grass.plant_grass(run, _plan()['grounds']) == 1
    meadow, rock, other, bare = (lines for _, lines in run.out['LTEX'])
    assert meadow[2:] == ['GrassCount=3', 'Grass[0]=gras:Meadow:paspalum', 'Grass[1]=gras:Meadow:basketgrass',
                          'Grass[2]=gras:Meadow:swordfern']
    assert len(rock) == len(other) == len(bare) == 2


def test_grass_model_path_survives_the_export_text(tmp_path):
    """Every GRAS reads back naming a pack model, `n` and `t` after the backslash included."""
    run = _Run()
    redguard_grass.plant_grass(run, _plan()['grounds'])
    write_export({'GRAS': run.out['GRAS']}, str(tmp_path))
    dests = {grass_model_dest(path).rsplit('_', 1)[1] for path in load_grass_model_paths(tmp_path)}
    assert dests == {f'{plant}.nif' for plant in _plan()['plants']}


def test_grounds_fit_the_engine():
    """No ground lists more grasses than the engine plants, a tile grown twice, water, or an unknown plant."""
    plan, seen = _plan(), set()
    for ground in plan['grounds']:
        assert len(ground['plants']) <= MAX_GRASSES_PER_TEXTURE
        assert set(ground['plants']) <= set(plan['plants'])
        assert not WATER_TILES & set(ground['tiles'])
        spots = {(palette, tile) for palette in ground['palettes'] for tile in ground['tiles']}
        assert not spots & seen
        seen |= spots


def test_no_pack_leaves_the_island_bare(tmp_path, monkeypatch, capsys):
    """With downloads off and no pack the export goes on, says so, and writes no grass."""
    monkeypatch.setattr(redguard_grass, 'pack_path', lambda: tmp_path / 'redguard_grass.zip')
    run = _Run(('ISLAND', 2))
    grounds = redguard_grass.unpack_grass(tmp_path, {'navmeshCacheDownload': False})
    redguard_grass.plant_grass(run, grounds)
    assert not run.out['GRAS'] and not redguard_grass.grassy_tiles(grounds)
    assert 'bare' in capsys.readouterr().out


def test_a_low_floor_covers_the_land_and_a_roof_does_not():
    """A floor 20 units up covers every vertex round the squares it lies on; one 300 units up covers none."""
    face = SimpleNamespace(vertices=[0, 1, 2, 3])
    heights = np.zeros((513, 513))
    floor = [(10, 10, 20), (250, 10, 20), (250, 120, 20), (10, 120, 20)]
    cover = covered_vertices([([face], floor)], heights)
    assert cover[256:258, 256:259].all() and cover.sum() == 6
    assert not covered_vertices([([face], [(x, y, 300) for x, y, _ in floor])], heights).any()


def test_covered_ground_goes_to_its_bare_twin():
    """Covered vertices of a grassy ground move to its twin, shares kept; rock and a full quadrant stay as they are."""
    cover, half = np.array([True, False]), np.array([.5, .5])
    split = split_covered([(2, half), (4, half)], cover, {2}, 6)
    assert [(tile, bare, list(shares)) for tile, bare, shares in split] == [
        (2, False, [0, .5]), (2, True, [.5, 0]), (4, False, [.5, .5])]
    assert [layer[:2] for layer in split_covered([(2, half), (4, half)], cover, {2}, 2)] == [(2, False), (4, False)]


def test_a_full_model_is_painted_onto_three_cards():
    """A green square a meter high fills its card's picture from the ground up, and small mips keep the coverage."""
    plant = {'points': [-1, 0, 0, 1, 0, 0, 1, 1, 0, -1, 1, 0], 'uvs': [0, 0, 1, 0, 1, 1, 0, 1],
             'triangles': [0, 1, 2, 0, 2, 3], 'colors': [0, .5, 0] * 4}
    cards, mips = _pack_module('bake').bake(plant, np.full((4, 4, 4), 255, np.uint8))
    assert len(cards['triangles']) == 18 and [m.shape[0] for m in mips][:3] == [512, 256, 128] and len(mips) == 10
    front = mips[0][:256, :256]
    assert front[5, 128, 3] == 255 and front[240, 128, 3] == 255 and front[255, 128, 3] < 100
    assert front[128, 128, 1] > front[128, 128, 0]
    cover = [(m[..., 3] >= 100).mean() for m in mips[:5]]
    assert max(cover) - min(cover) < .05


def test_leaned_cards_fan_out_evenly(monkeypatch):
    """A plant's three cards keep their height and foot, and tip outward a third of a turn apart."""
    monkeypatch.syspath_prepend(str(PLANTS.parent))
    cards, _ = _pack_module('bake').bake(
        {'points': [-1, 0, 0, 1, 0, 0, 1, 1, 0, -1, 1, 0], 'uvs': [0, 0, 1, 0, 1, 1, 0, 1],
         'triangles': [0, 1, 2, 0, 2, 3], 'colors': [0, .5, 0] * 4}, np.full((4, 4, 4), 255, np.uint8))
    upright = np.array(cards['points']).reshape(3, 4, 3)
    tipped = _pack_module('build').leaned(cards['points'], 30).reshape(3, 4, 3)
    rise = tipped[:, 2] - tipped[:, 0]
    assert np.allclose(tipped[:, :2], upright[:, :2])
    assert np.allclose(np.linalg.norm(rise, axis=1), 1.02)
    assert np.allclose(rise[:, 1], 1.02 * np.cos(np.radians(30)))
    assert np.allclose(rise[:, [0, 2]].sum(0), 0)
