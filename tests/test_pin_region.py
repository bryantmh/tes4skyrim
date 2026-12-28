"""The shipped-mesh pin planner reads only the target's worldspace and keeps existing edges whole."""
import struct

from shapely.geometry import Polygon

from tools.navmesh.authored import in_scope
from tools.navmesh.pin_region import densify, old_edges, ring_of


def _header(world, cell_or_grid):
    """An NVNM header: version, CRC, worldspace, then the interior cell or the exterior grid."""
    return struct.pack('<IIII', 12, 0, world, cell_or_grid)


def test_an_exterior_scope_reads_only_its_own_worldspace():
    """Two worlds' meshes at the same grid square: only the asked-for world's is in scope."""
    crucible, tamriel = _header(0x01011F7E, 0x00040010), _header(0x0100003C, 0x00040010)
    assert in_scope(crucible, None, 0x011F7E)
    assert not in_scope(tamriel, None, 0x011F7E)
    assert not in_scope(_header(0, 0x011F7E), None, 0x011F7E)


def test_an_interior_scope_reads_only_its_cell():
    """An interior cell matches by its low 24 bits and never an exterior mesh."""
    assert in_scope(_header(0, 0x010122EF), 0x0122EF, None)
    assert not in_scope(_header(0x01011F7E, 0x0122EF), 0x0122EF, None)


def test_an_outline_edge_along_an_existing_edge_gets_no_new_points():
    """A side lying on a shipped triangle's edge stays whole; the open sides are densified."""
    verts = [(0.0, 0.0, 0.0), (200.0, 0.0, 0.0), (100.0, -50.0, 0.0)]
    edges = old_edges(verts, [(0, 1, 2)])
    poly = densify(Polygon([(0, 0), (200, 0), (200, 200), (0, 200)]), edges)
    pts = list(poly.exterior.coords)[:-1]
    assert not [p for p in pts if p[1] == 0 and 0 < p[0] < 200]
    assert [p for p in pts if p[0] == 200 and 0 < p[1] < 200]


def test_a_ring_never_takes_a_vertex_of_another_storey():
    """A balcony corner right above the hole's corner stays the balcony's: the ring gets a new point there."""
    verts = [(0.0, 0.0, 300.0), (100.0, 0.0, 0.0), (100.0, 100.0, 0.0)]
    ring = ring_of(verts, [], Polygon([(0, 0), (100, 0), (100, 100)]), set(), lambda x, y: 0.0)
    assert {(x, y): k for k, x, y in ring} == {(0, 0): None, (100, 0): 1, (100, 100): 2}
