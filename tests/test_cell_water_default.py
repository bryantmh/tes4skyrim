"""A cell's "use the worldspace default" water height is omitted, whichever game wrote it.

See: docs/commentary/tes5_import_world.md#cell-water-default
"""

import struct

from tes5_import.record_types.world import build_cell_xclw


def test_fallout_flt_max_means_the_default():
    """FO3/FNV FLT_MAX is no height: Tranquility Lane was flooded at z 0 when it was written."""
    assert build_cell_xclw({'XCLW.WaterHeight': '3.4028234663852886e+38'}) is None


def test_tes4_sentinel_means_the_default():
    """TES4's -2147483648 is likewise omitted."""
    assert build_cell_xclw({'XCLW.WaterHeight': '-2147483648.0'}) is None


def test_an_authored_height_is_written():
    """A real height, zero included, is written as authored."""
    assert build_cell_xclw({'XCLW.WaterHeight': '-1200.5'}) == struct.pack('<f', -1200.5)
    assert build_cell_xclw({'XCLW.WaterHeight': '0.0'}) == struct.pack('<f', 0.0)
