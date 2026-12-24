"""A reference the author lost outside the world stays out of sight."""
import pytest

from tes5_import.record_types.lost_placements import placement_flags


@pytest.mark.parametrize('y, flags', [('23905.4', 0x400), ('-250000.0', 0x400), ('8.936455989415117e+17', 0xC00)])
def test_only_a_placement_outside_the_world_starts_disabled(y, flags):
    """An ordinary placement keeps its flags; one at an impossible position adds Initially Disabled."""
    assert placement_flags({'RecordFlags': '1024', 'PosX': '1.6e-36', 'PosY': y, 'PosZ': '0.0'}) == flags
