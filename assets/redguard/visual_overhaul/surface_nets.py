"""Mesh a signed distance function tile by tile with naive surface nets, on every core."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from core.heavy_lock import hold_heavy_lock
from core.worker_budget import free_memory_mb, worker_count

TILE, BLOCK = 64, 8
SIDE = TILE + 2
#: The memory one worker holds, and what is left free for all else that runs, in MB.
EACH, SPARE = 300, 6000
#: The fewest workers: with less the work takes so long that the memory it holds is no gain.
FEWEST = min(4, worker_count())


def sculptors():
    """How many workers a pool gets: one per core, fewer while the machine is short of memory."""
    return max(FEWEST, min(worker_count(), int((free_memory_mb() - SPARE) / EACH)))


def tile_points(low, step):
    """World points of one tile, one cell larger than TILE on each side."""
    axes = [low[i] + step * np.arange(SIDE) for i in range(3)]
    return np.stack(np.meshgrid(*axes, indexing="ij"), -1).reshape(-1, 3)


def add_crossings(field, axis, cells, total):
    """Add the zero crossings of the grid edges along `axis` to the four cells around each edge."""
    a = np.moveaxis(field, axis, 0)
    i, j, k = np.nonzero((a[1:] < 0) != (a[:-1] < 0))
    t = a[i, j, k] / (a[i, j, k] - a[i + 1, j, k])
    first, second = [x for x in range(3) if x != axis]
    for dj, dk in ((0, 0), (0, 1), (1, 0), (1, 1)):
        ok = (j >= dj) & (k >= dk) & (j - dj < SIDE - 1) & (k - dk < SIDE - 1)
        at = np.empty((3, ok.sum()), int)
        at[axis], at[first], at[second] = i[ok], j[ok] - dj, k[ok] - dk
        shift = np.empty((ok.sum(), 3), np.float32)
        shift[:, axis], shift[:, first], shift[:, second] = t[ok], dj, dk
        np.add.at(cells, tuple(at), 1)
        np.add.at(total, tuple(at), shift)


def cell_ids(cells):
    """One integer per global cell index."""
    c = cells.astype(np.int64) + (1 << 19)
    return (c[:, 0] << 40) | (c[:, 1] << 20) | c[:, 2]


def tile_quads(inside, corner):
    """For the sign-changing edges this tile owns, their quads (as global cell ids) and the id of the grid corner inside."""
    quads, unit = [], np.eye(3, dtype=int)
    core = inside[:-1, :-1, :-1]
    for axis in range(3):
        u, v = unit[(axis + 1) % 3], unit[(axis + 2) % 3]
        ahead = inside[tuple(slice(int(x == axis), SIDE - 1 + int(x == axis)) for x in range(3))]
        at = np.argwhere(core != ahead)
        at = at[(at >= 1).all(1)]
        ring = np.stack([cell_ids(at + corner - o) for o in (0 * u, u, u + v, v)], 1)
        out = core[tuple(at.T)]
        within = cell_ids(at + corner + np.where(out[:, None], 0, unit[axis]))
        quads.append(np.column_stack([np.where(out[:, None], ring, ring[:, ::-1]), within]))
    return np.concatenate(quads)


def tile_surface(field, low, step, corner):
    """(global cell ids, vertices, quads with their inside corners) of the zero surface in one tile."""
    d = field.reshape(SIDE, SIDE, SIDE)
    cells = np.zeros((SIDE - 1,) * 3, np.int32)
    total = np.zeros((SIDE - 1, SIDE - 1, SIDE - 1, 3), np.float32)
    for axis in range(3):
        add_crossings(d, axis, cells, total)
    used = np.argwhere(cells > 0)
    at = tuple(used.T)
    verts = low + step * (used + total[at] / cells[at][:, None])
    return cell_ids(used + corner), verts, tile_quads(d < 0, corner)


def weld(pieces):
    """Join tile pieces into (vertices, quads, each quad's inside corner)."""
    ids, verts, quads = (np.concatenate([p[i] for p in pieces]) for i in range(3))
    unique, first = np.unique(ids, return_index=True)
    return verts[first], np.searchsorted(unique, quads[:, :4]), quads[:, 4]


def parted(verts, quads, within):
    """(vertices, quads) with sheets that meet in one cell taken apart, so that no edge has more than two quads.

    Where four quads share an edge, the two around the same corner inside belong together.
    See: docs/commentary/assets_redguard_visual_overhaul.md#sheets-that-touch
    """
    node = np.arange(quads.size).reshape(quads.shape)
    ends, at = np.stack([quads, np.roll(quads, -1, 1)], -1).reshape(-1, 2), np.stack([node, np.roll(node, -1, 1)], -1).reshape(-1, 2)
    turn = ends[:, 0] > ends[:, 1]
    ends[turn], at[turn] = ends[turn][:, ::-1], at[turn][:, ::-1]
    order = np.lexsort((np.repeat(within, 4), ends[:, 1], ends[:, 0]))
    ends, at = ends[order], at[order]
    new = np.flatnonzero(np.r_[True, (ends[1:] != ends[:-1]).any(1)])
    second = (np.arange(len(ends)) - np.repeat(new, np.diff(np.r_[new, len(ends)]))) % 2 == 1
    a, b = at[np.flatnonzero(second) - 1].ravel(), at[second].ravel()
    _, own = connected_components(coo_matrix((np.ones(len(a)), (a, b)), (quads.size,) * 2), directed=False)
    _, first, quads_of = np.unique(own, return_index=True, return_inverse=True)
    return verts[quads.ravel()[first]], quads_of.reshape(quads.shape)


def tile_distance(form, low, step):
    """The form's distance over one tile, evaluated only in the blocks the surface can cross."""
    marks = np.minimum(np.arange(TILE // BLOCK + 2) * BLOCK, SIDE - 1)
    grid = low + step * np.stack(np.meshgrid(marks, marks, marks, indexing="ij"), -1).reshape(-1, 3)
    coarse = form(grid).dist.reshape((len(marks),) * 3)
    corners = np.stack([np.roll(coarse, (-i, -j, -k), (0, 1, 2)) for i in (0, 1) for j in (0, 1) for k in (0, 1)])
    crossed = np.abs(corners).min(0) < 1.6 * BLOCK * step
    at = np.minimum(np.arange(SIDE) // BLOCK, len(marks) - 2)
    dist, need = coarse[np.ix_(at, at, at)].ravel(), crossed[np.ix_(at, at, at)].ravel()
    if need.any():
        dist[need] = form(tile_points(low, step)[need]).dist
    return dist


def drop_scraps(verts, quads, share=.002):
    """Remove loose pieces holding less than `share` of the vertices."""
    links = coo_matrix((np.ones(len(quads) * 3), (np.repeat(quads[:, 0], 3), quads[:, 1:].ravel())), (len(verts),) * 2)
    _, piece = connected_components(links, directed=False)
    keep = np.bincount(piece)[piece] >= share * len(verts)
    return verts[keep], (np.cumsum(keep) - 1)[quads[keep[quads[:, 0]]]]


def relax(verts, quads, rounds=2):
    """Move each vertex halfway to its neighbors' middle, clearing the grid's terracing."""
    a, b = np.concatenate([quads, np.roll(quads, -1, axis=1)]).ravel(), np.concatenate(
        [np.roll(quads, -1, axis=1), quads]).ravel()
    count = np.maximum(np.bincount(a, minlength=len(verts)), 1)
    for _ in range(rounds):
        middle = np.stack([np.bincount(a, verts[b, i], minlength=len(verts)) for i in range(3)], 1) / count[:, None]
        verts = (verts + middle) / 2
    return verts


def run_tile(job):
    """Evaluate and mesh one tile in a worker; None when the surface misses it."""
    form, low, corner, step = job
    dist = tile_distance(form, low, step)
    if dist.min() >= 0 or dist.max() < 0:
        return None
    return tile_surface(dist, low, step, corner)


def tile_jobs(form, bounds, step):
    """The `run_tile` jobs of the tiles inside `bounds` that `form` may cross: those within `form.reach` of its rough
    distance, `form.guide(points)`."""
    size = TILE * step
    origin = np.floor(np.asarray(bounds[0]) / size).astype(int)
    count = np.ceil(np.asarray(bounds[1]) / size).astype(int) - origin
    index = np.indices(count).reshape(3, -1).T + origin
    keep = np.abs(form.guide((index + .5) * size)) < size * .87 + form.reach
    return [(form, (corner - 1) * step, corner - 1, step) for corner in index[keep] * TILE]


def joined(pieces):
    """(vertices, quads) of the meshed tiles `pieces`, some of them None."""
    verts, quads = drop_scraps(*parted(*weld([piece for piece in pieces if piece is not None])))
    return relax(verts, quads), quads


def mesh_form(form, bounds, step):
    """Mesh the picklable `form` (points -> Clay) inside `bounds` at `step` units per cell."""
    hold_heavy_lock("Redguard sculpt")
    with ProcessPoolExecutor(sculptors()) as pool:
        return joined(pool.map(run_tile, tile_jobs(form, bounds, step), chunksize=2))


def mesh_small(form, bounds, step):
    """`mesh_form` for a form of a few tiles: here and now, without workers or the heavy-job lock."""
    return joined([run_tile(job) for job in tile_jobs(form, bounds, step)])
