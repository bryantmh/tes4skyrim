"""Build the catacomb rooms: great chambers, vaulted halls, the water puzzle's room, ledges and blocks, hewn from pale rock."""
from dataclasses import replace
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from catacomb_rooms import pages
from parts import lathe
from plated import Drawing, carve
from refine import crosses, unit
from relief import broken
from remodel import Family, Look, Model, run
from setpiece import BULGE, add_faces, boxed

DRAWING = Drawing(pages.LAYERS, {})
#: Flat colors the source gives real faces, and what each is drawn with.
CAPS = {"532e0c": "205_0", "ffd42b": "205_0", "22b704": "214_8", "0606c2": "205_0", "000000": "void"}
#: Pages that hold a pattern: their walls stay flat where the bare rock round them is curved.
FLAT = tuple(page for page, layers in pages.LAYERS.items() if layers) + ("211_6", "206_0", "void")


def closed(shell):
    """`shell` with its flat-colored faces drawn as the rock beside them."""
    for color, page in CAPS.items():
        shell = boxed(shell, (color,), page) if color in shell.page else shell
    return settled(shell)


def room(shell, fineness=16.0, craggy=6.0, wide=120.0, longest=40.0):
    """A chamber or a hall: vaults curved, bands, arches and floor stones cut, the bare walls left as the chisel did."""
    shell, model = closed(shell).rounded(52, .8, 90, BULGE, FLAT), Model()
    carve(model, shell, DRAWING, fineness, tuple(fineness * share for share in (1.0, .45, .3, .3)))
    wall = np.isin(shell.page, pages.HEWN) & (unit(crosses(shell.points, shell.faces))[:, 2] < .7)
    return broken(model, shell.pick(wall).split(50).points, craggy, 36.0, longest, wide) if wall.any() else model


def ledge(shell, wear=.25):
    """A ledge or a slab: its edges worn, its faces a little uneven."""
    model, small = Model(), float(np.clip(np.ptp(shell.points, axis=0).max() / 8, 7, 30))
    add_faces(model, closed(shell).split(small).softened(2, wear, 40), 40, .06)
    return model


def coins(model, spots, ways, seed=0):
    """Gold coins lying at `spots`, each tipped a little off the way its ground faces."""
    rng = np.random.default_rng(seed)
    for spot, way in zip(spots, ways):
        tilt = unit(way + rng.normal(0, .22, 3))
        size = rng.uniform(3.4, 4.6)
        model.add("coin", lathe(spot + .5 * tilt, tilt, ((0, .01), (0, size), (.9, size), (.9, .01)), 10, (1.0, 20.0)), rng.uniform(.7, 1.1))


def hoard(shell):
    """A heap of gold: its slopes slumped into soft folds, with loose coins lying over them."""
    model, fine = Model(), settled(shell).rounded(80, .8, 60, .2)
    corners, cross = fine.points[fine.faces], crosses(fine.points, fine.faces)
    add_faces(model, fine, 80, .1)
    rng, area = np.random.default_rng(len(corners)), np.linalg.norm(cross, axis=1)
    faces = rng.choice(len(corners), 180, p=area / area.sum())
    coins(model, [rng.dirichlet((1.2, 1.2, 1.2)) @ corners[face] for face in faces], unit(cross[faces]))
    return model


def loose_coins(shell):
    """A few coins dropped on a floor."""
    model = Model()
    spots = [part.points.mean(0) for part in shell.pieces()]
    coins(model, spots, np.tile((0.0, 0.0, 1.0), (len(spots), 1)))
    return model


def turned(shell):
    """A round thing with a corner every so many degrees round its upright axis, its sides pushed out to a circle."""
    model, middle = Model(), (shell.points.min(0) + shell.points.max(0))[:2] / 2
    fine, around = closed(shell).split(14), shell.points[:, :2] - middle
    rim = np.sort(np.degrees(np.arctan2(*around.T[::-1])) % 360)
    rim = rim[np.diff(rim, prepend=rim[-1] - 360) > 5]
    half = 180 / len(rim)
    off = fine.points[:, :2] - middle
    turn = np.degrees(np.arctan2(*off.T[::-1]))
    near = np.abs((turn[:, None] - rim + 180) % 360 - 180).min(1)
    out = np.cos(np.radians(half - np.minimum(near, half))) / np.cos(np.radians(half))
    points = fine.points.copy()
    points[:, :2] = middle + off * out[:, None]
    add_faces(model, replace(fine, points=points), 50, .05)
    return model


STONE = Look(True, glossiness=14, specular=.25)
LOOKS = {page: STONE for page in pages.SKINS} | dict.fromkeys(("206_2", "206_7", "206_5", "208_1", "208_7", "208_8", "198_0", "213_1", "214_0", "214_5"), Look(True, glossiness=60, specular=.7)) | dict.fromkeys(("214_9", "coin"), Look(True, glossiness=70, specular=1.0, mirror=.35)) | {"195_0": Look(True, glow=1.4)} | {"210_1": Look(True, glow=1.2)}
ROOMS = (*(f"ctroom0{number}" for number in range(2, 10)), *(f"cthall0{number}" for number in range(2, 10)), "cthall10", "cthal73a", "ctledg03")
#: The numbered pieces: the great ones, cut coarsely for their size, the tunnels and rooms, and the plain blocks.
GREAT = ("5", "5a", "47", "65", "73", "74", "75", "76", "77", "80", "comb", "12", "15")
TUNNELS = ("1", "5b", "6", "7", "8", "9", "11", "13", "14", "16", "1718", "20", "21", "22", "23", "24", "25", "26", "27", "28", "29", "31", "32", "33", "34", "35", "36", "37", "38", "40", "41", "43", "44", "45", "46", "48", "49", "50", "51", "52", "53", "54", "55", "56",
           "57", "58", "59", "66", "72", "79", "81", "84", "86", "88", "90", "9192", "93", "94", "95", "96", "97")
BLOCKS = ("1a", "42", "42b", "44clw", "78", "83")
MODELS = {**{f"cc#{name}": partial(room, fineness=24.0, craggy=9.0, wide=200.0, longest=80.0) for name in GREAT}, **{f"cc#{name}": partial(room, fineness=11.0) for name in TUNNELS}, **{f"cc#{name}": ledge for name in BLOCKS}, "ctscrd01": ledge, "access": partial(ledge, wear=.04), "cavfak01": ledge,
          "catador2": partial(room, fineness=6.0, craggy=3.0), **dict.fromkeys(("ctledge1", "ctledge2", "ctledge3"), partial(room, fineness=6.0)), **{f"cc#gold{number}": hoard for number in range(1, 5)}, "cc#gold5": loose_coins, **dict.fromkeys(ROOMS, room), **dict.fromkeys(("ctroom06", "ctroom07", "ctroom09", *(f"cthall0{number}" for number in range(2, 5)), "cthall06"), partial(room, fineness=8.0)), "ct_wtpzl": room, **dict.fromkeys(("ctblock1", "ctblock2"), partial(room, fineness=8.0)), "ctledgf2": partial(room, fineness=5.0, craggy=2.5, wide=50.0),
          **dict.fromkeys(("ctledg01", "ctledg02", "ctledgf1", "ctring01", "ctsupp03"), ledge), **dict.fromkeys(("ctroof01", "ctroof02"), turned)}
FAMILY = Family("catacomb_rooms", MODELS, pages.SKINS, LOOKS, reach=110.0, shade=.6, thin=(5, 4, 3, 3))

if __name__ == "__main__":
    run(FAMILY, __doc__)
