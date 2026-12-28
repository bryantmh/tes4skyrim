"""Read the converted Hunding mesh and split its triangles into the regions the sculpt works on."""
import re

import numpy as np

from asset_convert.nif.sse_nif import read_nif
from cage_sculpt import capped, save_fields
from tools.nif.nif_render import collect_shapes

ROUNDING = {"limbs": 20, "torso": 14, "robe": 7, "head": 6, "collar": 3, "goblin": 13, "foot": 7, "greave": 11}


def source_triangles(raw):
    """(triangles (n,3,3), uv (n,3,2), texture number per triangle) of the converted NIF."""
    tris, uvs, textures = [], [], []
    for points, faces, uv, texture, *_ in collect_shapes(read_nif(raw)):
        page, index = re.search(r"(\d+)_(\d+)\.dds$", texture, re.I).groups()
        tris.append(np.asarray(points, float)[faces])
        uvs.append(np.asarray(uv, float)[faces])
        textures.append(np.full(len(faces), int(index) if page == "400" else 90))
    return np.round(np.concatenate(tris)), np.concatenate(uvs), np.concatenate(textures)


def between(tris, low, high):
    """Triangles wholly inside the box `low`..`high`."""
    return ((tris >= low) & (tris <= high)).all((1, 2))


def regions(tris, textures):
    """{region: bool per triangle}; the regions follow the source's own texture and position splits."""
    inf = 9e9
    room = np.isin(textures, (1, 9)) & between(tris, (-234, -172, -268), (72, 84, 60))
    out = {
        "room": room,
        "wall": textures == 90,
        "shield": between(tris, (324, -inf, -inf), (inf, inf, inf)),
        "sword": between(tris, (-330, -inf, 432), (-302, -560, inf)) | between(tris, (-324, -644, 144), (-300, -558, 340)),
        "hand": between(tris, (-350, -704, 340), (-278, -550, 448)),
        "robe": (textures == 2) & (tris[:, :, 0] < 324).all(1),
        "chest": textures == 3,
        "back": textures == 5,
        "head": np.isin(textures, (4, 13)),
        "collar": between(tris, (-178, -192, 82), (22, 106, 172)),
        "goblin": np.isin(textures, (17, 18)),
        "greave_front": between(tris, (-260, -512, -976), (-134, -450, -516)),
        "greave_side": between(tris, (-260, -512, -976), (-134, -346, -516)) & (np.ptp(tris[:, :, 0], axis=1) == 0),
        "foot": between(tris, (-260, -642, -1076), (-134, -360, -976)),
        "left_arm": between(tris, (100, -160, -inf), (324, 60, 100)),
        "right_arm": between(tris, (-372, -inf, -60), (-260, 60, 370)),
    }
    out["leg"] = between(tris, (-280, -520, -590), (-70, -40, -290)) & ~out["robe"]
    return out


def rounding_groups(part):
    """The regions sharing one rounding radius."""
    return {
        "limbs": part["left_arm"] | part["right_arm"] | part["leg"], "torso": part["chest"] | part["back"],
        "robe": part["robe"], "head": part["head"], "collar": part["collar"], "goblin": part["goblin"],
        "foot": part["foot"], "greave": part["greave_front"] | part["greave_side"],
    }


def save_cage(raw, folder, step=5.0):
    """Sample the figure (without sword, hand, shield, wall and chamber) and store its fields in `folder`."""
    tris, _, textures = source_triangles(raw)
    part = regions(tris, textures)
    apart = np.any([part[name] for name in ("room", "wall", "shield", "sword", "hand")], axis=0)
    body = capped(tris[~apart])
    grow = len(body) - (~apart).sum()
    groups = {**rounding_groups(part), **{k: part[k] for k in ("chest", "back", "greave_front", "greave_side")}}
    save_fields(body, {k: np.append(v[~apart], np.zeros(grow, bool)) for k, v in groups.items()}, folder, step)


def rounding(cage, points):
    """The rounding radius at `points`, blended from the regions around them."""
    weights = {name: cage.mask(name, points) + 1e-6 for name in ROUNDING}
    total = sum(weights.values())
    return sum(ROUNDING[name] * w for name, w in weights.items()) / total
