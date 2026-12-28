"""A body the source engine never moves converts as static, whatever mass its author left in it."""
from types import SimpleNamespace

import pytest

from asset_convert.collision import collision


@pytest.mark.parametrize('motion, constraints, static', [(7, 0, True), (0, 0, True), (0, 1, False), (4, 0, False),
                                                         (6, 0, False)])
def test_fixed_and_invalid_motion_are_static(motion, constraints, static):
    """Havok builds a fixed motion for the invalid type; a constrained body is a trap part and a box moves."""
    body = SimpleNamespace(motion_system=motion, num_constraints=constraints, mass=0.05)
    assert collision._is_scene_static(body) is static
