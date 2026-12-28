"""Tests for LAND VHGT decoding and NAVM/NAVI binary packing.

The NVNM/NVMI/NAVI layouts are validated against real Skyrim.esm records
(tools/navmesh/dump.py).  Those layouts are byte-exact and must not drift.

The geometry-behaviour tests that used to live here ("floors become navmesh,
walls do not", "an NPC walks OVER a rug but AROUND a table") drove the
voxelize/region/spanmesh generator through synthetic collision soups.  That
generator was replaced by the pathgrid CORRIDOR model (tes5_import/navmesh/
corridor.py) and has now been deleted, so those tests and their fixtures went
with it — they asserted rules the corridor model does not have: it derives the
mesh from the pathgrid rather than discovering walkable surface from collision.
Corridor geometry is verified against real cells instead, by the tools in
tools/ (navmesh_check.py, navmesh_reach.py, navmesh_slope_check.py).
"""

import struct
import zlib

import pytest

pytest.importorskip("numpy")
pytest.importorskip("scipy")

from tes5_import.navmesh import from_pgrd as p2n
from tes5_import.navmesh.lookup_grid import build_navmesh_grid
from tes5_import.base.navmesh_islands import island_data_end, island_fids
from tes5_import.navmesh.navi import build_navi_record


class FakeWriter:
    def __init__(self, start=0x01000800):
        self._next = start

    def alloc_formid(self):
        fid = self._next
        self._next += 1
        return fid


    def derive_formid(self, site, key):
        if not hasattr(self, '_derived'):
            self._derived = {}
        k = (site, repr(key))
        if k not in self._derived:
            self._derived[k] = self.alloc_formid()
        return self._derived[k]
# ---------------------------------------------------------------------------
# LAND VHGT decoding
# ---------------------------------------------------------------------------

def test_vhgt_offset_is_scaled_like_the_deltas():
    """The VHGT offset float is in delta units and scales by 8, like the deltas.

    Regression: the old decoder did `offset / 8` in and `* 8` out, which cancels
    for the deltas but ANNIHILATES the offset — putting exterior terrain
    thousands of units below the objects standing on it (Tamriel 47,6 decoded to
    z=829..3213 while its own REFRs sat at z=18288..19776).
    """
    from tes5_import.navmesh.world import decode_vhgt
    offset = 2397.0
    data = struct.pack('<f', offset) + bytes(33 * 33)   # all-zero gradients
    grid = decode_vhgt(data.hex())
    assert grid is not None
    assert grid.min() == pytest.approx(offset * 8.0)
    assert grid.max() == pytest.approx(offset * 8.0)


def test_wall_face_rotated_flat_becomes_floor():
    """A cached wall face that the placement lays flat is walkable (Nehrim cave rocks)."""
    import math
    from tes5_import.navmesh.world import gather_cell_geometry
    wall = [0, 0, 0, 100, 0, 0, 0, 0, 100]
    refr = {'NAME': '00000ABC', 'PosX': '0', 'PosY': '0', 'PosZ': '0',
            'RotX': str(math.pi / 2), 'RotY': '0', 'RotZ': '0'}
    walk, block = gather_cell_geometry([refr], {0xABC: 'rock'},
                                       lambda _k: {'w': [], 'b': wall})
    assert len(walk) == 1 and len(block) == 0


def test_vhgt_constant_slope_accumulates_linearly():
    from tes5_import.navmesh.world import decode_vhgt
    deltas = bytes([1]) * (33 * 33)          # +1 per step on both axes
    data = struct.pack('<f', 0.0) + deltas
    grid = decode_vhgt(data.hex())
    assert grid[0][0] == pytest.approx(8.0)
    assert grid[0][32] == pytest.approx(33 * 8.0)
    assert grid[32][0] == pytest.approx(33 * 8.0)


# ---------------------------------------------------------------------------
# NVNM / NAVI binary layout (validated against real Skyrim.esm records)
# ---------------------------------------------------------------------------

def _decode_nvnm(nvnm):
    p = 0
    ver = struct.unpack_from('<I', nvnm, p)[0]
    p += 4
    crc = struct.unpack_from('<I', nvnm, p)[0]
    p += 4
    wrld = struct.unpack_from('<I', nvnm, p)[0]
    p += 4
    if wrld == 0:
        parent = struct.unpack_from('<I', nvnm, p)[0]
        grid = None
    else:
        gy, gx = struct.unpack_from('<hh', nvnm, p)
        parent, grid = None, (gx, gy)
    p += 4
    nv = struct.unpack_from('<I', nvnm, p)[0]
    p += 4
    verts = []
    for _ in range(nv):
        verts.append(struct.unpack_from('<fff', nvnm, p))
        p += 12
    nt = struct.unpack_from('<I', nvnm, p)[0]
    p += 4
    tris, adj, flags = [], [], []
    for _ in range(nt):
        t = struct.unpack_from('<6h2H', nvnm, p)
        tris.append(t[0:3])
        adj.append(t[3:6])
        flags.append(t[6])
        p += 16
    return {'ver': ver, 'crc': crc, 'wrld': wrld, 'parent': parent,
            'grid': grid, 'verts': verts, 'tris': tris, 'adj': adj,
            'flags': flags}


def test_nvnm_header_constants():
    """Version and CRC constants must not drift from Skyrim.esm."""
    assert p2n.NVNM_VERSION == 12
    assert p2n.PATHING_CELL_CRC == 0xA5E9A03C
    assert p2n.PATHING_DOOR_CRC == 0xE48B73F3


def test_nvnm_roundtrip_and_adjacency_symmetry():
    verts = [(0.0, 0.0, 0.0), (100.0, 0.0, 0.0), (100.0, 100.0, 0.0),
             (0.0, 100.0, 0.0)]
    tris = [(0, 1, 2), (0, 2, 3)]
    adj = p2n.compute_adjacency(tris)
    nvnm = p2n.pack_nvnm(verts, tris, adj, [0] * len(tris),
                          wrld_fid=0, cell_fid=0x00001234,
                          grid_x=0, grid_y=0, is_exterior=False)
    d = _decode_nvnm(nvnm)
    assert d['ver'] == 12
    assert d['crc'] == 0xA5E9A03C
    assert d['parent'] == 0x00001234
    assert len(d['verts']) == 4
    assert len(d['tris']) == 2
    for ti, a in enumerate(d['adj']):
        for tj in a:
            if tj >= 0:
                assert ti in d['adj'][tj], "adjacency is not symmetric"


def test_nvnm_exterior_writes_grid_y_then_x():
    verts = [(0.0, 0.0, 0.0), (100.0, 0.0, 0.0), (100.0, 100.0, 0.0)]
    tris = [(0, 1, 2)]
    nvnm = p2n.pack_nvnm(verts, tris, p2n.compute_adjacency(tris), [0],
                          wrld_fid=0x0000003C, cell_fid=0,
                          grid_x=7, grid_y=-3, is_exterior=True)
    d = _decode_nvnm(nvnm)
    assert d['wrld'] == 0x0000003C
    assert d['grid'] == (7, -3)


def test_all_triangles_carry_found_flag():
    verts = [(0.0, 0.0, 0.0), (100.0, 0.0, 0.0), (100.0, 100.0, 0.0)]
    tris = [(0, 1, 2)]
    nvnm = p2n.pack_nvnm(verts, tris, p2n.compute_adjacency(tris), [0],
                          wrld_fid=0, cell_fid=1, grid_x=0, grid_y=0,
                          is_exterior=False)
    d = _decode_nvnm(nvnm)
    assert d['flags'][0] & p2n._TRI_FLAG_FOUND


def test_lookup_grid_lists_a_triangle_in_every_cell_it_overlaps():
    """A long triangle is in both cells it crosses; a cell it misses lacks it.

    See: docs/reference/navmesh_engine_contracts.md#the-lookup-grid
    """
    verts = [(0.0, 0.0, 0.0), (190.0, 10.0, 0.0), (10.0, 20.0, 0.0),
             (150.0, 150.0, 0.0), (160.0, 150.0, 0.0), (150.0, 160.0, 0.0)]
    grid = build_navmesh_grid(verts, [(0, 1, 2), (3, 4, 5)], 0.0, 0.0, 200.0, 200.0, 2)
    assert grid == [[0], [0], [], [1]]


def test_water_flag_set_below_water_height():
    verts = [(0.0, 0.0, -50.0), (100.0, 0.0, -50.0), (100.0, 100.0, -50.0),
             (0.0, 0.0, 50.0), (100.0, 0.0, 50.0), (100.0, 100.0, 50.0)]
    tris = [(0, 1, 2), (3, 4, 5)]
    flags = p2n.compute_water_flags(verts, tris, water_z=0.0)
    assert flags[0] == p2n.TRI_FLAG_WATER
    assert flags[1] == 0


def test_navm_record_is_compressed():
    verts = [(0.0, 0.0, 0.0), (100.0, 0.0, 0.0), (100.0, 100.0, 0.0)]
    tris = [(0, 1, 2)]
    nvnm = p2n.pack_nvnm(verts, tris, p2n.compute_adjacency(tris), [0],
                          wrld_fid=0, cell_fid=1, grid_x=0, grid_y=0,
                          is_exterior=False)
    from tes5_import.base.writer import pack_subrecord
    rec = p2n.pack_navm_record(0x01000801, pack_subrecord('NVNM', nvnm))
    sig, size, flags, formid = struct.unpack_from('<4sIII', rec, 0)
    assert sig == b'NAVM'
    assert flags & 0x00040000, "NAVM must be written compressed"
    assert formid == 0x01000801
    subs = zlib.decompress(rec[24:24 + size][4:])
    assert subs[:4] == b'NVNM'


def test_navi_record_layout():
    metas = [{
        'fid': 0x01000801, 'wrld_fid': 0, 'cell_fid': 0x00001234,
        'grid_x': 0, 'grid_y': 0, 'is_exterior': False,
        'center': (1.0, 2.0, 3.0), 'base_objects': [],
    }]
    rec = build_navi_record(0x01000900, metas)
    assert rec[:4] == b'NAVI'
    # NAVI carries no EDID; the first subrecord is NVER.
    assert rec[24:28] == b'NVER'


# ---------------------------------------------------------------------------
# Edge Links — cross-cell navmesh stitching

_CELL = 4096.0


def _edge_link_cell(gx, gy, fid, hug_west):
    """A 2-triangle quad hugging one vertical edge of an exterior cell."""
    from tes5_import.base.writer import pack_subrecord
    x0, x1 = gx * _CELL, (gx + 1) * _CELL
    y0, y1 = gy * _CELL, gy * _CELL + 512
    if hug_west:
        verts = [(x0, y0, 0.0), (x0 + 512, y0, 0.0),
                 (x0 + 512, y1, 0.0), (x0, y1, 0.0)]
    else:
        verts = [(x1 - 512, y0, 0.0), (x1, y0, 0.0),
                 (x1, y1, 0.0), (x1 - 512, y1, 0.0)]
    nvnm = p2n.pack_nvnm(verts, [(0, 1, 2), (0, 2, 3)],
                          [(-1, -1, 1), (0, -1, -1)], [0, 0],
                          0x0100003C, 0, gx, gy, True)
    rec = p2n.pack_navm_record(fid, pack_subrecord('NVNM', nvnm))
    meta = {'fid': fid, 'wrld_fid': 0x0100003C, 'grid_x': gx, 'grid_y': gy,
            'is_exterior': True}
    return rec, meta


def _two_cell_cache():
    return {
        ('a', 1): _edge_link_cell(0, 0, 0x1000, hug_west=False),
        ('b', 2): _edge_link_cell(1, 0, 0x2000, hug_west=True),
    }


def _decode_view(navm_bytes, fid):
    from tes5_import.navmesh import edge_links as el
    blob, _pre, _post = el.extract_nvnm(navm_bytes)
    return el.NavMeshView(fid, blob)


def test_adjacent_cells_get_reciprocal_portal_links():
    """Two cells meeting at a seam must link to each other, both ways."""
    from tes5_import.navmesh.edge_links import build_edge_links, LINK_TYPE_PORTAL
    cache = _two_cell_cache()
    made = build_edge_links(cache, verbose=False)
    assert made == 2, 'one link per side of the seam'

    a = _decode_view(cache[('a', 1)][0], 0x1000)
    b = _decode_view(cache[('b', 2)][0], 0x2000)
    assert len(a.links) == 1 and len(b.links) == 1
    # Reciprocal: each names the OTHER mesh.
    assert a.links[0][0] == LINK_TYPE_PORTAL
    assert a.links[0][1] == 0x2000
    assert b.links[0][1] == 0x1000
    # ...and each points at a real triangle in the other mesh.
    assert 0 <= a.links[0][2] < len(b.tris)
    assert 0 <= b.links[0][2] < len(a.tris)


def test_linked_edge_field_is_an_index_not_a_neighbour():
    """The flagged edge field must become an index into Edge Links."""
    from tes5_import.navmesh.edge_links import build_edge_links
    cache = _two_cell_cache()
    build_edge_links(cache, verbose=False)
    a = _decode_view(cache[('a', 1)][0], 0x1000)
    flagged = [(i, t) for i, t in enumerate(a.tris) if t[6] & 0x0007]
    assert flagged, 'some triangle edge must be flagged as an external link'
    for _i, t in flagged:
        for slot in range(3):
            if t[6] & (1 << slot):
                idx = t[3 + slot]
                assert 0 <= idx < len(a.links), \
                    'flagged edge must index the Edge Links array'


def test_non_adjacent_cells_are_not_linked():
    """Cells that share no seam must not be stitched."""
    from tes5_import.navmesh.edge_links import build_edge_links
    cache = {
        ('a', 1): _edge_link_cell(0, 0, 0x1000, hug_west=False),
        ('far', 2): _edge_link_cell(5, 5, 0x3000, hug_west=True),
    }
    assert build_edge_links(cache, verbose=False) == 0


def test_edge_linked_navm_round_trips_to_exact_length():
    """A re-packed NAVM must still consume exactly its blob (no drift)."""
    from tes5_import.navmesh.edge_links import build_edge_links
    cache = _two_cell_cache()
    build_edge_links(cache, verbose=False)
    for key, (rec, meta) in cache.items():
        size, flags = struct.unpack_from('<II', rec, 4)
        body = rec[24:24 + size]
        if flags & 0x00040000:
            body = zlib.decompress(body[4:])
        assert body[:4] == b'NVNM'


def test_edge_links_are_deterministic():
    """Same input must give byte-identical output (the ESM is reproducible)."""
    from tes5_import.navmesh.edge_links import build_edge_links
    c1, c2 = _two_cell_cache(), _two_cell_cache()
    build_edge_links(c1, verbose=False)
    build_edge_links(c2, verbose=False)
    for key in c1:
        assert c1[key][0] == c2[key][0]


# ---------------------------------------------------------------------------
# NAVI connectivity mirror — the engine's navmesh info map

def _parse_nvmi_entries(navi_rec):
    entries = {}
    off = 24
    while off + 6 <= len(navi_rec):
        sig = navi_rec[off:off + 4]
        sz = struct.unpack_from('<H', navi_rec, off + 4)[0]
        sd = navi_rec[off + 6:off + 6 + sz]
        off += 6 + sz
        if sig != b'NVMI':
            continue
        p = 0
        fid = struct.unpack_from('<I', sd, p)[0]; p += 24
        ne = struct.unpack_from('<I', sd, p)[0]; p += 4
        edges = list(struct.unpack_from(f'<{ne}I', sd, p)); p += 4 * ne
        npf = struct.unpack_from('<I', sd, p)[0]; p += 4 + 4 * npf
        nd = struct.unpack_from('<I', sd, p)[0]; p += 4
        doors = []
        for _ in range(nd):
            crc, dref = struct.unpack_from('<II', sd, p); p += 8
            assert crc == 0xE48B73F3, 'door link CRC must be PathingDoor'
            doors.append(dref)
        entries[fid] = (edges, doors)
    return entries


def test_nvmi_mirrors_edge_links_after_stitching():
    """Stitched meshes must advertise their neighbours in their NVMI entry."""
    from tes5_import.navmesh.edge_links import build_edge_links
    cache = _two_cell_cache()
    build_edge_links(cache, verbose=False)
    metas = [meta for (_rec, meta) in cache.values()]
    for m in metas:
        m.setdefault('cell_fid', 0)
        m.setdefault('center', (0.0, 0.0, 0.0))
    rec = build_navi_record(0x00012FB4, metas)
    entries = _parse_nvmi_entries(rec)
    assert entries[0x1000][0] == [0x2000]
    assert entries[0x2000][0] == [0x1000]


def test_nvmi_mirrors_door_links():
    """A mesh's door-triangle refs must appear as NVMI Door Links."""
    meta = {
        'fid': 0x01000801, 'wrld_fid': 0, 'cell_fid': 0x00001234,
        'grid_x': 0, 'grid_y': 0, 'is_exterior': False,
        'center': (1.0, 2.0, 3.0), 'base_objects': [],
        'door_refs': [0x01047A11, 0x01047A15],
    }
    rec = build_navi_record(0x00012FB4, [meta])
    entries = _parse_nvmi_entries(rec)
    assert entries[0x01000801][1] == [0x01047A11, 0x01047A15]


def _two_mesh_interior():
    """A big mesh without a door and a small one with, in one interior, and a lone mesh in another."""
    square = ([(0.0, 0.0, 0.0), (8.0, 0.0, 0.0), (8.0, 8.0, 0.0), (0.0, 8.0, 2.0)], [(0, 1, 2), (0, 2, 3)])
    base = {'wrld_fid': 0, 'grid_x': 0, 'grid_y': 0, 'is_exterior': False, 'center': (1.0, 2.0, 3.0)}
    return [dict(base, fid=1, cell_fid=0x10, outline=square),
            dict(base, fid=2, cell_fid=0x10, outline=(square[0][:3], square[1][:1]), door_refs=[0xA1]),
            dict(base, fid=3, cell_fid=0x11, outline=square)]


def test_a_cell_has_one_main_navmesh_and_the_rest_are_islands():
    """The mesh with the door is the cell's main one; the other carries the island flag and its outline."""
    rec = build_navi_record(0x00012FB4, _two_mesh_interior())
    assert island_fids(_two_mesh_interior()) == {1}
    at = rec.index(b'NVMI') + 6
    size = struct.unpack_from('<H', rec, at - 2)[0]
    entry = rec[at:at + size]
    assert struct.unpack_from('<II', entry) == (1, 0x20)
    assert entry[36] == 1 and island_data_end(entry, 36) == size - 12
    assert struct.unpack_from('<6f', entry, 37) == (0.0, 0.0, 0.0, 8.0, 8.0, 2.0)
    assert len(rec) == len(build_navi_record(0x00012FB4, [dict(m, outline=None) for m in _two_mesh_interior()])) + 24 + 4 + 12 + 4 + 48


def test_navi_is_override_of_vanilla_singleton():
    from tes5_import.navmesh.navi import NAVI_SINGLETON_FID
    assert NAVI_SINGLETON_FID == 0x00012FB4


class TestNativeGrowGuards:
    """The native corridor-grow extension must never abort the process.

    A C++ exception escaping the extension (its allocations sit inside
    Py_BEGIN_ALLOW_THREADS) reaches std::terminate() and kills the interpreter
    by abort(). In a process-pool worker that surfaced in the parent only as an
    opaque BrokenProcessPool with no traceback -- and under pythonw.exe the
    worker's stderr goes nowhere either, so nothing explained the failure.

    Nehrim triggers it for real: 17 REFRs across 10 base objects carry an
    uninitialised PosY of 8.936455989415117e+17, which stretched a cell's
    triangle soup to 8.9e17 units and blew the dense bucket grid up to 5.4e14
    buckets (a 4-billion-GB request).
    """

    def _stations(self, np):
        # One march station: cx,cy,cz,dirx,diry,tanx,tany,lo,edge_index
        return np.array([[0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 1.0, 0.0, -1.0]],
                        dtype=np.float64)

    def _params(self):
        """The march tunables grow_strips reads, with no LAND."""
        from tes5_import.navmesh import params as p
        return {'land_from': float(2 ** 31 - 1), 'land_ox': 0.0, 'land_oy': 0.0,
                'step': p.RIBBON_GROW_STEP, 'min_half': p.RIBBON_GROW_MIN_HALF,
                'half_width': p.RIBBON_HALF_WIDTH, 'slab_half_w': p.RIBBON_GROW_SLAB_HALF_WIDTH,
                'slab_depth': p.RIBBON_GROW_SLAB_DEPTH, 'slab_z_bottom': p.RIBBON_GROW_SLAB_Z_BOTTOM,
                'agent_height': p.AGENT_HEIGHT, 'max_climb': p.MAX_CLIMB,
                'ztol': p.SEED_Z_TOLERANCE, 'cap': p.RIBBON_GROW_MAX_HALF,
                'bisect': p.RIBBON_GROW_BISECT}

    def _tri(self, np, y):
        return np.array([[[0.0, y, 0.0], [10.0, y, 0.0], [0.0, y, 10.0]]],
                        dtype=np.float64)

    def test_absurd_extent_raises_instead_of_aborting(self):
        """A garbage coordinate must raise ValueError, not abort the process."""
        np = pytest.importorskip("numpy")
        from tes5_import.navmesh import corridor_grow as cg

        blocking = np.concatenate([self._tri(np, 0.0),
                                   self._tri(np, 8.936455989415117e+17)])
        with pytest.raises(ValueError):
            cg._native.grow_strips(
                blocking, None, self._stations(np), self._params())

    def test_non_finite_coordinate_raises(self):
        """NaN/Inf propagate through the extent maths, so reject them up front."""
        np = pytest.importorskip("numpy")
        from tes5_import.navmesh import corridor_grow as cg

        for bad in (float('nan'), float('inf')):
            blocking = np.concatenate([self._tri(np, 0.0), self._tri(np, bad)])
            with pytest.raises(ValueError):
                cg._native.grow_strips(
                    blocking, None, self._stations(np), self._params())

    def test_normal_soup_still_grows(self):
        """The guards must not reject legitimate cell-sized geometry."""
        np = pytest.importorskip("numpy")
        from tes5_import.navmesh import corridor_grow as cg

        # A 4096-unit exterior cell is 33x33 buckets -- far under the ceiling.
        blocking = np.concatenate([self._tri(np, 0.0), self._tri(np, 4096.0)])
        out = cg._native.grow_strips(
            blocking, None, self._stations(np), self._params())
        assert len(out) == 1
        assert out[0] >= 0.0


class TestPlacementSanity:
    """Garbage REFR placements must be dropped before they reach the native code."""

    def test_absurd_and_non_finite_placements_rejected(self):
        """Nehrim's PosY 8.9e17, NaN, inf, a NaN scale and 2x MAX_PLACEMENT all fail."""
        np = pytest.importorskip("numpy")
        from tes5_import.navmesh.world import finite_placement, MAX_PLACEMENT

        ok = np.array([100.0, -200.0, 30.0])
        assert finite_placement(ok, 1.0)
        for bad in ([1.68e-36, 8.936455989415117e+17, 0.0], [0.0, float('nan'), 0.0],
                    [0.0, float('inf'), 0.0], [MAX_PLACEMENT * 2, 0.0, 0.0]):
            assert not finite_placement(np.array(bad), 1.0)
        assert not finite_placement(ok, float('nan'))

    def test_wild_pathgrid_points_dropped_and_renumbered(self):
        """Issue #112: points 1 and 3 at 1.5e9 go with their edges; the rest and the InterCell renumber."""
        from tes5_import.navmesh.from_pgrd import cell_graph, record_graph

        wild = (1523151872.0, -1074418304.0, 1388934016.0)
        pts = [(10.0, 10.0, 0.0), wild, (500.0, 10.0, 0.0), wild, (900.0, 10.0, 0.0)]
        nbrs = {0: [1, 2], 1: [0, 3], 2: [0, 4], 3: [1, 4], 4: [2, 3]}
        rec = {'DATA.PointCount': '5', 'ParentWRLD': '0000003C',
               'InterCellCount': '2', 'InterCell[0].LocalPoint': '4',
               'InterCell[0].X': '4200.0', 'InterCell[0].Y': '10.0', 'InterCell[0].Z': '0.0',
               'InterCell[1].LocalPoint': '3',
               'InterCell[1].X': '4200.0', 'InterCell[1].Y': '20.0', 'InterCell[1].Z': '0.0'}
        for i, (x, y, z) in enumerate(pts):
            rec.update({'Point[%d].X' % i: repr(x), 'Point[%d].Y' % i: repr(y),
                        'Point[%d].Z' % i: repr(z), 'Point[%d].Connections' % i: str(len(nbrs[i]))})
            rec.update(('Point[%d].Edge[%d]' % (i, n), str(t)) for n, t in enumerate(nbrs[i]))

        assert record_graph(rec) == ([pts[0], pts[2], pts[4]], [(0, 1), (1, 2)])
        points, edges, *_ = cell_graph(rec, {'XCLC.X': '0', 'XCLC.Y': '0'})
        assert points[3] == (4200.0, 10.0, 0.0)
        assert edges == [(0, 1), (1, 2), (2, 3)]
