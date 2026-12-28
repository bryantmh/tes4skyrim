"""Measure how the finished clothes lie on each other and on the head, every pairing on every body.

    python assets/redguard/visual_overhaul/wardrobe/check.py [--output <folder>] [--least .15]

See: docs/commentary/assets_redguard_visual_overhaul.md#clothes-layers
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
import sys

import numpy as np
from scipy.spatial import cKDTree

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent)]

from asset_convert.character.worn import HEAD_HIGH
from asset_convert.nif.render_shapes import points_of, shapes_of, triangles_of
from asset_convert.nif.sse_nif import read_nif
from asset_convert.sources import output_files
from core.heavy_lock import hold_heavy_lock
from overhaul_build import OUTPUT
from wardrobe.build import MESHES, WARDROBE, outward, samples
from wardrobe.figure import TURNS, body_shapes
from wardrobe.layers import TUCKED, blouses, layer_of, off_skin, wide_sleeved

#: The rows (a unit high) and columns of the maps the depths of clothes are compared in, and rows left out at an edge.
ROWS, COLUMNS, EDGE = 126, 60, 2
#: Where the hand begins down the arm: past it nothing is measured.
HAND = 35
#: The mark of a place without cloth, and the deepest under the skin outer cloth counts: farther in is a split's far side.
NOWHERE, LEAST = -99.0, -.8
#: The bodies: a letter for the sex and an end of the weight slider.
BODIES = [(sex, weight) for sex in "mf" for weight in (0, 1)]


def cloth_of(folder, name, sex, weight):
    """(points, triangles) of a garment's own cloth with the ground at 0."""
    shape = shapes_of(read_nif(output_files.read_bytes(folder / MESHES / f"{name}_{sex}_{weight}.nif")))[0]
    return np.asarray(points_of(shape), float) + (0, 0, HEAD_HIGH), np.asarray(triangles_of(shape))


def outermost(tube, points, sex, weight):
    """The farthest any of a garment's `points` lies off the skin of a tube, by its row and direction; NOWHERE for none."""
    out = np.full((ROWS, COLUMNS), NOWHERE)
    row, turn, off, _, on = off_skin(tube, points, sex == "f", weight)
    held = on & (row >= 0) & (row < (HAND if tube == "arm" else ROWS)) & (off > -4)
    np.maximum.at(out, (np.floor(row[held]).astype(int), np.floor(turn[held] * COLUMNS / TURNS).astype(int) % COLUMNS), off[held])
    return out


def through(inner, outer, least):
    """(how many places the `inner` map lies more than `least` outside the `outer`, the most it does), its edges left out."""
    held = outer > LEAST
    for step in range(1, EDGE + 1):
        held &= (np.roll(outer, step, 0) > LEAST) & (np.roll(outer, -step, 0) > LEAST)
        held &= (np.roll(outer, step, 1) > LEAST) & (np.roll(outer, -step, 1) > LEAST)
    over = np.where(held & (inner > LEAST), inner - outer, -1.0)
    return int((over > least).sum()), float(over.max()), int(np.argwhere(over == over.max())[0][0])


def in_head(points, head, tris):
    """How deep in the head's skin each of `points` lies, below zero outside."""
    ways = outward(head, tris)
    gap, near = cKDTree(head).query(points)
    return np.where(gap < 4, -((points - head[near]) * ways[near]).sum(1), -9)


def on_body(folder, least, who):
    """The report's lines for one body."""
    sex, weight = who
    names = [name for name, garment in WARDROBE.items() if sex in garment.people]
    dense = {name: samples(*cloth_of(folder, name, sex, weight)) for name in names}
    layer, out = {name: layer_of(WARDROBE[name]) for name in names}, []
    trunk, leg, arm = ({name: outermost(tube, dense[name], sex, weight) for name in names} for tube in ("trunk", "leg", "arm"))
    slots = {name: WARDROBE[name].slot for name in names}

    def tell(kind, inner, outer, maps):
        """One pairing's line, if anything shows through."""
        count, most, row = through(maps[inner], maps[outer], least)
        if count:
            out.append((kind, inner, outer, f"{sex}{weight}", count, round(most, 2), row))

    for top in (name for name in names if slots[name] == 32):
        for bottom in (name for name in names if slots[name] == 49 and 49 not in WARDROBE[top].hides):
            inner, outer = (top, bottom) if layer[top] == TUCKED else (bottom, top)
            tell("waist", inner, outer, trunk)
        for glove in (name for name in names if slots[name] == 33):
            tell("wrist", *((glove, top) if wide_sleeved(dense[top], sex == "f", weight) else (top, glove)), arm)
    for boot in (name for name in names if slots[name] == 37):
        for bottom in (name for name in names if slots[name] == 49 and WARDROBE[name].legs):
            over = blouses(dense[bottom], sex == "f", weight) and dense[boot][:, 2].max() < 45
            tell("shin", *((boot, bottom) if over else (bottom, boot)), leg)
    return out + heads(dense, slots, least, who)


def heads(dense, slots, least, who):
    """The lines for what lies in the head's skin."""
    sex, weight = who
    out = []
    for shape in (shape for shape in body_shapes(sex == "f", weight) if b"ead" in shape.name):
        head, tris = np.asarray(points_of(shape), float) + (0, 1.5475, 0), np.asarray(triangles_of(shape))
        for name in (name for name in dense if slots[name] in (32, 44, 31, 42, 35)):
            deep = in_head(dense[name][dense[name][:, 2] > 108], head, tris)
            if (deep > least).any():
                out.append(("head", name, "", f"{sex}{weight}", int((deep > least).sum()), round(float(deep.max()), 2), 0))
    return out


def main():
    """Print every pairing in which something shows through, the worst first."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=OUTPUT, type=Path, help="Loose mod directory")
    parser.add_argument("--least", default=.15, type=float, help="Units that count")
    args = parser.parse_args()
    hold_heavy_lock("Redguard clothes check")
    with ProcessPoolExecutor(len(BODIES)) as pool:
        lines = [line for part in pool.map(partial(on_body, args.output, args.least), BODIES) for line in part]
    for line in sorted(lines, key=lambda line: (line[0], -line[4])):
        print(*line, sep="\t")
    print(f"{len(lines)} pairings show through")


if __name__ == "__main__":
    main()
