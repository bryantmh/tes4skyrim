"""Movable twins of a master's meshes, for the objects this plugin's own scripts move.

The mesh batch writes a twin beside each mesh of the plugin's own tree. Knights' turning statues stand on Oblivion's
meshes, whose own build knows nothing of Knights' scripts, so the plugin ships those twins itself.
See: docs/commentary/asset_convert_collision.md#moved-twin
"""

import os
import shutil
import tempfile

from asset_convert.nif import fixture_plan
from asset_convert.nif.nif_converter import convert_nif
from asset_convert.sources import source_files
from core.plugin_masters import master_dirs
from output_layout import assets_for
from tes5_import.record_types.script_moved import twin_path


def twin_mesh_roots(rec_dir) -> list:
    """The source mesh trees a moved object's model may lie in: the plugin's own, then its masters'."""
    return [os.path.join(str(assets_for(d)), 'meshes') for d in [str(rec_dir), *master_dirs(rec_dir)]]


def write_master_twins(rec_dir, mesh_dst, plan: dict) -> int:
    """Convert each planned twin whose mesh only a master has into `mesh_dst`; returns how many."""
    own, *masters = twin_mesh_roots(rec_dir)
    written = 0
    for model in sorted(plan.get(fixture_plan.SHARED_MOVED_KEY, ())):
        if source_files.exists(os.path.join(own, model)):
            continue
        root = next((r for r in masters if source_files.exists(os.path.join(r, model))), None)
        if root is None:
            continue
        with tempfile.TemporaryDirectory(prefix='moved_twin_') as folder:
            built = os.path.join(folder, model)
            convert_nif(os.path.join(root, model), built, src_meshes_dir=root, wearable_plan=plan)
            target = twin_path(os.path.join(str(mesh_dst), model))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copyfile(twin_path(built), target)
        written += 1
    return written
