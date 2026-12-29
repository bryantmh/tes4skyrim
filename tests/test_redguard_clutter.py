"""Redguard's small things as items, and the Skyrim meshes the visual overhaul draws in place of its own."""
import math
import sys
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from asset_convert.nif.render_shapes import diffuse_of
from tes4_export import redguard_clutter as clutter
from tes4_export import redguard_emblem
from tes4_export import redguard_swaps as swaps
from tes4_export.redguard_scene import skyrim_rotation

sys.path.append(str(Path(__file__).resolve().parents[1] / 'assets/redguard/visual_overhaul'))
from asset_convert.nif.shape_export import build_shape, lighting

#: A cup 16 high, its origin in its middle.
CUP = [(x, y, z) for x in (-5, 5) for y in (-5, 5) for z in (-8, 8)]


def test_an_upright_larger_cup_stands_on_the_same_shelf():
    """The new cup's foot, at its origin, is at the height the old cup's foot was."""
    assert clutter.standing([10, 20, 108], skyrim_rotation((0, 0, 1.0)), CUP, [6, 19]) == pytest.approx([10, 20, 100])


@pytest.mark.parametrize('tipped', [90, 180, 257])
def test_a_tipped_cup_neither_sinks_nor_floats(tipped):
    """Its lowest point is where the old cup's lowest point was."""
    turn = skyrim_rotation((math.radians(tipped), 0, 0))
    at = clutter.standing([0, 0, 0], turn, CUP, [6, 19])
    ring = [(6 * math.cos(a), 6 * math.sin(a), z) for a in np.linspace(0, math.tau, 73) for z in (0, 19)]
    low = min((np.array(CUP) @ np.array(turn))[:, 2])
    assert at[2] + min((np.array(ring) @ np.array(turn))[:, 2]) == pytest.approx(low, abs=.02)


def test_an_items_foot_is_its_origin():
    """Redguard's y points down: the foot, at y 8, comes to 0."""
    made = clutter.grounded([(3, 8, 1), (5, -8, 3)], [(3, 1, -8), (5, 3, 8)])
    assert made == [(-1, 0, -1), (1, -16, 1)]


def test_every_skyrim_sized_item_has_its_size_in_the_plugin():
    """An item swapped for Skyrim's larger mesh needs `stands`, or it is placed for the smaller one."""
    assert {stem for stem, how in clutter.TABLE['items'].items() if 'stands' in how} == set(swaps.TABLE['items'])


def test_nothing_made_from_skyrims_files_is_packed():
    """Swapped models and recolored textures stay out of the pack; remodels go in."""
    assert swaps.is_swap('meshes/redguard/items/SS_OBJ03.nif')
    assert swaps.is_swap('textures/redguard/skyrim_swaps/keys02_a5a5aa.dds')
    assert not swaps.is_swap('meshes/redguard/items/ss_obj02.nif')


def test_a_tint_sets_the_mean_and_keeps_light_and_dark():
    """The darker texel stays darker by the same share."""
    image = np.array([[[50, 50, 50, 255], [150, 150, 150, 255]]], np.float32)
    assert swaps.tinted(image, [100, 80, 60], .35)[0, :, :3] == pytest.approx(np.array([[50, 40, 30], [150, 120, 90]]))


def test_an_emblems_front_leaves_the_stone_whole():
    """The front cut out of a gravestone has triangles and textures of its own."""
    stone = build_shape('stone', {'verts': [[0, 1, 0, 0, 1, 0, 0, 0], [1, 1, 0, 0, 1, 0, 1, 0], [1, 1, 1, 0, 1, 0, 1, 1], [0, 1, 1, 0, 1, 0, 0, 1]],
                                  'tris': [[0, 1, 2], [0, 2, 3]]}, lighting(Path('textures'), 'marble', False, 30, 1.0))
    front = redguard_emblem.drawn_with(redguard_emblem.cut_out(stone, np.array([True, False]), (np.zeros(3), np.ones(3))), 'textures/emblem')
    assert (stone.data.num_triangles, front.data.num_triangles) == (2, 1)
    assert diffuse_of(stone) == 'textures/marble.dds' and diffuse_of(front) == 'textures/emblem.dds'


def _exported(monkeypatch) -> dict:
    """What `export_clutter` leaves of a compass with its comment, a torch in Gerrick's bin and a treasure heap."""
    sep = chr(92) * 2
    models = {'comp': f'island{sep}gr_comp.nif', 'torch': f'catacomb{sep}torch01.nif', 'heap': f'catacomb{sep}cc#gold1.nif'}
    out = defaultdict(list)
    out['ACTI'] = [(f'acti:{n}', [f'Model.MODL={m}']) for n, m in models.items()]
    out['STAT'] = [('stat:heap', [f'Model.MODL={models["heap"]}'])]
    out['MISC'] = [('misc:compass', ['EditorID=RGItem00Compass', f'Model.MODL={models["comp"]}'])]
    out['CELL'] = [('c', ['EditorID=RGGERRICKS'])]
    placed = {'compass': ('acti:comp', 'TMRgGERRICKS_XCOMPASS'),
              'torch': ('acti:torch', 'TMRgGERRICKS_XTORCH'), 'heap': ('acti:heap', 'TMRgCATACOMB_CT_GOLD')}
    out['REFR'] = [(n, [f'NAME={base}', 'ParentCELL=c', 'PosX=1.0', 'PosY=2.0', 'PosZ=3.0',
                        *([f'Papyrus.Script={script}'] if script else [])]) for n, (base, script) in placed.items()]
    monkeypatch.setattr(clutter, 'owner_lines', lambda *_a: [])
    monkeypatch.setattr(clutter, 'drop_unused', lambda *_a: None)
    clutter.export_clutter(SimpleNamespace(out=out, form_id=lambda key: key), {})
    return dict(out['REFR'])


def test_what_gerrick_shows_is_what_he_sells(monkeypatch):
    """His compass is the item itself, with no script left; the torch in his bin keeps its comment."""
    refs = _exported(monkeypatch)
    assert 'NAME=misc:compass' in refs['compass'] and not any(line.startswith('Papyrus') for line in refs['compass'])
    assert refs['torch'][0] == 'NAME=acti:torch' and 'Papyrus.Script=TMRgGERRICKS_XTORCH' in refs['torch']


def test_a_treasure_heap_gives_a_thousand_and_turns_scenery(monkeypatch):
    """The heap carries our script with its gold and the scenery of the same model."""
    heap = _exported(monkeypatch)['heap']
    assert 'Papyrus.Script=RGTreasurePile' in heap and 'Papyrus.Prop[1].Value=1000' in heap
    assert 'Papyrus.Prop[2].Value=stat:heap' in heap


@pytest.mark.parametrize('cell,taken', [('RGMGUILD', True), ('RGNECRTOWR', False)])
def test_only_the_guilds_amber_is_an_ingredient(monkeypatch, cell, taken):
    """N'Gasta's own keeps the script the potions are mixed at; the guild's is the ingredient, with none."""
    out = defaultdict(list)
    out['ACTI'], out['CELL'] = [('acti:amber', [f'Model.MODL=necro{chr(92) * 2}xamber.nif'])], [('c', [f'EditorID={cell}'])]
    out['INGR'] = [('ingr:amber', ['EditorID=RGAmber'])]
    placed = ['NAME=acti:amber', 'ParentCELL=c', 'PosX=1.0', 'PosY=2.0', 'PosZ=3.0', 'Papyrus.Script=TMRgMGUILD_XAMBER']
    out['REFR'] = [('amber', list(placed))]
    monkeypatch.setattr(clutter, 'drop_unused', lambda *_a: None)
    clutter.export_clutter(SimpleNamespace(out=out, form_id=lambda key: key), {})
    assert dict(out['REFR'])['amber'] == (['NAME=ingr:amber', *placed[1:-1]] if taken else placed)


def test_the_snakes_basket_is_scenery(monkeypatch):
    """The charmer's basket stays the static Redguard has, with nothing to take."""
    out = defaultdict(list)
    out['STAT'], out['CELL'] = [('stat:basket', [f'Model.MODL=island{chr(92) * 2}avk_bskt.nif'])], [('c', ['EditorID=RGISLANDX1Y2'])]
    placed = ['NAME=stat:basket', 'ParentCELL=c', 'PosX=7390.0', 'PosY=9208.0', 'PosZ=688.0']
    out['REFR'] = [('basket', list(placed))]
    monkeypatch.setattr(clutter, 'drop_unused', lambda *_a: None)
    clutter.export_clutter(SimpleNamespace(out=out, form_id=lambda key: key), {})
    assert dict(out['REFR'])['basket'] == placed and not out['MISC']


def test_what_hangs_is_held_until_touched():
    """The flag joins those a reference has, and the script keeps the player's coming near from shaking it down."""
    lines = ['RecordFlags=1024', 'NAME=x']
    clutter.hang(lines)
    assert lines == [f'RecordFlags={0x20000400}', 'NAME=x', *clutter.HELD]
