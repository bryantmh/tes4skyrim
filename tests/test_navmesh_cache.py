"""Shared navmesh geometry cache: hashing, gating and the publish contract.

The cache is shipped as a GitHub Release asset (tools/navmesh/navmesh_cache.py), so
three properties have to hold or downloaders silently lose the benefit -- or
worse, get stale geometry:

  * the cache tag must be MACHINE-INDEPENDENT (no mtime, no absolute paths),
  * one changed mesh must invalidate only the cells that place it,
  * the pre-push gate must fire for every file that can change cached geometry.
"""
import contextlib
import glob
import json
import os
import pickle
import struct
import sys
import zipfile
import zlib

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asset_convert.collision.collision_extract as ce
from core import release_assets
from tes5_import.navmesh import pool as navm_pool
from tes5_import.navmesh.from_pgrd import geom_hash
from tools.navmesh import navmesh_cache as nc
from tools.navmesh import navmesh_cache_hook as hook
from tools.navmesh import navmesh_adopt as adopt
from tes5_import.navmesh import cache_audit as navm_verify
from tes5_import.navmesh.from_pgrd import geom_equal, geom_quantize


REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _fake_collision(monkeypatch, table):
    monkeypatch.setattr(ce, '_COLLISION', table)
    monkeypatch.setattr(ce, '_DIGESTS', {})


def _soup(seed, n=4):
    rng = np.arange(n * 9, dtype=np.float32) + float(seed)
    return {'w': rng.copy(), 'b': (rng * 2).copy()}


def _refr(fid):
    return {'NAME': '%06X' % fid, 'PosX': '1', 'PosY': '2', 'PosZ': '3',
            'RotX': '0', 'RotY': '0', 'RotZ': '0'}


HASH_ARGS = dict(tag='T', points=[(0, 0)], edges=[], doors=[], land_rec=None,
                 origin_x=0, origin_y=0)


# ---------------------------------------------------------------------------
# Tag stability
# ---------------------------------------------------------------------------

def test_tag_ignores_collision_mtime(tmp_path, monkeypatch):
    """The tag must not move when only the collision cache's mtime changes.

    It used to hash (size, mtime).  mtime is machine-local and survives neither
    git nor a zip round-trip, so every downloader computed a different tag and
    a published cache would have missed 100% of the time.
    """
    col = tmp_path / 'collision_cache.bin'
    col.write_bytes(b'collision-payload')
    first = navm_pool.navmesh_geom_cache(str(col))
    assert first is not None
    st = os.stat(col)
    os.utime(col, (st.st_atime, st.st_mtime + 3600))
    assert navm_pool.navmesh_geom_cache(str(col))[1] == first[1]


def test_each_generator_keeps_its_own_cache_folder(tmp_path, monkeypatch):
    """The lattice never writes over the corridor's (published) cache folder, and its tag differs."""
    from core.navmesh_options import NAVMESH_GENERATOR_ENV_VAR
    col = tmp_path / 'collision_cache.bin'
    col.write_bytes(b'x')
    monkeypatch.setenv(NAVMESH_GENERATOR_ENV_VAR, 'corridor')
    corridor = navm_pool.navmesh_geom_cache(str(col))
    monkeypatch.setenv(NAVMESH_GENERATOR_ENV_VAR, 'lattice')
    lattice = navm_pool.navmesh_geom_cache(str(col))
    assert os.path.basename(corridor[0]) == 'navmesh_geom_cache'
    assert lattice[0] != corridor[0] and lattice[1] != corridor[1]


def _hashes_lattice():
    """True when the current generator's tag hashes any lattice/ source."""
    return any(os.sep + 'lattice' + os.sep in s for s in navm_pool.tag_sources())


def test_lattice_sources_never_feed_the_published_tag(monkeypatch):
    """Only a lattice run hashes lattice/, so editing it neither misses the corridor cache nor gates a push."""
    from core.navmesh_options import NAVMESH_GENERATOR_ENV_VAR
    monkeypatch.setenv(NAVMESH_GENERATOR_ENV_VAR, 'corridor')
    assert not _hashes_lattice()
    monkeypatch.setenv(NAVMESH_GENERATOR_ENV_VAR, 'lattice')
    assert _hashes_lattice()
    assert hook.touches_navmesh(['tes5_import/navmesh/lattice/simplify.py']) == []


def test_tag_tracks_navmesh_sources(tmp_path):
    """Editing a navmesh source must change the tag (self-invalidation)."""
    col = tmp_path / 'collision_cache.bin'
    col.write_bytes(b'x')
    before = navm_pool.navmesh_geom_cache(str(col))[1]
    src = os.path.join(REPO, 'tes5_import', 'navmesh', 'params.py')
    original = open(src, 'rb').read()
    try:
        with open(src, 'ab') as fh:
            fh.write(b'\n# cache-tag probe\n')
        assert navm_pool.navmesh_geom_cache(str(col))[1] != before
    finally:
        with open(src, 'wb') as fh:
            fh.write(original)
    assert navm_pool.navmesh_geom_cache(str(col))[1] == before


# ---------------------------------------------------------------------------
# Per-mesh invalidation
# ---------------------------------------------------------------------------

def test_one_changed_mesh_spares_other_cells(monkeypatch):
    """A replaced mesh must invalidate ONLY the cells that place it.

    With the whole-file collision hash this was false: swapping one mesh
    invalidated all ~8,200 Oblivion entries and forced a full regeneration.
    """
    _fake_collision(monkeypatch, {'a.nif': _soup(1), 'b.nif': _soup(2)})
    models = {0x111111: 'a.nif', 0x222222: 'b.nif'}
    cell_a = [_refr(0x111111)]
    cell_b = [_refr(0x222222)]

    a1 = geom_hash(refr_recs=cell_a, base_model_by_fid=models, **HASH_ARGS)
    b1 = geom_hash(refr_recs=cell_b, base_model_by_fid=models, **HASH_ARGS)

    _fake_collision(monkeypatch, {'a.nif': _soup(99), 'b.nif': _soup(2)})
    a2 = geom_hash(refr_recs=cell_a, base_model_by_fid=models, **HASH_ARGS)
    b2 = geom_hash(refr_recs=cell_b, base_model_by_fid=models, **HASH_ARGS)

    assert a1 != a2, 'cell placing the changed mesh must miss'
    assert b1 == b2, 'cell placing only unchanged meshes must still hit'


def test_geom_hash_is_refr_order_independent_for_collision(monkeypatch):
    """Collision digests are folded in sorted, so REFR order cannot perturb them.

    REFR order still contributes through the per-REFR lines above (position
    matters); this pins the *collision* contribution specifically.
    """
    _fake_collision(monkeypatch, {'a.nif': _soup(1), 'b.nif': _soup(2)})
    models = {0x111111: 'a.nif', 0x222222: 'b.nif'}
    refrs = [_refr(0x111111), _refr(0x222222)]
    h1 = geom_hash(refr_recs=refrs, base_model_by_fid=models, **HASH_ARGS)
    _fake_collision(monkeypatch, {'b.nif': _soup(2), 'a.nif': _soup(1)})
    h2 = geom_hash(refr_recs=refrs, base_model_by_fid=models, **HASH_ARGS)
    assert h1 == h2


def test_missing_collision_digest_is_empty(monkeypatch):
    """A mesh with no collision entry digests to '' rather than raising."""
    _fake_collision(monkeypatch, {})
    assert ce.collision_digest('nope.nif') == ''


def test_digest_accepts_lists_and_arrays(monkeypatch):
    """The scanners build float LISTS; load_collision builds numpy arrays.

    Both shapes reach collision_digest, so it must accept either and produce
    the SAME digest -- `.tobytes()` on a list raises AttributeError, which
    would crash any import that digested a freshly-scanned table.
    """
    w, b = [1.5] * 9, [2.5] * 9
    _fake_collision(monkeypatch, {'a.nif': {'w': w, 'b': b}})
    as_list = ce.collision_digest('a.nif')
    _fake_collision(monkeypatch, {'a.nif': {'w': np.array(w, np.float32),
                                            'b': np.array(b, np.float32)}})
    assert ce.collision_digest('a.nif') == as_list


def test_digests_cleared_on_reload(tmp_path, monkeypatch):
    """A reload must drop memoised digests, or they describe the OLD cache."""
    _fake_collision(monkeypatch, {'a.nif': _soup(1)})
    first = ce.collision_digest('a.nif')
    path = tmp_path / 'c.bin'
    path.write_bytes(ce._serialize({'a.nif': {'w': list(_soup(9)['w']),
                                              'b': list(_soup(9)['b'])}}))
    ce.load_collision(str(path), quiet=True)
    assert ce.collision_digest('a.nif') != first


def test_legacy_header_is_not_current(tmp_path):
    """Current magic + an unreadable entry table must read as STALE.

    A blob carrying a second count before the table (entries at offset 16, not
    12) passed the magic-only gate, then failed in _deserialize -- which
    load_collision swallows, so every cell voxelized an empty world.
    """
    blob = zlib.decompress(ce._serialize({'a.nif': {'w': list(_soup(1)['w']),
                                                    'b': list(_soup(1)['b'])}}))
    legacy = blob[:12] + struct.pack('<I', 1) + blob[12:]
    path = tmp_path / 'c.bin'
    path.write_bytes(zlib.compress(legacy, 6))
    assert legacy[:8] == ce._MAGIC, 'fixture must keep the CURRENT magic'
    assert ce.collision_cache_is_current(str(path)) is False
    assert ce.load_collision(str(path), quiet=True) == 0


def test_current_cache_round_trips(tmp_path):
    """A cache this build wrote must read back as current and load."""
    path = tmp_path / 'c.bin'
    path.write_bytes(ce._serialize({'a.nif': {'w': list(_soup(1)['w']),
                                              'b': list(_soup(1)['b'])},
                                    'b.nif': {'w': [], 'b': []}}))
    assert ce.collision_cache_is_current(str(path)) is True
    assert ce.load_collision(str(path), quiet=True) == 2


def test_truncated_cache_is_not_current(tmp_path):
    """A short blob must be rescanned, never partially trusted."""
    blob = zlib.decompress(ce._serialize({'a.nif': {'w': list(_soup(1)['w']),
                                                    'b': list(_soup(1)['b'])}}))
    path = tmp_path / 'c.bin'
    path.write_bytes(zlib.compress(blob[:-4], 6))
    assert ce.collision_cache_is_current(str(path)) is False


def test_content_hash_ignores_key_order(monkeypatch):
    """collision_content_hash certifies CONTENT, not dict/file layout."""
    _fake_collision(monkeypatch, {'a.nif': _soup(1), 'b.nif': _soup(2)})
    h1 = ce.collision_content_hash()
    _fake_collision(monkeypatch, {'b.nif': _soup(2), 'a.nif': _soup(1)})
    assert ce.collision_content_hash() == h1


# ---------------------------------------------------------------------------
# Pre-push gate
# ---------------------------------------------------------------------------

def test_gate_watches_every_tag_source():
    """Every file feeding the tag must be gated, or a push ships a dead cache.

    navmesh.pool.navmesh_geom_cache hashes tes5_import/navmesh/*.py minus
    pool._TAG_EXCLUDE; the hook must gate exactly that set.
    """
    watched = set(hook.NAVMESH_PATHS)
    assert 'tes5_import/navmesh/' in watched
    for src in glob.glob(os.path.join(REPO, 'tes5_import', 'navmesh', '*.py')):
        rel = os.path.relpath(src, REPO).replace('\\', '/')
        if os.path.basename(src) in navm_pool._TAG_EXCLUDE:
            assert hook.touches_navmesh([rel]) == [], rel
            continue
        assert any(rel.startswith(w) for w in watched), rel
        assert hook.touches_navmesh([rel]), rel


def test_gate_covers_cache_defining_modules():
    """collision_extract changes what gets cached without feeding the tag.

    The navmesh package feeds the tag directly, so it is gated by path; only
    collision_extract needs per-function gating.
    """
    assert 'tes5_import/navmesh/' in hook.NAVMESH_PATHS
    assert 'collision_digest' in \
        hook.NAVMESH_FUNCS['asset_convert/collision/collision_extract.py']
    assert 'tes5_import/pipeline.py' not in hook.NAVMESH_FUNCS


def test_gate_ignores_post_cache_stitching():
    """navm_edge_links runs AFTER the cache, so it must not gate a push."""
    assert hook.touches_navmesh(['tes5_import/navmesh/edge_links.py']) == []


def test_gate_matches_expected_paths():
    assert hook.touches_navmesh(['tes5_import/navmesh/corridor.py'])
    assert hook.touches_navmesh(['tes5_import/navmesh/from_pgrd.py'])
    assert hook.touches_navmesh(['docs/x.md', 'tools/y.py']) == []


def test_stamp_written_only_by_a_real_build(tmp_path):
    """Computing the tag must NOT certify the cache.

    navmesh_geom_cache is called by tools that merely want to know the tag; if
    it stamped CACHE_TAG, reading the tag would make a stale cache look freshly
    built and the gate would wave it through.
    """
    col = tmp_path / 'collision_cache.bin'
    col.write_bytes(b'payload')
    geom = navm_pool.navmesh_geom_cache(str(col))
    stamp = os.path.join(geom[0], 'CACHE_TAG')
    assert not os.path.exists(stamp), 'reading the tag must not stamp'

    navm_pool.stamp_navmesh_cache_tag(geom)
    assert open(stamp).read().strip() == geom[1]


def test_tag_ignores_line_endings(tmp_path, monkeypatch):
    """CRLF and LF copies of one source tree must tag identically.

    core.autocrlf rewrites line endings per file, so a checkout, a branch
    switch or an editor save flips individual files without changing content.
    Hashing raw bytes made the tag a property of the checkout: caches missed
    after edits that never touched navmesh logic.
    """
    def tag_for(newline, name):
        """Tag of a copy of the navmesh package written with *newline*."""
        pkg = tmp_path / name
        pkg.mkdir()
        for src in glob.glob(os.path.join(
                os.path.dirname(navm_pool.__file__), '*.py')):
            body = open(src, 'rb').read().replace(b'\r\n', b'\n')
            (pkg / os.path.basename(src)).write_bytes(
                body.replace(b'\n', newline))
        col = pkg / 'collision_cache.bin'
        col.write_bytes(b'payload')
        monkeypatch.setattr(navm_pool, '__file__', str(pkg / 'pool.py'))
        return navm_pool.navmesh_geom_cache(str(col))[1]

    assert tag_for(b'\n', 'lf') == tag_for(b'\r\n', 'crlf')


def test_without_sources_the_tag_is_the_one_the_build_shipped(tmp_path, monkeypatch):
    """TESRACT.exe has no navmesh sources: its tag is the one build_exe hashed, so caches still match and expire."""
    real = navm_pool.source_tag(False)
    (tmp_path / navm_pool.BAKED_TAGS).write_text(json.dumps({'corridor': real, 'lattice': 'L'}))
    col = tmp_path / 'collision_cache.bin'
    col.write_bytes(b'payload')
    monkeypatch.setattr(navm_pool, '__file__', str(tmp_path / 'pool.py'))
    monkeypatch.setattr(navm_pool, 'navmesh_generator', lambda: navm_pool.CORRIDOR)
    assert navm_pool.source_tag(False) is None
    assert navm_pool.navmesh_geom_cache(str(col))[1] == real


def test_cache_matches_tag_is_exact(tmp_path, monkeypatch):
    """A correct cache passes regardless of mtime (a checkout or unzip rewrites them); unstamped or stale never does."""
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    cdir = tmp_path / 'export' / 'Test.esm' / 'navmesh_geom_cache'
    cdir.mkdir(parents=True)

    assert nc.cache_matches_tag('Test.esm', 'TAG') is False
    (cdir / 'CACHE_TAG').write_text('TAG')
    assert nc.cache_matches_tag('Test.esm', 'TAG') is True
    os.utime(cdir / 'CACHE_TAG', (0, 0))
    assert nc.cache_matches_tag('Test.esm', 'TAG') is True
    assert nc.cache_matches_tag('Test.esm', 'OTHER') is False


def test_next_tag_format(monkeypatch):
    """The manifest's starting tag must match tag-on-push.yml's MAJOR.MMM."""
    monkeypatch.setattr(hook.subprocess, 'run', lambda *a, **k: None)
    monkeypatch.setattr(hook, 'git',
                        lambda *a: '0.54\n0.55\nnot-a-tag' if a[0] == 'tag' else '')
    assert hook.next_tag() == '0.551'


def test_next_tag_widens_legacy_two_digit_tags(monkeypatch):
    """A 2-digit tag is worth TEN new units: 0.58 is 0.580, so next is 0.581.

    Reading '0.58' as 58 thousandths would emit 0.059 and march the version
    backwards past every existing name.
    """
    monkeypatch.setattr(hook.subprocess, 'run', lambda *a, **k: None)
    monkeypatch.setattr(hook, 'git',
                        lambda *a: '0.57\n0.58' if a[0] == 'tag' else '')
    assert hook.next_tag() == '0.581'


def test_next_tag_ranks_three_digit_above_two_digit(monkeypatch):
    """0.580 outranks 0.58 (equal) and must not be beaten by a stray 0.59."""
    monkeypatch.setattr(hook.subprocess, 'run', lambda *a, **k: None)
    monkeypatch.setattr(hook, 'git',
                        lambda *a: '0.58\n0.581\n0.582' if a[0] == 'tag' else '')
    assert hook.next_tag() == '0.583'


def test_next_tag_rolls_over_to_v1_at_999(monkeypatch):
    """The thousandths scheme reaches v1 at 0.999 -> 1.000."""
    monkeypatch.setattr(hook.subprocess, 'run', lambda *a, **k: None)
    monkeypatch.setattr(hook, 'git',
                        lambda *a: '0.998\n0.999' if a[0] == 'tag' else '')
    assert hook.next_tag() == '1.000'


def test_next_tag_skips_names_already_taken(monkeypatch):
    """Must not predict a tag the remote already has.

    tag-on-push.yml fetches tags and then advances past any name already in
    use.  Reading only local refs predicted 0.56 while the remote already had
    it, which would have labelled the cache one version behind the code CI
    actually tagged (0.57).
    """
    monkeypatch.setattr(hook.subprocess, 'run', lambda *a, **k: None)
    monkeypatch.setattr(hook, 'git',
                        lambda *a: '0.54\n0.55\n0.551' if a[0] == 'tag' else '')
    assert hook.next_tag() == '0.552'


def test_next_tag_fetches_before_computing(monkeypatch):
    """A stale clone must not decide the version on its own."""
    ran = []
    monkeypatch.setattr(hook.subprocess, 'run',
                        lambda a, **k: ran.append(a))
    monkeypatch.setattr(hook, 'git', lambda *a: '0.55' if a[0] == 'tag' else '')
    hook.next_tag()
    assert any('fetch' in c and '--tags' in c for c in ran), \
        'next_tag must fetch remote tags first'


# ---------------------------------------------------------------------------
# Publish contract
# ---------------------------------------------------------------------------

def test_archive_excludes_collision_and_big_indexes(tmp_path, monkeypatch):
    """Only navmesh_geom_cache/*.pkl ships.

    collision_cache.bin is keyed-by-name Bethesda collision geometry and must
    never be redistributed; navmesh_index.pkl / audit_index3.pkl are ~2.1 GB
    each.  A glob over export/**/*.pkl would sweep in the latter, so the
    archiver names the cache directory explicitly.
    """
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    exp = tmp_path / 'export' / 'Test.esm'
    (exp / '_vanilla' / 'navmesh_geom_cache').mkdir(parents=True)
    (exp / 'navmesh_geom_cache').mkdir()
    (exp / 'navmesh_geom_cache' / '00000009_00000009.pkl').write_bytes(b'LOCAL-ONLY')
    (exp / 'collision_cache.bin').write_bytes(b'SECRET-COLLISION')
    (exp / 'navmesh_index.pkl').write_bytes(b'huge')
    for i in range(3):
        with open(exp / '_vanilla' / 'navmesh_geom_cache' / ('%08X_%08X.pkl' % (i, i)), 'wb') as fh:
            pickle.dump({'hash': 'h%d' % i,
                         'verts': np.zeros((3, 3), np.float32),
                         'tris': np.zeros((1, 3), np.int32),
                         'ledges': []}, fh)

    monkeypatch.setattr(nc, 'build_vanilla', lambda p: True)
    monkeypatch.setattr(nc, 'source_tag', lambda p: 'tag123')
    monkeypatch.setattr(nc, 'collision_hash', lambda *a: 'col456')
    zpath = nc.archive('Test.esm', str(tmp_path / 'out'), '0.56', quiet=True)
    assert zpath is not None

    with zipfile.ZipFile(zpath) as zf:
        names = zf.namelist()
        assert sorted(n for n in names if n.endswith('.pkl')) == [
            '00000000_00000000.pkl', '00000001_00000001.pkl',
            '00000002_00000002.pkl']
        assert not any('collision' in n for n in names)
        assert 'navmesh_index.pkl' not in names
        assert '00000009_00000009.pkl' not in names
        blob = b''.join(zf.read(n) for n in names)
        assert b'SECRET-COLLISION' not in blob
        manifest = json.loads(zf.read(nc.MANIFEST_NAME))

    assert manifest['source_tag'] == 'tag123'
    assert manifest['starting_tag'] == '0.56'
    assert manifest['entries'] == 3


def test_archive_refuses_corrupt_cache(tmp_path, monkeypatch):
    """A truncated entry must block the publish, not ship silently."""
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    cdir = tmp_path / 'export' / 'Test.esm' / '_vanilla' / 'navmesh_geom_cache'
    cdir.mkdir(parents=True)
    (cdir / 'bad.pkl').write_bytes(b'not a pickle')
    monkeypatch.setattr(nc, 'build_vanilla', lambda p: True)
    monkeypatch.setattr(nc, 'source_tag', lambda p: 'tag')
    monkeypatch.setattr(nc, 'collision_hash', lambda *a: 'col')
    assert nc.archive('Test.esm', str(tmp_path / 'out'), '0.56', quiet=True) is None


def test_archive_refuses_when_the_vanilla_build_fails(tmp_path, monkeypatch):
    """No zip without a fresh vanilla cache: the local one holds this machine's loose-mesh builds.

    See: docs/commentary/tes5_import_navmesh.md#published-cache-is-vanilla
    """
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    monkeypatch.setattr(nc, 'build_vanilla', lambda p: False)
    assert nc.archive('Test.esm', str(tmp_path / 'out'), '0.56', quiet=True) is None


def test_install_refuses_mismatched_manifest(tmp_path, monkeypatch):
    """A cache from different navmesh code must not install without --force."""
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    (tmp_path / 'export' / 'Test.esm').mkdir(parents=True)
    zpath = tmp_path / 'c.zip'
    with zipfile.ZipFile(zpath, 'w') as zf:
        zf.writestr(nc.MANIFEST_NAME, json.dumps(
            {'plugin': 'Test.esm', 'starting_tag': '0.56',
             'source_tag': 'OLD', 'collision_hash': 'OLD'}))
    monkeypatch.setattr(nc, 'source_tag', lambda p: 'NEW')
    monkeypatch.setattr(nc, 'collision_hash', lambda p: 'NEW')
    # INSTALL_MISMATCH, not a bare failure: auto_install() reports the CAUSE to
    # the user, and "built by different navmesh code" and "that file is not a
    # usable zip" send them to completely different fixes.
    assert nc.install('Test.esm', None, str(zpath)) == nc.INSTALL_MISMATCH
    assert nc.install('Test.esm', None, str(zpath), force=True) == nc.INSTALL_OK


def test_install_certifies_only_a_matching_cache(tmp_path, monkeypatch):
    """CACHE_TAG is written on a clean install and withheld under --force.

    A downloaded cache that matches must be certified, or the next verify calls
    a perfectly good download stale.  A --force install of a KNOWN-mismatched
    archive must not be certified, or the stamp would vouch for a cache the
    user was just warned about.
    """
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    (tmp_path / 'export' / 'Test.esm').mkdir(parents=True)
    zpath = tmp_path / 'c.zip'
    with zipfile.ZipFile(zpath, 'w') as zf:
        zf.writestr(nc.MANIFEST_NAME, json.dumps(
            {'plugin': 'Test.esm', 'starting_tag': '0.56',
             'source_tag': 'MATCHING', 'collision_hash': 'C'}))
        zf.writestr('CACHE_TAG', 'MATCHING')
        zf.writestr('a.pkl', b'x')
    stamp = tmp_path / 'export' / 'Test.esm' / 'navmesh_geom_cache' / 'CACHE_TAG'

    monkeypatch.setattr(nc, 'source_tag', lambda p: 'MATCHING')
    monkeypatch.setattr(nc, 'collision_hash', lambda p: 'C')
    assert nc.install('Test.esm', None, str(zpath)) == 0
    assert stamp.read_text() == 'MATCHING'

    # Now the local tree moves on: the same archive is stale, and --force must
    # clear the inherited stamp rather than leave it vouching for the cache.
    monkeypatch.setattr(nc, 'source_tag', lambda p: 'MOVED_ON')
    assert nc.install('Test.esm', None, str(zpath), force=True) == 0
    assert not stamp.exists()


def test_install_rejects_path_traversal(tmp_path, monkeypatch):
    """A crafted archive must not write outside the cache directory."""
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    (tmp_path / 'export' / 'Test.esm').mkdir(parents=True)
    zpath = tmp_path / 'evil.zip'
    with zipfile.ZipFile(zpath, 'w') as zf:
        zf.writestr(nc.MANIFEST_NAME, json.dumps(
            {'plugin': 'Test.esm', 'starting_tag': '0.56',
             'source_tag': 'T', 'collision_hash': 'C'}))
        zf.writestr('../../../evil.pkl', b'x')
    monkeypatch.setattr(nc, 'source_tag', lambda p: 'T')
    monkeypatch.setattr(nc, 'collision_hash', lambda p: 'C')
    assert nc.install('Test.esm', None, str(zpath)) == 1
    assert not (tmp_path.parent / 'evil.pkl').exists()


def test_install_requires_manifest(tmp_path, monkeypatch):
    """An archive with no manifest is unidentified and must be refused."""
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    (tmp_path / 'export' / 'Test.esm').mkdir(parents=True)
    zpath = tmp_path / 'nomanifest.zip'
    with zipfile.ZipFile(zpath, 'w') as zf:
        zf.writestr('a.pkl', b'x')
    assert nc.install('Test.esm', None, str(zpath)) == 1


def test_cache_release_never_shadows_the_code_tag():
    """A cache release must not be mistakable for the converter download.

    The repo ships code as annotated TAGS (tag-on-push.yml), and GitHub renders
    a real Release above a plain tag on /releases.  A release named '0.56'
    would therefore sit at the top looking like THE 0.56 download while holding
    only a build cache.
    """
    assert nc.cache_release_tag('0.56') == 'navmesh-cache-0.56+'
    assert nc.cache_release_tag('0.56') != '0.56'

    notes = nc.cache_release_notes('0.56')
    # Must say what it is not, and point at the tag list.
    assert 'not the converter' in notes.lower()
    assert '/tags' in notes
    assert '0.56' in notes
    # Release notes go through gh's argv; non-ASCII has bitten this repo
    # before (6b443f0), so keep the body plain.
    assert all(ord(c) < 128 for c in notes)


def test_latest_cache_release_sorts_numerically(monkeypatch):
    """Sort by version, not as strings, and ignore non-cache releases.

    '0.586' must beat '0.100' (string order puts '0.100' first), and the two
    schemes must interleave correctly: 0.58 IS 0.580, so 0.586 outranks it by
    six thousandths rather than being read as 58 vs 586.
    """
    class _R:
        returncode = 0
        stdout = '\n'.join(('navmesh-cache-0.100+', 'navmesh-cache-0.586+',
                            'navmesh-cache-0.58-0.585',
                            '0.55', 'some-other-release'))

    monkeypatch.setattr(nc.subprocess, 'run', lambda *a, **k: _R())
    assert nc.latest_cache_release() == 'navmesh-cache-0.586+'


def test_version_key_scales_by_minor_width():
    """The minor field's WIDTH sets its scale -- 0.58 means 0.580.

    The range check ("does this cache cover my version?") compares these keys
    directly, so an unscaled '0.57' start would appear to cover 0.100-0.569.
    """
    assert nc._version_key('0.58') == nc._version_key('0.580')
    assert nc._version_key('0.57') < nc._version_key('0.581')
    assert nc._version_key('0.586') > nc._version_key('0.58')
    # String order lies here; numeric order must not.
    assert nc._version_key('0.100') > nc._version_key('0.099')
    assert nc._version_key('not-a-version') is None


def test_version_key_never_hides_a_wider_minor_field():
    """A wider minor field must still yield a key, never None.

    None makes resolve_cache_release(), latest_cache_release() and
    auto_install()'s range check all skip that release SILENTLY, which is
    indistinguishable from "no cache exists" -- the exact failure mode this
    whole change set out to remove.  Scaling is by field WIDTH, so a 4-digit
    tag stays comparable with every 2- and 3-digit one.
    """
    assert nc._version_key('1.0000') is not None
    assert nc._version_key('0.1234') is not None
    assert nc._version_key('1.0') == nc._version_key('1.000')
    assert nc._version_key('0.9') == nc._version_key('0.900')


def test_local_version_key_is_none_for_a_dev_build(monkeypatch):
    """'0.0-dev' must read as UNKNOWN, never as the number 0.0.

    version.DEV_VERSION is the literal '0.0-dev'.  Stripping the suffix leaves
    '0.0', which parses to a perfectly valid (0, 0) -- and (0, 0) sorts BELOW
    every published range start, so the range check rejected every release with
    "no published cache covers this build".  That silently disabled the
    download for dev checkouts and untagged source drops: precisely the
    population range matching was added to serve.  None is permissive; zero is
    excluded from everything.
    """
    import version as _v
    monkeypatch.setattr(_v, 'current_version', lambda: _v.DEV_VERSION)
    assert nc._local_version_key() is None
    # A real tag, and a checkout past one, must still resolve.
    monkeypatch.setattr(_v, 'current_version', lambda: '0.586')
    assert nc._local_version_key() == nc._version_key('0.586')
    monkeypatch.setattr(_v, 'current_version', lambda: '0.586+geefacb3')
    assert nc._local_version_key() == nc._version_key('0.586')
    monkeypatch.setattr(_v, 'current_version', lambda: '0.586-3-gabc123')
    assert nc._local_version_key() == nc._version_key('0.586')


def test_auto_install_downloads_on_a_dev_build(tmp_path, monkeypatch):
    """An unplaceable build must still GET a cache, not be refused one.

    End-to-end guard for the bug above: with a real (unmocked)
    _local_version_key on a dev tree, auto_install must still reach a release.
    """
    import version as _v
    monkeypatch.setattr(_v, 'current_version', lambda: _v.DEV_VERSION)
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    monkeypatch.setattr(nc, 'cache_matches_tag', lambda *a, **k: False)
    monkeypatch.setattr(nc, 'source_tag', lambda _p: 'MY_TAG')
    monkeypatch.setattr(nc, '_api_releases', lambda: [{
        'tag_name': 'navmesh-cache-0.586+',
        'body': '<!-- navmesh-source-tag: OTHER -->',
        'assets': [{'name': nc.asset_name('Test.esm'), 'size': 1 << 20,
                    'browser_download_url': 'https://example/x.zip'}]}])
    seen = {}
    monkeypatch.setattr(nc, '_download',
                        lambda url, dest, **k: seen.update(url=url) or True)
    monkeypatch.setattr(nc, 'install', lambda *a, **k: 0)
    assert nc.auto_install('Test.esm', quiet=True) is True
    assert seen['url'] == 'https://example/x.zip'


def test_find_dropin_reaches_the_documented_three_levels(tmp_path, monkeypatch):
    """The docstring and navmesh_cache/README.md both promise three levels.

    `depth >= 3` pruned BEFORE scanning level 3's files, so the real reach was
    two -- a silent contradiction of the documented contract.
    """
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    deep = tmp_path / nc.DROPIN_DIRNAME / 'a' / 'b' / 'c'
    deep.mkdir(parents=True)
    (deep / nc.asset_name('Test.esm')).write_bytes(b'zip')
    assert nc._find_dropin('Test.esm') == str(deep / nc.asset_name('Test.esm'))


def test_latest_cache_release_none_when_absent(monkeypatch):
    class _R:
        returncode = 0
        stdout = '0.55\n0.54\n'

    monkeypatch.setattr(nc.subprocess, 'run', lambda *a, **k: _R())
    assert nc.latest_cache_release() is None


def test_release_name_states_the_version_range():
    """The name must say which versions the cache covers.

    Open-ended at publish time (the upper bound is not knowable yet -- nobody
    knows whether 0.56's cache survives to 0.57 or 0.72), closed later by
    close_cache_release when a navmesh change actually invalidates it.
    """
    assert nc.cache_release_tag('0.56') == 'navmesh-cache-0.56+'
    assert nc.cache_release_tag('0.56', '0.72') == 'navmesh-cache-0.56-0.72'
    assert nc.parse_cache_release_tag('navmesh-cache-0.56+') == ('0.56', None)
    assert nc.parse_cache_release_tag(
        'navmesh-cache-0.56-0.72') == ('0.56', '0.72')
    assert nc.parse_cache_release_tag('0.55') is None


def test_previous_tag_matches_tag_on_push_numbering():
    """A closed range ends on the last version the cache was VALID for."""
    # Legacy 2-digit tags keep stepping by a hundredth: those names are the
    # ones actually published, and '0.569' would 404.
    assert nc.previous_tag('0.73') == '0.72'
    assert nc.previous_tag('1.00') == '0.99'   # MAJOR.MM rollover
    assert nc.previous_tag('0.57') == '0.56'
    # 3-digit tags step by a thousandth.
    assert nc.previous_tag('0.582') == '0.581'
    assert nc.previous_tag('0.599') == '0.598'
    # Past the switchover every thousandth is a real published tag, so the
    # v1 rollover steps to 0.999 -- NOT to the 2-digit '0.99'.
    assert nc.previous_tag('1.000') == '0.999'
    assert nc.previous_tag('1.001') == '1.000'
    # The boundary steps back into the old scheme's spelling, since 0.581 was
    # the first 3-digit tag and 0.58 the last 2-digit one.
    assert nc.previous_tag('0.581') == '0.58'
    # A trailing-zero 3-digit tag is the same version as its 2-digit spelling.
    assert nc.previous_tag('0.580') == '0.57'


def _mock_releases(monkeypatch, listing):
    seen = []

    class _R:
        returncode = 0
        stdout = listing

    def _run(args, **kw):
        seen.append(args)
        return _R()

    monkeypatch.setattr(nc.subprocess, 'run', _run)
    return seen


def test_resolve_cache_release_matches_the_range_not_the_name(monkeypatch):
    """`--tag 0.60` must find the release COVERING 0.60.

    Constructing 'navmesh-cache-0.60+' would 404: the cache serving 0.60 is
    published as '0.56+' and later renamed '0.56-0.72'.
    """
    _mock_releases(monkeypatch,
                   'navmesh-cache-0.56-0.72\nnavmesh-cache-0.73+\n0.75\n')
    assert nc.resolve_cache_release('0.56') == 'navmesh-cache-0.56-0.72'
    assert nc.resolve_cache_release('0.60') == 'navmesh-cache-0.56-0.72'
    assert nc.resolve_cache_release('0.72') == 'navmesh-cache-0.56-0.72'
    assert nc.resolve_cache_release('0.73') == 'navmesh-cache-0.73+'
    assert nc.resolve_cache_release('0.90') == 'navmesh-cache-0.73+'
    # Older than every published cache -> nothing covers it.
    assert nc.resolve_cache_release('0.50') is None


def test_close_cache_release_renames_open_range(monkeypatch):
    seen = _mock_releases(monkeypatch, 'navmesh-cache-0.56+\n0.55\n')
    assert nc.close_cache_release('0.73') == 'navmesh-cache-0.56-0.72'
    edit = [c for c in seen if 'edit' in c]
    assert edit and 'navmesh-cache-0.56-0.72' in edit[0]


def test_close_cache_release_leaves_closed_ranges_alone(monkeypatch):
    """An already-closed range must never be renamed again."""
    _mock_releases(monkeypatch, 'navmesh-cache-0.56-0.72\n')
    assert nc.close_cache_release('0.73') is None


def test_close_cache_release_ignores_same_or_older(monkeypatch):
    """Republishing the same version must not close its own range."""
    _mock_releases(monkeypatch, 'navmesh-cache-0.56+\n')
    assert nc.close_cache_release('0.56') is None
    assert nc.close_cache_release('0.50') is None


def test_close_cache_release_never_emits_an_empty_range(monkeypatch):
    """The upper bound must never fall below the start.

    previous_tag() steps in the SPELLING's scheme while the range check
    compares thousandths-scaled keys, so closing '0.581+' against a 2-digit
    successor stepped in hundredths to '0.58' = (0, 580) -- one unit UNDER the
    start's (0, 581).  'navmesh-cache-0.581-0.58' then matched nothing at all,
    silently retiring a good cache for every version including its own.
    """
    seen = _mock_releases(monkeypatch, 'navmesh-cache-0.581+\n')
    closed = nc.close_cache_release('0.59')
    assert closed == 'navmesh-cache-0.581-0.581'

    lo, hi = nc.parse_cache_release_tag(closed)
    assert nc._version_key(hi) >= nc._version_key(lo)
    # The start version is still covered by the range that begins at it.
    assert seen and any('edit' in c for c in seen)


def test_version_key_agrees_with_the_program_wide_comparator():
    """navmesh_cache._version_key and version.version_key are ONE scale.

    _local_version_key() feeds version.py's key into a range check built from
    _version_key()'s keys, so any disagreement compares two different scales.
    They had already drifted: version.py scaled only a 2-digit minor, ranking
    the legacy tag '0.9' as nine THOUSANDTHS -- below '0.10'.
    """
    import version as _v
    for tag in ('0.9', '0.10', '0.56', '0.58', '0.580', '0.581', '0.586',
                '0.59', '0.73', '1.000', '0.100', '0.1234'):
        assert _v.version_key(tag) == nc._version_key(tag), tag
    # The ordering that motivates the scaling, in both directions.
    assert _v.version_key('0.9') > _v.version_key('0.10')
    assert _v.version_key('0.58') == _v.version_key('0.580')
    assert _v.version_key('0.59') > _v.version_key('0.581')


def test_have_gh_requires_auth_not_just_presence(monkeypatch):
    """An installed-but-logged-out gh must not count as usable.

    Otherwise publish builds every archive and then dies inside
    `gh release create` with an opaque error, having already spent the time.
    """
    monkeypatch.setattr(nc.shutil, 'which', lambda _n: None)
    assert nc.have_gh() is False

    monkeypatch.setattr(nc.shutil, 'which', lambda _n: 'C:/gh.exe')

    class _R:
        def __init__(self, rc):
            self.returncode = rc

    monkeypatch.setattr(nc.subprocess, 'run', lambda *a, **k: _R(1))
    assert nc.have_gh() is False, 'logged-out gh must not count as available'
    monkeypatch.setattr(nc.subprocess, 'run', lambda *a, **k: _R(0))
    assert nc.have_gh() is True


def test_auto_install_is_a_noop_when_already_current(tmp_path, monkeypatch):
    """A current cache must not be re-installed or re-downloaded every import."""
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    monkeypatch.setattr(nc, 'cache_matches_tag', lambda *a, **k: True)
    called = []
    monkeypatch.setattr(nc, 'install', lambda *a, **k: called.append(a) or 0)
    assert nc.auto_install('Test.esm', quiet=True) is False
    assert not called


def test_auto_install_prefers_dropin_over_download(tmp_path, monkeypatch):
    """An offline drop-in must win, so no network is needed at all."""
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    monkeypatch.setattr(nc, 'cache_matches_tag', lambda *a, **k: False)
    ddir = tmp_path / nc.DROPIN_DIRNAME
    ddir.mkdir()
    (ddir / nc.asset_name('Test.esm')).write_bytes(b'zip')

    seen = {}

    def _install(plugin, tag, zip_path, force=False):
        seen['zip'] = zip_path
        return 0

    monkeypatch.setattr(nc, 'install', _install)
    monkeypatch.setattr(nc, 'have_gh', lambda: True)
    monkeypatch.setattr(nc, 'latest_cache_release',
                        lambda: pytest.fail('must not download'))
    assert nc.auto_install('Test.esm', quiet=True) is True
    assert seen['zip'].endswith(nc.asset_name('Test.esm'))


def test_auto_install_tolerates_a_renamed_dropin(tmp_path, monkeypatch):
    """Browsers rename duplicates ('...(1).zip'); still find it."""
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    ddir = tmp_path / nc.DROPIN_DIRNAME
    ddir.mkdir()
    (ddir / 'navmesh-cache-Test (1).zip').write_bytes(b'zip')
    assert nc._find_dropin('Test.esm').endswith('(1).zip')


def test_auto_install_never_raises(tmp_path, monkeypatch):
    """It runs inside a conversion -- it must never break one."""
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))

    def _boom(*a, **k):
        raise RuntimeError('network on fire')

    monkeypatch.setattr(nc, 'cache_matches_tag', _boom)
    assert nc.auto_install('Test.esm', quiet=True) is False


def test_auto_install_respects_download_opt_out(tmp_path, monkeypatch):
    """allow_download=False must not touch the network (metered connections)."""
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    monkeypatch.setattr(nc, 'cache_matches_tag', lambda *a, **k: False)
    monkeypatch.setattr(nc, 'latest_cache_release',
                        lambda: pytest.fail('must not download'))
    assert nc.auto_install('Test.esm', quiet=True,
                           allow_download=False) is False


def test_api_repo_never_spawns_git(monkeypatch):
    """git is not a prerequisite, so the download path must never run it.

    A machine with no `git` on PATH raised WinError 2 at spawn time, which
    aborted auto_install() and disabled the download entirely.
    See: docs/commentary/tes5_import_navmesh.md#the-download-path-never-runs-git
    """
    def no_git(*a, **k):
        """Stand in for a machine with no git executable."""
        raise FileNotFoundError(2, 'The system cannot find the file specified')

    monkeypatch.setattr(nc.subprocess, 'run', no_git)
    assert nc.api_repo() == nc.CACHE_REPO
    assert '/' in nc.api_repo()


def test_install_accepts_a_collision_mismatch(tmp_path, monkeypatch):
    """Differing meshes must NOT block the install -- only differing CODE does.

    collision_content_hash folds in every mesh the user extracted, so it only
    matches someone with an identical game/DLC/mod/extraction state.  Refusing
    on it made the drop-in "not work if it is in the folder" for nearly
    everyone, even though invalidation is per mesh and the rest still hits.
    """
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    monkeypatch.setattr(nc, 'source_tag', lambda _p: 'TAG')
    monkeypatch.setattr(nc, 'collision_hash', lambda _p: 'MY_OWN_MESHES')

    zp = tmp_path / 'c.zip'
    with zipfile.ZipFile(zp, 'w') as zf:
        zf.writestr(nc.MANIFEST_NAME, json.dumps({
            'plugin': 'Test.esm', 'starting_tag': '0.586',
            'source_tag': 'TAG', 'collision_hash': 'PUBLISHERS_MESHES'}))
        zf.writestr('a.pkl', pickle.dumps({'hash': 'h', 'verts': [],
                                           'tris': [], 'ledges': []}))

    assert nc.install('Test.esm', None, str(zp)) == 0
    dest = nc.cache_dir('Test.esm')
    assert os.path.exists(os.path.join(dest, 'a.pkl'))
    # Built by this navmesh code, so it is still certified.
    with open(os.path.join(dest, 'CACHE_TAG')) as fh:
        assert fh.read().strip() == 'TAG'


def test_install_still_refuses_a_source_tag_mismatch(tmp_path, monkeypatch):
    """A cache from other navmesh code is dead weight -- keep refusing it."""
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    monkeypatch.setattr(nc, 'source_tag', lambda _p: 'TAG')
    monkeypatch.setattr(nc, 'collision_hash', lambda _p: None)

    zp = tmp_path / 'c.zip'
    with zipfile.ZipFile(zp, 'w') as zf:
        zf.writestr(nc.MANIFEST_NAME, json.dumps({
            'plugin': 'Test.esm', 'source_tag': 'OTHER_CODE'}))
        zf.writestr('a.pkl', b'x')

    assert nc.install('Test.esm', None, str(zp)) == nc.INSTALL_MISMATCH


def test_install_reports_a_bad_zip_without_raising(tmp_path, monkeypatch):
    """A truncated / 0-byte drop-in is a soft failure, never an exception.

    It used to raise BadZipFile straight out of install().  auto_install()
    swallowed that in its outer handler, so ONE unusable file -- a partial
    download, a `.part`, a 0-byte placeholder -- skipped every remaining
    drop-in candidate AND the HTTPS download that would have fixed it.
    """
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    monkeypatch.setattr(nc, 'source_tag', lambda _p: 'TAG')
    monkeypatch.setattr(nc, 'collision_hash', lambda _p: None)

    truncated = tmp_path / 'partial.zip'
    truncated.write_bytes(b'PK\x03\x04not-really-a-zip')
    assert nc.install('Test.esm', None, str(truncated)) == nc.INSTALL_FAILED

    empty = tmp_path / 'empty.zip'
    empty.write_bytes(b'')
    assert nc.install('Test.esm', None, str(empty)) == nc.INSTALL_FAILED


def test_auto_install_tries_every_dropin_candidate(tmp_path, monkeypatch):
    """A bad shallow zip must not shadow a good nested one.

    The depth-3 walk made this collision likely: an unusable file the user
    dropped at the top level sorts FIRST, and returning only that candidate
    made it fatal to the whole feature.
    """
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    monkeypatch.setattr(nc, 'source_tag', lambda _p: 'TAG')
    monkeypatch.setattr(nc, 'collision_hash', lambda _p: None)

    ddir = tmp_path / nc.DROPIN_DIRNAME
    ddir.mkdir()
    want = nc.asset_name('Test.esm')
    # Shallowest match is junk...
    (ddir / want).write_bytes(b'PK\x03\x04truncated')
    # ...and the real archive sits inside an extracted folder.
    sub = ddir / 'tes4skyrim-0.586'
    sub.mkdir()
    with zipfile.ZipFile(sub / want, 'w') as zf:
        zf.writestr(nc.MANIFEST_NAME, json.dumps({
            'plugin': 'Test.esm', 'source_tag': 'TAG',
            'starting_tag': '0.586'}))
        zf.writestr('cell.pkl', b'payload')

    assert len(nc.find_dropins('Test.esm')) == 2
    # Reaches the good one instead of dying on the junk one, and never falls
    # through to the network.
    monkeypatch.setattr(nc, '_api_releases', lambda: [])
    assert nc.auto_install('Test.esm', quiet=True) is True
    assert (nc.cache_dir('Test.esm') and
            os.path.exists(os.path.join(nc.cache_dir('Test.esm'), 'cell.pkl')))


def test_find_dropin_looks_inside_extracted_folders(tmp_path, monkeypatch):
    """Extracting a download leaves the zip one folder down -- still find it."""
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    nested = tmp_path / nc.DROPIN_DIRNAME / 'tes4skyrim-0.586'
    nested.mkdir(parents=True)
    (nested / nc.asset_name('Test.esm')).write_bytes(b'zip')
    got = nc._find_dropin('Test.esm')
    assert got and got.endswith(nc.asset_name('Test.esm'))


def test_find_dropin_prefers_the_shallowest_match(tmp_path, monkeypatch):
    """A file placed directly beats one left inside an extracted folder."""
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    ddir = tmp_path / nc.DROPIN_DIRNAME
    (ddir / 'sub').mkdir(parents=True)
    (ddir / 'sub' / nc.asset_name('Test.esm')).write_bytes(b'deep')
    (ddir / nc.asset_name('Test.esm')).write_bytes(b'shallow')
    assert nc._find_dropin('Test.esm') == str(ddir / nc.asset_name('Test.esm'))


def test_auto_install_downloads_a_cache_covering_a_later_version(
        tmp_path, monkeypatch, capsys):
    """'0.586+' must serve 0.590 -- "that version and above".

    The old rule demanded an exact source-tag match, which is strictly narrower
    than the range the release advertises: any build past the tag (every dev
    checkout) was told no cache existed.
    """
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    monkeypatch.setattr(nc, 'cache_matches_tag', lambda *a, **k: False)
    monkeypatch.setattr(nc, 'source_tag', lambda _p: 'MY_TAG')
    monkeypatch.setattr(nc, '_local_version_key', lambda: (0, 590))
    monkeypatch.setattr(nc, '_api_releases', lambda: [{
        'tag_name': 'navmesh-cache-0.586+',
        'body': '<!-- navmesh-source-tag: OTHER -->',
        'assets': [{'name': nc.asset_name('Test.esm'),
                    'size': 1 << 20,
                    'browser_download_url': 'https://example/x.zip'}]}])

    seen = {}
    monkeypatch.setattr(nc, '_download',
                        lambda url, dest, **k: seen.update(url=url) or True)
    monkeypatch.setattr(nc, 'install', lambda *a, **k: 0)

    assert nc.auto_install('Test.esm', quiet=False) is True
    assert seen['url'] == 'https://example/x.zip'
    # And it must be VISIBLE, not silent.
    assert 'downloading' in capsys.readouterr().out.lower()


def test_auto_install_skips_a_cache_below_its_range(tmp_path, monkeypatch):
    """A closed range must not serve a version above its upper bound."""
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    monkeypatch.setattr(nc, 'cache_matches_tag', lambda *a, **k: False)
    monkeypatch.setattr(nc, 'source_tag', lambda _p: 'MY_TAG')
    monkeypatch.setattr(nc, '_local_version_key', lambda: (0, 900))
    monkeypatch.setattr(nc, '_api_releases', lambda: [{
        'tag_name': 'navmesh-cache-0.57-0.585',
        'body': '',
        'assets': [{'name': nc.asset_name('Test.esm'), 'size': 1,
                    'browser_download_url': 'https://example/x.zip'}]}])
    monkeypatch.setattr(nc, '_download',
                        lambda *a, **k: pytest.fail('must not download'))
    assert nc.auto_install('Test.esm', quiet=True) is False


def test_no_download_env_var_is_shared_not_duplicated():
    """The GUI checkbox and convert.py must read the SAME variable name.

    Both used to spell 'TESCONV_NO_CACHE_DOWNLOAD' as a literal; a typo in
    either would silently disable the opt-out (the checkbox would appear to do
    nothing). Exporting one constant makes that impossible.
    """
    assert nc.NO_DOWNLOAD_ENV_VAR == 'TESCONV_NO_CACHE_DOWNLOAD'
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for name in ('core/gui/runner.py',):
        with open(os.path.join(root, name), encoding='utf-8') as fh:
            src = fh.read()
        assert 'NO_DOWNLOAD_ENV_VAR' in src, name
        # The bare literal must not reappear in CODE (comments may name it for
        # the reader -- it is the documented user-facing switch).
        code = [ln for ln in src.splitlines()
                if nc.NO_DOWNLOAD_ENV_VAR in ln
                and not ln.lstrip().startswith('#')]
        assert not code, (
            '%s hardcodes the env var in code; import NO_DOWNLOAD_ENV_VAR: %s'
            % (name, code))


def test_download_allowed_honors_saved_setting_and_env(monkeypatch):
    """A CLI run must obey the saved GUI setting, not only the env var."""
    monkeypatch.delenv(nc.NO_DOWNLOAD_ENV_VAR, raising=False)
    assert release_assets.download_allowed({}) is True
    assert release_assets.download_allowed({nc.DOWNLOAD_CONFIG_KEY: True}) is True
    assert release_assets.download_allowed({nc.DOWNLOAD_CONFIG_KEY: False}) is False
    monkeypatch.setenv(nc.NO_DOWNLOAD_ENV_VAR, '1')
    assert release_assets.download_allowed({nc.DOWNLOAD_CONFIG_KEY: True}) is False


def test_auto_install_explains_the_download_opt_out(
        tmp_path, monkeypatch, capsys):
    """Opting out must still say why nothing happened, and how to go offline."""
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    monkeypatch.setattr(nc, 'cache_matches_tag', lambda *a, **k: False)
    monkeypatch.setattr(nc, 'source_tag', lambda _p: 'TAG')
    monkeypatch.setattr(nc, '_api_releases',
                        lambda: pytest.fail('must not touch the network'))
    assert nc.auto_install('Test.esm', quiet=False,
                           allow_download=False) is False
    out = capsys.readouterr().out
    assert 'TESCONV_NO_CACHE_DOWNLOAD' in out
    assert nc.DROPIN_DIRNAME in out


def test_auto_install_announces_an_already_current_cache(
        tmp_path, monkeypatch, capsys):
    """Silence reads as "it does not work" -- say the cache is in place."""
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    monkeypatch.setattr(nc, 'cache_matches_tag', lambda *a, **k: True)
    assert nc.auto_install('Test.esm', quiet=False) is False
    assert 'up to date' in capsys.readouterr().out.lower()


def _fake_export(tmp_path, *plugins):
    for name in plugins:
        (tmp_path / 'export' / name / nc.CACHE_DIRNAME).mkdir(parents=True)


def test_discover_plugins_publishes_only_the_hosted_three(tmp_path, monkeypatch):
    """A local DLC / landmass cache must never reach the gate or a release.

    Before this filter, discover_plugins() returned every export/*/ with a
    cache dir, so a plugin run once for testing left a 0-entry cache that
    failed verify() and hard-blocked every push to master.
    """
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    _fake_export(tmp_path, 'Oblivion.esm', 'Nehrim.esm', 'Morrowind_ob.esm',
                 'DLCShiveringIsles.esp', 'ElsweyrAnequina.esp', 'Tamriel.esp')

    assert nc.discover_plugins() == ['Morrowind_ob.esm', 'Nehrim.esm',
                                     'Oblivion.esm']
    # The unfiltered view still sees everything -- `verify` reports local state.
    assert 'Tamriel.esp' in nc.discover_plugins(all_plugins=True)


def test_publishable_set_is_the_documented_three():
    assert set(nc.PUBLISHABLE_PLUGINS) == {
        'Oblivion.esm', 'Nehrim.esm', 'Morrowind_ob.esm'}


def test_is_publishable_ignores_case():
    """export/ folder names come from whatever the user typed after -f."""
    assert nc.is_publishable('nehrim.esm')
    assert nc.is_publishable('OBLIVION.ESM')
    assert not nc.is_publishable('Nehrim.esp')


def test_asset_name_is_stable():
    assert nc.asset_name('Oblivion.esm') == 'navmesh-cache-Oblivion.zip'
    assert nc.asset_name('Morrowind_ob.esm') == 'navmesh-cache-Morrowind_ob.zip'
    # Spaces would break `gh release download --pattern`.
    assert ' ' not in nc.asset_name('Morrowind_ob - Chargen and Transport Mod.esp')


def _job(stratum, i=0):
    """A job dict carrying only what _stratum and mark_jobs look at."""
    base = {'key': (i, i), 'land_rec': None, 'refr_recs': []}
    if stratum == 'exterior':
        base['land_rec'] = {'VHGT': 'x'}
    elif stratum == 'door':
        base['extra_door_refrs'] = [{'NAME': '1'}]
    elif stratum == 'crowded':
        base['refr_recs'] = [{}] * 150
    return base


def test_mark_jobs_never_exceeds_the_budget():
    """The sample is a CEILING: a per-worker budget would multiply by workers."""
    jobs = [_job('exterior', i) for i in range(500)]
    jobs += [_job('interior', 500 + i) for i in range(50)]
    assert navm_verify.mark_jobs(jobs, 40) == 40
    assert sum(1 for j in jobs if j.get('verify')) == 40


def test_mark_jobs_spreads_across_strata():
    """A behaviour change may touch only one kind of cell, so sample all kinds."""
    jobs = []
    for n, stratum in enumerate(('interior', 'exterior', 'door', 'crowded')):
        jobs += [_job(stratum, n * 1000 + i) for i in range(200)]
    navm_verify.mark_jobs(jobs, 40)
    got = {navm_verify._stratum(j) for j in jobs if j.get('verify')}
    assert got == {'interior', 'exterior', 'door', 'crowded'}


def test_mark_jobs_zero_budget_marks_nothing():
    """A zero budget disables verification without touching the jobs."""
    jobs = [_job('interior', i) for i in range(10)]
    assert navm_verify.mark_jobs(jobs, 0) == 0
    assert not any(j.get('verify') for j in jobs)


def test_verify_budget_env_var(monkeypatch):
    """The env var overrides the default; junk falls back, explicit wins."""
    monkeypatch.setenv(navm_verify.VERIFY_ENV_VAR, '7')
    assert navm_verify.verify_budget() == 7
    monkeypatch.setenv(navm_verify.VERIFY_ENV_VAR, '0')
    assert navm_verify.verify_budget() == 0
    monkeypatch.setenv(navm_verify.VERIFY_ENV_VAR, 'nonsense')
    assert navm_verify.verify_budget() == navm_verify.VERIFY_DEFAULT
    assert navm_verify.verify_budget(3) == 3


def test_geom_equal_is_exact_on_float32():
    """Fresh builds are f64; the cache is f32.  Compare AFTER demotion."""
    verts = [(1.0, 2.0, 3.0), (4.5, 5.5, 6.5)]
    tris = [(0, 1, 0)]
    assert geom_equal((verts, tris, []), (list(verts), list(tris), []))
    moved = [(1.5, 2.0, 3.0), (4.5, 5.5, 6.5)]
    assert not geom_equal((verts, tris, []), (moved, tris, []))


def test_geom_equal_ignores_ledge_order():
    """Ledges are a set of links; their order carries no meaning."""
    a = ([(0.0, 0.0, 0.0)], [(0, 0, 0)], [(1, 2), (3, 4)])
    b = ([(0.0, 0.0, 0.0)], [(0, 0, 0)], [(3, 4), (1, 2)])
    assert geom_equal(a, b)


def test_geom_quantize_matches_what_the_cache_stores():
    """The demotion must agree with geom_cache_store's float32 array."""
    verts = [(1.0000001, 2.0, 3.0)]
    stored = np.asarray(verts, dtype=np.float32).tolist()
    assert geom_quantize(verts) == [tuple(v) for v in stored]


def test_uncertify_removes_only_the_stamp(tmp_path):
    """A failed run must not delete entries other cells are still reading."""
    cdir = tmp_path / 'navmesh_geom_cache'
    cdir.mkdir()
    (cdir / 'CACHE_TAG').write_text('deadbeef')
    (cdir / '00000001_00000002.pkl').write_bytes(b'payload')
    assert navm_verify.uncertify((str(cdir), 'deadbeef')) is True
    assert not (cdir / 'CACHE_TAG').exists()
    assert (cdir / '00000001_00000002.pkl').exists()


def _failing_convert(monkeypatch, cdir, outcomes):
    """Patch the worker's build to replay `outcomes`, recording if the entry existed."""
    from tes5_import.navmesh import worker as navm_worker
    seen = []

    def convert(_job, geom_cache):
        """Raise or return the next outcome; note whether the entry is on disk."""
        seen.append((geom_cache is not None,
                     (cdir / '00000001_00000002.pkl').exists()))
        got = outcomes.pop(0)
        if isinstance(got, Exception):
            raise got
        return got
    monkeypatch.setattr(navm_worker, '_convert', convert)
    monkeypatch.setattr(navm_worker, '_GEOM_CACHE', (str(cdir), 'tag'))
    return navm_worker, seen


def test_a_failed_cell_drops_its_entry_and_builds_once_more(tmp_path, monkeypatch):
    """An adopted entry that cannot be packed must not keep failing the cell.

    See: docs/commentary/tes5_import_navmesh.md#a-failed-cell-keeps-no-cache-entry
    """
    cdir = tmp_path / 'navmesh_geom_cache'
    cdir.mkdir()
    (cdir / '00000001_00000002.pkl').write_bytes(b'payload')
    worker, seen = _failing_convert(
        monkeypatch, cdir, [ValueError('bad cached geometry'), (b'NAVM', {})])
    key, (navm, meta) = worker.run_job({'key': (1, 2)})
    assert key == (1, 2) and navm == b'NAVM' and 'error' not in meta
    assert seen == [(True, True), (True, False)]


def test_a_cell_that_fails_twice_leaves_no_entry(tmp_path, monkeypatch):
    """A retry that fails too reports the error and deletes what it stored."""
    cdir = tmp_path / 'navmesh_geom_cache'
    cdir.mkdir()
    (cdir / '00000001_00000002.pkl').write_bytes(b'payload')
    boom = ValueError('overflow')
    worker, _seen = _failing_convert(monkeypatch, cdir, [boom, boom])
    _key, (navm, meta) = worker.run_job({'key': (1, 2)})
    assert navm is None and 'overflow' in meta['error']
    assert not (cdir / '00000001_00000002.pkl').exists()


def test_a_prover_never_retries_or_deletes(tmp_path, monkeypatch):
    """A prove job builds without the cache, so it has no entry to drop."""
    cdir = tmp_path / 'navmesh_geom_cache'
    cdir.mkdir()
    (cdir / '00000001_00000002.pkl').write_bytes(b'payload')
    worker, seen = _failing_convert(monkeypatch, cdir, [ValueError('x')])
    worker.run_job({'key': (1, 2), 'prove': True})
    assert seen == [(False, True)]
    assert (cdir / '00000001_00000002.pkl').exists()


def test_a_cell_keeps_every_build(tmp_path):
    """A cell built several times in one run hits each build on the next.

    See: docs/commentary/tes5_import_navmesh.md#one-file-every-build
    """
    from tes5_import.navmesh.geom_cache import geom_cache_load, geom_cache_store
    path = str(tmp_path / 'e.pkl')
    for n, key in enumerate('abc'):
        geom_cache_store(path, key, [(float(n), 0.0, 0.0)], [(0, 0, 0)], [(n, n, 1.0)], 'T')
    assert [geom_cache_load(path, k)[0][0][0] for k in 'abc'] == [0.0, 1.0, 2.0]
    assert pickle.load(open(path, 'rb'))['hash'] == 'c'
    geom_cache_store(path, 'a', [(5.0, 0.0, 0.0)], [(0, 0, 0)], (), 'T')
    assert geom_cache_load(path, 'a')[0][0][0] == 5.0
    assert geom_cache_load(path, 'c')[0][0][0] == 2.0


def test_a_new_tag_drops_the_old_builds(tmp_path):
    """Builds stored under an older cache tag are not carried into the new file."""
    from tes5_import.navmesh.geom_cache import geom_cache_load, geom_cache_store
    path = str(tmp_path / 'e.pkl')
    geom_cache_store(path, 'a', [(0.0, 0.0, 0.0)], [(0, 0, 0)], (), 'T0')
    geom_cache_store(path, 'b', [(1.0, 0.0, 0.0)], [(0, 0, 0)], (), 'T1')
    assert geom_cache_load(path, 'a') is None
    assert 'more' not in pickle.load(open(path, 'rb'))


def test_adopted_lookup_takes_every_older_build_of_the_same_inputs(tmp_path, monkeypatch):
    """In an adopted cache each lookup takes the build its inputs made under the file's old tag.

    A cell holds several builds (pathgrid, regrow, door rebuild); every one is found, re-stored
    under this run's hash with its open lattice (so a regrown cell can still be skipped), and the
    others stay, also after a new build was stored first. Inputs whose old hash the file lacks still miss.
    See: docs/commentary/tes5_import_navmesh.md#adopt-on-lookup
    """
    from tes5_import.navmesh import geom_cache
    monkeypatch.setattr(geom_cache, '_ADOPTED', {})
    monkeypatch.setattr(geom_cache, '_USED', {})
    monkeypatch.setattr(geom_cache, '_FROM', {})
    path = str(tmp_path / 'e.pkl')
    for n, inputs in enumerate(('base', 'regrow', 'door')):
        geom_cache.geom_cache_store(path, 'T0:' + inputs, [(float(n), 0.0, 0.0)], [(0, 0, 0)], (), 'T0',
                                    opened='lattice')
    cache = (str(tmp_path), 'T1')
    assert geom_cache.cached_build(path, cache, lambda tag: tag + ':base') is None
    geom_cache.adopt_cache(str(tmp_path), 'T1')
    geom_cache.geom_cache_store(path, 'T1:new', [(9.0, 0.0, 0.0)], [(0, 0, 0)], (), 'T1')
    for inputs, x in (('door', 2.0), ('base', 0.0), ('regrow', 1.0)):
        got = geom_cache.cached_build(path, cache, lambda tag, i=inputs: tag + ':' + i)
        assert got[0][0][0] == x and got[3] == 'lattice'
    assert geom_cache.cached_build(path, cache, lambda tag: tag + ':changed') is None
    held = geom_cache.builds(pickle.load(open(path, 'rb')))
    assert {'T1:base', 'T1:regrow', 'T1:door', 'T1:new'} <= set(held)
    assert geom_cache.geom_cache_load(path, 'T1:regrow')[3] == 'lattice'
    assert geom_cache._USED[path] == {'T1:base', 'T1:regrow', 'T1:door', 'T1:new'}


def test_prune_keeps_only_the_builds_the_run_used(tmp_path, monkeypatch):
    """A full run keeps every build it loaded or stored, and nothing else.

    See: docs/commentary/tes5_import_navmesh.md#one-file-every-build
    """
    from tes5_import.navmesh import geom_cache
    monkeypatch.setattr(geom_cache, '_USED', {})
    path = str(tmp_path / 'e.pkl')
    for key in 'abc':
        geom_cache.geom_cache_store(path, key, [(0.0, 0.0, 0.0)], [(0, 0, 0)], (), 'T')
    assert geom_cache.prune() == 0
    geom_cache.geom_cache_load(path, 'a')
    geom_cache.geom_cache_store(path, 'd', [(1.0, 0.0, 0.0)], [(0, 0, 0)], (), 'T')
    assert geom_cache.prune() == 2
    stored = pickle.load(open(path, 'rb'))
    assert (stored['hash'], list(stored['more'])) == ('d', ['a'])


def test_prune_skips_files_holding_only_used_builds(tmp_path, monkeypatch):
    """A cold run's freshly written files are never reopened by prune; a file with an unused build is."""
    from tes5_import.navmesh import geom_cache
    monkeypatch.setattr(geom_cache, '_USED', {})
    monkeypatch.setattr(geom_cache, '_HELD', {})
    opened = []
    real = geom_cache._pruned
    monkeypatch.setattr(geom_cache, '_pruned', lambda path, used: opened.append(path) or real(path, used))
    fresh, mixed = str(tmp_path / 'f.pkl'), str(tmp_path / 'm.pkl')
    geom_cache.geom_cache_store(mixed, 'old', [(0.0, 0.0, 0.0)], [(0, 0, 0)], (), 'T')
    geom_cache.prune()
    geom_cache.geom_cache_store(fresh, 'a', [(0.0, 0.0, 0.0)], [(0, 0, 0)], (), 'T')
    geom_cache.geom_cache_store(mixed, 'new', [(1.0, 0.0, 0.0)], [(0, 0, 0)], (), 'T')
    opened.clear()
    assert geom_cache.prune() == 1
    assert opened == [mixed]


def test_prune_promotes_the_used_build_when_the_newest_went_unused(tmp_path, monkeypatch):
    """A run that hits only an older build leaves that build alone at the top."""
    from tes5_import.navmesh import geom_cache
    monkeypatch.setattr(geom_cache, '_USED', {})
    path = str(tmp_path / 'e.pkl')
    geom_cache.geom_cache_store(path, 'a', [(0.0, 0.0, 0.0)], [(0, 0, 0)], (), 'T')
    geom_cache.geom_cache_store(path, 'b', [(1.0, 0.0, 0.0)], [(0, 0, 0)], (), 'T')
    geom_cache.prune()
    assert geom_cache.geom_cache_load(path, 'a')[0] == [(0.0, 0.0, 0.0)]
    assert geom_cache.prune() == 1
    stored = pickle.load(open(path, 'rb'))
    assert (stored['hash'], stored['tag'], 'more' in stored) == ('a', 'T', False)


def test_adoption_takes_an_older_build_whose_inputs_match(tmp_path, monkeypatch):
    """A cell whose newest build came from other inputs still adopts the build made from today's.

    See: docs/commentary/tes5_import_navmesh.md#adoption-samples-only-stale-entries
    """
    from tes5_import.navmesh import geom_cache
    monkeypatch.setattr(geom_cache, '_ADOPTED', {})
    monkeypatch.setattr(geom_cache, '_FROM', {})
    path = str(tmp_path / '00000001_00000001.pkl')
    geom_cache.geom_cache_store(path, 'T0|vanilla', [(2.0, 0.0, 0.0)], [(0, 0, 0)], (), 'T0')
    geom_cache.geom_cache_store(path, 'T0|loose', [(9.0, 0.0, 0.0)], [(0, 0, 0)], (), 'T0')
    geom_cache.adopt_cache(str(tmp_path), 'T1')
    got = geom_cache.cached_build(path, (str(tmp_path), 'T1'), lambda tag: tag + '|vanilla')
    assert got[0] == [(2.0, 0.0, 0.0)]
    stored = pickle.load(open(path, 'rb'))
    assert (stored['hash'], stored['tag']) == ('T1|vanilla', 'T1')


def test_adoption_misses_cells_whose_inputs_changed(tmp_path, monkeypatch):
    """Only a build made from today's inputs by older code is adopted.

    A cell whose meshes, references or pins changed since its entry was built
    misses and regenerates; a sample proves nothing about it.
    See: docs/commentary/tes5_import_navmesh.md#adopt-and-pins
    """
    from tes5_import.navmesh import geom_cache
    monkeypatch.setattr(geom_cache, '_ADOPTED', {})
    monkeypatch.setattr(geom_cache, '_FROM', {})
    geom_cache.adopt_cache(str(tmp_path), 'T1')
    stored = {1: 'a', 2: 'old meshes', 3: 'old pins'}
    today = {1: 'a', 2: 'loose meshes', 3: 'new pins'}
    hits = {}
    for n, was in stored.items():
        path = str(tmp_path / ('%08X_%08X.pkl' % (n, n)))
        geom_cache.geom_cache_store(path, 'T0|' + was, [(float(n), 0.0, 0.0)], [(0, 0, 0)], (), 'T0')
        hits[n] = geom_cache.cached_build(path, (str(tmp_path), 'T1'),
                                          lambda tag, i=today[n]: tag + '|' + i) is not None
    assert hits == {1: True, 2: False, 3: False}


def test_adoption_is_kept_in_the_cache_and_scoped_to_its_tag(tmp_path, monkeypatch):
    """ADOPTED_TAG survives the process (the offline tool, then a build) and serves only its own tag.

    See: docs/commentary/tes5_import_navmesh.md#adopt-on-lookup
    """
    from tes5_import.navmesh import geom_cache
    monkeypatch.setattr(geom_cache, '_FROM', {})
    path = str(tmp_path / 'e.pkl')
    geom_cache.geom_cache_store(path, 'T0|a', [(1.0, 0.0, 0.0)], [(0, 0, 0)], (), 'T0')
    monkeypatch.setattr(geom_cache, '_ADOPTED', {})
    geom_cache.adopt_cache(str(tmp_path), 'T1')
    monkeypatch.setattr(geom_cache, '_ADOPTED', {})
    assert geom_cache.cached_build(path, (str(tmp_path), 'T2'), lambda tag: tag + '|a') is None
    assert geom_cache.cached_build(path, (str(tmp_path), 'T1'), lambda tag: tag + '|a') is not None


def test_environment_records_what_the_tag_cannot_see():
    """GEOS can change geometry without moving the source tag."""
    env = adopt.environment()
    assert 'python' in env
    assert 'shapely' in env and 'geos' in env


_GEOM_A = ([(0.0, 0.0, 0.0)], [(0, 0, 0)], [])
_GEOM_B = ([(9.0, 0.0, 0.0)], [(0, 0, 0)], [])


_BUILD_A = {'verts': np.zeros((1, 3), dtype=np.float32), 'tris': np.zeros((1, 3), dtype=np.int32), 'ledges': []}


def _stale_entries(monkeypatch, current=()):
    """Stub every cell's entry as built from today's inputs by OLDER code, except the keys in `current`."""
    monkeypatch.setattr(navm_verify, '_stored',
                        lambda g, key: ({g[1]: _BUILD_A}, g[1]) if key in current else ({'old': _BUILD_A}, 'old'))
    monkeypatch.setattr(navm_verify, '_job_key', lambda _j, g: g[1])


def test_proving_never_samples_entries_the_current_code_built(monkeypatch):
    """A half-regenerated cache must be proven on its STALE half.

    A stopped run left Morrowind_ob with 2,508 cells rebuilt by the new code;
    the next import sampled only those, found 40/40 identical, and adopted the
    2,777 cells nothing had rebuilt.
    See: docs/commentary/tes5_import_navmesh.md#adoption-samples-only-stale-entries
    """
    jobs = [_job('interior', i) for i in range(6)]
    _stale_entries(monkeypatch, current={(i, i) for i in range(3)})
    seen = []

    def _rebuild(js):
        """Record which cells were proven; every one reproduces."""
        for j in js:
            seen.append(j['key'][0])
            yield j['key'], (b'', {'geometry': _GEOM_A})

    assert navm_verify.prove_cache(jobs, ('dir', 'tag'), 6, _rebuild) == (3, [])
    assert seen == [3, 4, 5]


def _prove_with_stub(monkeypatch, geoms, jobs):
    """Run prove_cache over stubbed cells; returns (checked, bad, rebuilt).

    `geoms` maps a job index to the FRESH geometry for that cell; the STORED
    geometry is always _GEOM_A, so any other value reads as a mismatch.
    """
    from tes5_import.navmesh import worker as navm_worker
    _stale_entries(monkeypatch)
    rebuilt = []

    def _run(job):
        """Record the rebuild and hand back this cell's stubbed geometry."""
        rebuilt.append(job['key'][0])
        return job['key'], (b'', {'geometry': geoms[job['key'][0]]})

    monkeypatch.setattr(navm_worker, 'run_job', _run)
    checked, bad = navm_verify.prove_cache(jobs, ('dir', 'tag'), len(jobs))
    return checked, bad, rebuilt


def test_proving_stops_at_the_first_mismatch(monkeypatch):
    """One differing cell already decides the verdict -- don't rebuild the rest.

    Every caller refuses on a non-empty `bad`, so cells after the first
    mismatch cost a full rebuild each to enrich a message nothing reads.
    """
    jobs = [_job('interior', i) for i in range(4)]
    geoms = {0: _GEOM_A, 1: _GEOM_B, 2: _GEOM_A, 3: _GEOM_A}
    checked, bad, rebuilt = _prove_with_stub(monkeypatch, geoms, jobs)
    assert rebuilt == [0, 1]
    assert checked == 2
    assert [k[0] for k in bad] == [1]


def test_proving_compares_every_cell_when_all_reproduce(monkeypatch):
    """No mismatch means no early exit -- the whole sample must be compared."""
    jobs = [_job('interior', i) for i in range(4)]
    geoms = {i: _GEOM_A for i in range(4)}
    checked, bad, rebuilt = _prove_with_stub(monkeypatch, geoms, jobs)
    assert rebuilt == [0, 1, 2, 3]
    assert checked == 4
    assert bad == []


def test_proving_compares_the_open_lattice(monkeypatch):
    """Adoption keeps each build's open lattice, so the proof must show the code still makes it.

    A stored lattice that the rebuild no longer reproduces refuses; a build stored without one is
    proven on its geometry alone.
    See: docs/commentary/tes5_import_navmesh.md#adopt-on-lookup
    """
    mask = (np.array([1, 0, 1], dtype=np.uint8), True)
    stored = {0: dict(_BUILD_A, open=mask), 1: dict(_BUILD_A, open=mask), 2: _BUILD_A}
    fresh = {0: mask, 1: (np.array([1, 1, 1], dtype=np.uint8), True), 2: mask}
    for n, ok in ((0, True), (1, False), (2, True)):
        monkeypatch.setattr(navm_verify, '_stored', lambda g, key, b=stored[n]: ({'old': b}, 'old'))
        monkeypatch.setattr(navm_verify, '_job_key', lambda _j, g: g[1])
        meta = {'geometry': _GEOM_A, 'flood_opens': {'first': fresh[n]}}
        checked, bad = navm_verify.prove_cache([_job('interior', n)], ('dir', 'tag'), 1,
                                               lambda js, m=meta: ((j['key'], (b'', m)) for j in js))
        assert (checked, not bad) == (1, ok)


def test_proving_uses_the_rebuild_callable_it_was_given(monkeypatch):
    """The pooled prover, not run_job in the parent, does the rebuilding."""
    from tes5_import.navmesh import worker as navm_worker

    def _boom(_job):
        """Serial rebuilds are the regression this test guards against."""
        raise AssertionError('rebuilt in the parent')

    monkeypatch.setattr(navm_worker, 'run_job', _boom)
    _stale_entries(monkeypatch)
    jobs = [_job('interior', i) for i in range(3)]
    checked, bad = navm_verify.prove_cache(
        jobs, ('dir', 'tag'), 3,
        lambda js: ((j['key'], (b'', {'geometry': _GEOM_A})) for j in js))
    assert (checked, bad) == (3, [])


def test_proving_reports_the_first_mismatch_in_submission_order(monkeypatch):
    """Out-of-order completion must not change WHICH cell is blamed.

    ex.map yields in submission order, so the verdict is a property of the job
    list rather than of whichever worker finished first.
    """
    _stale_entries(monkeypatch)
    jobs = [_job('interior', i) for i in range(4)]
    geoms = {0: _GEOM_A, 1: _GEOM_B, 2: _GEOM_B, 3: _GEOM_A}

    def _ordered(js):
        """Yield in submission order, as ex.map does."""
        return ((j['key'], (b'', {'geometry': geoms[j['key'][0]]}))
                for j in js)

    checked, bad = navm_verify.prove_cache(jobs, ('dir', 'tag'), 4, _ordered)
    assert [k[0] for k in bad] == [1]
    assert checked == 2


def test_import_proves_on_the_pool_not_in_the_parent(monkeypatch):
    """precompute_navmeshes must hand prepare() a pooled rebuild callable."""
    got = {}
    monkeypatch.setattr(navm_pool, 'precompute_fallout_navmeshes',
                        lambda *a, **k: None)
    monkeypatch.setattr(navm_pool, 'gather_navm_jobs',
                        lambda *a, **k: [_job('interior', 0)])
    monkeypatch.setattr(navm_pool, 'navmesh_geom_cache',
                        lambda *a: ('dir', 'tag'))
    monkeypatch.setattr(navm_pool, 'navm_worker_count', lambda n: 4)
    monkeypatch.setattr(navm_verify, 'init_context', lambda *a, **k: None)
    monkeypatch.setattr(navm_pool, '_pool', lambda *a: contextlib.nullcontext())
    monkeypatch.setattr(navm_pool, '_run_jobs', lambda *a: {})
    monkeypatch.setattr(navm_pool, 'get_formid_index_offset', lambda: 0)
    monkeypatch.setattr(navm_pool, 'get_injected_formids', lambda: {})
    monkeypatch.setattr(navm_pool, 'stamp_navmesh_cache_tag', lambda *a: None)
    monkeypatch.setattr(navm_verify, 'prepare',
                        lambda jobs, gc, rebuild=None: got.setdefault(
                            'rebuild', rebuild))

    navm_pool.precompute_navmeshes({}, _StubWriter(), {}, set())
    assert callable(got.get('rebuild'))


def test_adopt_skips_when_the_stamp_already_matches(tmp_path):
    """A cache this code built needs no adoption; prepare() must not rebuild."""
    cdir = tmp_path / 'navmesh_geom_cache'
    cdir.mkdir()
    (cdir / 'CACHE_TAG').write_text('tag123')
    (cdir / '00000001_00000002.pkl').write_bytes(b'x')
    assert navm_verify.adopt_if_unchanged([], (str(cdir), 'tag123')) is False


def test_adopt_declines_an_empty_cache(tmp_path):
    """Nothing to adopt when no entries exist -- the run must regenerate."""
    cdir = tmp_path / 'navmesh_geom_cache'
    cdir.mkdir()
    assert navm_verify.adopt_if_unchanged([], (str(cdir), 'newtag')) is False


def test_adopt_declines_when_verification_is_disabled(tmp_path, monkeypatch):
    """--navmesh-verify 0 opts out of adoption too, not just of re-checking."""
    cdir = tmp_path / 'navmesh_geom_cache'
    cdir.mkdir()
    (cdir / '00000001_00000002.pkl').write_bytes(b'x')
    monkeypatch.setenv(navm_verify.VERIFY_ENV_VAR, '0')
    assert navm_verify.adopt_if_unchanged([], (str(cdir), 'newtag')) is False


def test_prepare_is_a_noop_without_a_cache():
    """No geometry cache configured means nothing to prepare."""
    jobs = [_job('interior', 0)]
    navm_verify.prepare(jobs, None)
    assert not any(j.get('verify') for j in jobs)


def test_speedtree_models_key_to_the_converted_nif():
    """A TREE keys to <ns>/speedtrees/<EditorID>.nif, the NIF convert_TREE names.

    The speedtree stage writes one NIF per TREE record, so the shared `.spt`
    name (DementiaTree01L -> \\DTree01Leaves.spt) matches no cache entry and
    the tree carves nothing.
    See: docs/commentary/tes5_import_navmesh.md#speedtree-model-keys
    """
    tree = {'Signature': 'TREE', 'EditorID': 'DementiaTree01L',
            'Model.MODL': '\\DTree01Leaves.spt'}
    assert (navm_pool.base_model_key(tree)
            == 'tes4/speedtrees/dementiatree01l.nif')
    nameless = {'Signature': 'TREE', 'Model.MODL': 'Trees\\Mania\\ManiaTree01.spt'}
    assert (navm_pool.base_model_key(nameless)
            == 'tes4/speedtrees/maniatree01.nif')
    chair = {'Signature': 'FURN', 'Model.MODL': 'Furniture\\ChairNoble01.NIF'}
    assert navm_pool.base_model_key(chair) == 'tes4/furniture/chairnoble01.nif'


def test_a_ref_reaching_past_its_cell_is_indexed_in_the_neighbour():
    """A big static is gathered by every square its geometry covers.

    AnvilBoardwalkComplete01 is parented to the cell holding its ORIGIN and
    reaches 1,192 units into the next one, which saw none of it.
    See: docs/commentary/tes5_import_navmesh.md#refs-overhang-their-cell
    """
    cell = {'FormID': '0000AC27', 'ParentWRLD': '0000003C',
            'XCLC.X': '-48', 'XCLC.Y': '-9', 'RecordFlags': '0'}
    refr = {'FormID': '00014CFB', 'NAME': '00014CF5',
            'PosX': '-193042.25', 'PosY': '-33222.15'}
    index = navm_pool._overhang_index(
        [cell], {0xAC27: [refr]}, {0x14CF5: 1721.96})

    assert index[(0x3C, -47, -9)] == [refr]
    assert (0x3C, -48, -9) not in index, 'never re-indexed into its own square'


def test_a_ref_inside_its_own_cell_is_not_indexed():
    """A small static reaching nowhere adds no work to any neighbour."""
    cell = {'FormID': '0000AC27', 'ParentWRLD': '0000003C',
            'XCLC.X': '-48', 'XCLC.Y': '-9', 'RecordFlags': '0'}
    refr = {'FormID': '00000001', 'NAME': '00000002',
            'PosX': '-194560.0', 'PosY': '-35000.0'}
    assert not navm_pool._overhang_index([cell], {0xAC27: [refr]},
                                         {0x2: 32.0})


def test_persistent_cells_never_enter_the_overhang_index():
    """Their refs are scattered worldwide, so XCLC says nothing about place."""
    cell = {'FormID': '0000AC27', 'ParentWRLD': '0000003C',
            'XCLC.X': '0', 'XCLC.Y': '0', 'RecordFlags': str(0x400)}
    refr = {'FormID': '00000001', 'NAME': '00000002',
            'PosX': '-193042.25', 'PosY': '-33222.15'}
    assert not navm_pool._overhang_index([cell], {0xAC27: [refr]},
                                         {0x2: 1721.96})


class _StubWriter:
    """Hands out one fixed NAVM FormID."""

    def derive_formid(self, *_a):
        """A stable id; nothing here writes a plugin."""
        return 0x01000800


def test_worker_context_is_initialized_before_any_rebuild(monkeypatch):
    """precompute_navmeshes must init the worker BEFORE navm_verify.prepare.

    prove_cache reads globals only init_worker sets, in the PARENT.
    Initializing after prepare (as the import did) left _BASE_MODEL_BY_FID
    empty, so every REFR resolved to no mesh, the cell voxelized bare terrain,
    and a good cache reported MISMATCH.
    """
    calls = []
    monkeypatch.setattr(navm_pool, 'precompute_fallout_navmeshes',
                        lambda *a, **k: None)
    monkeypatch.setattr(navm_pool, 'gather_navm_jobs',
                        lambda *a, **k: [_job('interior', 0)])
    monkeypatch.setattr(navm_pool, 'navmesh_geom_cache', lambda *a: None)
    monkeypatch.setattr(navm_pool, 'navm_worker_count', lambda n: 1)
    monkeypatch.setattr(navm_verify, 'init_context',
                        lambda *a, **k: calls.append('init'))
    monkeypatch.setattr(navm_verify, 'prepare',
                        lambda *a, **k: calls.append('prepare'))
    monkeypatch.setattr(navm_pool, '_run_inline', lambda jobs: {})
    monkeypatch.setattr(navm_pool, 'get_formid_index_offset', lambda: 0)
    monkeypatch.setattr(navm_pool, 'get_injected_formids', lambda: {})

    navm_pool.precompute_navmeshes({}, _StubWriter(), {}, set())
    assert calls == ['init', 'prepare']


def test_a_seeded_cell_template_gets_its_door_landings(monkeypatch):
    """Castle Bruma's front door: its landing lies in a seeded square (no pathgrid), whose template must carry it."""
    template = {'cell_rec': {'FormID': '00000B01', 'ParentWRLD': '0001C318', 'XCLC.X': '4', 'XCLC.Y': '36'}}

    def gather_exteriors(jobs, by_type, cells, indexes, pers_doors, overhang, seedable, regrow):
        seedable[(0x1C318, 4, 36)] = template

    monkeypatch.setattr(navm_pool, '_gather_exteriors', gather_exteriors)
    monkeypatch.setattr(navm_pool, '_merged', lambda *a: [])
    monkeypatch.setattr(navm_pool, '_overhang_index', lambda *a: {})
    monkeypatch.setattr(navm_pool, 'build_base_radius_index', lambda *a: {})
    monkeypatch.setattr(navm_pool, 'landings_by_cell', lambda refrs: {0x3497: [(20441.4, 148639.9, 27252.2)]})
    persistent = {'FormID': '00003497', 'ParentWRLD': '0001C318', 'RecordFlags': '1024'}
    by_type = {'CELL': [persistent], 'PGRD': [{'FormID': '00000C01'}], 'WRLD': []}
    seedable = {}
    navm_pool.gather_navm_jobs(by_type, set(), {}, seedable=seedable)
    assert seedable[(0x1C318, 4, 36)]['landings'] == [(20441.4, 148639.9, 27252.2)]


def test_a_small_world_keeps_only_the_cells_a_door_lands_travellers_in():
    """BrumaWorld is a small world: its castle forecourt (a door landing) is seeded, an empty cell is not."""
    from tes5_import.navmesh.seeding import drop_unplayable
    seedable = {(0x1C318, 4, 36): {'landings': [(20441.4, 148639.9, 27252.2)]},
                (0x1C318, 3, 36): {'landings': []},
                (0x3C, 4, 36): {}}
    worlds = [{'FormID': '0001C318', 'DATA.Flags': '1'}, {'FormID': '0000003C', 'DATA.Flags': '0'}]
    drop_unplayable(seedable, worlds, [])
    assert sorted(seedable) == [(0x3C, 4, 36), (0x1C318, 4, 36)]


def test_a_walled_off_seeded_cell_floods_from_its_door_landing():
    """Castle Bruma's forecourt: no neighbour seam reaches it, so its landing seeds it, once."""
    from tes5_import.navmesh.seeding import grow_into_empty
    template = {'key': 'forecourt', 'pgrd_rec': {}, 'land_rec': None, 'cell_rec': {'XCLC.X': '4', 'XCLC.Y': '36'},
                'landings': [(20441.4, 148639.9, 27252.2)]}
    waves = []

    def run(jobs):
        waves.append(jobs)
        return {}

    grow_into_empty({}, {(0x1C318, 4, 36): template}, {}, lambda key: 0x01000001, run)
    assert len(waves) == 1 and waves[0][0]['seeds'] == [(20441.4, 148639.9, 27252.2)]


def test_landings_stay_in_their_own_worldspace():
    """A Tamriel landing at grid 4,36 is not BrumaWorld's 4,36."""
    tamriel = {'cell_rec': {'FormID': '00000A01', 'ParentWRLD': '0000003C', 'XCLC.X': '4', 'XCLC.Y': '36'}}
    bruma = {'cell_rec': {'FormID': '00000B01', 'ParentWRLD': '0001C318', 'XCLC.X': '4', 'XCLC.Y': '36'}}
    navm_pool._attach_landings([tamriel, bruma], {0x3497: [(20441.4, 148639.9, 27252.2)]}, {0x3497: 0x1C318})
    assert tamriel['landings'] == [] and bruma['landings'] == [(20441.4, 148639.9, 27252.2)]


def test_no_pathgrids_gathers_no_jobs_and_still_stamps_cell_grids(monkeypatch):
    """Without PGRDs no master index is built, yet a grid-less exterior CELL still gets XCLC 0,0."""
    monkeypatch.setattr(navm_pool, '_merged', lambda *a: pytest.fail('master merge built'))
    cell = {'FormID': '00000A01', 'ParentWRLD': '0000003C', 'RecordFlags': '0'}
    by_type = {'CELL': [cell], 'WRLD': [{'FormID': '0000003C'}]}
    assert navm_pool.gather_navm_jobs(by_type, set(), {'REFR': {}}) == []
    assert (cell['XCLC.X'], cell['XCLC.Y']) == ('0', '0')


def test_the_release_list_is_asked_for_once_an_hour_and_kept_for_a_refusal(tmp_path, monkeypatch):
    """GitHub allows 60 anonymous requests an hour, and every uncached plugin's import used to make one."""
    import io
    import os

    from core import release_assets
    asked = []

    def answer(_request, timeout):
        """The list once, then a refusal."""
        asked.append(timeout)
        if len(asked) > 1:
            raise OSError('403: rate limit exceeded')
        return io.BytesIO(b'[{"tag_name": "navmesh-cache-0.6+"}]')
    monkeypatch.setattr(release_assets.urllib.request, 'urlopen', answer)
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    monkeypatch.setattr(nc, 'api_repo', lambda: 'a/b')
    first = nc._api_releases()
    assert nc._api_releases() == first == [{'tag_name': 'navmesh-cache-0.6+'}] and len(asked) == 1
    os.utime(tmp_path / 'logs' / 'releases.json', (0, 0))
    assert nc._api_releases() == first and len(asked) == 2


def test_the_cache_an_import_will_download_is_known_beforehand(tmp_path, monkeypatch):
    """Its size, and whether it is this code's; none for a plugin without a published cache or with one in place."""
    monkeypatch.setattr(nc, 'data_root', lambda: str(tmp_path))
    monkeypatch.setattr(nc, 'cache_matches_tag', lambda *a: False)
    monkeypatch.setattr(nc, 'code_tag', lambda: 'MINE')
    monkeypatch.setattr(nc, '_local_version_key', lambda: None)
    releases = [{'tag_name': 'navmesh-cache-0.6+', 'body': '<!-- navmesh-source-tag: MINE -->',
                 'assets': [{'name': nc.asset_name('Oblivion.esm'), 'size': 572}]}]
    monkeypatch.setattr(nc, '_api_releases', lambda _timeout: releases)
    assert nc.upcoming_download('Oblivion.esm') == (572, True)
    assert nc.upcoming_download('Some Mod.esp') is None
    releases[0]['body'] = ''
    assert nc.upcoming_download('Oblivion.esm') == (572, False)
    monkeypatch.setattr(nc, 'cache_matches_tag', lambda *a: True)
    assert nc.upcoming_download('Oblivion.esm') is None
