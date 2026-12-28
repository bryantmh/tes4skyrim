"""Path-toggling bases people walk on lose the Obstacle flag; gates and sunken walls keep it."""
import numpy as np

from asset_convert.collision import end_pose
from tes5_import.base import obstacles, path_floors

TOGGLES = 'scn Bridge\\r\\nbegin onActivate\\r\\n\\tenableLinkedPathPoints\\r\\nend'


def _slab(half_x, half_y, z):
    """Two triangles of a level rectangle at height z."""
    a, b, c, d = ((x, y, z) for x, y in ((-half_x, -half_y), (half_x, -half_y), (half_x, half_y), (-half_x, half_y)))
    return np.array([[a, b, c], [a, c, d]], float)


def test_a_point_floating_over_a_deck_stands_on_it():
    """Authored points float over the floor (54 units at the monastery bridge)."""
    assert end_pose._stands_on(_slab(100, 60, 0.0), (0.0, 0.0, 54.0))


def test_a_sunken_wall_s_thin_top_carries_nobody():
    """A secret wall sunk flush into the floor reaches the point but leaves no room to stand."""
    assert not end_pose._stands_on(_slab(100, 10, 0.0), (0.0, 0.0, 0.0))


def test_a_gate_raised_over_the_point_carries_nobody():
    """The raised gate's top is above the point, not under it."""
    assert not end_pose._stands_on(_slab(100, 60, 200.0), (0.0, 0.0, 0.0))


def _plugin():
    """One path-toggling bridge placed at (1000, 0, 0), turned a quarter, with one linked point 50 along world Y."""
    return {'SCPT': [{'FormID': '00000001', 'SCTX': TOGGLES}],
            'ACTI': [{'FormID': '0000000A', 'SCRI': '00000001', 'Model.MODL': 'bridge.nif'}],
            'REFR': [{'FormID': '000000F0', 'NAME': '0000000A', 'PosX': '1000', 'PosY': '0', 'PosZ': '0',
                      'RotX': '0', 'RotY': '0', 'RotZ': '1.5707963'}],
            'PGRD': [{'RefMapCount': '1', 'RefMap[0].Reference': '000000F0', 'RefMap[0].Point[0]': '3',
                      'Point[3].X': '1000', 'Point[3].Y': '50', 'Point[3].Z': '20'}]}


def test_only_a_base_its_own_points_stand_on_loses_the_flag(monkeypatch):
    """The linked point reaches the mesh test in the model's own space, and its verdict decides the flag."""
    plugin, seen = _plugin(), []
    base = plugin['ACTI'][0]
    monkeypatch.setattr(path_floors, '_mesh', lambda model, roots: model)
    for verdict in (False, True):
        obstacles.index_obstacles(plugin, {})
        monkeypatch.setattr(path_floors, 'carries', lambda data, points: seen.append(points) or verdict)
        assert path_floors.index_path_floors(plugin, []) == int(verdict)
        assert obstacles.has_obstacle_flag(base, 'ACTI') is not verdict
    assert np.allclose(np.abs(seen[0][0]), (50.0, 0.0, 20.0), atol=1e-4)
