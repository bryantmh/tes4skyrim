"""Grasses and ferns set on a ground model: the plants the export grows on the same grounds, as the land has them.

Skyrim plants grass on land alone, so a model that passes for land carries its own.
See: docs/commentary/assets_redguard_visual_overhaul.md#ground-models
"""
from functools import lru_cache
import json
import re

import numpy as np

from asset_convert.nif.render_shapes import points_of, shapes_of, triangles_of
from asset_convert.nif.sse_nif import read_nif
from overhaul_build import ARCHIVE, ROOT, archive_files
from refine import crosses

from works import roughness

PLAN = ROOT / "assets/redguard/grass/plants.json"
#: The side of the block of land the plan's densities are for, and the places the game tries in one, for each plant.
BLOCK, TRIES = 256.0, 9
#: How much thicker plants stand along the line where a model meets the land, and how far up from it.
SEAM, NEAR = 1.4, 45.0
#: Plants sink this far into the ground, so that none hovers over a hollow.
SINK = 4.0


@lru_cache(None)
def plant(name):
    """(points, triangles, uv) of a converted grass model."""
    path = f"meshes/redguard/grass/{name}.nif"
    shape = shapes_of(read_nif(archive_files(ARCHIVE, {path})[path]))[0]
    return points_of(shape), triangles_of(shape), np.array([(t.u, t.v) for t in shape.data.uv_sets[0]])


def planted_grounds():
    """{ground texture's tile: {plant: chance a try succeeds}} on the island's palette."""
    plan = json.loads(PLAN.read_text("utf-8"))["grounds"]
    return {str(tile): {name: density / 100 for name, density in ground["plants"].items()}
            for ground in plan if "ISLAND" in ground["palettes"] for tile in ground["tiles"]}


def sown(shell, place, shares, terrain, seed=17):
    """{plant: [(point, up, turn, size)]} over the model's open level faces, by the ground each spot shows."""
    rng, grounds, out = np.random.default_rng(seed), planted_grounds(), {}
    way = crosses(shell.points, shell.faces)
    area = np.linalg.norm(way, axis=1)
    level = np.flatnonzero((way[:, 2] > .6 * area) & (area > 1))
    chance = area[level] / 2 / BLOCK ** 2 * TRIES
    for name in sorted({plant for plants in grounds.values() for plant in plants}):
        counts = rng.poisson(chance * SEAM)
        faces = np.repeat(level, counts)
        weight = rng.dirichlet((1, 1, 1), len(faces))
        spots = np.einsum("nk,nkj->nj", weight, shell.points[shell.faces[faces]])
        above = place(spots)[:, 2] - terrain.height(place(spots))
        want = np.zeros(len(faces))
        for icon, share in shares.items():
            tile, twin = re.fullmatch(r"302_(\d+)([a-z]*)", icon.split("/")[-1]).groups()
            part = {"": 1.0, "worn": .9, "edge": .6}.get(twin, .15)
            want += (share[shell.faces[faces]] * weight).sum(1) * grounds.get(tile, {}).get(name, 0) * part
        want *= np.where(above < NEAR, 1.0, 1 / SEAM) * (above > -12)
        kept = np.flatnonzero(rng.random(len(faces)) < want)
        ups = way[faces[kept]] / area[faces[kept], None]
        out[name] = list(zip(spots[kept], ups, rng.random(len(kept)) * 2 * np.pi, .8 + .4 * rng.random(len(kept))))
    return {name: spots for name, spots in out.items() if spots}


def tuft_payload(name, spots, tints):
    """The `build_shape` payload of one plant at all its `spots`; their light comes from the ground's own way up."""
    points, tris, uv = plant(name)
    verts, faces = [], []
    for count, ((at, up, turn, size), tint) in enumerate(zip(spots, tints)):
        spin = np.array([[np.cos(turn), -np.sin(turn), 0], [np.sin(turn), np.cos(turn), 0], [0, 0, 1]])
        tilt = np.outer(points[:, 0] * spin[0, 0] + points[:, 1] * spin[0, 1], [0, 0, -up[0] / max(up[2], .5)])
        tilt += np.outer(points[:, 0] * spin[1, 0] + points[:, 1] * spin[1, 1], [0, 0, -up[1] / max(up[2], .5)])
        put = (points @ spin.T + tilt) * size + at - (0, 0, SINK)
        shade = tint * (.88 + .12 * step_up(points[:, 2]))
        verts.append(np.column_stack([put, np.tile(up, (len(put), 1)), uv, np.repeat(shade[:, None], 3, 1)]))
        faces.append(tris + count * len(points))
    return {"verts": np.concatenate(verts).tolist(), "tris": np.concatenate(faces).tolist()}


def step_up(heights):
    """0 at a plant's foot to 1 at its tip."""
    return np.clip(heights / max(heights.max(), 1), 0, 1)


def patch_tints(spots, place):
    """A little light and dark for each spot, in patches, as the game varies its grass."""
    return .68 + .08 * np.clip(roughness(place(np.array([spot[0] for spot in spots])), 23), -1, 1)
