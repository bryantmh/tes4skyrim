"""Navmesh build entry point.

`build_navmesh` runs the pathgrid corridor generator (corridor.py,
docs/commentary/tes5_import_navmesh.md).  Cross-cell edge links and NAVI are
downstream of it.

Returns (verts, tris) in world space.  The caller (pgrd_to_navm) owns the
NVNM/NAVM binary packing, validated byte-exact against Skyrim.esm — do not
change it.
"""

import logging
import math

from . import corridor
from . import world

_log = logging.getLogger(__name__)


def teleport_door_positions(refr_recs):
    """(x, y, z, rot_z, True, 0.0) of every teleport-door REFR (XTEL) in the cell.

    The FALLBACK door list, used only when the caller supplies none.
    See: docs/commentary/tes5_import_navmesh.md#teleport-doors-are-barriers-and-anchors
    """
    out = []
    for refr in refr_recs or ():
        if refr.get('XTEL.Door'):
            try:
                x, y = float(refr.get('PosX')), float(refr.get('PosY'))
                z = float(refr.get('PosZ'))
                rz = float(refr.get('RotZ') or 0.0)
            except (TypeError, ValueError):
                continue
            if not (world.finite_placement((x, y, z)) and math.isfinite(rz)):
                continue
            # Width 0: no measured doorway span for a bare-XTEL fallback door;
            # corridor_doors falls back to its constant half-width.
            out.append((x, y, z, rz, True, 0.0))
    return out


def build_navmesh(refr_recs, base_model_by_fid, get_collision, nodes, edges,
                  land_rec=None, origin_x=0.0, origin_y=0.0, budget=None,
                  doors=None, ledges_out=None, door_bases=None, lone=(), water_z=None,
                  obstacles=(), flood=(), flood_out=None, opens_out=None, known_open=None):
    """Build a navmesh for one cell.  Returns (verts3d, tris) or ([], []).

    doors: (x, y, z, rot_z, is_teleport, width) door REFRs, else from XTEL.
    door_bases: low-24 DOOR bases whose panel collision is EXCLUDED.  lone: edgeless
    nodes that still get a disc.  obstacles: (placement, model key) pairs `edges` is
    bridged across.  flood, flood_out, opens_out, known_open: as build_corridors'.
    Ledges go to `ledges_out`.
    See: docs/commentary/tes5_import_navmesh.md#ledges-are-returned-out-of-band
    """
    if not nodes:
        return [], []
    if doors is None:
        doors = teleport_door_positions(refr_recs)
    verts, tris, ledges = corridor.build_corridors(
        refr_recs, base_model_by_fid, get_collision, nodes, edges,
        land_rec=land_rec, origin_x=origin_x, origin_y=origin_y, doors=doors,
        door_bases=door_bases, lone=lone, water_z=water_z, obstacles=obstacles, flood=flood,
        flood_out=flood_out, opens_out=opens_out, known_open=known_open)
    if ledges_out is not None:
        ledges_out.extend(ledges)
    return verts, tris
