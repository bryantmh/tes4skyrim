"""Build the goblin caverns' set pieces: the rusty arrow signs, the rune platforms and the mill wheel."""
from functools import partial
from pathlib import Path
import sys

import numpy as np
from shapely.geometry import LineString

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import welded
from joinery import Joiner, head, loft, material, rivet, shaped, staves, turned_about
from organic import finer, tusk
from relief import split_near
from remodel import Family, Look, run
from scans import Stuff
from setpiece import plain
from timbers import hewn

RUST = Stuff("Metal022", .6, relief=2.6, contrast=1.5, gloss=.2, hue=.6)
STONE = Stuff("Rock030", .6, relief=2.2, contrast=1.0, gloss=.14, hue=.15)
WOOD = Stuff("Wood067", 1.0, relief=2.4, contrast=1.2, gloss=.14, hue=.3)
#: The sign's outline in (x, z), and how its sheet is bent: y over x.
ARROW = ((-58, 25), (-46, 62), (-33, 52), (-11, 48), (12, 44), (24, 43.6), (39, 37), (45, 47), (58, 3), (19, -12), (24, -1), (8, 6), (-5, 6), (-16, 8), (-36, 10))
BENT = ((-58, -46, -36, -33, -16, -10, 0, 13, 19, 24, 40, 45, 58), (-34, -25, -17.5, -15.5, -4, -1, 5, 10, 17.5, 20, 23.5, 26, 34))
#: The rune, as the source paints it: the corners of its one stroke in texels of its page.
RUNE = ((57.6, 83.0), (46.0, 61.5), (67.6, 38.5), (88.0, 62.0), (62.0, 62.4), (62.0, 78.6), (79.0, 79.0))


def sign(shell):
    """An arrow cut from a rusted sheet, bent and dented, spiked to a crooked branch."""
    model = Joiner(seed=1, vary=.05)
    rows = shaped(ARROW, -1.5, 1.5, 1, 3, .5, upright=False)
    rows = split_near(rows, lambda middles: np.ones(len(middles), bool), 5.0)
    corners = rows[:, [0, 1, 2, 6, 7]].reshape(-1, 3, 5).copy()
    x, z = corners[..., 0], corners[..., 2]
    corners[..., 1] += np.interp(x, *BENT) + 1.1 * np.sin(x * .21 + z * .13) + .8 * np.sin(z * .33 - x * .09)
    model.add("rust", welded(corners, "rust").rows(38))
    path = [((-19, 2, -62), 7.6, 8.4), ((-19.5, 3, -48), 6.8, 7.6), ((-20, 4, -36), 6.6, 7.4), ((-15.5, 7, -6), 6.0, 7.2), ((-12, 6.6, 8), 6.2, 6.6), ((-7, 8, 46), 5.6, 6.2), ((-5, 8.4, 58), 5.0, 5.6)]
    fine, _ = finer(path, (1, 0, 0), 22)
    tusk(model, "branch", fine, 10, 4, .13)
    for spot in ((-13, -5.0, 16), (-8, -1.6, 38)):
        model.add("rust", rivet(spot, (.5, -.87, 0), 2.0, 7), .7)
    return model


def inset(ring, by):
    """The convex outline `ring` moved in by `by` units, corner for corner."""
    ring = np.asarray(ring, float)
    way = np.roll(ring, -1, 0) - ring
    way /= np.linalg.norm(way, axis=1)[:, None]
    inward = np.column_stack([-way[:, 1], way[:, 0]])
    inward *= np.sign((inward * (ring.mean(0) - ring)).sum())
    before = np.roll(inward, 1, 0)
    return ring + by * (inward + before) / (1 + (inward * before).sum(1))[:, None]


def platform(model, shell, profile):
    """A six-sided stone through `profile` ((height, inset) ...), a sunk panel on it with the rune standing in the middle."""
    top = shell.on("12_2")
    height = top.points[:, 2].mean()
    around = top.points[:, :2] - top.points[:, :2].mean(0)
    ring = top.points[np.argsort(np.arctan2(around[:, 1], around[:, 0])), :2]
    loops = [np.column_stack([inset(ring, by), np.full(len(ring), z)]) for z, by in profile]
    model.lay("stone", loft, loops, crease=10.0, turned=True)
    uv = np.column_stack([top.uv.reshape(-1, 2) * 128, np.ones(len(top.uv) * 3)])
    onto = np.linalg.lstsq(uv, top.points[top.faces.ravel(), :2], rcond=None)[0]

    pages = [np.array((i, j)) * 128 for i in range(-3, 4) for j in range(-3, 4)]
    page = min(pages, key=lambda shift: np.linalg.norm(np.array((*(shift + (66, 64)), 1)) @ onto - ring.mean(0)))

    def place(spots):
        """Places on the page as places on the stone."""
        return np.column_stack([np.asarray(spots, float) + page, np.ones(len(spots))]) @ onto

    for (left, up, right, down), wide, high in (((32.5, 23.5, 99.5, 104.5), 3.4, 1.5), ((38.5, 29.5, 93.5, 97.0), 2.0, .7)):
        outer, inner = np.array([(left, up), (right, up), (right, down), (left, down)]), np.array([(left + wide, up + wide), (right - wide, up + wide), (right - wide, down - wide), (left + wide, down - wide)])
        for i in range(4):
            j = (i + 1) % 4
            model.lay("dark", shaped, place([outer[i], outer[j], inner[j], inner[i]]), height - .6, height + high, 2, bevel=.4)
    model.lay("dark", shaped, place([(42, 33), (90, 33), (90, 93), (42, 93)]), height - .5, height + .25, 2, bevel=.1)
    stroke = LineString(RUNE).buffer(1.7, cap_style=2, join_style=2)
    outline = place(np.array(stroke.exterior.coords)[:-1])
    model.lay("rune", shaped, outline, height - .4, height + 1.1, 2, bevel=.25)


def rune_stone(shell):
    """The low rune stone, its edge cut to a molding."""
    model = Joiner(seed=2, vary=.04)
    platform(model, shell, ((-29, -13), (-15.4, -13), (-14, -11.6), (-13.4, -8.6), (-11.4, -8.6), (-9.6, -9.4), (-8, -8.4), (-7.4, -5), (-5.6, -4.4), (-5, -2.6)))
    return model


def rune_seat(shell):
    """The rune stone under its leaning stone arm."""
    model = Joiner(seed=3, vary=.04)
    platform(model, shell, ((-80, 0), (-51, 0), (-50, 3.4), (-46, 3.4), (-45, 0), (-40, 0), (-39, 4), (-33.6, 4), (-32.6, -1), (-26, -1), (-24, 1.4)))
    sides = [((14, -80), (95, -80)), ((30, -52), (97, -40)), ((47, -30), (99, -4)), ((60, 10), (101, 24)), ((70, 46), (102, 52)), ((56, 79), (72, 96)), ((32, 108), (42, 122)), ((6, 136), (6, 152))]
    rings = np.array([[(-23, *front), (25, *front), (25, *back), (-23, *back)] for front, back in sides], float)
    model.lay("stone", hewn, rings, bevel=2.6, worn=.7, longest=22.0)
    return model


def laid_over(rows, middle):
    """Rows built round the z axis, turned to lie along y round `middle` (x, z)."""
    rows = turned_about(rows, 90, 0)
    rows[:, [0, 2]] += middle
    return rows


def wheel(shell):
    """The mill wheel: two thick plank discs on a drum of staves, and the three handles let into it."""
    model, middle = Joiner(seed=4, vary=.1), (19.2, .3)
    for low, high in ((-76, -28), (28, 76)):
        for number, (start, end) in enumerate(((low, low + 9), (high - 9, high))):
            for rows, tint in head(105.0, start, end, 8, low + 200 + number, 0.0):
                model.add("plank", laid_over(rows, middle), tint)
        for rows, tint in staves(((low - 1.4, 111.0), (low + 1, 112.4), ((low + high) / 2, 112.4), (high - 1, 112.4), (high + 1.4, 111.0)), 18, 10.0, low + 90):
            model.add("rim", laid_over(rows, middle), tint)
    for rows, tint in staves(((-29, 73), (0, 73.6), (29, 73)), 14, 8.0, 5):
        model.add("rim", laid_over(rows, middle), tint)
    model.board("plank", (-40, 0, -1.1), (-192, 0, -1.1), 24, 24, bevel=2.4, stations=5, worn=.5, tile=110.0)
    for side in (-1, 1):
        model.board("plank", (0, 0, side * 60), (-26.6, 0, side * 160.5), 8.4, 12.4, bevel=1.4, stations=4, tile=110.0, up=(1, 0, 0))
    return model


SKINS = {"rust": partial(material, RUST, (96, 62, 50), 2, 512, .5), "branch": partial(material, WOOD, (112, 76, 42), 3, 512, .4),
         "stone": partial(material, STONE, (92, 95, 102), 4, 1024, .4), "dark": partial(material, STONE, (62, 64, 70), 5, 512, .4),
         "rune": partial(plain, (70, 90, 235), "smooth", .4, 1, 64), "plank": partial(material, WOOD, (84, 78, 42), 6, 1024, .45),
         "rim": partial(material, WOOD, (56, 56, 30), 7, 1024, .5)}
LOOKS = {**dict.fromkeys(SKINS, Look(True, glossiness=20, specular=.3)), "rust": Look(True, glossiness=30, specular=.45),
         "rune": Look(glossiness=60, specular=.6, glow=1.8)}
FAMILY = Family("cavern_pieces", {"cv_sign": sign, "cv_tele2": rune_seat, "cv_tele3": rune_stone, "cv_wheel": wheel}, SKINS, LOOKS, reach=30.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
