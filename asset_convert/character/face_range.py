"""A carried face held within the range of head shapes Skyrim's own people have.

See: docs/commentary/asset_convert_facegen.md#shape-range
"""

from functools import lru_cache

import numpy as np

from asset_convert import paths
from asset_convert.character.face_light import soft
from asset_convert.character.facegen_shape import nearest_on

#: Standard deviations from Skyrim's average a feature may reach, and units a vertex may leave Skyrim's shapes by.
_FAR, _APART = 2.5, 0.5

#: How much of an ear a vertex is, from and to which it is the skin around one.
_RIM = 0.02, 0.6


def table(female: int):
    """The file `tools/generators/gen_head_shapes.py` keeps a gender's head shapes in."""
    return paths.GENERATED / f"head_shapes_{('male', 'female')[female]}.npz"


@lru_cache(maxsize=2)
def _people(female: int) -> tuple:
    """(average (V,3), features (K,V*3), their spreads (K,)) of Skyrim's own human heads."""
    with np.load(table(female), allow_pickle=False) as shapes:
        return tuple(shapes[name].astype(np.float64) for name in ('average', 'features', 'spreads'))


def held(transfer, moved: np.ndarray, female: int, race) -> np.ndarray:
    """(V,3) offsets `moved` of a head, its shape kept within the range of Skyrim's people.

    What its `race` morph adds is no exaggeration, an ear goes along with the skin around it, and the neck's edge stays.
    A head Skyrim's grown humans do not wear, a child's, has no such range and stays as it is.
    """
    average, features, spreads = _people(female)
    if average.shape != moved.shape:
        return moved
    verts = transfer.target.verts
    away = (verts + moved - race - average) * transfer.strength
    along = features @ away.ravel()
    rest = away - (along @ features).reshape(-1, 3)
    size = np.linalg.norm(rest, axis=1, keepdims=True)
    shape = ((soft(along / spreads, _FAR) * spreads) @ features).reshape(-1, 3) + rest * soft(size, _APART) / np.maximum(size, 1e-6)
    return moved + beside_ears(shape - away, transfer.on_ears(verts)[:, None], verts[:, :1]) * transfer.strength


def beside_ears(change: np.ndarray, ear: np.ndarray, across: np.ndarray) -> np.ndarray:
    """`change` with each `ear` moved as one, by what the skin around it moves on average."""
    for here in (across < 0, across > 0):
        rim = here * (ear > _RIM[0]) * (ear < _RIM[1]) + 1e-9
        change = np.where(here, change * (1 - ear) + ear * (change * rim).sum(axis=0) / rim.sum(), change)
    return change


def followed(shapes: list, skin: np.ndarray, faces: np.ndarray, change: np.ndarray) -> list:
    """The (UVs, vertices) `shapes` worn on the vertices `skin` of a head, moved by the `change` of the skin under them."""
    out = []
    for uvs, verts in shapes:
        ids, weights = nearest_on(verts, skin, faces)
        out.append((uvs, verts + np.einsum('vk,vkc->vc', weights, change[ids])))
    return out
