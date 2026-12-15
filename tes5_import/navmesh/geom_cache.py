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

#: {cache file path: the build hashes the file holds, as this run last loaded or wrote it}.
_HELD = {}

#: The file in a cache dir naming the cache tag whose lookups may adopt older code's builds.
ADOPTED_NAME = 'ADOPTED_TAG'

#: {cache dir: the tag its ADOPTED_TAG names ('' for none)}, read once per dir.
_ADOPTED = {}

#: {cache file path: the older tag its adopted builds were made under}, once this run rewrote it.
_FROM = {}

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
            held = builds(pickle.load(fh))
    except Exception:
        return None
    entry = held.get(want_hash)
    if entry is None:
        return None
    _HELD[path] = set(held)
    _note(path, want_hash)
    return (*entry_geometry(entry), entry.get('open'))


def adopt_cache(cache_dir, tag) -> None:
    """Record in `cache_dir` that lookups under cache `tag` may take older code's builds of the same inputs.
    See: docs/commentary/tes5_import_navmesh.md#adopt-on-lookup
    """
    with open(os.path.join(cache_dir, ADOPTED_NAME), 'w') as fh:
        fh.write(tag)
    _ADOPTED[os.path.normpath(cache_dir)] = tag


def cached_build(path, geom_cache, key_for):
    """(verts, tris, ledges, open lattice) of the file's build for this run's hash `key_for(tag)`, or None.

    In an adopted cache a miss also takes the build older code stored for the same inputs
    (`key_for(the file's own tag)`), open lattice included, and stores it under this run's hash,
    keeping the file's other builds.
    See: docs/commentary/tes5_import_navmesh.md#adopt-on-lookup
    """
    tag = geom_cache[1]
    want = key_for(tag)
    got = geom_cache_load(path, want)
    if got is not None or not _adopted(path, tag):
        return got
    old = _FROM.get(path) or _file_tag(path)
    if not old or old == tag:
        return None
    was = key_for(old)
    got = geom_cache_load(path, was)
    if got is not None:
        _restore(path, was, want, tag, old)
    return got


def _restore(path, was, want, tag, old_tag) -> None:
    """Move the file's build `was` to the top under hash `want` and cache `tag`."""
    try:
        with open(path, 'rb') as fh:
            held = builds(pickle.load(fh))
        write(path, want, held.pop(was), tag, held)
    except Exception:
        return
    _FROM.setdefault(path, old_tag)
    _HELD[path] = {want, *held}
    used = _USED.setdefault(path, set())
    used.discard(was)
    used.add(want)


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


def _adopted(path, tag) -> bool:
    """Whether the cache holding `path` was adopted for cache `tag` (its ADOPTED_TAG names it)."""
    cache_dir = os.path.dirname(os.path.normpath(path))
    if cache_dir not in _ADOPTED:
        try:
            with open(os.path.join(cache_dir, ADOPTED_NAME)) as fh:
                _ADOPTED[cache_dir] = fh.read().strip()
        except OSError:
            _ADOPTED[cache_dir] = ''
    return bool(tag) and _ADOPTED[cache_dir] == tag


def _file_tag(path) -> str:
    """The cache tag the file at `path` was written under ('' if unreadable)."""
    try:
        with open(path, 'rb') as fh:
            return pickle.load(fh).get('tag') or ''
    except Exception:
        return ''


def _older_builds(path, geom_key, tag) -> dict:
    """{hash: build} the file at `path` already holds besides `geom_key` under cache tag `tag` (any tag
    in an adopted cache); none when it was written under another tag."""
    try:
        with open(path, 'rb') as fh:
            stored = pickle.load(fh)
    except Exception:
        return {}
    if stored.get('tag') != tag:
        if not _adopted(path, tag):
            return {}
        _FROM.setdefault(path, stored.get('tag'))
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
        more = _older_builds(path, geom_key, tag)
        write(path, geom_key, build, tag, more)
        _HELD[path] = {geom_key, *more}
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

    A file known to hold only used builds is not reopened.
    See: docs/commentary/tes5_import_navmesh.md#one-file-every-build
    """
    dropped = sum(_pruned(path, used) for path, used in sorted(_USED.items())
                  if path not in _HELD or not _HELD[path] <= used)
    _USED.clear()
    _HELD.clear()
    return dropped
