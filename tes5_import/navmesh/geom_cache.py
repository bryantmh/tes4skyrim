"""The navmesh geometry cache's files: one per cell, holding every build of it the last full run used.

A file keeps its newest build at the top level and the cell's other builds under `more`
({hash: build}, oldest first). Every load that hits and every store is recorded; `prune` then
drops from each touched file the builds the run never asked for.
See: docs/commentary/tes5_import_navmesh.md#one-file-every-build
"""

import os
import pickle

#: {cache file path: the build hashes this run loaded or stored there}.
_USED = {}

#: The fields of one stored build.
_BUILD_FIELDS = ('verts', 'tris', 'ledges', 'open')


def _note(path, geom_key) -> None:
    """Record that this run used build `geom_key` of the file at `path`."""
    _USED.setdefault(path, set()).add(geom_key)


def entry_geometry(entry):
    """(verts, tris, ledges) lists from one stored build."""
    return ([tuple(v) for v in entry['verts'].tolist()], [tuple(t) for t in entry['tris'].tolist()],
            [tuple(l) for l in entry.get('ledges', ())])


def builds(stored) -> dict:
    """{hash: build} of every build one loaded file holds, oldest first, its top-level one last."""
    out = dict(stored.get('more') or {})
    if stored.get('hash'):
        out[stored['hash']] = {k: stored[k] for k in _BUILD_FIELDS if k in stored}
    return out


def geom_cache_load(path, want_hash):
    """(verts, tris, ledges, open lattice or None) of the file's build stored under `want_hash`, or None
    on any miss/problem."""
    try:
        with open(path, 'rb') as fh:
            entry = builds(pickle.load(fh)).get(want_hash)
    except Exception:
        return None
    if entry is None:
        return None
    _note(path, want_hash)
    return (*entry_geometry(entry), entry.get('open'))


def geom_cache_path(geom_cache, cell_fid, pgrd_fid):
    """Path of one cell's entry in the navmesh geometry cache."""
    return os.path.join(geom_cache[0], '%08X_%08X.pkl' % (cell_fid, pgrd_fid))


def cached_geometry(geom_cache, cell_fid, pgrd_fid):
    """The stored (verts, tris, ledges) for one cell's top-level build, ignoring its hash, or None."""
    if not geom_cache:
        return None
    try:
        with open(geom_cache_path(geom_cache, cell_fid, pgrd_fid), 'rb') as fh:
            return entry_geometry(pickle.load(fh))
    except Exception:
        return None


def write(path, geom_key, build, tag, more=None) -> None:
    """Write one file atomically: `build` at the top under `geom_key` and cache `tag`, `more` beneath."""
    blob = dict(build, hash=geom_key, tag=tag)
    if more:
        blob['more'] = more
    tmp = path + '.tmp%d' % os.getpid()
    with open(tmp, 'wb') as fh:
        pickle.dump(blob, fh, pickle.HIGHEST_PROTOCOL)
    os.replace(tmp, path)


def _older_builds(path, geom_key, tag) -> dict:
    """{hash: build} the file at `path` already holds besides `geom_key` under cache tag `tag`; none when
    it was written under another tag."""
    try:
        with open(path, 'rb') as fh:
            stored = pickle.load(fh)
    except Exception:
        return {}
    if stored.get('tag') != tag:
        return {}
    more = builds(stored)
    more.pop(geom_key, None)
    return more


def geom_cache_store(path, geom_key, verts, tris, ledges=(), tag='', opened=None):
    """Write one build of a cell (and its open lattice, `opened`) to its cache file under its hash,
    keeping the cell's other builds made under the same cache `tag`."""
    import numpy as np
    _note(path, geom_key)
    try:
        build = {'verts': np.asarray(verts, dtype=np.float32), 'tris': np.asarray(tris, dtype=np.int32),
                 'ledges': [tuple(l) for l in (ledges or ())], 'open': opened}
        write(path, geom_key, build, tag, _older_builds(path, geom_key, tag))
    except Exception:
        pass


def _pruned(path, used) -> int:
    """Rewrite one file with only its `used` builds, the newest at the top; how many it dropped."""
    try:
        with open(path, 'rb') as fh:
            stored = pickle.load(fh)
    except Exception:
        return 0
    held = builds(stored)
    kept = {h: b for h, b in held.items() if h in used}
    if not kept or len(kept) == len(held):
        return 0
    top = stored['hash'] if stored.get('hash') in kept else next(reversed(kept))
    write(path, top, kept.pop(top), stored.get('tag', ''), kept)
    return len(held) - len(kept) - 1


def prune() -> int:
    """Drop the builds this run never used from the files it touched (FULL runs only); the count dropped.

    See: docs/commentary/tes5_import_navmesh.md#one-file-every-build
    """
    dropped = sum(_pruned(path, used) for path, used in sorted(_USED.items()))
    _USED.clear()
    return dropped
