"""The FO3/FNV female reference body for `body_wrap_build`: one whole-body skin and two hands.

FO3/FNV men's gear is fitted from Oblivion's body, so there is no male one.

See: docs/commentary/asset_convert_falloutnv.md#fnv-body-fitting
"""

from functools import partial

import numpy as np

from asset_convert import paths
from asset_convert.character.body_wrap import field_corrections, get_field
from asset_convert.character.dismember_falloutnv import is_cap_skin
from asset_convert.character.wrap_mesh import iter_skinned_geoms, read_nif
from asset_convert.nif.nif_scene import remove_child
from asset_convert.sources import source_files

#: The naked-body folder; Fallout3.esm ships the same body.
_BODY_DIR = paths.EXPORT / 'FalloutNV.esm' / 'meshes' / 'characters' / '_male'

#: Wrap group -> the female body NIFs; the feet are cut from the body by `split_feet`.
_BODY_PARTS = {'body': ['femaleupperbody.nif'], 'hands': ['femalelefthand.nif', 'femalerighthand.nif']}

#: The bones, both sides, whose weight makes a vertex the foot's.
_FOOT_BONES = tuple(f'Bip01 {side} {bone}' for side in 'LR' for bone in ('Foot', 'Toe0'))

#: Heights over which the fit gives way to Oblivion's: above the bust, to the base of the neck.
_NECKLINE = (99.0, 104.0)

#: |x| and z ranges a bust peak lies in (above the belly), and how near the foremost point (y) belongs to it.
_BUST_X, _BUST_Z, _BUST_DEPTH = (2.0, 9.0), (88.0, 104.0), 0.6

#: Distances from a bust peak within which all of its shift applies, and past which none does.
_BUST_WHOLE, _BUST_END = 4.0, 9.0

#: How much more than its peak's height difference a bust is raised; the fit and the field's smoothing lose it.
_BUST_LIFT = 1.7


def _read_body(path):
    """A body NIF without its gore-cap shapes."""
    data = read_nif(source_files.read_bytes(str(path)))
    caps = [b for b, _r in iter_skinned_geoms(data) if is_cap_skin(b.skin_instance)]
    for node in [n for root in data.roots for n in root.tree() if hasattr(n, 'children')]:
        for cap in caps:
            if any(child is cap for child in node.children):
                remove_child(node, cap)
    return data


def body_groups(gender: str) -> dict:
    """{wrap group: [(name, factory of a fresh Data)]} of the female body, feet uncut; {} for the male."""
    return {group: [(name, partial(_read_body, _BODY_DIR / name)) for name in names]
            for group, names in _BODY_PARTS.items() if gender == 'female'}


def _taken(arrays: dict, posed, tris) -> tuple:
    """(arrays, posed verts) cut down to `tris` and the vertices they use."""
    used, flat = np.unique(tris, return_inverse=True)
    row = np.full(len(posed), -1)
    row[used] = np.arange(len(used))
    bones = {bone: (row[idx[row[idx] >= 0]], w[row[idx] >= 0]) for bone, (idx, w) in arrays['bones'].items()}
    return {'v0': arrays['v0'][used], 'tris': flat.reshape(-1, 3), 'bones': bones}, posed[used]


def _bust_peaks(verts) -> list:
    """The middle of the foremost part of the chest on each side of the midline."""
    near, far = _BUST_X
    verts = verts[(verts[:, 2] > _BUST_Z[0]) & (verts[:, 2] < _BUST_Z[1])]
    sides = (verts[(side * verts[:, 0] > near) & (side * verts[:, 0] < far)] for side in (-1, 1))
    return [side[side[:, 1] > side[:, 1].max() - _BUST_DEPTH].mean(axis=0) for side in sides]


def match_bust(verts, target):
    """`verts` with each side's whole bust moved up and in by what its peak is off the `target` body's.

    See: docs/commentary/asset_convert_falloutnv.md#fnv-female-field
    """
    acc, total = np.zeros_like(verts), np.zeros(len(verts))
    for peak, goal in zip(_bust_peaks(verts), _bust_peaks(target)):
        away = np.linalg.norm(verts - peak, axis=1)
        w = np.clip((_BUST_END - away) / (_BUST_END - _BUST_WHOLE), 0.0, 1.0)
        acc += np.outer(w, (goal - peak) * (0.0, 1.0, _BUST_LIFT))
        total += w
    return verts + acc / np.maximum(total, 1.0)[:, None]


def lift_neckline(posed, centroids, fitted) -> list:
    """The `fitted` bodies, _0 and _1, moved by Oblivion's correction from the neckline up.

    See: docs/commentary/asset_convert_falloutnv.md#fnv-body-fitting
    """
    low, high = _NECKLINE
    share = np.clip((posed[:, 2:] - low) / (high - low), 0.0, 1.0)
    lent = (posed + field_corrections(get_field(True), posed, centroids, weight) for weight in (0, 1))
    return [dst + share * (goal - dst) for dst, goal in zip(fitted, lent)]


def split_feet(groups: dict, posed: dict) -> tuple:
    """(groups, posed) with the body's foot triangles, by skin weight, moved to a `feet` group, and
    the body marked for `match_bust` and `lift_neckline`."""
    body, share = groups['body'], np.zeros(len(posed['body']))
    for bone in _FOOT_BONES:
        np.add.at(share, *body['bones'].get(bone, (np.zeros(0, int), np.zeros(0))))
    foot = share[body['tris']].mean(axis=1) > 0.5
    cut = {'body': _taken(body, posed['body'], body['tris'][~foot]),
           'feet': _taken(body, posed['body'], body['tris'][foot])}
    cut['body'][0]['fallout'] = True
    return ({**groups, **{g: c[0] for g, c in cut.items()}}, {**posed, **{g: c[1] for g, c in cut.items()}})
