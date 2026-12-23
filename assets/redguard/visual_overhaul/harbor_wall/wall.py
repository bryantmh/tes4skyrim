"""The harbor approach wall, and the roughening the Hunding statue's own wall piece shares."""
import numpy as np

from masonry import broken_skin, coping_skin, rubble_skin, tile_skin
from parts import beam, lathe, sweep
from remodel import Family, Look, Model

SKINS = {"90_5": rubble_skin, "90_2": broken_skin, "90_8": tile_skin, "coping": coping_skin}
DEPTH = {"90_5": 9.0, "90_2": 11.0, "90_8": 2.5}
FINIAL = [(-6, 40), (4, 42), (12, 30), (22, 20), (36, 15), (46, 21), (57, 15), (74, 9), (112, 6), (186, 0)]


def roughened(shell, longest=34.0):
    """`shell` split, its corners worn, and its faces pushed in and out by their own skins; open edges stay put."""
    fine = shell.split(longest).softened(2, .4, 40)
    height = np.zeros(len(fine.faces) * 3)
    for page, depth in DEPTH.items():
        on = np.repeat(fine.page == page, 3)
        if on.any():
            relief = SKINS[page]().sample(fine.uv.reshape(-1, 2)[on])
            height[on] = (relief - relief.mean()) / np.ptp(relief) * depth
    edges = [edge for edge, sides in shell.edge_faces().items() if len(sides) != 2]
    if edges:
        a, b = (shell.points[list(ends)] for ends in zip(*edges))
        corners = fine.points[fine.faces.ravel()]
        for start, end in zip(a, b):
            share = np.clip((corners - start) @ (end - start) / ((end - start) @ (end - start)), 0, 1)
            height[np.linalg.norm(corners - start - share[:, None] * (end - start), axis=1) < 6] = 0
    return fine.displaced(height)


def turret_trim(model, shell):
    """Cut-stone moldings around the turret's tiles, and a turned finial over the source's spike."""
    tiles = shell.on("90_8").points
    low, high = tiles.min(0), tiles.max(0)
    ring = [(low[0], low[1]), (high[0], low[1]), (high[0], high[1]), (low[0], high[1])]
    for z, wide, tall in ((low[2] + 6, 9, 7), (high[2] - 2, 11, 8)):
        for a, b in zip(ring, ring[1:] + ring[:1]):
            line = np.array([(*a, z), (*b, z)])
            model.add("coping", sweep(line, 1.0, beam(wide, tall), (1.0, 512.0), up=(0, 0, 1), turned=True))
    for x, y in ring:
        line = np.array([(x, y, low[2]), (x, y, high[2])])
        model.add("coping", sweep(line, 1.0, beam(8, 8), (1.0, 512.0), up=(0, 1, 0), turned=True))
    spike = shell.points[shell.points[:, 2] > 880]
    model.add("coping", lathe((*spike[:, :2].mean(0), 764), (0, 0, 1), FINIAL, 14, (1.0, 120.0)))


def wall(shell):
    """The source wall as real masonry, with the turret's trim."""
    model = Model()
    turret_trim(model, shell)
    foot = shell.page == "000000"
    spots = shell.points[shell.faces[foot]]
    shell.uv[foot] = np.dstack([spots[:, :, 0], spots[:, :, 1]]) / 256
    shell.page = np.where(foot, "90_5", shell.page)
    fine = roughened(shell)
    place = fine.points[fine.faces.ravel()]
    stain = .93 + .07 * np.sin(place[:, 1] / 170 + 1.3 * np.sin(place[:, 2] / 210))
    for page in DEPTH:
        on = np.repeat(fine.page == page, 3)
        model.add(page, fine.on(page).rows(50), stain[on])
    return model


FAMILY = Family(
    "harbor_wall", {"hundwl01": wall}, SKINS,
    {"90_8": Look(glossiness=30, specular=.5), "coping": Look(glossiness=10, specular=.2),
     "90_5": Look(True, glossiness=8, specular=.15), "90_2": Look(True, glossiness=8, specular=.15)},
    reach=110.0, shade=.75)
