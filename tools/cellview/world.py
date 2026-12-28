"""The import's own navmesh phase (navmesh.phase.build_navmeshes) for cellview: every cell of a plugin,
or one interior alone (nothing outside an interior changes it).

cellview never builds a navmesh itself: it shows each cell from this build, so it cannot differ from
the plugin.  The mesh build reads every cell the import already generated from the navmesh geometry
cache.  The flood build keeps each cell's flood graph, which the cache does not hold, so it generates
every cell; it runs only when the page asks for the flood.  Each build runs in its own process (it
rewrites module state cellview's index relies on) and is saved in `cellview_builds/` beside the
geometry cache, rebuilt only when its key changes: the generator's code tag, the plugin's export, or
the pins that reach a cell's edge (only those change a neighbour).  Every other pin is applied on top
of its own cell, as the build does.  Interiors are built by one worker per plugin and build kind that
loads the plugin once and stays up while its key holds.

    python tools/cellview/world.py <plugin> <out.pkl> <key> [--flood]     # the whole plugin
    python tools/cellview/world.py --serve <plugin> [--flood]             # the interior worker

See: docs/commentary/tes5_import_navmesh.md#seeded-cells
"""

import glob
import hashlib
import os
import pickle
import subprocess
import sys
import threading
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from core.python_cmd import python_cmd
from core.navmesh_options import set_edge_pins_only, set_keep_flood
from core.subprocess_flags import POPEN_FLAGS
from tes5_import.base.navmesh_pins import PARTS, build_pins, hand_edits_for, load
from tes5_import.base.text_reader import get_formid
from tes5_import.navmesh import pool
from tes5_import.navmesh.cache_audit import VERIFY_ENV_VAR
from tes5_import.navmesh.edge_links import LINK_TYPE_PORTAL, NavMeshView, extract_nvnm
from tes5_import.navmesh.phase import build_navmeshes
from tools.cellview import plugins
from tools.navmesh.job_trace import load_records

#: The FormID index offset the build runs at; it numbers records, it never moves geometry.
OFFSET = 1


#: (saved-build key, interior or '') -> that saved build's (path, data start, cell index), this session.
_BUILT = {}

#: Layout of a saved build; a change rebuilds every saved one.
SAVE_FORMAT = 7

#: The command-line flag, and saved-build file suffix, of the build that keeps each cell's flood graph.
FLOOD = '--flood'

#: (plugin, flood build) -> (saved-build key, worker process) building that plugin's interiors.
_WORKERS = {}

#: One request at a time per worker; the page's threaded server can ask for two cells at once.
_WORKER_LOCK = threading.Lock()

#: The line a worker prints once a requested build is saved.
DONE = 'cellview-worker: done'

#: Worker output lines kept for the error when a build fails.
TAIL_LINES = 60


class Ids:
    """The writer calls the navmesh phase makes; the ids only label results here."""

    def derive_formid(self, _sig, key):
        """A stable id per key."""
        return 0x01000000 | (zlib.crc32(repr(key).encode()) & 0xFFFFFF)


def _doors(view):
    """The centroid of each Door Triangle of one built mesh."""
    return [tuple(float(c) for c in view.verts[view.tris[ti][:3]].mean(axis=0)) for ti, _ref in view.door_triangles()]


def _sibling_links(view, bases):
    """[(triangle, linked triangle)] of every ledge link into another mesh of the cell, the linked triangle numbered
    from this mesh's first."""
    out = []
    for ti, t in enumerate(view.tris):
        for slot in (k for k in range(3) if t[6] & (1 << k)):
            typ, fid, other = view.links[t[3 + slot]]
            if typ != LINK_TYPE_PORTAL and fid != view.fid and fid in bases:
                out.append((ti, bases[fid] + int(other) - bases[view.fid]))
    return out


def _ledges(views):
    """Per mesh of one cell, its ledge links as (upper tri, lower tri, drop), numbered in the cell's joined triangles.
    See: docs/commentary/tes5_import_navmesh.md#patching-a-navmesh-into-a-built-esm"""
    centre = [c for v in views for c in v.verts[v.tris[:, :3]].mean(axis=1)]
    starts = [sum(len(v.tris) for v in views[:i]) for i in range(len(views))]
    bases = {v.fid: start for v, start in zip(views, starts)}
    out, seen = [], set()
    for view, base in zip(views, starts):
        pairs = {tuple(sorted((base + a, base + b))) for a, b in view.own_links() + _sibling_links(view, bases)} - seen
        seen |= pairs
        tops = [(a, b) if centre[a][2] >= centre[b][2] else (b, a) for a, b in sorted(pairs)]
        out.append([(hi, lo, float(centre[hi][2] - centre[lo][2])) for hi, lo in tops])
    return out


def _navms(cache):
    """Every (navm_bytes, meta) built, split interiors' pieces included."""
    for navm_bytes, meta in cache.values():
        yield navm_bytes, meta
        yield from (meta or {}).get('extra_navms', ())


def _by_cell(cache, by_type):
    """{cell export FormID: [(verts, tris, door points, ledges, flood)]} from the phase's {key: (navm_bytes,
    meta)}, split interiors' pieces included; flood is the generated graph (points, edges) the mesh was
    built over, or None."""
    names = {get_formid(c, 'FormID'): (c.get('FormID') or '').upper() for c in by_type.get('CELL', [])}
    out = {}
    for navm_bytes, meta in _navms(cache):
        blob = extract_nvnm(navm_bytes)[0] if navm_bytes and meta else None
        name = names.get(meta.get('cell_fid')) if blob is not None else None
        if name:
            view = NavMeshView(meta['fid'], blob)
            out.setdefault(name, []).append((view, meta.get('flood')))
    return {name: [(v.verts, v.tris[:, :3].copy(), _doors(v), ledges, flood)
                   for (v, flood), ledges in zip(built, _ledges([v for v, _flood in built]))]
            for name, built in out.items()}


def _records(plugin, flood):
    """(export dir, records by type, override context) of one plugin, loaded once for its builds; `flood`
    keeps each cell's flood graph, which bypasses the geometry cache.  The build never verifies the cache:
    that check is the import's, and a failed one unstamps the import's cache."""
    export = plugins.export_dir(plugin)
    set_edge_pins_only(True)
    set_keep_flood(flood)
    os.environ[VERIFY_ENV_VAR] = '0'
    by_type, _masters, ctx = load_records(export, OFFSET)
    return export, by_type, ctx


def _build(plugin, state, cell):
    """{cell export FormID: [(verts, tris)]}: the plugin's navmesh phase, here, with its edge pins; only
    the interior `cell` (export FormID text) when one is named."""
    export, by_type, ctx = state
    t0 = time.time()
    cells = {get_formid(c, 'FormID') for c in by_type.get('CELL', [])
             if (c.get('FormID') or '').upper() == cell} if cell else None
    cache = build_navmeshes(by_type, Ids(), ctx, export, plugin, cells)[0]
    out = _by_cell(cache, by_type)
    print('cellview: built %d cells of %s in %.0fs' % (len(out), plugin, time.time() - t0), flush=True)
    return out


def _edge_pins(plugin, grid_of):
    """repr of every pinned cell whose pins reach its edge, in key order; `grid_of(key)` -> grid or None."""
    doc = load(plugin)
    keys = sorted({k for part in PARTS for k in doc.get(part, {})})
    rows = []
    for key in keys:
        held = build_pins(hand_edits_for(plugin, key), grid_of(key))
        if held:
            rows.append((key, held))
    return repr(rows)


def _folder(export, geom):
    """Where saved builds go: beside the navmesh geometry cache, never in it (everything there is a
    published cache entry); builds an older cellview left inside it are deleted."""
    if not geom:
        return export
    for old in glob.glob(os.path.join(geom[0], 'cellview_*.pkl')):
        os.remove(old)
    folder = os.path.join(os.path.dirname(geom[0]), 'cellview_builds')
    os.makedirs(folder, exist_ok=True)
    return folder


def _key(plugin, export, grid_of, flood):
    """(folder, key) of a saved build: its kind, the generator's code tag, the export's files, the edge pins."""
    geom = pool.navmesh_geom_cache(pool.collision_cache_chain(export)[-1])
    h = hashlib.sha1(repr((SAVE_FORMAT, flood, geom[1] if geom else '')).encode())
    h.update(_edge_pins(plugin, grid_of).encode())
    for entry in sorted(os.scandir(export), key=lambda e: e.name):
        if entry.name.endswith('.txt'):
            st = entry.stat()
            h.update(repr((entry.name, st.st_size, st.st_mtime_ns)).encode())
    return _folder(export, geom), h.hexdigest()


def _saved(path, key):
    """`(path, data start, {cell: (offset, size)})` of the build saved at `path` under `key`, or None; only
    the key and the cell index are read, so a stale or huge build costs nothing to open."""
    try:
        with open(path, 'rb') as fh:
            if pickle.load(fh) != key:
                return None
            index = pickle.load(fh)
            return path, fh.tell(), index
    except (OSError, EOFError, pickle.UnpicklingError, AttributeError, ImportError):
        return None


def _cell(saved, cell):
    """The `[(verts, tris, door points, ledges, flood)]` one saved build holds for `cell`, read alone."""
    path, start, index = saved
    if cell not in index:
        return []
    offset, size = index[cell]
    with open(path, 'rb') as fh:
        fh.seek(start + offset)
        return pickle.loads(fh.read(size))


def _save(path, key, meshes):
    """Write one build to `path` atomically: its key, its cell index, then each cell's meshes on their own."""
    blobs = {cell: pickle.dumps(meshes[cell], pickle.HIGHEST_PROTOCOL) for cell in sorted(meshes)}
    index, at = {}, 0
    for cell, blob in blobs.items():
        index[cell] = (at, len(blob))
        at += len(blob)
    with open(path + '.tmp', 'wb') as fh:
        pickle.dump(key, fh, pickle.HIGHEST_PROTOCOL)
        pickle.dump(index, fh, pickle.HIGHEST_PROTOCOL)
        for blob in blobs.values():
            fh.write(blob)
    os.replace(path + '.tmp', path)


#: Tries, and seconds between them, when Windows runs out of system resources (WinError 1450) mid-build.
RESOURCE_TRIES, RESOURCE_WAIT = 3, 20.0


def _run_build(cmd) -> None:
    """Run the build process; wait and retry while Windows reports WinError 1450, raise on any other failure."""
    for attempt in range(RESOURCE_TRIES):
        done = subprocess.run(cmd, capture_output=True, text=True, **POPEN_FLAGS)
        err = done.stderr or done.stdout
        if not done.returncode:
            return
        if 'WinError 1450' not in err or attempt == RESOURCE_TRIES - 1:
            raise RuntimeError('navmesh build failed:\n' + err[-3000:])
        print('cellview: build out of system resources (WinError 1450); retrying in %.0fs' % RESOURCE_WAIT,
              flush=True)
        time.sleep(RESOURCE_WAIT)


def _flags(flood):
    """This script's extra arguments for the build that keeps flood graphs (`flood`), else none."""
    return [FLOOD] if flood else []


def _worker(plugin, key, flood):
    """The running interior worker for `plugin` at `key` of this build kind; a stale or dead one is replaced."""
    got = _WORKERS.get((plugin, flood))
    if got and got[0] == key and got[1].poll() is None:
        return got[1]
    if got:
        got[1].kill()
    proc = subprocess.Popen(python_cmd(os.path.abspath(__file__), '--serve', plugin, *_flags(flood)),
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, errors='replace', **POPEN_FLAGS)
    _WORKERS[(plugin, flood)] = (key, proc)
    return proc


def _ask(proc, cell, path, key):
    """Have a worker build interior `cell` into `path` under `key`; raise with its output if it dies."""
    proc.stdin.write('%s\t%s\t%s\n' % (cell, path, key))
    proc.stdin.flush()
    tail = []
    for line in proc.stdout:
        if line.startswith(DONE):
            return
        tail = (tail + [line])[-TAIL_LINES:]
    raise RuntimeError('navmesh build failed:\n' + ''.join(tail))


def _make(plugin, path, key, cell, flood):
    """Build into `path`: an interior in the plugin's worker, the whole plugin in a process of its own."""
    if not cell:
        _run_build(python_cmd(os.path.abspath(__file__), plugin, path, key, *_flags(flood)))
        return
    with _WORKER_LOCK:
        _ask(_worker(plugin, key, flood), cell, path, key)


def _serve(plugin, flood):
    """Load `plugin` once, then build each interior asked for on stdin as `cell<TAB>path<TAB>key`."""
    state = _records(plugin, flood)
    for line in sys.stdin:
        cell, path, key = line.rstrip('\n').split('\t')
        _save(path, key, _build(plugin, state, cell))
        print(DONE, flush=True)


def _path(folder, plugin, cell, flood):
    """Where one build is saved (`cell` '' for the whole plugin)."""
    return os.path.join(folder, 'cellview_%s%s%s.pkl' % (plugin, cell and '_' + cell, FLOOD[1:] if flood else ''))


def _load(folder, plugin, key, cell, flood):
    """One saved build (`cell` '' for the whole plugin), as `_saved` gives it: this session's, else the
    saved one, else built in its own process first."""
    if (key, cell) not in _BUILT:
        path = _path(folder, plugin, cell, flood)
        saved = _saved(path, key)
        if saved is None:
            _make(plugin, path, key, cell, flood)
            saved = _saved(path, key)
        _BUILT[(key, cell)] = saved or ('', 0, {})
    return _BUILT[(key, cell)]


def cell_entries(plugin, grid_of, cell_fid, interior, flood=False):
    """`[(verts, tris, door points, ledges, flood)]` of one cell (export FormID text) from the plugin's
    build, with the pins that reach a cell's edge: the page's pinned box only applies or skips each cell's
    other pins on top, so it never starts a build.  An `interior` is built alone unless the whole build is
    current, since no other cell changes it.  `grid_of(pin key)` gives an exterior cell's grid, None for an
    interior.  `flood` asks for the build that keeps flood graphs."""
    folder, key = _key(plugin, plugins.export_dir(plugin), grid_of, flood)
    cell = cell_fid.upper()
    if interior and (key, '') not in _BUILT:
        whole = _saved(_path(folder, plugin, '', flood), key)
        if whole is None:
            return _cell(_load(folder, plugin, key, cell, flood), cell)
        _BUILT[(key, '')] = whole
    return _cell(_load(folder, plugin, key, '', flood), cell)


def cell_mesh(plugin, cell_fid, grid_of, interior):
    """`(verts, tris, door points, ledges)` of every mesh the build made for one cell (export FormID text),
    joined; a ledge is (upper tri, lower tri, drop) in the joined numbering."""
    verts, tris, doors, ledges = [], [], [], []
    for v, t, d, lk, _flood in cell_entries(plugin, grid_of, cell_fid, interior):
        tris += [tuple(int(i) + len(verts) for i in row) for row in t]
        verts += [tuple(float(c) for c in p) for p in v]
        doors += d
        ledges += lk
    return verts, tris, doors, ledges


def cell_flood(plugin, cell_fid, grid_of, interior):
    """`(points, edges)` of the graph the flood build generated for one cell (gap flood or seeding), or None."""
    for *_mesh, flood in cell_entries(plugin, grid_of, cell_fid, interior, flood=True):
        if flood:
            return flood
    return None


def main():
    """Run the interior worker (`--serve`), or build a whole plugin and save it; `--flood` keeps flood graphs."""
    args = [a for a in sys.argv[1:] if a != FLOOD]
    flood = FLOOD in sys.argv[1:]
    if args[0] == '--serve':
        _serve(args[1], flood)
        return 0
    plugin, path, key = args[:3]
    _save(path, key, _build(plugin, _records(plugin, flood), ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
