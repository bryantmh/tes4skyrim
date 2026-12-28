"""Build the amulet that is N'Gasta's soul gem: a jade dragon curled in its own wings round a cut red stone it holds in its claws."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from cage_sculpt import along, smoothstep, spline
from ingredients.build import red_depth
from remodel import Family, Look, Model
from statue import Statue, inside, run

CUBES = "textures/cubemaps/".replace("/", chr(92))
#: The stone's middle and its turn in the setting, in degrees.
STONE, TURN = np.array((-.2, -.76)), 9.0
#: Half a turn about z.
HALF = np.diag((-1.0, -1.0, 1.0))
#: The dragon's neck and skull from its shoulders to its snout, with their radii, and the line of its mouth.
NECK = ((-.1, -4.0, .0), (.45, -4.2, .2), (.95, -3.85, .32), (1.3, -3.25, .40), (1.75, -2.75, .42), (2.15, -2.3, .42))
MUZZLE = ((2.15, -2.3, .40), (2.5, -1.85, .36), (2.8, -1.4, .30), (2.98, -1.08, .26))
MOUTH = ((2.02, -1.72, .52), (2.34, -1.42, .52), (2.62, -1.12, .50), (2.86, -.86, .40))
HORNS = (((2.3, -2.85, .62), (2.75, -3.05, .66), (3.15, -2.98, .52), (3.4, -2.72, .36)), ((2.62, -2.42, .52), (3.0, -2.5, .54), (3.3, -2.34, .42), (3.46, -2.08, .3)))
#: The crest down the back of its neck, as (root, tip) places.
CREST = (((.0, -4.3), (-.2, -4.9)), ((.55, -4.45), (.68, -5.3)), ((1.0, -4.3), (1.2, -5.08)), ((1.45, -3.95), (1.84, -5.3)), ((1.8, -3.45), (2.3, -4.2)))
#: The tail, from behind the stone to its fluke, and the fluke's outline.
TAIL = ((-2.7, 1.75, .12), (-2.35, 1.35, .36), (-1.6, 1.22, .55), (-.75, 1.42, .58), (-.28, 2.0, .54), (-.45, 2.65, .5), (-1.0, 3.2, .4), (-1.5, 3.8, .16), (-1.95, 4.7, -.1), (-2.26, 5.85, -.55))
FLUKE = ((-2.28, 5.95), (-.95, 4.3), (.02, 3.52), (-.9, 3.58), (-1.35, 3.72), (-1.85, 3.42), (-2.7, 2.62), (-2.2, 4.0))
#: Each folded wing: its arm and finger bones from shoulder to claw, and the wrists its membrane is stretched from.
BONES = (((-.7, -3.7, .1), (-.95, -4.8, .05), (-1.15, -5.65, -.2)), ((-1.15, -5.65, -.2), (-2.35, -4.72, .05), (-3.45, -3.05, .05), (-3.95, -2.45, -.25)),
         ((1.95, -4.1, .1), (2.75, -4.4, .02), (3.42, -4.45, -.2)), ((3.42, -4.45, -.2), (3.55, -3.1, .05), (3.65, -1.6, .02), (3.95, -.75, -.3)))
FINGERS = ((((-3.45, -2.95), (-3.72, -1.4), (-3.7, .1), (-3.88, 1.1)), ((-2.95, -3.05), (-3.2, -1.2), (-3.05, .9), (-2.3, 2.5)), ((-2.3, -3.4), (-2.72, -2.2), (-2.75, .1), (-2.2, 1.0))),
           (((3.55, -1.5), (3.1, .2), (2.75, 1.6), (1.95, 2.8)), ((3.3, -1.0), (2.65, .9), (1.7, 2.1), (.7, 2.75)), ((2.75, -.55), (2.3, 1.05), (1.2, 1.95), (.1, 2.6))))
#: The claws as (knuckle, joint, tip on the stone).
CLAWS = (((2.5, .78, .22), (2.0, .92, .72), (1.38, .62, .74)), ((2.62, .45, .22), (2.02, .52, .86), (1.3, .24, .86)), ((2.62, .1, .22), (2.02, .12, .86), (1.36, -.12, .86)), ((2.5, -.25, .2), (2.05, -.3, .68), (1.5, -.42, .78)),
         ((-2.35, -3.0, .22), (-2.3, -2.55, .78), (-1.95, -1.98, .84)), ((-2.0, -3.25, .22), (-1.9, -2.72, .88), (-1.6, -2.1, .94)), ((-1.6, -3.4, .22), (-1.5, -2.88, .88), (-1.28, -2.25, .94)), ((-1.2, -3.5, .2), (-1.1, -3.0, .76), (-.92, -2.42, .88)))


def setting(brush):
    """The hollow that holds the stone, with a raised collar round it."""
    x, y, z = brush.points.T
    out = np.hypot(x - STONE[0], y - STONE[1])
    brush.ball((*STONE, .55), (2.52, 2.52, 1.1), k=.05, carve=True)
    turn = np.linspace(0, 2 * np.pi, 48)
    brush.tube(np.column_stack([STONE[0] + 2.62 * np.cos(turn), STONE[1] + 2.62 * np.sin(turn), np.full(48, .2)]), .17, k=.12)
    brush.swell(.035 * smoothstep(.5, .1, np.abs(out - 2.62)) * np.sin(np.arctan2(y - STONE[1], x - STONE[0]) * 44) * (z > .1))


def wings(brush):
    """The folded wings: round arm and finger bones over membranes hollowed between them and creased toward the edge."""
    flat = np.column_stack([brush.points[:, :2], np.zeros(len(brush.points))])
    out = np.hypot(*(brush.points[:, :2] - STONE).T)
    free = smoothstep(2.75, 3.0, out) * smoothstep(-.5, -.2, brush.points[:, 2])
    for fingers in FINGERS:
        gaps = np.array([along(flat, spline(np.column_stack([np.array(path, float), np.zeros(4)]), steps=8))[1] for path in fingers])
        near = np.sort(gaps, 0)
        brush.swell(-.05 * free * smoothstep(.10, .55, near[0]) * smoothstep(1.3, .9, near[0]))
        brush.swell(.03 * free * smoothstep(1.2, .7, near[0]) * np.sin(9 * (near[1] - near[0]) + 2.2 * flat[:, 1]))
        for path in fingers:
            line = spline(np.array(path, float), steps=5)
            brush.tube(np.column_stack([line, np.linspace(.20, -.18, len(line))]), np.linspace(.17, .07, len(line)), k=.14)
    for bone in BONES:
        line = spline(np.array(bone, float), steps=6)
        brush.tube(line + (0, 0, .10), .22 + .05 * np.cos(np.linspace(0, 2 * np.pi, len(line))), k=.12)
    for wrist, tip in (((-1.15, -5.6, .0), (-1.05, -6.0, -.1)), ((-3.8, -2.7, .0), (-4.08, -2.32, -.1)), ((3.42, -4.45, 0), (3.62, -4.72, -.1)), ((3.85, -1.0, .0), (4.08, -.6, -.1))):
        brush.ball(wrist, (.27, .27, .27), k=.1)
        brush.tube((wrist, tip), (.17, .03), k=.05, smooth=False, material=.8)


def tail(brush):
    """The tail curling over the stone's rim to a finned, barbed fluke."""
    x, y, z = brush.points.T
    fluke = np.maximum(np.abs(z + .28 + .06 * (y - 3.5)) - .15, -inside(brush.points[:, :2], (FLUKE,)))
    near = np.flatnonzero(fluke < 1)
    brush.clay.blend(near, fluke[near] * brush.size, .05 * brush.size)
    line = spline(np.array(TAIL, float), steps=8)
    brush.tube(line, np.interp(np.linspace(0, 1, len(line)), (0, .25, .5, .75, 1), (.42, .44, .36, .22, .04)), k=.08)
    place, gap = along(brush.points.astype(float), line)
    brush.swell(.035 * smoothstep(.65, .45, gap) * smoothstep(6.6, 5.6, place) * (np.abs(np.sin(place * 8.5)) ** .6 - .5))
    ribs = np.abs(np.sin((x * .83 + y * .55) * 9)) ** 3
    brush.swell(.04 * ribs * smoothstep(3.6, 3.9, y) * smoothstep(.12, .25, gap) * smoothstep(1.2, .9, gap))


def neck(brush):
    """The scaled neck with its crest of spines, and the skull: brows, sunken eyes, nostrils, an open lip, swept horns."""
    brush.tube(NECK, (.42, .52, .56, .55, .54, .46), k=.12)
    brush.tube(MUZZLE, (.46, .37, .30, .24), k=.10)
    for root, tip in CREST:
        brush.tube([(*root, .15), ((root[0] + tip[0]) / 2, (root[1] + tip[1]) / 2, .02), (*tip, -.35)], (.26, .17, .03), k=.09, material=.35)
    for horn in HORNS:
        line = spline(np.array(horn, float), steps=6)
        brush.tube(line, np.linspace(.21, .03, len(line)), k=.06, material=.8)
        place, gap = along(brush.points.astype(float), line)
        brush.swell(.022 * smoothstep(.3, .2, gap) * np.sin(place * 34))
    brush.tube(((1.72, -2.42, .82), (2.1, -2.1, .86), (2.42, -1.78, .74)), (.12, .15, .07), k=.06)
    brush.ball((1.98, -1.98, .72), (.17, .15, .13), k=.04, carve=True)
    brush.ball((2.0, -1.99, .69), (.12, .11, .10), k=.01, material=1.0)
    brush.tube(((1.85, -1.86, .60), (2.12, -1.72, .60), (2.4, -1.48, .56)), (.10, .11, .08), k=.05)
    brush.tube(MOUTH, .055, k=.03, carve=True)
    brush.tube(np.array(MOUTH) + (.05, .10, -.12), (.10, .11, .11, .09), k=.05)
    brush.ball((2.78, -1.16, .52), (.06, .09, .06), k=.03, carve=True)
    for place in np.linspace(.15, .9, 6):
        spot = np.array([np.interp(place, (0, 1 / 3, 2 / 3, 1), column) for column in np.array(MOUTH).T])
        brush.tube((spot + (.0, -.02, .04), spot + (.03, .08, -.02)), (.04, .012), k=.01, smooth=False, material=1.0)


def scales(brush):
    """Overlapping scales on the neck and cheeks, smaller toward the snout."""
    line = spline(np.array(NECK, float), steps=8)
    place, gap = along(brush.points.astype(float), line)
    side = np.cross(np.gradient(line, axis=0), (0, 0, 1.0))
    nearest = np.clip((place / max(place.max(), 1e-6) * (len(line) - 1)).astype(int), 0, len(line) - 1)
    across = np.einsum("ij,ij->i", brush.points - line[nearest], side[nearest] / np.linalg.norm(side[nearest], axis=1)[:, None])
    row, best = place / .19, np.zeros(len(place))
    for shift in (0.0, .5):
        a, b = np.mod(row + shift, 1) - .5, np.mod(across / .21 + shift, 1) - .5
        best = np.maximum(best, np.clip(1 - 4.2 * b ** 2 - 3.2 * (a + .1) ** 2, 0, 1) ** .7)
    brush.swell(.065 * (best - .45) * smoothstep(.78, .6, gap) * smoothstep(3.6, 2.9, place) * smoothstep(-.2, .1, brush.points[:, 2]))


def claws(brush):
    """The two four-fingered hands: knuckled fingers bent over the stone's rim, and long nails lying on it."""
    brush.ball((2.72, .3, .1), (.42, .62, .36), k=.12)
    brush.ball((-1.8, -3.45, .1), (.72, .40, .36), k=.12)
    for knuckle, joint, tip in np.array(CLAWS):
        middle = joint + (tip - joint) * .42
        brush.tube((knuckle, joint, middle), (.17, .15, .11), k=.05)
        brush.ball(joint, (.17, .17, .15), k=.05)
        brush.tube((middle - (tip - joint) * .05, middle + (tip - middle) * .5 + (0, 0, .10), tip), (.10, .08, .015), k=.02, material=1.0)


def turned(stroke):
    """`stroke` drawn half round: the source lies with its tail toward -y, and every place here has it toward +y."""
    return partial(half_round, stroke)


def half_round(stroke, brush):
    """Work `stroke` on the brush turned half round about z."""
    stroke(brush.local((0, 0, 0), HALF))


def tones(points):
    """(membrane, polish, shade): the wings' skin a deeper green than the bones, and a dark hollow behind the stone."""
    points = points @ HALF
    x, y, _ = points.T
    flat = np.column_stack([x, y, 0 * x]).astype(float)
    ribs = [np.array(path, float)[:, :2] for path in (*FINGERS[0], *FINGERS[1], *BONES)]
    bone = np.min([along(flat, spline(np.column_stack([path, 0 * path[:, 0]]), steps=6))[1] for path in ribs], 0)
    body = np.min([along(flat, spline(np.array(path, float) * (1, 1, 0), steps=6))[1] for path in (NECK, MUZZLE, TAIL)], 0)
    out = np.hypot(x - STONE[0], y - STONE[1])
    return np.stack([smoothstep(.12, .3, bone) * smoothstep(.45, .65, body) * smoothstep(2.7, 2.95, out), 0 * x, .8 * smoothstep(2.5, 2.2, out) * (points[:, 2] < .55)], 1)


def cut_ring(radius, high, half):
    """Nine places round the stone (the last the first again), turned by `half` a facet."""
    turn = np.radians(TURN) + np.pi / 8 * (2 * np.arange(9) + half)
    return np.column_stack([STONE[0] + radius * np.cos(turn), STONE[1] + radius * np.sin(turn), np.full(9, high)])


def stone(shell):
    """The red stone, cut with an eight-sided table, two rings of facets and a girdle."""
    model, facets = Model(), []
    table, star, girdle, foot = cut_ring(1.42, 1.06, 0), cut_ring(1.98, .84, 1), cut_ring(2.5, .36, 0), cut_ring(2.44, .05, 0)
    for i in range(8):
        facets += [((*STONE, 1.06), table[i], table[i + 1]), (table[i], star[i], table[i + 1]), (star[i], girdle[i + 1], table[i + 1])]
        facets += [(star[i], girdle[i], girdle[i + 1]), (table[i], girdle[i], star[i]), (girdle[i], foot[i], foot[i + 1]), (girdle[i], foot[i + 1], girdle[i + 1])]
    corners = np.array([np.array(facet) for facet in facets])
    way = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    back = np.einsum("ij,ij->i", way, corners.mean(1) - (*STONE, 0)) < 0
    corners[back], way[back] = corners[back][:, ::-1], -way[back]
    corners, way = corners @ HALF, way @ HALF
    normal = np.repeat((way / np.linalg.norm(way, axis=1)[:, None])[:, None], 3, 1)
    uv = (corners[..., :2] + STONE) / 5.6 + .5
    model.add("ruby", np.dstack([corners, normal, uv]).reshape(-1, 8), np.repeat(.88 + .12 * np.cos(np.arange(len(corners)) * 2.4), 3))
    return model


STONES = Family("amulet", {"rgitem11": stone}, {"ruby": red_depth}, {"ruby": Look(glossiness=110, specular=1.6, mirror=.3, cube=CUBES + "ore_steel_e.dds", glow=.3)}, reach=2.0, shade=.35)
JADE = {"paint": "jade", "cube": CUBES + "ore_steel_e.dds", "glossiness": 80, "specular": 1.1}
STATUES = {"rgitem11": Statue(tuple(turned(stroke) for stroke in (setting, wings, tail, neck, scales, claws)), tones, rounding=.09, size=20.0, triangles=9000, texture=1024, detail=.9, reach=60.0, fittings=STONES, **JADE)}

if __name__ == "__main__":
    run("amulet", STATUES, __doc__)
