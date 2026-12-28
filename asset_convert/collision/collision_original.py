"""Which mesh is converting, and whether it is Morroblivion's own file.

Latched once per NIF by the converter so per-mesh rules deep in the
conversion (the geometry shader's lookups, two-sided collision) can key on
the mesh without threading the path through every call.
"""

import os
from pathlib import Path

from asset_convert import paths
from asset_convert.sources import source_files
from output_layout import asset_root
from tes4_export.morroblivion import MORROBLIVION_PREFIX

#: [mesh path under its meshes root or None, its source file, is-Morroblivion's once asked].
_CURRENT = [None, None, None]

#: The converted Morroblivion plugins' mesh trees, listed once per process.
_MORROBLIVION_ROOTS = []


def latch_original(src_path, src_meshes_dir) -> None:
    """Note which mesh is converting; a mesh outside `src_meshes_dir` has no path."""
    rel = None
    if src_path and src_meshes_dir:
        src, root = Path(os.path.abspath(src_path)), Path(os.path.abspath(src_meshes_dir))
        rel = str(src.relative_to(root)) if src.is_relative_to(root) else None
    _CURRENT[:] = [rel, src_path, None]


def current_mesh():
    """The converting mesh's path under its meshes root, or None."""
    return _CURRENT[0]


def morroblivion_roots() -> list:
    """Each converted Morroblivion plugin's mesh tree, listed once per process."""
    if not _MORROBLIVION_ROOTS and os.path.isdir(paths.EXPORT):
        _MORROBLIVION_ROOTS.extend(
            asset_root(paths.EXPORT, name) / 'meshes' for name in sorted(os.listdir(paths.EXPORT))
            if name.lower().startswith(MORROBLIVION_PREFIX))
    return _MORROBLIVION_ROOTS


def _is_own_file(a: Path, b) -> bool:
    """Whether the plugin holding `a` owns that file itself, with the bytes of `b`."""
    own = source_files.owned_source(a)
    sig_b = source_files.signature(b) if own is not None else None
    return (sig_b is not None and source_files.size(a) == sig_b[0]
            and source_files.read_source(own) == source_files.read_bytes(b))


def is_morroblivion_mesh() -> bool:
    """Whether the converting mesh is Morroblivion's own file, wherever it was copied to.

    See: docs/commentary/asset_convert_collision.md#two-sided-collision
    """
    rel, src = _CURRENT[0], _CURRENT[1]
    if _CURRENT[2] is None:
        _CURRENT[2] = bool(rel) and any(_is_own_file(root / rel, src) for root in morroblivion_roots())
    return _CURRENT[2]
