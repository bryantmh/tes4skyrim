"""The clothes of Redguard's people as items. See: docs/commentary/assets_redguard_visual_overhaul.md#clothes-as-items"""
import struct
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from asset_convert.character.ground_halves import body_template, write_halves_apart
from asset_convert.character.wearable_plan_falloutnv import uses_weight_slider
from asset_convert.collision.cms_builder import GAME_UNITS_PER_HAVOK
from asset_convert.nif.render_shapes import shapes_of
from asset_convert.nif.sse_nif import read_nif
from asset_convert.sources.skyrim_assets import get_asset_bytes
from tes4_export import redguard_wardrobe as wardrobe
from tes4_export.redguard_creatures import wear_lines
from tes5_import.actors.stand_in_wear import outfit_of
from tes5_import.record_types import equipment
from tes5_import.record_types.equipment import armo_slots

sys.path.append(str(Path(__file__).parents[1] / 'assets/redguard/visual_overhaul'))

from surface_nets import SIDE, parted, tile_surface, weld
from wardrobe.folded import folded

#: The Havok layer of things that fall and can be picked up.
CLUTTER = 4
TORSO, FOREARM, AMULET, FACE = 1 << 2, 1 << 4, 1 << 5, 1 << 14


def exported() -> tuple:
    """(records by type, worn by script) of the wardrobe's export, a FormID being its key."""
    run = SimpleNamespace(out={'ARMO': [], 'CLOT': []}, form_id=lambda key: key)
    return run.out, wardrobe.export_wardrobe(run)


def fields(lines: list) -> dict:
    """A record's lines by key."""
    return dict(line.split('=', 1) for line in lines)


def test_armor_is_armor_and_clothes_are_clothes():
    """The guards' pieces and Dram's leathers have a rating and are armor; everything else is clothing."""
    out, _ = exported()
    armor = {form: fields(lines) for form, lines in out['ARMO']}
    assert set(armor) == {f'clothes:guard_{part}' for part in ('helmet', 'cuirass', 'gauntlets_left', 'gauntlets_right', 'boots')} | {
        f'clothes:dram_{part}' for part in ('top', 'gauntlets_left', 'gauntlets_right', 'boots')}
    assert armor['clothes:guard_cuirass']['DATA.ArmorRating'] == '2300'
    items = wardrobe.load_wardrobe()['items'].values()
    assert len(out['CLOT']) + len(armor) == len(items) + sum(map(wardrobe.is_pair, items))


def test_a_pair_of_gloves_is_two_items():
    """Whoever wears the pair gets both; each is one hand's, with its own meshes, and together they are worth the pair."""
    out, worn = exported()
    left, right = (fields(dict(out['ARMO'])[f'clothes:dram_gauntlets_{side}']) for side in ('left', 'right'))
    pair = wardrobe.load_wardrobe()['items']['dram_gauntlets']
    assert {'clothes:dram_gauntlets_left', 'clothes:dram_gauntlets_right'} <= set(worn['DRAM'])
    assert (left['MorrowindWearableType'], right['MorrowindWearableType']) == ('6', '7')
    assert left['FULL'] == 'Banded Russet Gauntlet (L)' and right['Male.BipedModel.MODL'].endswith('dram_gauntlets_right_m.nif')
    assert int(left['DATA.Value']) + int(right['DATA.Value']) == pair['value']
    assert int(left['DATA.ArmorRating']) + int(right['DATA.ArmorRating']) == pair['armor'] * 100
    assert left['Skyrim.CoverSlots'] == '34' and right['Skyrim.CoverSlots'] == '60'


def test_a_ground_pair_is_cut_down_its_middle(tmp_path):
    """Each half keeps its glove's own triangles, unbent, with a falling body."""
    raw = get_asset_bytes('meshes/clothes/yarlclothes/m/glovesgnd.nif')
    left, right = halves = [tmp_path / name for name in ('l.nif', 'r.nif')]
    assert write_halves_apart(raw, halves, GAME_UNITS_PER_HAVOK)
    whole, parts = shapes_of(read_nif(raw)), [read_nif(path.read_bytes()) for path in (left, right)]
    assert sum(shape.data.num_triangles for shape in whole) == sum(shape.data.num_triangles for part in parts for shape in shapes_of(part))
    assert all(body_template(part) is not None for part in parts)


def test_slots_named_outright_are_the_items_own():
    """A face wrap is worn on Skyrim's face slot, a vest and a chain on those of their TES4 flags."""
    items = {form: fields(lines) for form, lines in exported()[0]['CLOT']}
    assert armo_slots(items['clothes:dram_mask']) == FACE
    assert armo_slots(items['clothes:vandar_vest']) & TORSO and armo_slots(items['clothes:gold_chain']) == AMULET


def test_tops_and_gloves_cover_the_forearm():
    """The skin a top leaves bare down to the wrist is drawn only if its armature claims Skyrim's forearm slot."""
    items = {form: fields(lines) for form, lines in exported()[0]['CLOT']}
    assert equipment._arma_bod2(items['clothes:coyle_shirt'], TORSO, 2) & FOREARM and equipment._arma_bod2(items['clothes:white_gloves_left'], 1 << 3, 2) & FOREARM
    assert not equipment._arma_bod2(items['clothes:black_boots'], 1 << 7, 2) & FOREARM


def test_every_garment_names_its_weight_variants():
    """Jewelry and hats too, whose converted records name one mesh for every weight: ours would then be missing."""
    assert all(uses_weight_slider(fields(lines)) for records in exported()[0].values() for _, lines in records)


def test_every_garment_falls():
    """Some of Skyrim's ground models hang in the air (RedguardOutfit_GO, most circlets): none lends its body."""
    grounds = {item['falls_like'] for item in wardrobe.load_wardrobe()['items'].values()}
    bodies = {path: body_template(read_nif(wardrobe.skyrim_mesh(path))).body for path in grounds}
    assert not [path for path, body in bodies.items() if body.havok_col_filter.layer != CLUTTER]


def writer_into(made: list):
    """A writer that keeps (type, record) in `made` and numbers derived FormIDs."""
    ids = {}
    return SimpleNamespace(derive_formid=lambda *key: ids.setdefault(key, 0x01000800 + len(ids)), add_record=lambda sig, raw: made.append((sig, raw)))


def test_an_actor_on_another_wears_all_its_meshes():
    """Vile's horns, clothes and boots are an armature and an item each, in one outfit."""
    made = []
    rec = {'FormID': '01000001', 'EditorID': 'Vile', 'Template': 'Skyrim:019A2C'}
    wear = {'model': 'a.nif', 'race': 'Skyrim:02C65C', 'slots': 4096, 'also': [{'model': 'b.nif', 'slots': 116}]}
    assert outfit_of(rec | fields(wear_lines({'wear': wear})), writer_into(made))
    assert [sig for sig, _ in made] == ['ARMA', 'ARMO', 'ARMA', 'ARMO', 'OTFT']
    assert struct.pack('<I', 116) in made[2][1] and b'b.nif' in made[2][1]


def most_quads_on_an_edge(quads) -> int:
    """The most of the `quads` that share one edge."""
    ends = np.sort(np.stack([quads, np.roll(quads, -1, 1)], -1).reshape(-1, 2), 1)
    return np.unique(ends, axis=0, return_counts=True)[1].max()


def test_sheets_that_touch_are_taken_apart():
    """Two blocks meeting corner to corner share the cells between them; taken apart, no edge has more than two quads."""
    at = np.stack(np.meshgrid(*(np.arange(SIDE),) * 3, indexing='ij'), -1)
    first, second = ((at >= low) & (at <= high) for low, high in (((4, 4, 4), (8, 8, 8)), ((9, 9, 4), (13, 13, 8))))
    field = np.where(first.all(-1) | second.all(-1), -1.0, 1.0)
    verts, quads, within = weld([tile_surface(field.ravel(), np.zeros(3), 1.0, np.zeros(3, int))])
    assert most_quads_on_an_edge(quads) == 4
    assert most_quads_on_an_edge(parted(verts, quads, within)[1]) == 2


def robe() -> np.ndarray:
    """Rows of a closed tube 24 wide, 16 deep and 104 long, its normals pointing out, as a robe without sleeves hangs."""
    turns, highs = np.linspace(0, 2 * np.pi, 33), np.linspace(4, 108, 53)
    ring = np.column_stack([np.cos(turns), np.sin(turns)])
    rows = [[(*(ring[i] * (12, 8)), z, *ring[i], 0, i / 32, z / 108) for i, z in corners] for k in range(32) for low, high in zip(highs, highs[1:])
            for corners in (((k, low), (k + 1, low), (k + 1, high)), ((k, low), (k + 1, high), (k, high)))]
    return np.array(rows, float).reshape(-1, 8)


def test_a_robe_lies_folded_as_skyrims_do():
    """It is about 50 long and under 20 thick, its cloth keeps its length, and its outside still faces out."""
    rows = folded(robe(), 32)
    size = np.ptp(rows[:, :3], axis=0)
    assert 40 < size[1] < 58 and size[2] < 20 and abs(rows[:, 2].min()) < 1e-6
    tris = rows[:, :3].reshape(-1, 3, 3)
    across = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    whole = np.linalg.norm(across, axis=1) > 1e-6
    assert ((across * rows[::3, 3:6]).sum(1)[whole] > 0).mean() > .97


def test_boots_stand():
    """What is not cloth is only moved over the origin."""
    rows = robe()
    assert np.allclose(np.ptp(folded(rows, 37)[:, :3], axis=0), np.ptp(rows[:, :3], axis=0))
