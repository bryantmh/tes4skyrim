"""seeding: the playable-area filter against the scalar test it replaced, and cells whose only mesh is a pin."""

import random

import numpy as np

from tes5_import.navmesh.seeding import build_pinned, inside_any, pinned_graph


def _inside(x, y, poly):
    """The scalar even-odd test: (x, y) lies inside the polygon."""
    hit = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            hit = not hit
    return hit


def _polygon(rng):
    """A random polygon on a coarse grid, so horizontal edges and shared vertices occur."""
    return [(float(rng.randint(-8, 8) * 512), float(rng.randint(-8, 8) * 512))
            for _ in range(rng.randint(1, 12))]


def test_inside_any_matches_the_scalar_test():
    """Every point's answer equals any() of the scalar test over the polygons, vertex hits included."""
    rng = random.Random(3)
    for _ in range(60):
        polys = [_polygon(rng) for _ in range(rng.randint(0, 4))]
        pts = [(rng.randint(-10, 10) * 256.0, rng.randint(-10, 10) * 256.0) for _ in range(200)]
        px = np.array([p[0] for p in pts]).reshape(20, 10)
        py = np.array([p[1] for p in pts]).reshape(20, 10)
        want = [any(_inside(x, y, poly) for poly in polys) for x, y in pts]
        assert inside_any(px, py, polys).ravel().tolist() == want


def _tri(*corners):
    """A flat triangle at height 200 from (x, y) corners."""
    return tuple((float(x), float(y), 200.0) for x, y in corners)


def test_pinned_graph_links_triangles_that_share_a_side():
    """Two joined triangles give two nodes and one edge; a triangle apart gets no edge; one alone is no graph."""
    a, b, far = _tri((0, 0), (90, 0), (0, 90)), _tri((90, 0), (90, 90), (0, 90)), _tri((900, 0), (990, 0), (900, 90))
    points, edges = pinned_graph([a, b, far])
    assert points[0] == (30.0, 30.0, 200.0) and len(points) == 3
    assert edges == [(0, 1)]
    assert pinned_graph([a]) is None and pinned_graph([]) is None


def test_only_a_pinned_cell_with_no_mesh_is_built_from_its_pin():
    """A cell seeding already meshed and an unpinned empty one are left alone."""
    land = {'pgrd_rec': {'FormID': '1'}, 'cell_rec': {}, 'land_rec': None, 'key': 'deck'}
    seedable = {(1, 0, 0): dict(land, pinned=[(5.0, 5.0, 200.0)]), (1, 1, 0): dict(land, key='sea', pinned=[]),
                (1, 2, 0): dict(land, key='meshed', pinned=[(9.0, 9.0, 0.0)])}
    cache = {'meshed': (b'mesh', {})}
    ran = []

    def run(jobs):
        """Record the jobs; every one builds."""
        ran.extend((job['key'], job['pinned_only']) for job in jobs)
        return {job['key']: (b'deck', {}) for job in jobs}

    assert build_pinned(cache, seedable, lambda key: 7, run) == [land['pgrd_rec']]
    assert ran == [('deck', True)] and cache['meshed'] == (b'mesh', {}) and cache['deck'] == (b'deck', {})
