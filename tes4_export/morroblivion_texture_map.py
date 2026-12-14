"""The Morroblivion texture map: which vanilla textures Morroblivion's twin can replace.

Proven once, by whichever needs it first: the compatibility patch's Export
step, or a hybrid export that finds it missing or stale. Every vanilla mesh Morroblivion
replaced through its records is paired with that replacement; where a vanilla
shape and a Morroblivion shape are the same geometry with the same UVs, and the
Morroblivion shape wears the vanilla texture's renamed twin ('_' -> 'u'), that
twin is proven to fit the vanilla UVs and goes in the map. Converted meshes of
every plugin downstream of the patch, and of every hybrid export, then wear the
twin (`asset_convert/nif/morroblivion_textures.py`).

See: docs/commentary/asset_convert_texture.md#morroblivion-texture-substitution
"""

import logging
import multiprocessing as mp
from collections import Counter
from pathlib import Path

import numpy as np

from asset_convert.nif.flipbook import read_dds_header
from asset_convert.nif.morroblivion_textures import (ALPHA_NAME, ALPHA_TEST_BITS, ALPHA_TEST_ENABLE, ANY_MESH,
                                                     LEGACY_ALPHA_NAME, MAP_NAME, NO_TEST, map_dir, mesh_key,
                                                     texture_key, write_alpha, write_map)
from asset_convert.nif.sse_nif import NifFormat, read_nif
from asset_convert.nif.tex_paths import as_dds, texture_rel_path
from asset_convert.sources import source_files
from asset_convert.sources.morrowind_assets import find_archived_mesh
from asset_convert.sources.source_registry import asset_root, record_dir
from core.process_job import join_pool_job
from core.worker_budget import worker_count

from .morroblivion import MorroblivionModels, archive_path

#: Position rounding; NIF float32 makes identical geometry differ at 1e-4.
POS_QUANT = 2

#: UV rounding. The UV is the value under test, so it stays tight.
UV_QUANT = 4

#: Archive folder every vanilla mesh key starts with.
MESH_PREFIX = 'meshes\\'

def _base_texture(block) -> str:
    """The authored base texture path of a geometry block, or ''."""
    for prop in list(getattr(block, 'properties', ()) or ()):
        if isinstance(prop, NifFormat.NiTexturingProperty):
            src = getattr(getattr(prop, 'base_texture', None), 'source', None)
            if src is not None and src.file_name:
                return src.file_name.decode('latin-1')
    return ''


def _alpha_cutoff(block):
    """The block's alpha test as (test flag bits, threshold), or None when it does not test."""
    for prop in list(getattr(block, 'properties', ()) or ()):
        if isinstance(prop, NifFormat.NiAlphaProperty) and int(prop.flags) & ALPHA_TEST_ENABLE:
            return int(prop.flags) & ALPHA_TEST_BITS, int(prop.threshold)
    return None


def pair_set(verts, uv) -> Counter:
    """One shape as a multiset of rounded (x, y, z, u, v) tuples.

    See: docs/commentary/asset_convert_texture.md#comparing-shapes-across-the-pair
    """
    rows = np.hstack([np.round(verts, POS_QUANT), np.round(uv, UV_QUANT)])
    return Counter(map(tuple, rows.tolist()))


def shape_signatures(source) -> list:
    """[(authored texture, pair set, alpha cutoff)] for every textured shape with UVs.

    `source` is NIF bytes or a path.
    """
    out = []
    for block in read_nif(source).blocks:
        if not isinstance(block, NifFormat.NiTriBasedGeom) or block.data is None:
            continue
        geom = block.data
        tex = _base_texture(block)
        uvs = list(getattr(geom, 'uv_sets', ()) or ())
        if not tex or not uvs or len(uvs[0]) != len(geom.vertices) \
                or not len(uvs[0]):
            continue
        uv = np.array([[v.u, v.v] for v in uvs[0]], dtype=np.float64)
        verts = np.array([[v.x, v.y, v.z] for v in geom.vertices],
                         dtype=np.float64)
        out.append((tex, pair_set(verts, uv), _alpha_cutoff(block)))
    return out


def _file_name(key: str) -> str:
    """The last segment of a backslash texture key."""
    return key.rpartition('\\')[2]


def twins_and_worn(vanilla, morroblivion) -> tuple:
    """(proven twins, worn cutoffs) of one record-paired mesh.

    Proven twins: [(vanilla texture key, Morroblivion texture, its shape's alpha cutoff)] for
    shapes the two share exactly. Worn cutoffs: {vanilla texture key: {alpha cutoffs}} of every
    Morroblivion shape wearing that texture's twin name, matched geometry or not.
    See: docs/commentary/asset_convert_texture.md#twin-alpha-cutoff
    """
    theirs = [(_file_name(texture_key(tex)), tex, pairs, cutoff)
              for tex, pairs, cutoff in shape_signatures(morroblivion)]
    out, worn = [], {}
    for tex, pairs, _cutoff in shape_signatures(vanilla):
        key = texture_key(tex)
        want = _file_name(key).replace('_', 'u')
        named = [(m_tex, m_pairs, cutoff) for name, m_tex, m_pairs, cutoff in theirs if name == want]
        worn.setdefault(key, set()).update(cutoff for _tex, _pairs, cutoff in named)
        match = next(((m_tex, cutoff) for m_tex, m_pairs, cutoff in named if m_pairs == pairs), None)
        if match is not None:
            out.append((key, *match))
    return out, {key: cuts for key, cuts in worn.items() if cuts}


def proven_twins(vanilla, morroblivion) -> list:
    """[(vanilla texture key, Morroblivion texture, its shape's alpha cutoff)] for shapes the two share exactly."""
    return twins_and_worn(vanilla, morroblivion)[0]


def _worker_init() -> None:
    """Tie a pool worker to the parent's lifetime and keep pyffi's warnings quiet."""
    join_pool_job()
    logging.getLogger('pyffi').setLevel(logging.ERROR)


def _proven_twins_task(job) -> tuple:
    """Pool task: (ok, mesh key, twins, worn) for one (vanilla mesh key, vanilla bytes, Morroblivion bytes) job."""
    mesh, vanilla, morroblivion = job
    try:
        return (True, mesh, *twins_and_worn(vanilla, morroblivion))
    except Exception:
        return False, mesh, [], {}


def twin_meshes(export_dir: str, morroblivion, vanilla_esm: str, index) -> dict:
    """{vanilla archive mesh key: Morroblivion mesh file} for every record-paired mesh."""
    models = MorroblivionModels(export_dir, [(n, None) for n in morroblivion],
                                vanilla_esm)
    roots = [asset_root(export_dir, name) / 'meshes' for name in morroblivion]
    return paired_meshes(models, roots, index)


def paired_meshes(models: MorroblivionModels, roots, index) -> dict:
    """{vanilla archive mesh key: replacement file under `roots`} for every record-paired mesh `models` owns."""
    out = {}
    for rel in (r for r in models.owners if r.endswith('.nif')):
        model = archive_path(models.replacement(rel, index))
        if not model:
            continue
        model = model[len(MESH_PREFIX):] if model.startswith(MESH_PREFIX) \
            else model
        found = next((r / model.replace('\\', '/') for r in roots
                      if source_files.exists(r / model.replace('\\', '/'))), None)
        if found is not None:
            out[MESH_PREFIX + rel] = found
    return out


def _shipped(tex: str, roots) -> Path:
    """The Morroblivion texture file `tex` names, or None when none ships."""
    rel = as_dds(texture_rel_path(tex)).replace('\\', '/')
    return next((r / 'textures' / rel for r in roots
                 if source_files.exists(r / 'textures' / rel)), None)


def _pixels(path: Path) -> int:
    """Width times height of a DDS file; 0 when its header cannot be read."""
    try:
        with source_files.open_binary(path) as handle:
            width, height = read_dds_header(handle.read(128))[:2]
    except (OSError, ValueError):
        return 0
    return width * height


def _choose(candidates: set, roots) -> str:
    """The twin to wear: the largest shipped copy, as a `textures\\` path, or ''."""
    files = [(tex, _shipped(tex, roots)) for tex in sorted(candidates)]
    files = [(tex, path) for tex, path in files if path is not None]
    if not files:
        return ''
    tex, _path = max(files, key=lambda item: _pixels(item[1]))
    return 'textures\\' + as_dds(texture_rel_path(tex)).lower()


def _prove_all(jobs) -> tuple:
    """({texture key: {Morroblivion textures}}, {(mesh or ANY_MESH, texture key): {alpha cutoffs}}, unreadable).

    Texture-wide cutoffs come from the proven shapes; a mesh's own from every counterpart shape wearing the twin.
    """
    found, cutoffs, unreadable = {}, {}, 0
    if not jobs:
        return found, cutoffs, unreadable
    with mp.Pool(processes=min(worker_count(), len(jobs)),
                 initializer=_worker_init) as pool:
        for ok, mesh, pairs, worn in pool.imap_unordered(_proven_twins_task, jobs, 16):
            unreadable += not ok
            for key, tex, cutoff in pairs:
                found.setdefault(key, set()).add(tex)
                cutoffs.setdefault((ANY_MESH, key), set()).add(cutoff)
            for key, cuts in worn.items():
                cutoffs[(mesh, key)] = cuts
    return found, cutoffs, unreadable


def shared_cutoff(cutoffs: set):
    """Every paired shape's common alpha test at its lowest threshold, else None.

    See: docs/commentary/asset_convert_texture.md#twin-alpha-cutoff
    """
    if None in cutoffs or len({bits for bits, _thr in cutoffs}) != 1:
        return None
    return min(cutoffs, key=lambda cutoff: cutoff[1])


def scope_cutoff(scope: tuple, cutoffs: set):
    """`shared_cutoff`, except that a mesh whose counterpart never tests the twin records NO_TEST."""
    return NO_TEST if scope[0] != ANY_MESH and cutoffs == {None} else shared_cutoff(cutoffs)


def build_map(meshes: dict, twins: dict, export_dir: str, morroblivion,
              progress=print) -> tuple:
    """({vanilla texture key: Morroblivion path}, {(mesh or ANY_MESH, key): alpha cutoff}) over every paired mesh.

    `meshes` holds the archived vanilla bytes of each key in `twins`.
    """
    jobs = [(mesh_key(key[len(MESH_PREFIX):]), meshes[key], source_files.read_bytes(twins[key]))
            for key in sorted(meshes)]
    found, cutoffs, unreadable = _prove_all(jobs)
    roots = [asset_root(export_dir, name) for name in morroblivion]
    table = {key: _choose(texs, roots) for key, texs in found.items()}
    table = {key: path for key, path in table.items() if path}
    alpha = {scope: scope_cutoff(scope, cuts) for scope, cuts in cutoffs.items() if scope[1] in table}
    alpha = {scope: cutoff for scope, cutoff in alpha.items() if cutoff}
    progress(f"  {len(table)} vanilla textures proven to fit Morroblivion's "
             f'twin over {len(jobs)} paired meshes ({unreadable} unreadable); '
             f'{sum(scope[0] == ANY_MESH for scope in alpha)} carry its alpha test everywhere, '
             f'{sum(scope[0] != ANY_MESH for scope in alpha)} on a paired mesh')
    return table, alpha


def prove_map(export_dir: str, morroblivion, vanilla_esm: str, index, progress=print) -> int:
    """Prove the one map from the ARCHIVED vanilla meshes and write it to `map_dir`; its entry count.

    Never a loose mesh: a user's replacer must not change the proof.
    See: docs/commentary/asset_convert_texture.md#one-map
    """
    twins = twin_meshes(export_dir, morroblivion, vanilla_esm, index)
    meshes = {}
    for key in twins:
        found = find_archived_mesh(export_dir, key[len(MESH_PREFIX):])
        if found is not None:
            meshes[key] = source_files.read_bytes(found)
    table, alpha = build_map(meshes, {k: twins[k] for k in meshes}, export_dir, morroblivion, progress)
    write_map(map_dir(export_dir), table)
    write_alpha(map_dir(export_dir), alpha)
    (Path(map_dir(export_dir)) / LEGACY_ALPHA_NAME).unlink(missing_ok=True)
    return len(table)


def map_is_current(export_dir: str, morroblivion) -> bool:
    """Whether the stored map and its alpha list are newer than every Morroblivion export they were proven from."""
    path = Path(map_dir(export_dir)) / MAP_NAME
    if not path.is_file() or not (path.parent / ALPHA_NAME).is_file():
        return False
    built = path.stat().st_mtime
    headers = [record_dir(export_dir, name) / '_HEADER.txt' for name in morroblivion]
    return all(not h.is_file() or h.stat().st_mtime <= built for h in headers)
