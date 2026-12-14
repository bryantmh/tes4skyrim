"""Build a plugin's navmesh cache as a vanilla install of the game builds it: the cache we publish.

A loose file that replaces an archived mesh changes that mesh's collision, bounds and door shape,
and so the key of every cell that places it: a published cache built from such an install misses
those cells for everyone else. This converts the ARCHIVED version of each replaced mesh into the
plugin's `_vanilla/` folder, writes the mesh caches a vanilla install has there, and runs the
import's navmesh phase against them into `_vanilla/navmesh_geom_cache/`. That folder persists, so
a later run rebuilds only the cells whose inputs changed; it starts as a copy of the local cache.

    python tools/navmesh/vanilla_cache.py --plugin Oblivion.esm

See: docs/commentary/tes5_import_navmesh.md#published-cache-is-vanilla
"""

import argparse
import hashlib
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from asset_convert.asset_pipeline import activate_namespace, convert_speedtrees, mesh_plan
from asset_convert.collision.collision_extract import overlay_mesh_caches, scan_door_axes
from asset_convert.nif import nif_batch
from asset_convert.sources import source_registry, source_view
from asset_convert.sources.bsa_extract import get_bsa_files
from core.collision_options import TWO_SIDED_ENV_VAR, default_for_plugin
from core.plugin_masters import master_dir, masters_from_export_header
from output_layout import DATA_ROOT, VANILLA_ASSETS_ENV, VANILLA_DIR, assets_for, plugin_out_root, record_dir
from tes5_import.navmesh import geom_cache, pool
from tes5_import.navmesh.phase import build_navmeshes
from tes5_import.pipeline import rescan_mesh_caches
from tes5_import.pipeline_records import without_marker_doors
from tools.cellview.world import OFFSET, Ids
from tools.navmesh.job_trace import load_records

#: The export root every plugin's records and asset caches sit under.
EXPORT_ROOT = str(DATA_ROOT / 'export')

#: In the vanilla folder: the inputs its mesh caches were written from.
STAMP_NAME = 'VANILLA_STAMP'

#: The asset caches the navmesh reads, each kept in the vanilla folder as a vanilla install has it.
MESH_CACHES = ('collision_cache.bin', 'mesh_bounds_cache.json', 'door_panel_axis_cache.json')

#: The source-view prefix of every mesh key.
MESHES = 'meshes\\'

#: The navmesh geometry cache's folder, local and vanilla alike.
GEOM_DIR = 'navmesh_geom_cache'

#: The source-view prefixes of the files a speedtree NIF is converted from.
TREE_INPUTS = ('trees\\', 'textures\\trees\\')


def vanilla_dir(plugin: str):
    """The folder holding `plugin`'s asset caches and navmesh cache as a vanilla install builds them."""
    return assets_for(record_dir(EXPORT_ROOT, plugin)) / VANILLA_DIR


def _cache_key(ns: str, key: str) -> str:
    """A source-view mesh key as the mesh caches key it."""
    return ns + '/' + key[len(MESHES):].replace('\\', '/')


def _stamp(plugin: str, assets, changed) -> str:
    """The inputs the vanilla mesh caches derive from: the replaced meshes, the archives, the local caches."""
    data_dir = source_registry.directory_for(EXPORT_ROOT, plugin)
    files = [os.path.join(assets, n) for n in MESH_CACHES] + list(get_bsa_files(data_dir, plugin) if data_dir else ())
    stats = [(str(f), os.stat(f).st_size, os.stat(f).st_mtime_ns) for f in files if os.path.exists(f)]
    return hashlib.sha1(repr((changed, stats, default_for_plugin(plugin))).encode()).hexdigest()


def _loose(plugin: str, data_dir, prefix: str) -> tuple:
    """(loose files replacing archived ones, loose files with no archived copy) under `prefix`."""
    return source_view.loose_overrides(plugin, data_dir, EXPORT_ROOT, prefix) if data_dir else ([], [])


def _convert_speedtrees(plugin: str, vdir, ns: str) -> None:
    """Convert every speedtree of `plugin` into `vdir`'s mesh folder."""
    convert_speedtrees(plugin, EXPORT_ROOT, str(vdir / 'spt'))
    (vdir / 'meshes' / ns).mkdir(parents=True, exist_ok=True)
    shutil.move(str(plugin_out_root(str(vdir / 'spt'), plugin, EXPORT_ROOT) / 'meshes' / ns / 'speedtrees'),
                str(vdir / 'meshes' / ns / 'speedtrees'))


def _convert(plugin: str, rec, vdir, overrides, trees: bool) -> str:
    """Convert the archived version of each mesh in `overrides`, and every speedtree when `trees`, into `vdir`
    and measure the doors there; the asset namespace."""
    os.environ[source_view.ARCHIVES_ONLY_ENV] = '1'
    source_view.forget()
    try:
        ns = activate_namespace(str(rec))
        os.environ[TWO_SIDED_ENV_VAR] = '1' if default_for_plugin(plugin) else '0'
        if overrides:
            nif_batch.batch_convert(str(assets_for(rec) / 'meshes'), str(vdir / 'meshes' / ns),
                                    subdir_filter=[k[len(MESHES):] for k in overrides],
                                    wearable_plan=mesh_plan(EXPORT_ROOT, plugin), scan_dir=str(vdir / 'scan'))
        if trees:
            _convert_speedtrees(plugin, vdir, ns)
        if overrides or trees:
            rescan_mesh_caches(str(rec), str(vdir / 'meshes'), force=True, assets_dir=str(vdir / 'scan'))
        scan_door_axes(str(rec), str(vdir / 'door_panel_axis_cache.json'))
    finally:
        os.environ.pop(source_view.ARCHIVES_ONLY_ENV, None)
        source_view.forget()
    return ns


def _clear(vdir) -> None:
    """Remove the converted meshes, the maps the converter wrote beside them, and their scan from `vdir`."""
    for sub in ('meshes', 'scan', 'textures', 'spt'):
        shutil.rmtree(vdir / sub, ignore_errors=True)


def prepare(plugin: str):
    """Write `plugin`'s mesh caches as a vanilla install has them into its vanilla folder, masters first;
    the folder. Skipped while its stamp holds."""
    rec = record_dir(EXPORT_ROOT, plugin)
    for master in masters_from_export_header(str(rec)):
        if os.path.isfile(os.path.join(master_dir(str(rec), master), '_HEADER.txt')):
            prepare(master)
    assets, vdir = assets_for(rec), vanilla_dir(plugin)
    data_dir = source_registry.directory_for(EXPORT_ROOT, plugin)
    overrides, gone = _loose(plugin, data_dir, MESHES)
    trees = [f for prefix in TREE_INPUTS for part in _loose(plugin, data_dir, prefix) for f in part]
    stamp = _stamp(plugin, assets, (overrides, gone, trees))
    if (vdir / STAMP_NAME).is_file() and (vdir / STAMP_NAME).read_text(encoding='utf-8') == stamp:
        print(f'{plugin}: vanilla mesh caches are current')
        return vdir
    vdir.mkdir(parents=True, exist_ok=True)
    print(f'{plugin}: {len(overrides)} loose meshes replace archived ones, {len(gone)} have no archived copy; '
          f'{len(trees)} loose speedtree inputs')
    _clear(vdir)
    ns = _convert(plugin, rec, vdir, overrides, bool(trees))
    scan = vdir / 'scan'
    overlay_mesh_caches(str(assets), str(scan) if (scan / MESH_CACHES[0]).is_file() else None, str(vdir),
                        [_cache_key(ns, k) for k in overrides + gone])
    _clear(vdir)
    (vdir / STAMP_NAME).write_text(stamp, encoding='utf-8')
    return vdir


def _seed(local: str, vanilla: str) -> None:
    """Start a missing vanilla navmesh cache as a copy of the local one."""
    if os.path.isdir(vanilla) or not os.path.isdir(local):
        return
    print(f'Seeding {vanilla} from the local cache...')
    shutil.copytree(local, vanilla)


def _vanilla_records(export: str) -> tuple:
    """`load_records` with its furniture meshes read from the archives, as a vanilla install reads them."""
    os.environ[source_view.ARCHIVES_ONLY_ENV] = '1'
    source_view.forget()
    try:
        return load_records(export, OFFSET)
    finally:
        os.environ.pop(source_view.ARCHIVES_ONLY_ENV, None)
        source_view.forget()


def build(plugin: str) -> str:
    """Build `plugin`'s vanilla navmesh cache, rebuilding only cells whose inputs changed; its folder."""
    prepare(plugin)
    export = str(record_dir(EXPORT_ROOT, plugin))
    _seed(str(assets_for(export) / GEOM_DIR), str(vanilla_dir(plugin) / GEOM_DIR))
    os.environ[VANILLA_ASSETS_ENV] = '1'
    try:
        t0 = time.time()
        by_type, _masters, ctx = _vanilla_records(export)
        build_navmeshes(without_marker_doors(by_type), Ids(), ctx, export, plugin)
        print(f'{plugin}: vanilla navmesh built in {time.time() - t0:.0f}s; '
              f'dropped {geom_cache.prune()} builds it did not use')
        return pool.navmesh_geom_cache(pool.collision_cache_chain(export)[-1])[0]
    finally:
        os.environ.pop(VANILLA_ASSETS_ENV, None)


def main() -> int:
    """Build the vanilla navmesh cache of each plugin named."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--plugin', action='append', required=True, help='plugin name (repeatable)')
    for plugin in ap.parse_args().plugin:
        print(build(plugin))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
