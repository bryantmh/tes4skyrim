"""Build the harbor town's houses: the tavern, the mages guild, the shops and homes, with real doors, beams and tiles."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

import blocks
from building import CLAY_TILES, Courses, house, one_door, raised, sloped
from bridges import BRIDGES, bridge_of
from gatehouse import COLORS, dressed, masonry
from harbor_wall.masonry import FITTINGS as BUILT, SKINS as EMBLEMS
from laid import layouts, shares
from logs import bark, end_grain, log_ends
import pages
from refine import Shell
from remodel import Family, Look, run
from scans import surface
from setpiece import add_faces, plain


def alike(page):
    """Stone without joints in the color of the brightest stone that `page` draws."""
    return dressed(np.clip(np.median(pages.SKINS[page]().color, (0, 1)) * shares(page)[1], 0, 1) * 255)


LAID = ("131_0", "131_2", "180_0", "180_2", "90_0")
SKINS = pages.SKINS | blocks.SKINS | {
    **{skin: partial(dressed, color) for skin, color in COLORS.items()},
    **{f"plain_{page}": partial(alike, page) for page in ("131_0", "131_2")},
    "log": bark, "log_end": end_grain, "000000": partial(plain, (12, 11, 10), "smooth", .1), "3a3a3a": partial(plain, (58, 58, 58), "smooth", .1), "94_0": EMBLEMS["94_0"], "clay": partial(plain, (112, 48, 34)), "02b8ff": partial(plain, (30, 90, 130), "smooth", .4), "02aaeb": partial(plain, (30, 90, 130), "smooth", .4), "850e0b": partial(plain, (112, 34, 24)), "080808": partial(plain, (12, 11, 10), "smooth", .1),
    "277_37": partial(surface, "277_37", pages.ROCK, blur=6.0), "1b0a02": partial(plain, (27, 10, 2), "wood"),
    "138_10": partial(surface, "138_10", pages.ROCK, scale=32, blur=2.0), "5fc639": partial(plain, (70, 110, 45), "smooth", .2), "6e5537": partial(plain, (110, 85, 55)),
    "984b31": partial(plain, (152, 75, 49), "wood"), "b56216": partial(plain, (181, 98, 22), "wood"),
    "e4e403": partial(plain, (228, 200, 40), "smooth", .6)}
ROOFS = {"133_1": CLAY_TILES,
         "133_2": Courses((.148, .414, .703, .977), (), 6.0)}
TIMBERS = ("132_0", "132_1", "132_2")
FRAMES = [("132_2", ("133_0", "151_0"), None, (4, 4)), ("132_2", ("16_7", "133_6"), None, (5, 5))]
NAMES = ("tavern", "mguild", *(f"tsblg{i:02d}" for i in (1, 2, 3, 4, 5, 6, 7, 9, 11)), *(f"tssblg{i:02d}" for i in (1, 2, 3, 4)),
         "mkblg1", "mkblg2", "mkblg3a", "mkblg4", "mkblg5", "mkblg6", "mkblg7", "hbblg01", "hbblg02", "hbblg03", "hbblg04",
         "hbbridge", "twnbrdg", "stblg00", "stblg01", "stblg02", "hbbld01", "hbbld02", "hbbld03", "mkarchs1", "pkarch",
         "hbbld04", "hbjump01", "hbjump02", "hbjump04", "bt_towr")
HOUSE = partial(house, skins=SKINS, timbers=TIMBERS, roofs=ROOFS, fittings=pages.FITTINGS | blocks.FITTINGS | {"94_0": BUILT["94_0"]}, frames=FRAMES, crease=36,
                deep=0.0, wear=.2, stones=layouts(LAID))
CHIMNEY = partial(house, skins=SKINS, deep=0.0, wear=.04, stones=layouts(LAID))
#: The triangle the source leaves out of the tower house's gable, between its windows, and its places on the page.
GAP, GAP_UV = np.array(((151, 10, 255), (151, 35, 255), (151, 53, 271))), np.array(((-.04, .49), (.13, .49), (.25, .44)))
#: The wall that the climbing house's source leaves out behind its stone box, and its places on the page.
BEHIND = np.array(((-288, 52, 112), (-288, -278, 112), (-288, -278, 18), (-288, 52, 18)))
BEHIND_UV = np.array(((-.686, .071), (1.461, .071), (1.461, .491), (-.686, .491)))


def closed(shell, gap, uv, page):
    """`shell` with one more triangle of a `page`, between the points nearest to those of `gap`."""
    corners = np.argmin(np.linalg.norm(shell.points[:, None] - gap, axis=2), axis=0)
    return Shell(shell.points, np.vstack([shell.faces, corners]), np.concatenate([shell.uv, uv[None]]), np.append(shell.page, page))


def tower_house(shell):
    """The tower house with its gable closed."""
    return HOUSE(closed(shell, GAP, GAP_UV, "130_4"))


def harbor_tower(shell):
    """A harbor tower: each slope of its roofs tiled as one, their edges in plain clay."""
    return HOUSE(sloped(shell, "133_1", "clay"))


def gatehouse(shell):
    """The bridge gatehouse: the source's door, and its tiles over the arch, in walls of real stones."""
    model, low = masonry(shell), shell.points[shell.faces][..., 2].max(1) < 1
    door = HOUSE(shell.pick((shell.page == "16_7") | ((shell.page == "90_5") & low)))
    model.rows |= {skin: rows for skin, rows in door.rows.items() if skin != "90_5"}
    add_faces(model, raised(shell.on("90_8"), 5.0), 30, 0.0)
    return model


def climbing_house(shell):
    """The harbor house whose side is climbed by a ledge: logs that run out of its wall."""
    box = shell.page == "131_0"
    wall = shell.pick(~box)
    for corners in ([0, 1, 2], [0, 2, 3]):
        wall = closed(wall, BEHIND[corners], BEHIND_UV[corners], "136_4")
    model = HOUSE(wall)
    log_ends(model, shell.pick(box))
    return model


def town_bridge(shell, name):
    """One of the town's sloping bridges, in stone of the colors its two pages have."""
    return bridge_of(shell, name, lambda page, _: f"plain_{page}")


def crypt_mouth(shell):
    """The way down to the catacombs: both leaves of its door drawn by one page."""
    return HOUSE(one_door(shell))


FAMILY = Family("town", dict.fromkeys(NAMES, HOUSE) | dict.fromkeys(("jc_chim1", "jc_chim2", "stblg01c"), CHIMNEY) | {"hbblg04": tower_house, "hbbld01": harbor_tower, "hbbld03": harbor_tower, "ccgrate": crypt_mouth, "mkblg2": gatehouse, "hbjump02": climbing_house} | {name: partial(town_bridge, name=name) for name in BRIDGES}, SKINS,
                {**{page: Look(True, glossiness=10, specular=.2) for page in SKINS},
                 **{page: Look(True, glossiness=50, specular=.7) for page in ("133_0", "180_3")},
                 "151_0": Look(True, glossiness=50, specular=.7, glow=1.6),
                 **{page: Look(True, glossiness=35, specular=.6) for page in ("133_6", "16_7")}},
                reach=90.0, shade=.7)

if __name__ == "__main__":
    run(FAMILY, __doc__)
