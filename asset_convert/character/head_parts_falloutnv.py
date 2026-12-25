"""Fallout beards, brows and eyepatches as Skyrim head-part meshes, seated on Skyrim's head.

See: docs/commentary/asset_convert_facegen.md#fallout-head-parts
"""

import io
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from asset_convert.character import face_heads, face_stage
from asset_convert.character.facegen_shape import Tri, nearest_on
from asset_convert.character.facegen_tri import TriFile
from asset_convert.character.hair_pipeline import emit_variant
from asset_convert.character.hair_plan import iter_records, norm_model, out_rel_dir
from asset_convert.nif.nifcore import NifFormat
from asset_convert.sources import source_files
from core.plugin_masters import master_dirs
from core.worker_budget import worker_count
from output_layout import assets_for

#: Skyrim's head of each gender, whose expressions a part follows.
_SKYRIM_HEADS = tuple('Actors/Character/Character Assets/%sHead.tri' % g for g in ('Male', 'Female'))


def _source_heads(rec_dir) -> list:
    """Every (export folder, head model, female) this plugin's and its masters' races author."""
    races = face_stage.source_races([*master_dirs(rec_dir), rec_dir])
    return sorted({(r['dir'], head.lower(), female) for r in races.values() for female, head in enumerate(r['heads'])})


def _modeled_on(verts: np.ndarray, heads: list) -> tuple:
    """The (folder, head, female) whose skin a part's vertices lie closest to."""
    def gap(head):
        """Mean distance of the part to one head; infinite where its .tri is missing."""
        data = face_heads.source_file(head[0], os.path.splitext(head[1])[0], '.tri')
        if not data:
            return np.inf
        skin = Tri(data)
        ids, weights = nearest_on(verts, skin.verts, skin.faces)
        return np.linalg.norm(verts - np.einsum('vk,vkc->vc', weights, skin.verts[ids]), axis=1).mean()
    return min(heads, key=gap)


def _expressions(transfer, verts: np.ndarray, shape) -> bytes:
    """A .tri that moves the part with the skin under it in every expression of Skyrim's head."""
    target = transfer.target
    ids, weights = nearest_on(verts, target.verts, target.faces)
    uvs = [(uv.u, uv.v) for uv in shape.data.uv_sets[0]]
    tri = TriFile(verts.tolist(), [tuple(t) for t in shape.data.get_triangles()], uvs, [])
    for name, moved in target.moved.items():
        offsets = np.einsum('vk,vkc->vc', weights, moved[ids])
        if np.abs(offsets).max() > 1e-4:
            tri.morphs[target.names[name]] = offsets.tolist()
    return tri.to_bytes()


def _convert(job: tuple) -> tuple:
    """Seat and convert one part; (model, error or None)."""
    model, folder, heads, out_dir = job
    src = Path(assets_for(folder)) / 'meshes' / norm_model(model)
    if not source_files.exists(src):
        return model, 'no source mesh'
    data = NifFormat.Data()
    data.read(io.BytesIO(source_files.read_bytes(src)))
    shape = next(b for b in data.roots[0].tree() if isinstance(b, NifFormat.NiTriBasedGeom))
    verts = np.array([(p.x, p.y, p.z) for p in shape.data.vertices], dtype=np.float64)
    head = _modeled_on(verts, heads)
    transfer = face_heads.head_transfer(*head, _SKYRIM_HEADS[head[2]], '')
    seated = transfer.seated(verts)
    for point, (x, y, z) in zip(shape.data.vertices, seated.tolist()):
        point.x, point.y, point.z = x, y, z
    shape.data.update_center_radius()
    out = io.BytesIO()
    data.write(out)
    root = str(assets_for(folder))
    return model, emit_variant(out.getvalue(), _expressions(transfer, seated, shape), norm_model(model), [src.stem.lower()],
                               out_dir, os.path.join(root, 'meshes'), os.path.join(root, 'textures'))[3]


def run(rec_dir, out_meshes_dir) -> dict:
    """Convert every mesh this plugin's own HDPT records name; {'written', 'errors': {model: why}}."""
    models = sorted({norm_model(r['Model.MODL']): r['Model.MODL']
                     for r in iter_records(os.path.join(str(rec_dir), 'HDPT.txt')) if r.get('Model.MODL')}.values())
    if not models:
        return {'written': 0, 'errors': {}}
    out_dir = os.path.join(str(out_meshes_dir), *out_rel_dir().split(os.sep))
    os.makedirs(out_dir, exist_ok=True)
    heads = _source_heads(rec_dir)
    with ProcessPoolExecutor(min(worker_count(), len(models))) as pool:
        done = list(pool.map(_convert, [(m, str(rec_dir), heads, out_dir) for m in models]))
    errors = {model: why for model, why in done if why}
    print(f"  Head parts: {len(done) - len(errors)} written" + (f", failed: {errors}" if errors else ""))
    return {'written': len(done) - len(errors), 'errors': errors}
