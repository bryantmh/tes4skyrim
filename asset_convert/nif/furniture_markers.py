"""Shared Oblivion -> Skyrim furniture marker conversion logic.

Oblivion BSFurnitureMarker positions are ENTRY POINTS: where the NPC stands
on the floor (~50-95 units away from the furniture) before the sit/sleep
animation carries them onto it.  One marker exists per approach direction
(a single chair has up to 4).  Skyrim BSFurnitureMarkerNode positions are
the actual SIT/SLEEP spots (hip position), one per physical seat.

This module is the single source of truth for deriving seats from entries.
It is used by TWO consumers that MUST agree on seat clustering and order:

  - asset_convert.nif.nif_converter writes the BSFurnitureMarkerNode positions
    into the converted NIF (one per seat, in cluster order).
  - tes5_import.record_types.items.convert_FURN writes the FURN record's
    MNAM active-marker bitmask and FNPR entry-point structs.  MNAM bit i
    enables NIF position i, so both sides must produce the same seat list.
    (TES4 MNAM bit i enabled ENTRY i in the Oblivion NIF; each seat here
    records which TES4 entry indices feed it so per-record entry
    restrictions like SEChair01F/R/L survive the conversion.)

Data-verified relations (100% consistent across all 48 marker-bearing
Oblivion.esm furniture NIFs, plus the marker files in dungeons/architecture):
  - position_ref 1-10 = sleep entries, 11-19 = sit entries
  - orientation (milliradians) is the approach walk direction (0 = +Y)
  - occupant facing (Skyrim heading; for sleep = head-to-feet direction)
    = orientation + offset by ref:
      left side {1, 3, 11}: -pi/2      right side {2, 12}: +pi/2
      behind occupant / beyond head {4, 13}: 0
      in front {14}: +pi  (NPC approaches facing the seat, turns, sits)
    (ref 3 = mat side entry, ref 4 = mat head-end crawl entry -- verified
     against sleepingmat01's pillow bump, calibrated on Skyrim bedroll01)
  - entries stand on the floor: mesh-space floor z = entry z
  - Skyrim marker z above floor: 34.0 for sit (vanilla chairs/benches),
    37.09 for sleep (vanilla beds; all 24 Oblivion bed mattress surfaces
    lie 36.5-42 above their entry z, so this matches them too)

Seat recovery:
  - SIT entries stand a fixed distance from their seat: 51.5 units for
    side entries, 55.0 for front/behind (measured spread across all
    chairs/benches/stools: 51.3-51.8 and 54.5-55.9).  Walking that far
    along the approach direction lands on the seat.  A bench's side entry
    is 51.5 from the END seat, so it merges with the correct cluster, and
    curved benches (anviltreebenchseat01) get seats on the arc rather
    than at the geometry center.
  - SLEEP entry distances vary per bed (67-106) but always point across
    the hip line, so the geometry center projected onto the approach ray
    recovers the hip position.
Candidates are then clustered: a chair's 3-4 entries converge on one
seat; a bench's front/behind entry pairs form one cluster per physical
seat (matching vanilla commonbench01's 3 positions).

ORIGIN SHIFT (the floating-sit fix, verified in-game 2026-07):
The Skyrim engine anchors the seated actor's root to the furniture
REFERENCE's Z (measured: seated getpos z == REFR z) and the sit/sleep
animation supplies the fixed ~34-unit hip rise; the marker's Z does NOT
set the actor height.  Every vanilla furniture mesh has its origin at the
mesh BOTTOM (floor plane), so root = floor and the hip lands on the seat.
Oblivion furniture origins are at mid-height, which floated actors by
exactly the origin-to-floor distance (~16 on stools/benches = 1 game
foot, ~34 on chairs).  Fix: re-origin converted furniture to the vanilla
convention — the NIF converter wraps the model in an inner NiNode
translated by `origin_shift` (= -floor_z = -min entry z, entries stand on
the floor) and shifts the marker offsets the same way, while the importer
subtracts the same shift from every placed reference of every base record
using the model (FURN and STAT share these meshes).  World-space visuals
are unchanged; the REFR now sits at the floor like vanilla.
"""

import math

from asset_convert.sources import source_files
from asset_convert.nif.nifcore import NifFormat

REF_HEADING = {
    1: -math.pi / 2, 2: math.pi / 2, 3: -math.pi / 2, 4: 0.0,  # bed (sleep)
    11: -math.pi / 2, 12: math.pi / 2, 13: 0.0, 14: math.pi,   # chair (sit)
    22: 0.0,
}

#: FO3/FNV's wall-lean marker ID (GetFurnitureMarkerID 19 picks the WallLean idles): Skyrim's lean, in place.
LEAN_REF = 19
#: FO3/FNV's work-station marker ID (bar, workbench, blackboard, anvil): Skyrim's counter lean, in place.
STATION_REF = 22
#: Vanilla CounterLeanMarker.nif marker z (floor-relative).
COUNTER_LEAN_HEIGHT = 32.0

#: Skyrim furniture animation types (BSFurnitureMarkerNode and FURN FNPR): sit, sleep, lean.
ANIM_SIT, ANIM_SLEEP, ANIM_LEAN = 1, 2, 4
SIT_SIDE_DIST = 51.5    # entry-to-seat travel, side sit entries (11/12)
SIT_FRONT_DIST = 55.0   # entry-to-seat travel, front/behind sit entries (13/14)
SIT_HEIGHT = 34.0       # vanilla commonchair01 marker z (floor-relative)
SLEEP_HEIGHT = 37.0931  # vanilla commonbed01 marker z (floor-relative)
CLUSTER_RADIUS = 20.0   # bench seats are ~43 apart; same-seat entries land within ~2

# Entry-direction flag bits.  Same encoding in the NIF's FurnitureEntryPoints
# bitfield and the FURN record's FNPR/NAM0 U16 flags.
ENTRY_FRONT = 0x01
ENTRY_BEHIND = 0x02
ENTRY_RIGHT = 0x04
ENTRY_LEFT = 0x08


def extract_entries(marker_blocks):
    """Flatten Oblivion BSFurnitureMarker blocks into entry dicts.

    'index' is the running position index across all blocks -- the index
    TES4 FURN MNAM bits refer to.
    """
    entries = []
    for ed in marker_blocks:
        for pi in range(ed.num_positions):
            fp = ed.positions[pi]
            theta = fp.orientation / 1000.0  # milliradians -> radians
            ref = fp.position_ref_1
            entries.append({
                'index': len(entries),
                'p': (fp.offset.x, fp.offset.y, fp.offset.z),
                'd': (math.sin(theta), math.cos(theta)),  # approach direction
                'heading': (theta + REF_HEADING.get(ref, math.pi)) % (2 * math.pi),
                'sleep': 1 <= ref <= 10,
                'ref': ref,
            })
    return entries


def geometry_center_xy(root):
    """World-space XY center of the geometry bounding box under a PyFFI root
    node (all local transforms applied, including the root's own)."""
    import numpy as np
    lo = [np.inf, np.inf]
    hi = [-np.inf, -np.inf]

    def walk(block, M):
        if block is None:
            return
        if hasattr(block, 'translation') and hasattr(block.translation, 'x'):
            r = block.rotation
            L = np.eye(4)
            L[0, :3] = [r.m_11, r.m_12, r.m_13]
            L[1, :3] = [r.m_21, r.m_22, r.m_23]
            L[2, :3] = [r.m_31, r.m_32, r.m_33]
            L[:3, :3] *= block.scale
            L[3, :3] = [block.translation.x, block.translation.y, block.translation.z]
            M = L @ M  # NIF row-vector convention: child-local applied first
        d = getattr(block, 'data', None)
        if d is not None and hasattr(d, 'vertices') and getattr(d, 'num_vertices', 0) > 0:
            verts = np.array([[v.x, v.y, v.z] for v in d.vertices])
            world = verts @ M[:3, :3] + M[3, :3]
            for ax in range(2):
                lo[ax] = min(lo[ax], world[:, ax].min())
                hi[ax] = max(hi[ax], world[:, ax].max())
        if hasattr(block, 'children'):
            for c in block.children:
                walk(c, M)

    walk(root, np.eye(4))
    if not np.isfinite(lo).all():
        return 0.0, 0.0
    return (lo[0] + hi[0]) / 2.0, (lo[1] + hi[1]) / 2.0


def _entry_flag(entry, seat_x, seat_y, heading):
    """Which side of the seat this entry point lies on, relative to the
    occupant's facing direction."""
    vx, vy = entry['p'][0] - seat_x, entry['p'][1] - seat_y
    norm = math.hypot(vx, vy)
    if norm < 1e-3:
        return ENTRY_FRONT
    vx, vy = vx / norm, vy / norm
    fwd = (math.sin(heading), math.cos(heading))
    right = (fwd[1], -fwd[0])
    along = vx * fwd[0] + vy * fwd[1]
    if along > 0.5:
        return ENTRY_FRONT
    if along < -0.5:
        return ENTRY_BEHIND
    if vx * right[0] + vy * right[1] > 0:
        return ENTRY_RIGHT
    return ENTRY_LEFT


def marker_seats(marker_blocks, center_fn, travels=None) -> tuple:
    """(seats, origin shift) for source marker blocks; seat z is before the shift.

    `travels` maps a marker id to the (right, forward) travel its authored
    enter animation carries the sitter, entry to seat; that sitter keeps
    facing the way it walked in.  Both seat consumers call this.
    See: docs/commentary/asset_convert_falloutnv.md#stool-entries
    """
    entries = extract_entries(marker_blocks)
    if not entries:
        return [], 0.0
    for e in entries:
        travel = (travels or {}).get(e['ref'])
        if travel:
            e['travel'] = travel
            e['heading'] = math.atan2(e['d'][0], e['d'][1]) % (2 * math.pi)
    return cluster_seats(entries, center_fn), origin_shift(entries)


def _travel_seat(entry) -> tuple:
    """Entry point plus its authored travel, turned to the approach."""
    (right, forward), (dx, dy) = entry['travel'], entry['d']
    return (entry['p'][0] + right * dy + forward * dx,
            entry['p'][1] - right * dx + forward * dy)


def _walk_seat(entry, center: list, center_fn) -> tuple:
    """The seat down the approach ray: a sleeper's hip at the geometry center, a sitter a fixed distance.

    `center` caches center_fn's (cx, cy) across entries.
    """
    if entry['sleep']:
        if not center:
            center.append(center_fn())
        cx, cy = center[0]
        t = max(0.0, (cx - entry['p'][0]) * entry['d'][0] +
                (cy - entry['p'][1]) * entry['d'][1])
    elif entry['ref'] in (LEAN_REF, STATION_REF):
        t = 0.0
    else:
        t = SIT_SIDE_DIST if entry['ref'] in (11, 12) else SIT_FRONT_DIST
    return entry['p'][0] + t * entry['d'][0], entry['p'][1] + t * entry['d'][1]


def _mean_heading(cluster) -> float:
    """Circular mean of the entries' headings, in (-pi, pi] as vanilla's."""
    return math.atan2(sum(math.sin(m['heading']) for m in cluster),
                      sum(math.cos(m['heading']) for m in cluster))


def cluster_seats(entries, center_fn):
    """Convert entry points into seats.

    center_fn: zero-arg callable returning the geometry (cx, cy), called only
    for a sleep entry, whose seat is the hip: that center projected onto the
    approach ray.  A sit entry walks a fixed distance, or its authored
    `travel` (then `authored_entry`).

    Returns seat dicts in the order both consumers reproduce:
    {'x','y','z','heading','sleep','anim','counter_lean','entry_flags','authored_entry',
    'members': [(tes4_entry_index, entry_flag_bit), ...]}
    """
    if not entries:
        return []

    center = []
    for e in entries:
        e['seat'] = _travel_seat(e) if e.get('travel') else _walk_seat(e, center, center_fn)

    clusters = []
    for e in entries:
        for cluster in clusters:
            sx = sum(m['seat'][0] for m in cluster) / len(cluster)
            sy = sum(m['seat'][1] for m in cluster) / len(cluster)
            if math.hypot(e['seat'][0] - sx, e['seat'][1] - sy) < CLUSTER_RADIUS:
                cluster.append(e)
                break
        else:
            clusters.append([e])

    seats = []
    for cluster in clusters:
        sx = sum(m['seat'][0] for m in cluster) / len(cluster)
        sy = sum(m['seat'][1] for m in cluster) / len(cluster)
        height, anim, counter_lean = _seat_kind(cluster)
        floor_z = min(m['p'][2] for m in cluster)
        heading = _mean_heading(cluster)
        members = [(m['index'], ENTRY_BEHIND if counter_lean else _entry_flag(m, sx, sy, heading))
                   for m in cluster]
        flags = 0
        for _idx, f in members:
            flags |= f
        seats.append({
            'x': sx,
            'y': sy,
            'z': floor_z + height,
            'heading': heading,
            'sleep': anim == ANIM_SLEEP,
            'anim': anim,
            'counter_lean': counter_lean,
            'entry_flags': flags,
            'authored_entry': any('travel' in m for m in cluster),
            'members': members,
        })
    return seats


def _seat_kind(cluster) -> tuple:
    """(height above the floor, Skyrim animation type, counter lean) for one seat's entries.

    See: docs/commentary/asset_convert_falloutnv.md#work-stations
    """
    refs = {m['ref'] for m in cluster}
    if any(m['sleep'] for m in cluster):
        return SLEEP_HEIGHT, ANIM_SLEEP, False
    if refs == {LEAN_REF}:
        return 0.0, ANIM_LEAN, False
    if refs == {STATION_REF}:
        return COUNTER_LEAN_HEIGHT, ANIM_SIT, True
    return SIT_HEIGHT, ANIM_SIT, False


def origin_shift(entries):
    """Model-space z translation that moves the furniture's floor plane to
    z=0 (the vanilla origin convention).  Entries stand on the floor, so
    the floor plane = the lowest entry z."""
    if not entries:
        return 0.0
    return -min(e['p'][2] for e in entries)


def furniture_model_info(nif_path, travels=None):
    """Parse an Oblivion NIF and return its furniture conversion data:

      {'seats': [...see cluster_seats; z already in re-origined coords...],
       'origin_shift': float}

    Returns {'seats': [], 'origin_shift': 0.0} when the NIF has no
    furniture markers; raises on read errors.  `travels` is as for
    marker_seats.  PyFFI 2.2.3 still calls the removed `time.clock`, so it
    is restored first.
    """
    import time
    if not hasattr(time, 'clock'):
        time.clock = time.perf_counter

    data = NifFormat.Data()
    with source_files.open_binary(nif_path) as fh:
        data.inspect(fh)
        data.read(fh)

    roots = list(data.roots)
    marker_blocks = [ed for root in roots for ed in source_markers(root)]
    seats, shift = marker_seats(marker_blocks, lambda: geometry_center_xy(roots[0]), travels)
    for s in seats:
        s['z'] += shift
    return {'seats': seats, 'origin_shift': shift}


def _has_marker_header(path):
    """True if the NIF's header block-type table names BSFurnitureMarker."""
    try:
        with source_files.open_binary(path) as fh:
            return b'BSFurnitureMarker' in fh.read(8192)
    except OSError:
        return False


def scan_marker_nifs(meshes_dir):
    """Return the set of relative paths (lowercase, forward slashes) of all
    NIFs under meshes_dir containing a BSFurnitureMarker block.

    Cheap per file: block type names are plaintext in the NIF header, which
    sits in the first few KB — no PyFFI parse needed. But there are ~10k NIFs
    to probe, so the 8 KB header reads run across a thread pool (file I/O
    releases the GIL; processes would only add spawn cost here).
    """
    import os
    from concurrent.futures import ThreadPoolExecutor

    rels = [rel.replace('\\', '/') for rel in source_files.files_under(meshes_dir, '.nif')]
    paths = [os.path.join(meshes_dir, rel) for rel in rels]

    found = set()
    if not paths:
        return found
    with ThreadPoolExecutor(max_workers=min(32, max(4, len(paths) // 64))) as ex:
        for rel, has_marker in zip(rels, ex.map(_has_marker_header, paths)):
            if has_marker:
                found.add(rel.lower())
    return found


def furniture_model_info_job(args):
    """(key, info, error) for one NIF — module-level so it is picklable for
    ProcessPoolExecutor (PyFFI parsing is CPU-bound; processes scale it)."""
    key, nif_path, travels = args
    try:
        return key, furniture_model_info(nif_path, travels), None
    except Exception as exc:
        return key, None, f'{type(exc).__name__}: {exc}'

def source_markers(root) -> list:
    """A root's source BSFurnitureMarker blocks, from its extra data list or an older NIF's extra data chain."""
    found, link = list(getattr(root, 'extra_data_list', None) or ()), getattr(root, 'extra_data', None)
    while link is not None:
        found.append(link)
        link = link.next_extra_data
    return [ed for ed in found if _is_superseded_marker(ed)]


def _is_superseded_marker(ed):
    """True for a source BSFurnitureMarker, excluding the Skyrim Node form."""
    return (isinstance(ed, NifFormat.BSFurnitureMarker)
            and not isinstance(ed, NifFormat.BSFurnitureMarkerNode))

def drop_superseded_markers(root):
    """Remove the source BSFurnitureMarker once its Node form is written.

    Vanilla Skyrim furniture ships only BSFurnitureMarkerNode, so leaving the
    superseded block behind gives the engine two competing marker lists.
    """
    keep = [ed for ed in root.extra_data_list
            if not _is_superseded_marker(ed)]
    if len(keep) == root.num_extra_data_list:
        return
    root.num_extra_data_list = len(keep)
    root.extra_data_list.update_size()
    for i, ed in enumerate(keep):
        root.extra_data_list[i] = ed
