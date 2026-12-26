"""Redguard's surface materials, its worn stairs, and feet carried down into the land."""
import numpy as np

from asset_convert.collision.collision_stairs import WORN_TILT_DEG, stairs_materials
from tes4_export.record_types.morrowind_materials import CLOTH, METAL, SAND, STONE, WOOD
from asset_convert.nif.render_shapes import carried_uv
from tes4_export.redguard_footing import ground_at, sink_overrides, sunk
from tes4_export.redguard_materials import ground_lines, page_material
from tes4_export.redguard_model import Face, Model

WOODEN = 500811281


def flight(slope):
    """Six treads 40 deep and 30 apart in height, each `slope` lower at its front, as triangles."""
    out = []
    for step in range(6):
        near, far, low = step * 40.0, step * 40.0 + 40, step * 30.0
        a, b, c, d = (0, near, low), (200, near, low), (200, far, low + slope), (0, far, low + slope)
        out += [(a, b, c), (a, c, d)]
    return out


def test_a_page_goes_before_its_bank():
    """The dock's boards are wood, a page of its own word beats its bank, and other files are no pages."""
    assert page_material('textures/island/132_2.dds') == WOOD
    assert page_material('44_5.dds') == METAL and page_material('44_1.dds') == WOOD
    assert page_material('150_0.dds') == CLOTH and page_material('90_1.dds') == STONE
    assert page_material('tx_wood_12_3.dds') is None and page_material('solid/8dabb7.dds') is None


def test_sand_is_named_outright():
    """TES4 has no sand, so the ground names Skyrim's."""
    assert page_material('302_3bare.dds') == SAND
    assert ground_lines(302, 3) == ['HNAM.Material=0', 'HNAM.MaterialFormID=00012F3E']


def test_worn_treads_are_stairs_for_redguard_only():
    """Treads sloping 11 degrees get the stairs material under Redguard's limit and keep their own under the others'."""
    treads = flight(8.0)
    assert set(stairs_materials(treads, [WOODEN] * 12, 1.0)) == {WOODEN}
    assert 1461712277 in stairs_materials(treads, [WOODEN] * 12, 1.0, WORN_TILT_DEG)


def test_the_land_between_its_points():
    """Heights are interpolated from the southwest corner."""
    heights = np.tile(np.arange(513.0), (513, 1))
    assert ground_at(heights, np.array([64.0]), np.array([0.0]))[0] == 256.5


def test_a_lowered_foot_takes_its_texture_down():
    """A wall of two triangles and a point inside: its foot goes 20 down and every corner keeps the wall's one map."""
    old = np.array([(0, 0, 0), (100, 0, 0), (100, 0, 200), (0, 0, 200), (60, 0, 120)], float)
    faces = np.array([(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)])
    uv = np.column_stack([old[:, 0] / 100, old[:, 2] / -200])
    new = old - np.outer(old[:, 2] == 0, (0, 0, 20.0))
    out = carried_uv(old, new, faces, uv[faces])
    assert np.allclose(out, np.stack([new[faces][..., 0] / 100, new[faces][..., 2] / -200], -1))


def test_a_lowered_plain_model_keeps_its_faces_maps():
    """A gable (five corners, y down) goes 20 down at its foot: every corner keeps the face's map, the roof its UVs."""
    corners = [(0, 0, 0), (100, 0, 0), (100, -200, 0), (50, -260, 0), (0, -200, 0)]
    gable = Face(vertices=[0, 1, 2, 3, 4], solid=False, uv=[(x, y / 2) for x, y, _z in corners])
    low = sunk(Model('v', vertices=corners, faces=[gable]), {'foot': 0.0, 'drop': 20.0})
    assert [y for _x, y, _z in low.vertices] == [20, 20, -200, -260, -200]
    assert np.allclose(low.faces[0].uv, [(x, y / 2) for x, y, _z in low.vertices])


def test_an_older_export_sinks_nothing(tmp_path):
    """Without the export's table the overhaul's meshes stay as they are."""
    assert sink_overrides(tmp_path, tmp_path) == []
