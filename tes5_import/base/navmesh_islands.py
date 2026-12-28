"""Which of a cell's navmeshes is its main one, and the island entry the others get in NAVI.

See: docs/commentary/tes5_import_navmesh.md#one-main-mesh-per-cell
"""

import struct
from collections import defaultdict

#: NVMI flag "Is Island": the entry carries its own outline and is matched by it, not by its cell.
NVMI_FLAG_ISLAND = 0x20


def outline_of(verts, tris) -> tuple:
    """`(verts, tris)` holding only the vertices `tris` use, renumbered, each triangle its three corners."""
    used = sorted({v for t in tris for v in t[:3]})
    local = {v: i for i, v in enumerate(used)}
    return [verts[v] for v in used], [tuple(local[v] for v in t[:3]) for t in tris]


def pack_outline(outline) -> bytes:
    """An NVMI entry's Island Data: bounds, triangles, vertices."""
    verts, tris = outline
    axes = list(zip(*verts))
    return b''.join((struct.pack('<6f', *map(min, axes), *map(max, axes)),
                     struct.pack('<I', len(tris)), *(struct.pack('<3H', *t) for t in tris),
                     struct.pack('<I', len(verts)), *(struct.pack('<3f', *v[:3]) for v in verts)))


def island_data_end(data, at: int) -> int:
    """The offset past the Has Island Data byte at `at` of an NVMI body, and past the data it announces."""
    if not data[at]:
        return at + 1
    tris = at + 25
    verts = tris + 4 + 6 * struct.unpack_from('<I', data, tris)[0]
    return verts + 4 + 12 * struct.unpack_from('<I', data, verts)[0]


def _cell_key(meta: dict) -> tuple:
    """The pathing cell an NVMI entry names: a grid square of a world, or an interior."""
    if meta['is_exterior']:
        return meta['wrld_fid'], meta['grid_x'], meta['grid_y']
    return 0, meta['cell_fid'], 0


def island_fids(metas: list) -> set:
    """The navmeshes that are not their cell's main one: that is the largest with a door, else the largest.

    A mesh without an `outline` is never made an island.
    See: docs/commentary/tes5_import_navmesh.md#one-main-mesh-per-cell
    """
    cells = defaultdict(list)
    for meta in metas:
        cells[_cell_key(meta)].append(meta)
    out = set()
    for group in cells.values():
        main = max(group, key=lambda m: (bool(m.get('door_refs')), len((m.get('outline') or ((), ()))[1])))
        out.update(m['fid'] for m in group if m is not main and m.get('outline'))
    return out
