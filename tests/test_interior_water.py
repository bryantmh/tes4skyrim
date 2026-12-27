"""Each wet interior gets the plane Skyrim draws its water from.

See: docs/commentary/tes5_import_landscape.md#interior-water-plane
"""
import struct

import pytest

from tes5_import.actors.interior_water import InteriorWater
from tes5_import.base.tes5_reader import read_record


class _Writer:
    """Collects records, and derives an id from the site and key alone."""

    def __init__(self):
        """Start empty."""
        self.records = []

    def add_record(self, sig, data):
        """Keep one record."""
        self.records.append((sig, data))

    def derive_formid(self, site, key):
        """A stand-in for the real hash."""
        return 0x01800000 + key % 0x1000 + (0x1000 if site.endswith('REFR') else 0)


def _ref(x, y, name='00000100'):
    """One placement."""
    return {'NAME': name, 'PosX': str(x), 'PosY': str(y)}


def _cell(**fields):
    """A wet interior."""
    return {'FormID': '00000900', 'DATA.Flags': '3', 'XCWT.Water': '00000200', 'XCLW.WaterHeight': '6440.0', **fields}


@pytest.fixture
def water():
    """Two waters, one of them lava, and a base that is water already."""
    return InteriorWater({'WATR': [{'FormID': '00000200'}, {'FormID': '00000300', 'MNAM.MaterialID': 'lava'}],
                          'ACTI': [{'FormID': '00000400', 'DNAM.Water': '00000200'}]}, None, _Writer())


def _floats(record, sig):
    """A subrecord as floats."""
    data = read_record(record, 0)[0].sub(sig)
    return struct.unpack(f'<{len(data) // 4}f', data)


def test_the_plane_covers_the_cell_at_its_height(water):
    """Centered on the placements, 1,024 units past them, a stray left out; one activator per water."""
    refs = [_ref(-1000, 0), _ref(3096, 2000), _ref(8.9e17, 5)]
    record, = water.refrs_for(_cell(), refs)
    assert _floats(record, b'DATA')[:3] == (1048.0, 1000.0, 6440.0)
    assert _floats(record, b'XSCL') == (3.0,)
    water.refrs_for(_cell(FormID='00000901'), refs)
    assert [sig for sig, _data in water._writer.records] == ['ACTI'] and water.placed == 2


@pytest.mark.parametrize('cell, refs', [
    (_cell(**{'DATA.Flags': '1'}), [_ref(0, 0)]),
    (_cell(**{'XCWT.Water': '00000300'}), [_ref(0, 0)]),
    (_cell(), [_ref(0, 0), _ref(5, 5, '00000400')]),
    (_cell(), []),
])
def test_dry_lava_own_water_and_empty_cells_get_none(water, cell, refs):
    """No plane where the source shows no water, lava, or a water surface of its own."""
    assert water.refrs_for(cell, refs) == []
