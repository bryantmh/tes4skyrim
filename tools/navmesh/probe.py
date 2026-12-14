"""Shared cell-loading helpers for navmesh debugging tools.

Loads a cell's records, collision cache, pathgrid and world-space geometry, so
the render/probe tools all agree on how a cell is assembled.

    python tools/navmesh/probe.py --cell AnvilFightersGuild
"""

import argparse
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from asset_convert.collision import collision_extract as ce
from tes5_import.navmesh import world
from tes5_import.base.text_reader import get_formid, get_int
from tes5_import.navmesh.from_pgrd import collect_doors, load_door_centroids, record_graph
from tools.navmesh.cell_index import CellIndex

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
from output_layout import assets_for

#: One open index per export dir, for this process.
_INDEXES = {}


def _index(export_dir):
    """`export_dir`'s CellIndex, opened once per process."""
    key = os.path.abspath(export_dir)
    if key not in _INDEXES:
        _INDEXES[key] = CellIndex(export_dir)
    return _INDEXES[key]


def _find_cell(cells, cell_arg):
    """The CELL record `cell_arg` names: an EditorID, a FormID, or `grid:X:Y` (Tamriel first)."""
    if not cell_arg.lower().startswith('grid:'):
        want = cell_arg.lower()
        return next((c for c in cells if (c.get('FormID') or '').lower() == want
                     or (c.get('EditorID') or '').lower() == want), None)
    try:
        gx, gy = (int(v) for v in cell_arg[5:].replace(',', ':').split(':'))
    except ValueError:
        raise SystemExit('bad grid spec %r (want grid:X:Y)' % cell_arg)
    matches = [c for c in cells
               if c.get('ParentWRLD') and c.get('ParentWRLD') != '00000000'
               and get_int(c, 'XCLC.X', 10**9) == gx
               and get_int(c, 'XCLC.Y', 10**9) == gy]
    matches.sort(key=lambda c: c.get('ParentWRLD') != '0000003C')
    return matches[0] if matches else None


def load_cell(export_dir, cell_arg, load_collision=True):
    """Return a dict with cell/refrs/pgrd/land/nodes/edges/base_model, read through the cell index.

    `door_fids` maps DOOR base FormID -> model key, so collect_doors can move
    the door point from the REFR pivot (hinge) to the panel center.
    """
    if load_collision:
        ce.load_collision(str(assets_for(export_dir) / 'collision_cache.bin'),
                          quiet=True)
    idx = _index(export_dir)
    cell = _find_cell(idx.cells, cell_arg)
    if cell is None:
        raise SystemExit('cell %s not found' % cell_arg)

    fid = cell['FormID']
    refrs, pgrd, land = idx.of_cell(fid)
    base_model, door_fids = idx.base_model, idx.door_fids

    nodes, edges = record_graph(pgrd) if pgrd is not None else (None, None)
    nodes, edges = nodes or [], edges or []

    load_door_centroids(
        str(assets_for(export_dir) / 'door_centers_cache.json'),
                        quiet=True)
    doors = [(x, y, z, r, tp, w)
             for (x, y, z, r, _f, tp, w) in collect_doors(refrs, door_fids)]

    is_ext = bool(cell.get('ParentWRLD') and
                  cell.get('ParentWRLD') != '00000000')
    grid_x = get_int(cell, 'XCLC.X', 0) if is_ext else 0
    grid_y = get_int(cell, 'XCLC.Y', 0) if is_ext else 0

    return {
        'cell': cell, 'cell_fid': fid, 'refrs': refrs,
        'pgrd': pgrd, 'land': land, 'nodes': nodes, 'edges': edges,
        'base_model': base_model, 'door_fids': door_fids, 'doors': doors,
        'is_exterior': is_ext, 'grid_x': grid_x, 'grid_y': grid_y,
    }


def cell_geometry(ctx, pad=200.0):
    """(walkable, blocking, bounds) world-space triangles for a loaded cell."""
    ox = ctx['grid_x'] * 4096.0
    oy = ctx['grid_y'] * 4096.0
    walk, block = world.gather_cell_geometry(
        ctx['refrs'], ctx['base_model'], ce.get_collision,
        land_rec=ctx['land'] if ctx['is_exterior'] else None,
        origin_x=ox, origin_y=oy)

    parts = [a for a in (walk, block) if len(a)]
    if not parts:
        return walk, block, None
    allt = np.concatenate(parts, axis=0)
    bounds = (float(allt[:, :, 0].min()) - pad,
              float(allt[:, :, 1].min()) - pad,
              float(allt[:, :, 2].min()) - pad,
              float(allt[:, :, 0].max()) + pad,
              float(allt[:, :, 1].max()) + pad,
              float(allt[:, :, 2].max()) + pad)
    return walk, block, bounds


def probe_point(ctx, px, py, radius=64.0):
    """Dump what the navmesh build knows about one XY spot: nearby REFRs and
    pathgrid nodes/edge samples."""
    import math

    print('--- probe (%.0f, %.0f) r=%.0f ---' % (px, py, radius))
    for r in ctx['refrs']:
        try:
            rx, ry, rz = (float(r.get('PosX')), float(r.get('PosY')),
                          float(r.get('PosZ')))
        except (TypeError, ValueError):
            continue
        if abs(rx - px) < radius * 2 and abs(ry - py) < radius * 2:
            base = get_formid(r, 'NAME')
            print('  REFR %s base=%06X model=%s pos=(%.0f,%.0f,%.0f) scale=%s'
                  % (r.get('FormID'), base,
                     ctx['base_model'].get(base, '?'),
                     rx, ry, rz, r.get('XSCL.Scale', '1')))
    for i, (nx, ny, nz) in enumerate(ctx['nodes']):
        if abs(nx - px) < radius * 2 and abs(ny - py) < radius * 2:
            print('  PGRD node %d (%.0f,%.0f,%.0f)' % (i, nx, ny, nz))
    for (i, j) in ctx['edges']:
        a, b = ctx['nodes'][i], ctx['nodes'][j]
        # closest point of the edge to the probe, in XY
        vx, vy = b[0] - a[0], b[1] - a[1]
        den = vx * vx + vy * vy
        t = 0.0 if den < 1e-9 else max(0.0, min(1.0, (
            (px - a[0]) * vx + (py - a[1]) * vy) / den))
        cx, cy = a[0] + t * vx, a[1] + t * vy
        if math.dist((cx, cy), (px, py)) < radius:
            print('  PGRD edge %d-%d  z@closest=%.0f (a=%.0f b=%.0f t=%.2f)'
                  % (i, j, a[2] + t * (b[2] - a[2]), a[2], b[2], t))

    # (The voxel span-column dump that used to follow went away with the
    # voxel/region/spanmesh generator — the corridor model has no heightfield.)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--export', default='export/Oblivion.esm')
    ap.add_argument('--cell', required=True)
    ap.add_argument('--probe', default=None,
                    help='world "X,Y": dump REFRs/pathgrid/span column there')
    ap.add_argument('--probe-radius', type=float, default=64.0)
    a = ap.parse_args()

    ctx = load_cell(a.export, a.cell)
    if a.probe:
        px, py = (float(v) for v in a.probe.split(','))
        probe_point(ctx, px, py, a.probe_radius)
        return
    walk, block, bounds = cell_geometry(ctx)
    print('cell %s (%s)  exterior=%s'
          % (ctx['cell_fid'], ctx['cell'].get('EditorID'), ctx['is_exterior']))
    print('refrs=%d  pathgrid nodes=%d edges=%d'
          % (len(ctx['refrs']), len(ctx['nodes']), len(ctx['edges'])))
    print('collision: walkable=%d blocking=%d' % (len(walk), len(block)))
    if bounds is None:
        print('no geometry')
        return
    print('bounds: x %.0f..%.0f  y %.0f..%.0f  z %.0f..%.0f'
          % (bounds[0], bounds[3], bounds[1], bounds[4], bounds[2], bounds[5]))


if __name__ == '__main__':
    main()
