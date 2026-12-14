"""Pick which navmesh cells get re-built and compared against the cache.

The cache tag hashes the navmesh sources, so it cannot see a shapely/GEOS or
`.pyd` change -- and once a cache may be ADOPTED (re-keyed after proving the
geometry is unchanged) a matching tag no longer proves the entries were produced
by the current code.  Re-building a sample of cache hits on every import is what
restores the "a wrong cache is slow, never incorrect" guarantee.

See: docs/commentary/tes5_import_navmesh.md#verifying-a-cache-against-fresh-geometry
"""

import os
import pickle
from collections import defaultdict

from .geom_cache import builds, entry_geometry, geom_cache_path, write

#: Cells re-built and compared against the cache on every import, by default.
VERIFY_DEFAULT = 40

#: Env var overriding VERIFY_DEFAULT; 0 disables verification entirely.
VERIFY_ENV_VAR = 'TESCONV_NAVMESH_VERIFY'


def verify_budget(explicit: int = None) -> int:
    """How many cells to verify: explicit value, else the env var, else default."""
    if explicit is not None:
        return max(0, explicit)
    raw = os.environ.get(VERIFY_ENV_VAR, '').strip()
    if raw:
        try:
            return max(0, int(raw))
        except ValueError:
            pass
    return VERIFY_DEFAULT


def _stratum(job: dict) -> str:
    """Which sampling bucket this navmesh job belongs to."""
    if job.get('extra_door_refrs'):
        return 'door'
    if job.get('land_rec') is not None:
        return 'exterior'
    return 'crowded' if len(job.get('refr_recs') or ()) >= 100 else 'interior'


def mark_jobs(jobs: list, budget: int) -> int:
    """Flag up to *budget* jobs with job['verify'], spread across strata.

    Returns how many were flagged.  The PARENT owns this choice: `initargs` are
    copied into every worker, so a per-worker budget would multiply by the
    worker count and rebuild a large fraction of the cache instead of a sample.
    """
    if budget <= 0 or not jobs:
        return 0
    buckets = defaultdict(list)
    for i, job in enumerate(jobs):
        buckets[_stratum(job)].append(i)
    chosen = []
    names = sorted(buckets)
    per = max(1, budget // len(names))
    for name in names:
        idx = buckets[name]
        step = max(1, len(idx) // per)
        chosen.extend(idx[::step][:per])
    picked = sorted(set(chosen))[:budget]
    for i in picked:
        jobs[i]['verify'] = True
    return len(picked)


def report(cache: dict) -> list:
    """Cells whose cached geometry did not reproduce, as [(key, meta), ...]."""
    return [(key, m) for key, (_b, m) in cache.items()
            if m and m.get('verify_mismatch')]


def verified_count(cache: dict) -> int:
    """How many cells actually ran a verification build."""
    return sum(1 for (_b, m) in cache.values() if m and m.get('verified'))


def uncertify(geom_cache) -> bool:
    """Drop CACHE_TAG so the next run does not trust a cache that failed.

    Only the stamp goes.  THIS run has already read most of the entries, and
    each verified cell that mismatched kept its own fresh build, so deleting
    them mid-run would strand the reads still to come while fixing nothing.  An
    unstamped cache is what `verify` and the pre-push gate call stale -- exactly
    the state a cache that failed to reproduce belongs in.
    """
    if not geom_cache:
        return False
    try:
        os.remove(os.path.join(geom_cache[0], 'CACHE_TAG'))
        return True
    except OSError:
        return False


def report_failures(cache: dict) -> bool:
    """Print cells that produced no navmesh.  True if any did.

    Reported in the PARENT: workers run under pythonw.exe where stdout goes
    nowhere, so a failed cell would otherwise vanish silently and leave the
    plugin a navmesh short with nothing in the log.  A run with failures must
    not stamp the cache -- entries are missing, and stamping would advertise a
    partial cache as a full one to anyone who downloads it.
    """
    failures = [(key, m) for key, (b, m) in cache.items()
                if b is None and m and m.get('error')]
    if not failures:
        return False
    print('    WARNING: %d cells produced no navmesh:' % len(failures))
    for (cell_fid, pgrd_fid), m in failures[:20]:
        print('      cell %08X pgrd %08X: %s'
              % (cell_fid, pgrd_fid, m['error']))
    if len(failures) > 20:
        print('      ... and %d more' % (len(failures) - 20))
    return True


def report_verification(cache: dict, geom_cache) -> bool:
    """Print the verification result; unstamp a cache that did not reproduce.

    True when a mismatch was found.  The plugin is still correct either way:
    a mismatching cell keeps the fresh build made to test it.

    A mismatch means the cached geometry is not what this code builds -- which
    the tag cannot detect, since it hashes sources rather than output.
    """
    checked = verified_count(cache)
    if not checked:
        return False
    bad = report(cache)
    if not bad:
        print('    Navmesh cache verified: %d cells rebuilt, all identical.'
              % checked)
        return False
    print('    WARNING: navmesh cache FAILED verification -- %d/%d rebuilt '
          'cells differ from the cached geometry.' % (len(bad), checked))
    for (cell_fid, pgrd_fid), _m in bad[:10]:
        print('      cell %08X pgrd %08X' % (cell_fid, pgrd_fid))
    uncertify(geom_cache)
    print('      Mismatched cells used their FRESH build, so this plugin is '
          'correct; the cache is now marked stale.')
    return True


def _stored(geom_cache, key) -> tuple:
    """({hash: build} one cell's cache file holds, the cache tag it was written under); ({}, '') without one."""
    try:
        with open(geom_cache_path(geom_cache, *key), 'rb') as fh:
            blob = pickle.load(fh)
        return builds(blob), blob.get('tag') or ''
    except Exception:
        return {}, ''


def _stale_by_code(job: dict, geom_cache) -> str:
    """The hash of the cell's stored build older code made from today's inputs, else ''.

    It is this job's key under the file's own tag: the same inputs (meshes,
    references, pins) built by older code. Any build the file holds counts. A
    cell whose inputs changed is not adoptable; it regenerates on its own.
    See: docs/commentary/tes5_import_navmesh.md#adoption-samples-only-stale-entries
    """
    held, old = _stored(geom_cache, job['key'])
    if not held or not old or old == geom_cache[1]:
        return ''
    was = _job_key(job, (geom_cache[0], old))
    return was if was in held else ''


def _stale_jobs(jobs: list, geom_cache) -> list:
    """Jobs whose entry older code built from today's inputs: the only ones adoption can prove."""
    return [job for job in jobs if _stale_by_code(job, geom_cache)]


def _sampled_with_entries(jobs: list, geom_cache, sample: int) -> tuple:
    """The sampled STALE jobs that have a cache entry, and those entries.

    Reading the stored payload first keeps un-cached cells out of the rebuild
    entirely: there is nothing to compare them against.
    """
    picked = [dict(j) for j in _stale_jobs(jobs, geom_cache)]
    mark_jobs(picked, sample)
    todo, stored = [], []
    for job in [j for j in picked if j.get('verify')]:
        build = _stored(geom_cache, job['key'])[0].get(_stale_by_code(job, geom_cache))
        if build is not None:
            todo.append(dict(job, prove=True))
            stored.append(entry_geometry(build))
    return todo, stored


def _rebuild_here(jobs: list):
    """Rebuild each job in THIS process, yielding (key, result) in order."""
    from . import worker as navm_worker
    for job in jobs:
        yield navm_worker.run_job(job)


def prove_cache(jobs: list, geom_cache, sample: int, rebuild=None):
    """Rebuild a sample and compare against the STORED payload.  (checked, bad).

    `rebuild(jobs)` yields `(key, (bytes, meta))` in submission order; the
    default rebuilds serially in this process.  Returns after the FIRST
    mismatch, so `checked` counts cells compared, not the sample size.

    Ignores each entry's stored hash: that hash is what a source change
    invalidated, so matching it would refuse before comparing a single vertex.

    See: docs/commentary/tes5_import_navmesh.md#proving-runs-on-the-pool
    """
    from .from_pgrd import geom_equal
    todo, stored = _sampled_with_entries(jobs, geom_cache, sample)
    if not todo:
        return 0, []
    checked, bad = 0, []
    for was, (key, (_b, meta)) in zip(stored, (rebuild or _rebuild_here)(todo)):
        fresh = (meta or {}).get('geometry')
        if fresh is None:
            continue
        checked += 1
        ok = geom_equal(was, fresh)
        print('      %08X %s' % (key[0], 'identical' if ok else 'MISMATCH'),
              flush=True)
        if not ok:
            bad.append(key)
            break
    return checked, bad


def _job_key(job: dict, geom_cache) -> str:
    """One job's cache hash under `geom_cache`'s tag, from its inputs alone."""
    from . import worker as navm_worker
    from .from_pgrd import cell_geom_key
    return cell_geom_key(job['pgrd_rec'], job['land_rec'], job['cell_rec'],
                         job['refr_recs'], navm_worker._BASE_MODEL_BY_FID,
                         navm_worker._DOOR_FIDS, geom_cache,
                         job.get('extra_door_refrs'), job.get('spawns'))


def rekey_entry(path: str, want: str, was: str = '', tag: str = '') -> bool:
    """Make one file's build `was` (its top-level one when empty) its only build, under hash `want` and
    cache `tag`.  True when it changed.

    The file's other builds are dropped (their hashes carry the old tag), and so is the build's open
    lattice: adoption proves the geometry, not the first mesh the mask came from.
    """
    try:
        with open(path, 'rb') as fh:
            blob = pickle.load(fh)
        build = builds(blob).get(was or blob.get('hash'))
        if build is None or blob.get('hash') == want:
            return False
        write(path, want, {k: v for k, v in build.items() if k != 'open'}, tag)
        return True
    except Exception:
        return False


def rekey_cache(jobs: list, geom_cache) -> tuple:
    """Re-key each entry only the navmesh code made stale to the CURRENT tag.  (done, skipped).

    Hashes come from `cell_geom_key`, so no geometry is built. An entry whose
    inputs changed is skipped and regenerates.
    See: docs/commentary/tes5_import_navmesh.md#adopt-and-pins
    """
    done = skipped = 0
    for job in jobs:
        was = _stale_by_code(job, geom_cache)
        if was and rekey_entry(geom_cache_path(geom_cache, *job['key']),
                               _job_key(job, geom_cache), was, geom_cache[1]):
            done += 1
        else:
            skipped += 1
    return done, skipped


def adopt_if_unchanged(jobs: list, geom_cache, sample: int = None,
                       rebuild=None) -> bool:
    """Salvage a stale cache whose geometry still reproduces.  True if adopted.

    Called before the navmesh pool dispatches.  A source edit moves the tag, so
    every entry misses and an output-neutral refactor costs a FULL
    regeneration; proving a sample and re-keying makes it a sample plus a hash
    rewrite.  A cache that does not reproduce is left alone.  False (no work)
    when CACHE_TAG already matches: that cache is this code's own.

    See: docs/commentary/tes5_import_navmesh.md#verifying-a-cache-against-fresh-geometry
    """
    if geom_cache is None:
        return False
    budget = verify_budget() if sample is None else sample
    if budget <= 0:
        return False
    cache_dir, tag = geom_cache
    old_tag = ''
    try:
        with open(os.path.join(cache_dir, 'CACHE_TAG')) as fh:
            old_tag = fh.read().strip()
    except OSError:
        pass
    if old_tag == tag:
        return False
    if not any(n.endswith('.pkl') for n in os.listdir(cache_dir)):
        return False
    print('  Navmesh cache: built by different navmesh code -- checking '
          'whether its geometry still reproduces (%d cells)...' % budget,
          flush=True)
    checked, bad = prove_cache(jobs, geom_cache, budget, rebuild)
    if not checked:
        print('    no comparable entries; regenerating.', flush=True)
        return False
    if bad:
        print('    cell %08X differs after %d compared -- a real geometry '
              'change; regenerating.' % (bad[0][0], checked), flush=True)
        return False
    done, _skipped = rekey_cache(jobs, geom_cache)
    try:
        with open(os.path.join(cache_dir, 'CACHE_TAG'), 'w') as fh:
            fh.write(tag)
    except OSError:
        pass
    print('    %d/%d identical; adopted %d entries instead of regenerating.'
          % (checked, checked, done), flush=True)
    for job in jobs:
        job.pop('verify', None)
    return True


def door_centers_cache_path(collision_cache):
    """The door panel-centroid cache(s), sitting beside the collision cache.

    Mirrors `collision_cache`: a single path in, a single path out; a
    masters-first chain in, the matching chain out, so a child plugin loads
    its masters' door meshes as well as its own.
    """
    if not collision_cache:
        return None
    if isinstance(collision_cache, str):
        return os.path.join(os.path.dirname(collision_cache),
                            'door_centers_cache.json')
    return tuple(os.path.join(os.path.dirname(p), 'door_centers_cache.json')
                 for p in collision_cache)


def init_context(base_model_by_fid, door_fids, collision_cache,
                 formid_offset, geom_cache, injected_formids,
                 door_centers_cache, activator_fids=None) -> None:
    """Populate this process's navm_worker globals before any run_job call.

    MUST run before `prepare`: `rekey_cache` reads these globals in the PARENT,
    a serial prover rebuilds cells here too, and the native pool's threads
    build every cell against them.
    disable_gc=False keeps the parent's collector; the pool's copies pass True.

    See: docs/commentary/tes5_import_navmesh.md#verifying-a-cache-against-fresh-geometry
    """
    from . import worker as navm_worker
    navm_worker.init_worker(base_model_by_fid, door_fids, collision_cache,
                            formid_offset, geom_cache, injected_formids,
                            disable_gc=False,
                            door_centers_cache=door_centers_cache,
                            activator_fids=activator_fids)


def prepare(jobs: list, geom_cache, rebuild=None) -> None:
    """Ready the navmesh cache for this run: adopt if salvageable, then sample.

    The one call the import makes.  Adoption rescues a cache whose tag moved
    but whose geometry still reproduces; marking then picks the cells this run
    re-verifies.  `rebuild` is the pooled prover; without it adoption proves
    serially and `init_context` MUST have run first.
    """
    if not geom_cache:
        return
    adopt_if_unchanged(jobs, geom_cache, rebuild=rebuild)
    mark_jobs(jobs, verify_budget())
