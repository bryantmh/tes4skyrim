"""Build the palace chandelier: a cross of heavy planks joined by mitered corner pieces, hung on four ropes."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, material
from parts import sweep
from remodel import Family, Look, run
from scans import Stuff
from skins import rope_skin
from timbers import hewn

WOOD = Stuff("Wood062", .5, relief=2.4, contrast=1.6, gloss=.22, hue=.25)
LOW, HIGH = -288.0, -256.0


def corner_piece(model, across, along):
    """The piece closing one corner of the cross, its ends cut square against the two arms."""
    inner = np.array(((-48.3, 144), (-64, 128), (-96, 96), (-128, 64), (-144, 48.3)))
    outer = np.array(((-48.3, 191.4), (-80, 191.4), (-135.6, 135.6), (-191.4, 80), (-191.4, 48.3)))
    rings = []
    for a, b in zip(inner, outer):
        a, b = a * (across, along), b * (across, along)
        rings.append([(*a, LOW + 1), (*b, LOW + 1), (*b, HIGH - 1), (*a, HIGH - 1)])
    model.lay("wood", hewn, np.array(rings), bevel=2.6, worn=.5, tile=150.0)
    for share in (.13, .87):
        spot = (outer[1] * .5 + inner[1] * .5) if share < .5 else (outer[3] * .5 + inner[3] * .5)
        model.rivets("iron", [(spot[0] * across, spot[1] * along, HIGH - 1)], (0, 0, 1), 4.0)


def rope(model, across, along):
    """One rope: round the corner piece, knotted on itself, and up to the ring."""
    foot, top = np.array((118.0 * across, 118 * along, HIGH)), np.array((5.0 * across, 5 * along, -5))
    way = (top - foot) / np.linalg.norm(top - foot)
    side, up, turn = np.array((across, along, 0)) / np.sqrt(2), np.array((0, 0, 1.0)), np.linspace(0, 2 * np.pi, 17)
    middle = np.array((116.0 * across, 116 * along, (LOW + HIGH) / 2))
    loop = middle + 33 * np.cos(turn)[:, None] ** 3 * side + 22 * np.sign(np.sin(turn))[:, None] * np.abs(np.sin(turn))[:, None] ** .6 * up
    model.add("rope", sweep(loop, 4.6, 8, (1.0, 26.0)))
    model.add("rope", sweep(np.linspace(foot + way * 4, top, 6), 5.2, 9, (1.0, 30.0)))
    coil = np.linspace(0, 6 * np.pi, 34)
    normal = np.cross(way, side) / np.linalg.norm(np.cross(way, side))
    other = np.cross(way, normal)
    model.add("rope", sweep(foot + way * (12 + 1.5 * coil)[:, None] + 7.6 * (np.cos(coil)[:, None] * normal + np.sin(coil)[:, None] * other), 3.6, 7, (1.0, 22.0)))


def chandelier(shell):
    """The whole chandelier."""
    model = Joiner(seed=15, vary=.1)
    for low in (-48, -16, 16):
        model.box("wood", (-192, low + .3, LOW), (192, low + 31.7, HIGH), 0, bevel=2.4, stations=9, worn=.6, tile=150.0)
        for start, end in ((-192, -48.4), (48.4, 192)):
            model.box("wood", (low + .3, start, LOW + .6), (low + 31.7, end, HIGH - .6), 1, bevel=2.4, stations=5, worn=.6, tile=150.0)
    for x, y in ((x, y) for x in (-1, 1) for y in (-1, 1)):
        corner_piece(model, x, y)
        rope(model, x, y)
    for x in (-170, -60, 60, 170):
        model.rivets("iron", [(x, y, HIGH) for y in (-32, 0, 32)] + [(y, x, HIGH - .6) for y in (-32, 0, 32)], (0, 0, 1), 3.4)
    turn = np.linspace(0, 2 * np.pi, 21)
    model.add("iron", sweep(np.column_stack([11 * np.cos(turn), 0 * turn, 11 * np.sin(turn) - 12]), 2.8, 9, (.4, 40.0)))
    coil = np.linspace(0, 8 * np.pi, 44)
    model.add("rope", sweep(np.column_stack([12.4 * np.cos(coil), 12.4 * np.sin(coil), -30 + .95 * coil]), 4.2, 7, (1.0, 26.0)))
    return model


SKINS = {"wood": partial(material, WOOD, (74, 34, 16), 1), "rope": partial(rope_skin, 512), "iron": partial(material, Stuff("Metal023", .5, relief=1.0, contrast=.9, gloss=.42, hue=.3), (52, 48, 46), 3, 256)}
LOOKS = {"wood": Look(glossiness=20, specular=.3), "rope": Look(glossiness=8, specular=.08), "iron": Look(glossiness=40, specular=.7)}
FAMILY = Family("palace_chandelier", {"pichndlr": chandelier}, SKINS, LOOKS, reach=40.0, shade=.6, thin=(1.2, 2.4, 4.0, 4.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
