"""What a race wears in the mouth slots of its face: beards, mustaches, horns.

See: docs/commentary/asset_convert_facegen.md#race-beards
"""

from functools import lru_cache
from pathlib import Path, PurePosixPath
from typing import NamedTuple

import numpy as np

from asset_convert.character import face_heads
from asset_convert.character.hair_plan import iter_records, norm_model
from asset_convert.character.mesh_rays import ray_hits

#: The FacePart slots of a RACE that hold its mouth: mouth, lower teeth, upper teeth, tongue.
_MOUTH_SLOTS = range(3, 7)

#: The share of a model seen from the front from which it is worn: beards show 0.77 and up, teeth and tongues to 0.35.
_SHOWS = 0.5

#: How far in front of a point the closed face is looked for.
_FRONT = 50.0


class RacePart(NamedTuple):
    """A worn face part: the HDPT's EditorID, its source model and texture, and the stem of its converted mesh."""

    edid: str
    model: str
    texture: str
    stem: str


@lru_cache(maxsize=None)
def _shows(folder: str, head: str, model: str) -> bool:
    """Whether most of a model is seen from the front while the source `head`'s mouth is shut."""
    face = face_heads.drawn(folder, head.rsplit('.', 1)[0])
    shapes = face_heads.textured(folder, model)
    if face is None or not shapes:
        return False
    points = np.array([(p.x, p.y, p.z) for shape in shapes for p in shape.data.vertices])
    ahead = np.tile((0.0, 1.0, 0.0), (len(points), 1))
    return 1 - ray_hits(points, ahead, face.verts[face.faces], 0.05, _FRONT).any(axis=1).mean() >= _SHOWS


def _part(model: str, texture: str) -> RacePart:
    """The part for a model drawn with a texture, named after both when their names differ."""
    names = dict.fromkeys(PurePosixPath(path).stem for path in (model, texture) if path)
    stem = '_'.join(['race', *names])
    return RacePart('TES4' + stem, model, texture, stem)


def worn_parts(folder) -> dict:
    """{low 24 bits of a RACE's id: [RacePart]} of the races one export folder defines."""
    found = {}
    for rec in iter_records(str(Path(folder) / 'RACE.txt')):
        head = norm_model(rec.get('FacePart[0].Model'))
        slots = [[norm_model(rec.get(f'FacePart[{i}].{key}')) for key in ('Model', 'Texture')] for i in _MOUTH_SLOTS]
        parts = [_part(*slot) for slot in slots if head and slot[0] and _shows(str(folder), head, slot[0])]
        if parts:
            found[int(rec['FormID'], 16) & 0x00FFFFFF] = parts
    return found
