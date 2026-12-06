"""FO3/FNV collision materials: their own enum, and sub-shapes stored on the packed data.

See: docs/commentary/asset_convert_falloutnv.md#materials--128-values-32-bases
"""
from types import SimpleNamespace

from asset_convert.nif.pyffi_monkey_patch import apply_patches
apply_patches()

from asset_convert.collision import collision_falloutnv
from asset_convert.collision.collision import _packed_sub_shapes
from asset_convert.collision.collision_material import skyrim_material

STONE, SOLID_METAL, SAND, STAIRS_STONE = 3741512247, 1288358971, 2168343821, 899511101
BROKEN_STONE, STAIRS_BROKEN_STONE = 131151687, 2892392795


def _as_fallout(flag):
    """Latch the converting mesh's source game the way `latch_source` does."""
    collision_falloutnv._SOURCE[0] = flag


def test_fallout_enum_reads_base_platform_and_stairs_bits():
    """Low five bits name the material; +32 platform keeps it; +64 makes it the stairs variant."""
    _as_fallout(True)
    try:
        assert skyrim_material(5) == SOLID_METAL
        assert skyrim_material(18) == SAND
        assert skyrim_material(37) == SOLID_METAL
        assert skyrim_material(69) == STAIRS_STONE
        assert skyrim_material(83) == STAIRS_BROKEN_STONE
        assert skyrim_material(19) == BROKEN_STONE
    finally:
        _as_fallout(False)


def test_tes4_enum_and_crcs_unchanged():
    """A TES4 index keeps its own table (15 = Stone Stairs); a Skyrim CRC passes through."""
    _as_fallout(False)
    assert skyrim_material(15) == STAIRS_STONE
    assert skyrim_material(0) == STONE
    assert skyrim_material(SAND) == SAND


def test_packed_sub_shapes_fall_back_to_the_data_block():
    """FO3/FNV keep sub-shapes on hkPackedNiTriStripsData, TES4 on the shape."""
    subs = [SimpleNamespace(num_vertices=3, material=0), SimpleNamespace(num_vertices=3, material=5)]
    shape = SimpleNamespace(sub_shapes=[], data=SimpleNamespace(sub_shapes=subs))
    assert [s.material for s in _packed_sub_shapes(shape)] == [0, 5]
