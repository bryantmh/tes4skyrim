"""
Vanilla Morrowind meshes for a plugin whose TES3 masters were never exported.

In Morroblivion mode the three vanilla ESMs are dropped from the master chain,
but a dependent plugin's wearables are still assembled from vanilla BODY parts
on the vanilla skeleton. Those resolve through the registered Morrowind
install: a loose file under its Data Files, else the archive holding the path,
named under `export/morrowind_assets/`, a folder no file is written to: its view
serves the archives (`source_view.vanilla_sources`), read through `source_files`.

See: docs/commentary/tes4_export_morrowind.md#vanilla-assets
"""

import os
import shutil
from pathlib import Path

from asset_convert.sources import source_files, source_registry
from asset_convert.sources.source_view import VANILLA_ROOT, clear_copies
from asset_convert.sources.bsa_extract import get_bsa_files, split_category
from asset_convert.sources.bsa_extract_morrowind import is_morrowind_bsa, read_index

#: Folder under the export root naming the vanilla files (no file is written there).
CACHE_DIR = VANILLA_ROOT

#: The plugin whose registered directory is the Morrowind install.
_ANCHOR_PLUGIN = 'Morrowind.esm'

#: Archive subfolder every mesh path is stored under.
_MESHES = 'meshes'

_index_cache = {}


def _archive_index(data_dir: str) -> dict:
    """{lower stored path: (archive, start, size)} over the install's archives."""
    if data_dir in _index_cache:
        return _index_cache[data_dir]
    index = {}
    for name in sorted(os.listdir(data_dir)):
        path = os.path.join(data_dir, name)
        if name.lower().endswith('.bsa') and is_morrowind_bsa(path):
            for stored, (start, size) in read_index(path).items():
                index[stored] = (path, start, size)
    _index_cache[data_dir] = index
    return index


def clear_vanilla_copies(export_root, plugin: str) -> None:
    """At the Morrowind.esm export: delete the files older builds extracted under the vanilla root (its caches stay)."""
    data_dir = source_registry.directory_for(str(export_root), _ANCHOR_PLUGIN)
    if plugin != _ANCHOR_PLUGIN or not data_dir:
        return
    root = Path(export_root, CACHE_DIR)
    clear_copies(root)
    for top in {stored.split(chr(92), 1)[0] for stored in _archive_index(data_dir)}:
        shutil.rmtree(root / top, ignore_errors=True)


def _normalize(rel: str) -> str:
    """A mesh path in archive form: lower case, backslashes, no doubling."""
    rel = rel.replace(chr(92) * 2, chr(92)).replace('/', chr(92))
    return rel.strip(chr(92)).lower()


def find_vanilla_mesh(export_root, rel: str):
    """The vanilla mesh at `rel` (relative to meshes) as a local path, or None."""
    data_dir = source_registry.directory_for(str(export_root), _ANCHOR_PLUGIN)
    if not data_dir:
        return None
    rel = _normalize(rel)
    loose = Path(data_dir) / _MESHES / rel
    if loose.is_file():
        return loose
    return _archived(export_root, data_dir, _MESHES + chr(92) + rel)


def _archived(export_root, data_dir: str, stored: str):
    """The path naming archived `stored` under the vanilla root, or None when no archive holds it."""
    if stored not in _archive_index(data_dir):
        return None
    category, rest = split_category(stored)
    return Path(export_root, CACHE_DIR, category, *rest.split(chr(92)))


def find_archived_mesh(export_root, rel: str):
    """The archived vanilla mesh at `rel`, ignoring any loose replacer.

    See: docs/commentary/tes4_export_morrowind.md#morroblivion-origin-shift
    """
    data_dir = source_registry.directory_for(str(export_root), _ANCHOR_PLUGIN)
    if not data_dir:
        return None
    return _archived(export_root, data_dir, _MESHES + chr(92) + _normalize(rel))


def resolve_mesh(roots, rel: str, export_root):
    """The first mesh root holding `rel` (a real file or its source, `source_files`), then the vanilla install; else None."""
    rel = _normalize(rel)
    for root in roots:
        path = Path(root) / rel
        if source_files.exists(path):
            return path
    return find_vanilla_mesh(export_root, rel)


def find_archived_file(export_root, rel: str):
    """Any vanilla file at `rel` (a stored path like `textures\\x.dds`), else None.

    Prefers the ARCHIVED copy over a loose replacer, as `find_archived_mesh`
    does. Falls back to loose only when no archive holds the path: vanilla
    ships `Fonts/` loose, so there is no shipped copy to prefer.
    See: docs/commentary/tes4_export_morrowind.md#vanilla-assets
    """
    data_dir = source_registry.directory_for(str(export_root), _ANCHOR_PLUGIN)
    if not data_dir:
        return None
    rel = _normalize(rel)
    found = _archived(export_root, data_dir, rel)
    loose = Path(data_dir, *rel.split(chr(92)))
    return found or (loose if loose.is_file() else None)


def source_meshes(source_path: str) -> frozenset:
    """Mesh paths the archives beside `source_path` ship, relative to `meshes\\`.

    Asked at EXPORT time, when the plugin's own extracted tree may not exist.
    See: docs/commentary/tes4_export_morrowind.md#who-owns-a-mesh
    """
    data_dir = os.path.dirname(str(source_path))
    if not os.path.isdir(data_dir):
        return frozenset()
    prefix = _MESHES + chr(92)
    return frozenset(
        key[len(prefix):] for key in _archive_index(data_dir)
        if key.startswith(prefix))


def plugin_meshes(source_path: str) -> frozenset:
    """Mesh paths only the archives `source_path` itself claims ship (`get_bsa_files`), relative to `meshes\\`.

    `source_meshes` reads every archive in the folder, so Tribunal and Bloodmoon read as owning Morrowind's.
    See: docs/commentary/tes4_export_morrowind.md#who-owns-a-mesh
    """
    data_dir = os.path.dirname(str(source_path))
    if not os.path.isdir(data_dir):
        return frozenset()
    prefix, out = _MESHES + chr(92), set()
    for bsa in map(str, get_bsa_files(data_dir, os.path.basename(str(source_path)))):
        if is_morrowind_bsa(bsa):
            out.update(key[len(prefix):] for key in read_index(bsa) if key.startswith(prefix))
    return frozenset(out)
