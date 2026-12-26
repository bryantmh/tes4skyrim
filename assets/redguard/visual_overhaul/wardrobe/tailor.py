"""Cutting and sewing: cloth and leather laid over a person's body, with hems, seams, folds and the stuff they are made of.

Places are in Skyrim's units with the ground at 0; his right is +x, his front +y.
See: docs/commentary/assets_redguard_visual_overhaul.md#wardrobe
"""
from functools import lru_cache

import numpy as np

from asset_convert.character.worn import resting
from cage_sculpt import along, smoothstep
from grain import soft, srgb
from wardrobe.figure import beside, cut_on, whose

#: How deep inside an open edge the cloth's own inner side is made; farther in only skin would see it.
HOLLOW = 4.0
#: The same for what is worn open over bare skin: its whole inner side shows when it lies on the ground.
LINED = 60.0
#: The least thickness of cloth: thinner edges pinch together, and what is worn over a thinner one tears it.
STOUT = .9
#: How far under a cloth what it covers ends, and how far above it that is pressed down from.
PRESSED, REACHED = .2, 3.5
#: The nearest to the skin any cloth lies above the waist: closer, the skin came through on the heavy bodies.
LEAST = .6
#: The same for men, whose backs grow wide with their weight, and on everyone's shoulders.
BROAD = 1.15
#: How round the edge of a cloth is.
RIM = .38
#: The nearest to the skin that cloth is pressed: thinner than this it would tear.
PRESSED_TO = 1.15
#: How far from the cloth its distance is still told, which the mesher goes by when it leaves out empty blocks.
REACH = 45.0


@lru_cache(None)
def limb(kind, female=False):
    """The middle line of the right "arm" (shoulder, elbow, wrist, fist) or "leg" (hip, knee, ankle)."""
    bones = {"arm": ("NPC R UpperArm [RUar]", "NPC R Forearm [RLar]", "NPC R Hand [RHnd]"),
             "leg": ("NPC R Thigh [RThg]", "NPC R Calf [RClf]", "NPC R Foot [Rft ]")}[kind]
    line = [resting(female)[bone][0] for bone in bones]
    if kind == "arm":
        line.append(line[2] + 9 * (line[2] - line[1]) / np.linalg.norm(line[2] - line[1]))
    return np.array(line)


def half(points):
    """`points` with both sides laid on his right."""
    return np.column_stack([np.abs(points[:, 0]), points[:, 1:]])


def down_arm(points, female=False):
    """(how far down from the shoulder, how far from the middle of the arm) of places on either arm."""
    return along(half(points), limb("arm", female))


def down_leg(points, female=False):
    """(how far down from the hip, how far from the middle of the leg) of places on either leg."""
    return along(half(points), limb("leg", female))


def ahead(x, z, ease, soften=1.2, female=None, behind=False):
    """How far ahead (or `behind`) of the middle cloth lies at (x, z), `ease` clear of the skin."""
    way = np.linspace(0, 30, 301) * (-1 if behind else 1)
    clear = beside(np.column_stack([np.full(len(way), x), way, np.full(len(way), z)]), female, soften) - ease
    return float(way[len(clear) - 1 - np.argmax(clear[::-1] < 0)]) if (clear < 0).any() else 0.0


def sat_on(spot, ease, **how):
    """The place on the cloth at `spot`, (across, height)."""
    return np.array((spot[0], ahead(*spot, ease, **how), spot[1]))


def around_leg(place, turn, ease, soften=2.4, female=None):
    """The spot on his right leg `place` units down from the hip, `turn` degrees from his right to his front, `ease` clear of the skin."""
    hip, knee = limb("leg")[:2]
    middle = hip + (knee - hip) * place / np.linalg.norm(knee - hip)
    out = np.linspace(2, 14, 200)[:, None] * (np.cos(np.radians(turn)), np.sin(np.radians(turn)), 0) + middle
    return out[np.argmax(beside(out, female, soften) > ease)]


def rounded(points, middle, size):
    """How far places lie outside an egg of the half axes `size` about its `middle`."""
    off = (points - middle) / size
    far = np.linalg.norm(off, axis=1)
    return far * (far - 1) / np.maximum(np.linalg.norm(off / size, axis=1), 1e-6)


def joined(one, other, soft_by):
    """The distance to two shapes run together, the hollow between them filled over about `soft_by` units."""
    near = np.clip(.5 + .5 * (other - one) / soft_by, 0, 1)
    return other * (1 - near) + one * near - soft_by * near * (1 - near)


def belt(brush, off, wide, ease, material=.5, female=None, apart=-9.0, skin=None, wall=None, thick=.9):
    """A strap where `off` (units above its middle) is within half of `wide` and not `apart`, `thick` deep."""
    inside = np.maximum.reduce([np.abs(off) - wide / 2, np.abs(brush.points[:, 0]) - (18.5 if skin is None else 22), np.broadcast_to(apart, len(off))])
    edges = .10 * smoothstep(-.34, -.24, inside) - .06 * np.exp(-((inside + .30) / .07) ** 2)
    lay(brush, inside, ease + edges + .03 * soft(brush.points, .8, 291, 2), thick=thick, soften=2.4, female=female, material=material, k=.06, skin=skin, wall=wall)


def buckle(brush, spot, size, material=1.0, bar=.27):
    """A square metal buckle with its tongue at `spot`; `size` is how wide and how high, `bar` its bars' radius."""
    wide, high = size[0] / 2, size[1] / 2
    ring = [(spot[0] + sx * wide, spot[1] + .12, spot[2] + sz * high) for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    for start, end in zip(ring, ring[1:] + ring[:1]):
        brush.tube((start, end), bar, k=.08, smooth=False, material=material)
    brush.tube((spot + (-wide, .22, 0), spot + (wide + .1, .30, 0)), (.63 * bar, .48 * bar), k=.06, smooth=False, material=material)


def press(brush, outer, inside, thick, skin):
    """Press what lies on the `skin` down under a new cloth, whose surface is `outer` and outline `inside`."""
    under = np.minimum(outer + thick + PRESSED - .3 * np.clip(inside + 2, 0, 2), skin - PRESSED_TO)
    near = np.flatnonzero((inside < 0) & (outer < REACHED) & (outer > -6))
    brush.clay.dist[near] = np.maximum(brush.clay.dist[near], under[near] * brush.size)


def cornered(one, other, wide=RIM):
    """The distance to where two shapes overlap, the corner between their faces rounded off over `wide`."""
    return np.minimum(np.maximum(one, other) + wide, 0) + np.hypot(np.maximum(one + wide, 0), np.maximum(other + wide, 0)) - wide


def lay(brush, inside, ease, thick=.35, soften=1.2, female=None, material=0.0, k=.05, skin=None, hollow=HOLLOW, wall=None):
    """Lay cloth where `inside` (units, per point) is below zero, `ease` clear of the `skin`, its inner side made `hollow` deep.

    It goes no farther out than where `wall` is zero, and lies flat there.
    """
    high = brush.points[:, 2]
    ease = np.maximum(ease, LEAST * smoothstep(80, 87, high) + (BROAD - LEAST) * (smoothstep(99, 104, high) if whose() else smoothstep(80, 87, high)))
    skin, thick = beside(brush.points, female, soften) if skin is None else skin, max(thick, STOUT)
    outer = skin - ease if wall is None else np.maximum(skin - ease, wall)
    inner = outer + thick
    open_part = np.maximum(inner, -(inside + hollow))
    shape = cornered(cornered(outer, inside), -open_part)
    press(brush, outer, inside, thick, skin)
    near = np.flatnonzero(shape < REACH)
    if len(near):
        brush.clay.blend(near, (shape[near] * brush.size).astype(np.float32), k * brush.size, material=material)


def parts_told(brush, female=False, rise=0.0):
    """The first stroke of a garment: whose body it is cut on, and one cloth's color stops where the next begins."""
    cut_on(female, rise)
    brush.clay.melt = .001


def edge(inside, at, wide, high):
    """The height of a ridge `at` units in from the cloth's edge; below zero for a groove."""
    return high * np.exp(-((-inside - at) / wide) ** 2)


def hemmed(inside, fold=1.0):
    """The height of a hem: the turned edge a little thicker, with its line of stitches."""
    return .10 * smoothstep(-fold - .1, -fold + .1, inside) + edge(inside, fold, .12, -.10)


def stitched(gap, run, wide=.10, high=.06, pitch=.55):
    """The height of a line of stitches where `gap` is 0, one every `pitch` of `run`."""
    return high * np.exp(-(gap / wide) ** 2) * smoothstep(-.35, .35, np.sin(2 * np.pi * run / pitch))


def seamed(gap, high=.09, wide=.16):
    """The height of a sewn seam where `gap` is 0: a fine groove between two raised lips."""
    return high * (np.exp(-((np.abs(gap) - 1.9 * wide) / (1.3 * wide)) ** 2) - 1.4 * np.exp(-(gap / (.7 * wide)) ** 2))


def ringed(run, place, wide=.62):
    """The height of mail at places `run` round a limb and `place` along it, every other row of rings set between."""
    row = np.floor(place / (.62 * wide))
    across, up = np.mod(run / wide + .5 * np.mod(row, 2), 1) - .5, np.mod(place / (.62 * wide), 1) - .5
    return .16 * np.exp(-((np.hypot(across, .8 * up) - .34) / .13) ** 2)


def framed(points, way, across, lengthwise, seed, octaves=3):
    """Noise whose lumps are `across` wide along the direction `way` and `lengthwise` long the other ways."""
    way = np.asarray(way, float) / np.linalg.norm(way)
    side = np.cross(way, (0, 1, .1))
    side /= np.linalg.norm(side)
    return soft(points @ np.array([way, side, np.cross(way, side)]).T, (across, lengthwise, lengthwise), seed, octaves, .45)


def folds(points, way, across, lengthwise, deep, seed):
    """The height of loose folds that follow each other along `way`: round on top, creased in the valleys."""
    warped = points + .30 * across * np.column_stack([soft(points, 2.5 * across, seed + 50 + k, 2) for k in range(3)])
    lump = framed(warped, way, across, lengthwise, seed)
    return deep * (.75 * lump + .9 * np.sqrt(lump ** 2 + .012) - .30)


def pits(points, way, across, lengthwise, seed, strength=1.3):
    """0 to 1 in the hollows of the folds of the same numbers."""
    return np.clip(-strength * 2 * folds(points, way, across, lengthwise, .5, seed), 0, 1)


def pulled_from(points, spot, count, reach, deep, seed):
    """The height of tension folds that fan out from `spot` on the cloth and die out over `reach`."""
    off = points - np.asarray(spot, float)
    gap = np.linalg.norm(off, axis=1)
    turn = np.arctan2(off[:, 0], off[:, 2]) + .25 * soft(points, 6, seed, 2)
    return deep * smoothstep(.12 * reach, .5 * reach, gap) * smoothstep(reach, .35 * reach, gap) * np.cos(count * turn) * (.6 + .5 * soft(points, 9, seed + 1, 2))


def weave(points, wide=.16, seed=0):
    """Light and dark of a plain weave, -1 to 1: crossed threads, some thicker."""
    x, y, z = (points + .05 * np.column_stack([soft(points, 1.5, seed + k, 2) for k in range(3)])).T
    threads = np.sin(2 * np.pi * (x + .6 * y) / wide) * .5 + np.sin(2 * np.pi * z / wide) * .5
    slubs = .6 * soft(points, (1.8, 1.8, .16), seed + 5, 1) + .6 * soft(points, (.16, .16, 1.8), seed + 6, 1)
    return .55 * threads + slubs


def dyed(points, color, fade, shade, hollow=0.0, seed=0, thread=.10):
    """The color of worn cloth: `fade` where it is rubbed, `shade` in its folds (`hollow`, 0 to 1), and its weave."""
    old, small = soft(points, (13, 13, 17), seed + 11, 4, .55), soft(points, 2.2, seed + 12, 3, .6)
    amount = np.clip(.18 + .30 * old + .16 * small - .5 * hollow, 0, 1)[:, None]
    dark = np.clip(.12 - .25 * old + .75 * hollow, 0, 1)[:, None]
    out = np.asarray(color) * (1 - amount) + np.asarray(fade) * amount
    out = out * (1 - dark) + np.asarray(shade) * dark
    return out * (1 + thread * weave(points, seed=seed))[:, None]


def leather(points, color, seed=0, worn=0.0):
    """The color of leather: mottled, darker in its pores, paler where it is `worn` (0 to 1)."""
    wide, small = soft(points, 6, seed + 21, 4, .6), soft(points, .7, seed + 22, 3, .6)
    out = np.asarray(color) * np.clip(1 + .28 * wide + .16 * small, .3, 2)[:, None]
    rubbed = .5 * np.clip(np.broadcast_to(worn, len(points)), 0, 1)[:, None]
    return out * (1 - rubbed) + srgb(150, 118, 84) * rubbed


def metal(points, color, seed=0):
    """The color of handled metal, tarnished in patches."""
    dull = np.clip(.35 + .5 * soft(points, 1.6, seed + 31, 3), 0, 1)[:, None]
    return np.asarray(color) * (1 - .55 * dull)


def clothed(points, material, looks):
    """The paint of a garment of several stuffs; every look is (material value, "cloth", "hide" or "metal", its color or colors, gloss, seed, hollows)."""
    rows = []
    for value, stuff, color, gloss, seed, hollow in looks:
        if stuff == "cloth":
            shade = dyed(points, *color, hollow(points) if hollow else 0.0, seed, .10)
        elif stuff == "hide":
            shade = leather(points, color, seed, np.clip(.12 + .28 * soft(points, 5, seed + 1, 3), 0, 1))
        else:
            shade = metal(points, color, seed)
        rows.append((value, finished(shade, gloss)))
    return chosen(material, *rows)


def finished(color, gloss):
    """(red, green, blue, gloss) rows of a paint."""
    return np.column_stack([color, np.broadcast_to(gloss, len(color))])


def chosen(material, *paints):
    """The rows of `paints`, (material value, rows), whose value is nearest each point's `material`."""
    values = np.array([value for value, _ in paints])
    pick = np.abs(np.asarray(material)[:, None] - values).argmin(1)
    return np.stack([rows for _, rows in paints])[pick, np.arange(len(pick))]
