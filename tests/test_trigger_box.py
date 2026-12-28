"""A Dialogue package whose trigger location is a trigger box.

See: docs/commentary/tes5_import_package.md#a-trigger-box-is-the-trigger
"""

import pytest

from tes5_import.packages.types_falloutnv import index_trigger_boxes, trigger_place

_BOX = {'FormID': '0015D9BA', 'XPRM.BoundX': '30.0', 'XPRM.BoundY': '40.0', 'XPRM.BoundZ': '0.5'}


def _package(radius: int) -> dict:
    """A package triggered at the box, or at the plain reference when the box is not one."""
    return {'PLD2.Type': '0', 'PLD2.Location': _BOX['FormID'], 'PLD2.Radius': str(radius)}


@pytest.fixture(autouse=True)
def _forget_boxes():
    """No box of one test is known to the next."""
    yield
    index_trigger_boxes((), ())


@pytest.mark.parametrize('radius', [0, 9000])
def test_the_box_decides_not_the_radius(radius):
    """The radius reaches the box's corners, whatever the package says."""
    index_trigger_boxes([_package(radius)], [_BOX])
    assert trigger_place(_package(radius))[1] == 51


def test_a_plain_reference_keeps_the_radius():
    """Without a box a radius counts, and 0 is no trigger."""
    index_trigger_boxes([_package(150)], [{'FormID': _BOX['FormID']}])
    assert trigger_place(_package(150))[1] == 150 and trigger_place(_package(0)) is None
