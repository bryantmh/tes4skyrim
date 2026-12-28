"""Build the dwarven banners of sheet metal, hung with bosses, hexagons and triangles, and the plated dwarven sphere."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from dwarven_plates import BRONZE, plate, shrunk
from joinery import Joiner, material, rivet, shaped
from parts import lathe, sweep
from refine import unit
from relief import evened
from remodel import Family, Look, run

#: The wide banner's sheet, and the sixfold plate in its middle, in page texels of 286_1.
SHEET = ((0, 0), (112, 0), (112, 75), (84, 224), (56, 168), (28, 224), (0, 75))
HEXAGON = ((56, 37), (101, 58), (101, 112), (56, 151), (11, 112), (11, 58))
#: The small triangles on it: middle and the way they point.
TRIANGLES = ((14, 40, (-1, 0)), (98, 40, (1, 0)), (28, 155, (0, -1)), (85, 155, (0, -1)))
#: The narrow banner's bright strips of 286_2, left to right, and their foot.
STRIPS = ((8, 19), (28, 36), (45, 56))


class Hanging:
    """A banner's sheet facing `way` on y: places on its page set in the world, `high` units off the metal."""

    def __init__(self, model, size, half, way, thick=1.2):
        """Hang on `model` the page `size` in texels, `half` its size in the world."""
        self.model, self.size, self.half, self.way, self.thick = model, size, half, way, thick

    def at(self, spots, high=0.0):
        """World places of page `spots`, `high` off the front."""
        spots = np.asarray(spots, float)
        side = (spots[:, 0] / self.size[0] * 2 - 1) * self.half[0]
        return np.column_stack([side, np.full(len(spots), self.way * (self.thick + high)), self.half[1] - spots[:, 1] / self.size[1] * 2 * self.half[1]])

    def plate(self, skin, spots, high, low=0.0, bevel=.5, tint=1.0):
        """A beveled plate on the convex outline `spots`, from `low` to `high`."""
        plate(self.model, skin, self.at(spots), np.array((0, self.way, 0.0)), high, bevel, low - .4, tint)

    def framed(self, skin, spots, wide, high, low=0.0):
        """A mitered frame `wide` units across along the outline `spots`."""
        outer = self.at(spots)
        inner = shrunk(outer, wide)
        for i in range(len(outer)):
            j = (i + 1) % len(outer)
            plate(self.model, skin, [outer[i], outer[j], inner[j], inner[i]], np.array((0, self.way, 0.0)), high, .35 * min(wide, high - low), low - .4)

    def turned(self, skin, spot, outline, sides=24):
        """A turned boss at `spot`: ((height, radius), ...)."""
        self.model.add(skin, lathe(self.at([spot])[0], (0, self.way, 0), outline, sides, (2.0, 40.0)))

    def line(self, spots, wide=.45, high=0.0, skin="dark"):
        """A fine engraved line, drawn as a low dark wire."""
        path = self.at(spots, high)
        self.model.add(skin, sweep(path, 1.0, np.array(((-wide, -.3), (wide, -.3), (0, .16), (-wide, -.3))), (.1, 40.0), up=(0, self.way, 0)))


def triangle(x, y, size, way):
    """An equal-sided triangle about (x, y) pointing `way`."""
    turn = np.arctan2(way[1], way[0]) + np.radians((0, 120, 240))
    return np.column_stack([x + size * np.cos(turn), y + size * np.sin(turn)])


def studded(hung, x, y, size, way, high):
    """A triangle plate in a dark groove with a turned stud in its middle."""
    hung.plate("dark", triangle(x, y, size * 1.16, way), high + .2)
    hung.plate("bronze", triangle(x, y, size, way), high + 1.2, tint=1.05)
    unit_size = size * .857
    hung.turned("copper", (x, y), ((high, .36 * unit_size), (high + 1.8, .36 * unit_size), (high + 2.2, .3 * unit_size), (high + 1.5, .24 * unit_size), (high + 1.6, .2 * unit_size), (high + 2.6, .15 * unit_size), (high + 3.0, .01)), 16)


def glyph(hung, x, y, size, turn, high):
    """The gate-shaped rune between two quotes, turned by `turn` degrees."""
    way = np.radians(turn)
    spin = np.array(((np.cos(way), np.sin(way)), (-np.sin(way), np.cos(way))))
    for line in (((-.5, .6), (-.4, -.55)), ((-.75, -.55), (.75, -.55)), ((.4, -.55), (.5, .6)), ((-1.3, -.2), (-1.1, .1)), ((1.3, -.2), (1.1, .1))):
        hung.line(np.array(line) * size @ spin + (x, y), .55, high)


def wide_front(hung):
    """What stands on the wide banner: the head rail, the sixfold plate and its boss, four studded triangles, the tails' bars."""
    hung.plate("bronze", ((0, 0), (112, 0), (112, 26), (0, 26)), 1.6, tint=1.1)
    hung.framed("gold", ((0, 0), (112, 0), (112, 27), (0, 27)), 2.6, 3.4)
    for line in (((10, 7), (22, 18), (36, 18), (40, 7), (28, 7)), ((52, 6), (50, 12), (64, 12), (60, 19)), ((72, 15), (82, 6), (94, 7), (96, 19), (84, 18))):
        hung.line(line, .5, 1.6)
    hung.framed("bronze", HEXAGON, 3.0, 2.6)
    small = 56 + (np.array(HEXAGON) - 56) * .87
    small[:, 1] = 90 + (np.array(HEXAGON)[:, 1] - 90) * .87
    hung.plate("dark", small, .6)
    smaller = np.column_stack([56 + (small[:, 0] - 56) * .93, 90 + (small[:, 1] - 90) * .93])
    hung.framed("copper", smaller, 3.2, 3.6)
    hung.plate("bronze", smaller, 1.8, tint=1.08)
    hung.turned("copper", (56, 88), ((1.4, 21.5), (3.4, 21.5), (4.2, 20.5), (3.6, 17.5), (2.6, 16.6), (2.6, 16.0), (4.4, 15.4), (4.8, 14.2), (4.0, 12)), 40)
    hung.turned("gold", (56, 87), ((3.6, 12.2), (5.6, 11.8), (8.6, 10), (11, 6.8), (12.2, 3.4), (12.6, .01)), 32)
    for spot in ((41, 65), (74, 65), (35, 114), (77, 114)):
        hung.model.add("gold", rivet(hung.at([spot], 1.8)[0], (0, hung.way, 0), 2.0, 12))
    turn = np.linspace(np.radians(218), np.radians(322), 13)
    hung.line(np.column_stack([56 + 27 * np.cos(turn), 88 + 27 * np.sin(turn)]), .5, 1.8)
    for x, y, turned in ((56, 125, 0), (26, 90, 90), (87, 90, -90)):
        glyph(hung, x, y, 6.0 if turned == 0 else 4.0, turned, 1.8)
    for x, y, way in TRIANGLES:
        studded(hung, x, y, 7.6, way, .6)
    hung.plate("bronze", ((18.5, 168), (93.5, 168), (93.0, 171), (19.0, 171)), 1.2)
    for side in (1, -1):
        for y in (194, 201, 208, 213):
            first, last = 28 - (224 - y) * 28 / 149 + 1.2, 28 + (224 - y) * .5 - 1.6
            ends = np.array(((first, y), (last, y)), float)
            ends[:, 0] = ends[:, 0] if side > 0 else 112 - ends[:, 0]
            hung.line(ends, .8, 0, "copper")
        studded(hung, 34 if side > 0 else 78, 181, 3.6, (0, 1), .1)


def wide_banner(shell):
    """The wide banner: a swallowtailed sheet, worked alike on both sides."""
    model = Joiner(seed=31, vary=.05)
    spots = np.array(SHEET, float)
    model.lay("sheet", shaped, np.column_stack([spots[:, 0] / 112 * 96 - 48, 96 - spots[:, 1] / 224 * 192]), -1.2, 1.2, axis=1, bevel=.5, crease=25.0, upright=True)
    for way in (-1, 1):
        wide_front(Hanging(model, (112, 224), (48, 96), way))
    return evened(model, 12.0)


def clipped(spots, margin=.7):
    """The convex outline `spots` cut off where the narrow banner's sheet tapers to its point."""
    for side in (1, -1):
        kept = []
        inside = [32 - side * (x - 32) - 32 * (y - 124) / 124 - margin for x, y in spots]
        for (spot, deep), (after, next_deep) in zip(zip(spots, inside), zip([*spots[1:], spots[0]], [*inside[1:], inside[0]])):
            if deep >= 0:
                kept.append(tuple(spot))
            if (deep >= 0) != (next_deep >= 0):
                share = deep / (deep - next_deep)
                kept.append(tuple(np.add(spot, share * np.subtract(after, spot))))
        spots = kept
    return spots


def narrow_front(hung):
    """What stands on the narrow banner: bright strips between copper bands, two studded triangles and a sixfold boss in rings."""
    for left, right in STRIPS:
        hung.plate("gold", clipped(((left, 0), (right, 0), (right, 238), (left, 238))), 1.0)
    for x in (4, 22.5, 41.5, 60):
        hung.plate("copper", clipped(((x - 2.4, 0), (x + 2.4, 0), (x + 2.4, 230), (x - 2.4, 230))), .6)
    for y in (172, 184, 196, 208, 220):
        hung.line(((30, y), (34, y), (34, y + 7), (30, y + 7), (30, y)), .35, 1.0)
    for radius in (22.5, 30.0):
        turn = np.linspace(0, 2 * np.pi, 41)
        hung.model.add("copper", sweep(hung.at(np.column_stack([32 + radius * np.cos(turn), 86 + radius * np.sin(turn)]), 1.0), .55, 5, (.1, 40.0)))
    turn = np.radians(np.arange(30, 390, 60))
    six = np.column_stack([32 + 13 * np.cos(turn), 86 + 13 * np.sin(turn)])
    hung.plate("dark", six, 1.5)
    hung.framed("bronze", six, 2.4, 3.0)
    hung.turned("copper", (32, 86), ((1.2, 7.4), (3, 7.4), (3.4, 6.4), (2.6, 5.4), (2.6, 4.6), (4, 4.2), (5.2, 2.8), (5.8, .01)), 20)
    studded(hung, 33, 26, 22, (0, 1), .9)
    studded(hung, 32, 150, 22, (0, -1), .9)


def narrow_banner(shell, sides):
    """A narrow banner: a pointed sheet worked on the `sides` that are seen."""
    model = Joiner(seed=32, vary=.05)
    model.lay("sheet", shaped, ((-32, 128), (32, 128), (32, 0), (0, -128), (-32, 0)), -1.2, 1.2, axis=1, bevel=.5, crease=25.0, upright=True)
    for way in sides:
        narrow_front(Hanging(model, (64, 248), (32, 128), way))
    return evened(model, 12.0)


def engraved(model, corners, way, seed):
    """Square-cornered channels on a triangular plate, as every dwarven plate has them, running along its first side."""
    rng, middle = np.random.default_rng(seed), corners.mean(0)
    along = unit(corners[1] - corners[0])
    up = np.cross(way, along)
    reach = np.linalg.norm(corners - middle, axis=1).mean() * .5
    for _ in range(7):
        spot, line = rng.uniform(-.55, .55, 2) * reach, []
        for turn in range(4):
            line.append(spot.copy())
            spot = np.clip(spot + np.array(((1, 0), (0, 1))[turn % 2]) * rng.choice((-1, 1)) * rng.uniform(.3, .8) * reach, -.62 * reach, .62 * reach)
        path = np.array([middle + along * a + up * b for a, b in line])
        model.add("dark", sweep(path + way * .72, 1.0, np.array(((-.24, -.12), (.24, -.12), (0, .06), (-.24, -.12))), (.1, 20.0), up=way))


def sphere(shell):
    """The sphere: a beveled plate on every facet, dark seams between them, and a copper stud on every corner."""
    model = Joiner(seed=33, vary=.07)
    center = (shell.points.min(0) + shell.points.max(0)) / 2
    for number, face in enumerate(shell.faces):
        corners = shell.points[face]
        way = unit(np.cross(corners[1] - corners[0], corners[2] - corners[0]))
        way = way * np.sign(way @ (corners.mean(0) - center))
        plate(model, "dark", corners, way, .02, .01, -.8)
        plate(model, "bronze", shrunk(corners, .5), way, .7, .35, -.3)
        engraved(model, corners, way, number)
    for spot in np.unique(shell.points.round(2), axis=0):
        model.add("copper", rivet(spot + unit(spot - center) * .1, spot - center, 1.25, 10))
    return model


SKINS = {"sheet": partial(material, BRONZE, (96, 68, 26), 1, 1024, .45), "bronze": partial(material, BRONZE, (146, 96, 30), 2, 1024, .35), "gold": partial(material, BRONZE, (178, 134, 48), 3, 1024, .25),
         "copper": partial(material, BRONZE, (122, 66, 28), 4, 512, .3), "dark": partial(material, BRONZE, (46, 32, 14), 5, 512, .3)}
LOOKS = dict.fromkeys(SKINS, Look(True, glossiness=60, specular=1.0, mirror=.5))
FAMILY = Family("dwarven_banners", {"dr_bnr1b": wide_banner, "dr_bnr2a": partial(narrow_banner, sides=(-1, 1)), "dr_bnr2b": partial(narrow_banner, sides=(-1, 1)), "ball0000": sphere}, SKINS, LOOKS, reach=14.0, shade=.6, thin=.25)

if __name__ == "__main__":
    run(FAMILY, __doc__)
