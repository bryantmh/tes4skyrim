"""Whether a piece of head gear covers the ears of Skyrim's head once it is fitted there.

See: docs/commentary/asset_convert_armor.md#ears-slot
"""

from functools import lru_cache
from pathlib import Path

import numpy as np

from asset_convert.character import head_fit
from asset_convert.character.hair_plan import norm_model, plugin_source_heads
from asset_convert.character.mesh_rays import ray_hits
from asset_convert.character.source_head import fit_race, head_bone_origin, head_space
from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.sse_nif import read_nif
from asset_convert.sources import source_files
from asset_convert.sources.skyrim_assets import get_asset_bytes

#: The part of Skyrim's head mesh the Ears slot hides, and how far beside it gear is looked for.
_EARS_PART, _BESIDE = 143, 30.0

#: The share of the ears gear covers from which it hides them: vanilla's least is 0.56, its open hats have less.
_COVERS = 0.5


@lru_cache(maxsize=None)
def _ears(race) -> np.ndarray:
    """(n,3) the points of the ears of Skyrim's male head of `race` (None: human), about the head bone."""
    head = read_nif(get_asset_bytes(f'meshes/actors/character/character assets/malehead{race or ""}.nif'))
    shape = next(b for b in head.roots[0].tree() if isinstance(b, NifFormat.NiTriBasedGeom))
    skin = shape.skin_instance
    held = sorted({block.vertex_map[i] for part, block in zip(skin.partitions, skin.skin_partition.skin_partition_blocks)
                   if part.body_part == _EARS_PART for i in range(block.num_vertices)})
    points = np.array([(p.x, p.y, p.z) for p in shape.data.vertices])[held].reshape(-1, 3)
    return points - head_bone_origin(shape)


@lru_cache(maxsize=None)
def _share(mesh: str, source_head, race) -> float:
    """The share of the ears' points that have the fitted `mesh` beside them; 1 when it cannot be told."""
    ears = _ears(race)
    if not len(ears) or not source_files.exists(mesh):
        return 1.0
    verts, tris = head_space(mesh)
    moved = head_fit.field_deltas(verts, False, race=fit_race(False, source_head, race)[0])
    if moved is None:
        return 1.0
    aside = np.sign(ears[:, :1]) * np.array([1.0, 0.0, 0.0])
    return float(ray_hits(ears, aside, (verts + moved)[tris], -0.5, _BESIDE).any(axis=1).mean())


class EarCover:
    """The head gear of one plugin's run: its mesh trees and the head its gear was modeled on."""

    def __init__(self, export_dir, mesh_roots: list):
        """`mesh_roots`: the trees a model may lie in, in order."""
        self.roots, self.head = [Path(r) for r in mesh_roots], plugin_source_heads(export_dir).get(False)

    def hides(self, model: str, race=None) -> bool:
        """Whether gear of this MODL path hides the ears of `race` (None: human)."""
        mesh = next((p for p in (root / norm_model(model) for root in self.roots) if source_files.exists(p)), None)
        return mesh is None or _share(str(mesh), self.head, race) >= _COVERS
