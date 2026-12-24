"""A carried thing without thickness still gets a body. See: docs/commentary/asset_convert_collision.md#morrowind-dynamic-clutter"""
import numpy as np

from asset_convert.collision.collision_hulls import build_clutter_hull


def spans(shape):
    """How far the shape's points reach along x, y and z."""
    points = np.array([(v.x, v.y, v.z) for v in shape.vertices])
    return np.ptp(points, axis=0)


def test_a_flat_sheet_is_given_thickness():
    """Two triangles in a plane make a thin slab of their own outline."""
    a, b, c, d = np.array([(0, 0, 0), (.2, 0, 0), (.2, .3, 0), (0, .3, 0)])
    wide, long, thick = spans(build_clutter_hull([(a, b, c), (a, c, d)], 0))
    assert (round(wide, 2), round(long, 2)) == (.2, .3)
    assert 0 < thick <= .03


def test_a_solid_keeps_its_own_hull():
    """A box is not thickened."""
    corners = np.array(np.meshgrid((0, .1), (0, .2), (0, .3))).reshape(3, -1).T
    assert np.allclose(spans(build_clutter_hull([corners], 0)), (.1, .2, .3), atol=.009)
