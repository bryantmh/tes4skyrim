"""Broken glass: a jar's jagged foot, its corked neck, and loose shards, each broken along the source's own edge."""
import numpy as np

from joinery import Joiner, loft
from parts import lathe, sheet
from refine import unit
from skins import noise

#: Steps round a broken wall.
AROUND = 64


def edge_of(shell, up):
    """The height of the broken edge at each step round, from the source's eight corners; `up` for a foot, else a neck."""
    points = shell.points
    out = np.hypot(points[:, 0], points[:, 1])
    outer = points[(out > .85 * out.max()) & ((points[:, 2] > points[:, 2].min() + .5) if up else (points[:, 2] < points[:, 2].max() * .15))]
    turn = np.round(np.degrees(np.arctan2(outer[:, 1], outer[:, 0])) / 45).astype(int) % 8
    corners = np.array([outer[turn == k, 2].max() if up else outer[turn == k, 2].min() for k in range(8)])
    steps = np.linspace(0, 8, AROUND, endpoint=False)
    jag = noise((AROUND, 4), (16, 1), 3, 5)[:, 0]
    low, share = np.floor(steps).astype(int), steps % 1
    height = corners[low] * (1 - share) + corners[(low + 1) % 8] * share
    return height + .035 * np.ptp(points[:, 2]) * jag


def ring(radius, height, sides=8):
    """Places round a jar of `sides` faint faces at `radius` and `height`, each a number or one per step."""
    turn = 2 * np.pi * np.arange(AROUND) / AROUND
    flat = np.cos(np.pi / sides) / np.cos((turn + np.pi / sides) % (2 * np.pi / sides) - np.pi / sides)
    out = radius * (.35 + .65 * flat / flat.max())
    return np.column_stack([out * np.cos(turn), out * np.sin(turn), np.broadcast_to(height, AROUND)])


def wall(model, skin, loops, tint, inward=False):
    """The rings `loops` joined, foot to rim to inside; the first faces out, or `inward`."""
    loops = np.array([np.vstack([loop, loop[:1]]) for loop in loops])
    around = np.linspace(0, 4, AROUND + 1)
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(loops, axis=0), axis=2).mean(1))] / 14
    rows = sheet(loops, np.dstack(np.broadcast_arrays(around[None], along[:, None])))
    inner = loops[0].mean(0) * (1, 1, 0)
    first = rows[:AROUND * 6]
    if (((first[:, :2] - inner[:2]) * first[:, 3:5]).sum() < 0) != inward:
        rows = sheet(loops, np.dstack(np.broadcast_arrays(around[None], along[:, None])), flip=True)
    model.add(skin, rows, tint)


def foot(shell, tint):
    """The bottom of a broken jar, a thick floor in it and dregs on that."""
    model, low = Joiner(seed=31, vary=.02), shell.points[:, 2].min()
    wide, top = np.hypot(shell.points[:, 0], shell.points[:, 1]).max(), edge_of(shell, True)
    thick, floor = .10 * wide, low + .16 * wide
    top = np.maximum(top, floor + .1 * wide)
    middle = [ring(wide, low + .1 * wide + (top - low - .1 * wide) * t) for t in (0, .33, .66)]
    model.lay("pane", loft, [ring(.90 * wide, low), ring(.90 * wide, low + .01)], caps=(True, False), tint=tint)
    wall(model, "pane", [ring(.90 * wide, low), ring(.97 * wide, low + .03 * wide), *middle, ring(wide - .1 * thick, top), ring(wide - .8 * thick, top - .25 * thick),
                            ring(wide - thick, floor + (top - floor) * .5), ring(wide - 1.1 * thick, floor + .05 * wide), ring(wide - 2 * thick, floor), ring(.02, floor)], tint)
    model.add("dregs", lathe((0, 0, floor), (0, 0, 1), ((.012 * wide, .84 * wide), (.022 * wide, .78 * wide), (.02 * wide, .02)), 24, (2.0, 14.0)))
    return model


def neck(shell, tint):
    """The neck and shoulders of a broken jar, its cork still in it."""
    model, points = Joiner(seed=32, vary=.02), shell.points
    out = np.hypot(points[:, 0], points[:, 1])
    wide, high, tall = out.max(), points[:, 2].max(), np.ptp(points[:, 2])
    slim, mouth, shoulder = out[points[:, 2] > high - .1].max(), high - .2 * tall, high - .4 * tall
    low = np.minimum(edge_of(shell, False), shoulder - .06 * tall)
    thick = .09 * wide
    outside = [low, *(low + (shoulder - low) * t for t in (.5, 1))]
    curve = [(wide * .97, shoulder + .05 * tall), (wide * .78, shoulder + .11 * tall), (slim * 1.18, mouth - .035 * tall), (slim * 1.05, mouth), (slim * 1.22, mouth + .02 * tall), (slim * 1.22, mouth + .05 * tall), (slim * .98, mouth + .06 * tall)]
    wall(model, "pane", [*(ring(wide, height) for height in outside), *(ring(*spot) for spot in curve)], tint)
    wall(model, "pane", [ring(wide, low), ring(wide - .8 * thick, low + .2 * thick), ring(wide - thick, shoulder), ring(slim, mouth - .06 * tall)], .8 * tint, True)
    model.add("cork", lathe((0, 0, 0), (0, 0, 1), ((mouth - .1 * tall, .02), (mouth - .1 * tall, slim * .86), (mouth + .06 * tall, slim * .95), (high - .02 * tall, slim), (high, slim * .92), (high, .02)), 24, (1.0, 14.0)))
    return model


def shard(shell, tint):
    """One loose piece of a jar's wall: three broken sides, bent as the wall was."""
    model, corners = Joiner(seed=33, vary=.02), np.unique(shell.points[:, :2].round(2), axis=0)
    corners = corners[np.argsort(np.arctan2(*(corners - corners.mean(0)).T))]
    rim, size = [], np.ptp(corners, axis=0).max()
    for number, (a, b) in enumerate(zip(corners, np.roll(corners, -1, 0))):
        share = np.linspace(0, 1, 7)[:-1, None]
        across = unit(np.array([a[1] - b[1], b[0] - a[0]]))
        rim.append(a + (b - a) * share + across * .03 * size * np.sin(share * 9 + 2 * number) * np.sin(np.pi * share))
    rim, middle, half = np.concatenate(rim), corners.mean(0), np.ptp(shell.points[:, 2]) / 2
    loops = []
    for shrink, high in ((.0, -.35), (.55, -.35), (.97, -.35), (1, -.1), (.98, .3), (.55, .35), (0, .35)):
        flat = middle + (rim - middle) * max(shrink, .01)
        bend = 1.1 * half * (1 - 2 * ((flat[:, 0] - middle[0]) / size * 1.6) ** 2)
        loops.append(np.column_stack([flat, bend - .55 * half + high * half]))
    model.lay("pane", loft, np.array(loops), crease=50.0, tile=14.0, tint=tint)
    return model


#: The two kinds of glass: the mages', green in the bottle, and the alchemist's, gray with smoke.
CLEAR, SMOKED = np.array((.86, 1.0, .97)), np.array((.66, .66, .64))
