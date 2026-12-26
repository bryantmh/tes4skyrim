"""Redguard's surface materials, its worn stairs, and feet carried down into the land."""
import numpy as np

from asset_convert.collision.collision_stairs import WORN_TILT_DEG, stairs_materials
from tes4_export.record_types.morrowind_materials import CLOTH, METAL, SAND, STONE, WOOD
from tes4_export.redguard_footing import ground_at, sink_overrides
from tes4_export.redguard_materials import ground_lines, page_material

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


def test_an_older_export_sinks_nothing(tmp_path):
    """Without the export's table the overhaul's meshes stay as they are."""
    assert sink_overrides(tmp_path, tmp_path) == []
