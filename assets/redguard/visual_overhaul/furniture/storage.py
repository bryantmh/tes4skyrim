"""The beds, bunks, chests and the wardrobe."""
from itertools import product

import numpy as np

from joinery import Joiner, band, cushion, moved, rivet, shaped
from parts import lathe, sheet
from seats import turned

#: The palace chest's lid and the hinged chest's, as (across, up) from one edge over the top to the other.
VAULT = np.array(((-16.2, 24.2), (-14.6, 27.2), (-11, 29.8), (-5.8, 31.5), (0, 32), (5.8, 31.5), (11, 29.8), (14.6, 27.2), (16.2, 24.2)))
LID = np.array(((.2, .2), (1.8, 4.6), (5, 8.8), (10, 12), (16.4, 13.2), (25.6, 13.2), (32, 12), (37, 8.8), (40.2, 4.6), (41.8, .2)))


def settled(model, shell, low):
    """`model`, built with its foot at `low`, raised to where this copy of the source has its own."""
    rise = shell.points[:, 2].min() - low
    return turned(model, lambda rows: moved(rows, (0, 0, rise))) if abs(rise) > .01 else model


def arched_board(model, y, low, side, middle):
    """An end board of the bed: upright planks' worth of width under a top cut to a low arch."""
    x = np.linspace(-1, 1, 13)
    top = side + (middle - side) * np.clip(1.25 * np.cos(x * np.pi / 2) ** .8, 0, 1)
    step = (side - low - 3) / 2
    for bottom in (low, low + step):
        model.box("umber", (-32.6, y - 2.6, bottom), (32.6, y + 2.6, bottom + step - .25), 0, bevel=.5, stations=1)
    outline = np.concatenate([[(-32.6, low + 2 * step)], [(32.6, low + 2 * step)], np.column_stack([x * 32.6, top])[::-1]])
    model.lay("umber", shaped, outline, y - 2.6, y + 2.6, 1, bevel=.5)


def bed(shell):
    """The bed: square posts with cut caps, arched end boards, a striped mattress sunk between its rails and a pillow."""
    model = Joiner(seed=11, vary=.06)
    for x, (y, top) in product((-36, 36), ((-68, 32), (68, 48))):
        model.board("walnut", (x, y, -24), (x, y, top - 4.6), 7.8, 7.8, up=(1, 0, 0), bevel=.8, stations=1)
        model.box("walnut", (x - 4.4, y - 4.4, top - 4.8), (x + 4.4, y + 4.4, top - 3), 0, bevel=.6)
        model.board("walnut", (x, y, top - 3.2), (x, y, top + .2), 7.4, 7.4, up=(1, 0, 0), bevel=.9, taper=.62)
    arched_board(model, -68, -4, 24, 32)
    arched_board(model, 68, -4, 40, 48)
    for side in (-1, 1):
        model.box("umber", (side * 36 - 1.8, -64.4, -4), (side * 36 + 1.8, 64.4, 16), 1, bevel=.7, stations=2)
        model.rivets("walnut", [(side * 37.8, y, z) for y in (-61, 61) for z in (1, 11)], (side, 0, 0), .8, .75)
    bedding(model)
    return settled(model, shell, -24)


def bedding(model):
    """A straw-filled mattress sagging where it is slept on, tucked between the rails, and a pillow at its head."""
    x, y = np.linspace(-1, 1, 15), np.linspace(-1, 1, 25)
    across, along = np.meshgrid(x, y, indexing="ij")
    edge = (1 - np.abs(across) ** 8) ** .5 * (1 - np.abs(along) ** 14) ** .5
    lumps = .5 * np.sin(5 * across + 3 * along) + .4 * np.sin(9 * along - 4 * across + 1) + .3 * np.sin(13 * across + 7 * along)
    height = 7 + 11.4 * edge + lumps * edge - 1.7 * np.exp(-((across / .45) ** 2 + ((along + .1) / .6) ** 2))
    model.add("ticking", sheet(np.dstack([across * 33.6, along * 65, height]), np.dstack([(across + 1) / 2, (along + 1)])))
    pillow = cushion((29.5, 17.5), 6.6, 3.2, 5, (13, 11))
    pillow[:, 7] *= .55
    model.add("ticking", moved(pillow, (0, 44.5, 20.4)), 1.06)


def bunk(shell):
    """The guards' bunk: eleven worn slats on a pegged frame between four short posts."""
    model = Joiner(seed=12)
    for x, y in product((-36, 36), (-68, 68)):
        model.board("chestnut", (x, y, -16), (x, y, 16.6), 7.9, 7.9, up=(1, 0, 0), bevel=.9, stations=1)
    for side in (-1, 1):
        model.box("chestnut", (side * 35.4 - 1.6, -64.4, .4), (side * 35.4 + 1.6, 64.4, 13.4), 1, bevel=.6, stations=2)
        model.box("chestnut", (-32.4, side * 67.4 - 1.6, .4), (32.4, side * 67.4 + 1.6, 15.8), 0, bevel=.6, stations=1)
        model.rivets("walnut", [(side * 37, y, z) for y in (-62, 62) for z in (4, 10)], (side, 0, 0), .8, .7)
    edges = np.linspace(-63.8, 63.8, 12)
    for low, high in zip(edges, edges[1:]):
        rise, skew = model.rng.uniform(-.2, .3), model.rng.uniform(-.5, .5)
        model.board("chestnut", (-37.4, (low + high) / 2 - skew, 14.7 + rise), (37.4, (low + high) / 2 + skew, 14.7 + rise), high - low - 1.5, 2.4, bevel=.5, stations=1)
        model.rivets("iron", [(x, (low + high) / 2, 15.8 + rise) for x in (-35.4, 35.4)], (0, 0, 1), .6)
    return settled(model, shell, -16)


def wall_bunk(shell):
    """The cell's bunk: six thick planks on two wedge brackets, bolted down through iron plates."""
    model = Joiner(seed=13)
    edges = np.linspace(-62, 16, 7)
    for low, high in zip(edges, edges[1:]):
        model.box("walnut", (-94 + model.rng.uniform(0, .8), low + .2, .3), (94 - model.rng.uniform(0, .8), high - .2, 8 + model.rng.uniform(-.3, .2)), 0, bevel=.8, stations=3)
    for x in (-60, 60):
        model.lay("umber", shaped, np.array(((-62, -32), (16, -8), (24, -7.6), (24, 0), (-62, .2))), x - 4, x + 4, 0, bevel=.8)
        model.box("iron", (x - 3, -62, 7.7), (x + 3, 15.4, 8.5), 1, bevel=.3, stations=1)
        model.rivets("iron", [(x, (low + high) / 2, 8.4) for low, high in zip(edges, edges[1:])], (0, 0, 1), 1.4, 1.1)
    return settled(model, shell, -32)


def strapped(model, skin, path, up, wide, studs):
    """An iron or bronze strap along `path`, riveted at the shares `studs` of its length."""
    path = np.asarray(path, float)
    model.add(skin, band(path, wide, .7, up))
    place = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
    side = np.eye(3)[int(np.argmin(np.ptp(path, axis=0)))]
    for share in studs:
        spot = np.array([np.interp(share * place[-1], place, path[:, i]) for i in range(3)])
        near = np.clip(np.searchsorted(place, share * place[-1]), 1, len(path) - 1)
        out = np.cross(side, path[near] - path[near - 1])
        out *= np.sign(out @ np.asarray(up, float)) or 1
        model.add(skin, rivet(spot + .3 * out / np.linalg.norm(out), out, .17 * wide), 1.12)


def stave_vault(model, skin, arc, axis, reach, thick):
    """Long boards laid side by side over `arc` ((across, up) points), `reach` long both ways along `axis`."""
    other = 1 - axis
    for first, last in zip(arc, arc[1:]):
        middle, way = (first + last) / 2, last - first
        out = np.array((-way[1], way[0])) / np.linalg.norm(way)
        out = out if out[1] > 0 or abs(out[0]) > .9 and out[0] * (middle[0] - arc[:, 0].mean()) > 0 else -out
        start, up = np.zeros(3), np.zeros(3)
        start[[other, 2]], up[[other, 2]] = middle - out * thick / 2, out
        end = start.copy()
        start[axis], end[axis] = -reach, reach
        model.board(skin, start, end, np.linalg.norm(way) + .25, thick, up=up, bevel=.35, stations=1)


def palace_chest(shell):
    """The palace chest: planked sides under a vaulted lid, two bronze straps gone green, and a lock plate."""
    model = Joiner(seed=14)
    for (low, high), side in product(((.4, 8.2), (8.4, 16.2), (16.4, 23.7)), (-1, 1)):
        model.box("redwood", (-32, side * 14.9 - 1.1, low), (32, side * 14.9 + 1.1, high), 0, bevel=.45, stations=1)
        model.box("redwood", (side * 30.6 - 1.1, -13.8, low), (side * 30.6 + 1.1, 13.8, high), 1, bevel=.45)
    model.box("redwood", (-31, -14, .1), (31, 14, 1.2), 0, bevel=.2)
    for side in (-1, 1):
        model.box("redwood", (-32.5, side * 15.6 - .9, 0), (32.5, side * 15.6 + .9, 3.6), 0, bevel=.6)
        model.box("redwood", (side * 31.4 - .9, -15.4, 0), (side * 31.4 + .9, 15.4, 3.6), 1, bevel=.6)
        model.lay("redwood", shaped, VAULT, side * 31.2 - 1, side * 31.2 + 1, 0, bevel=.4)
    stave_vault(model, "redwood", VAULT, 0, 30.1, 1.8)
    for x in (-19.6, 19.6):
        over = np.column_stack([np.full(len(VAULT), x), VAULT * (1.03, 1) + (0, .35)])
        strapped(model, "bronze", over, (0, 0, 1), 4.6, (.05, .27, .5, .73, .95))
        for side in (-1, 1):
            strapped(model, "bronze", [(x, side * 16.4, 23.4), (x, side * 16.4, 12), (x, side * 16.4, 3.8)], (0, side, 0), 4.6, (.12, .86))
    lock(model, "bronze", (0, -16.2, 20.4), 1)
    return model


def lock(model, skin, spot, axis):
    """A lock plate with its hasp and keyhole on a chest's front, the side `spot` has along `axis`."""
    spot = np.asarray(spot, float)
    out, along = np.sign(spot[axis]) * np.eye(3)[axis], np.eye(3)[1 - axis]
    for low, high, wide, thick, skin_at in ((-4.6, 3.2, 3.8, .7, skin), (1.0, 6.4, 1.5, 1.5, skin), (-2.8, -.6, .45, .95, "keyhole")):
        first, last = spot - along * wide + (0, 0, low), spot + along * wide + out * thick + (0, 0, high)
        model.box(skin_at, np.minimum(first, last), np.maximum(first, last), 2, bevel=.25)
    model.add("keyhole", lathe(spot + out * .5 + (0, 0, -.4), out, ((0, .9), (.5, .85), (.5, .01)), 10))
    model.rivets(skin, [spot + out * .7 + along * a + (0, 0, h) for a in (-3, 3) for h in (-3.8, 2.3)], out, .5, 1.1)


def chest_box(model):
    """The hinged chest's open box: thick planked walls round a floor, two riveted iron straps front and back, a lock."""
    for low, high in ((-12, -.2), (.1, 11.9)):
        for side in (-1, 1):
            model.box("redwood", (side * 18.6 - 2.4, -32, low), (side * 18.6 + 2.4, 32, high), 1, bevel=.5, stations=1)
            model.box("redwood", (-16.3, side * 30 - 1.9, low), (16.3, side * 30 + 1.9, high), 0, bevel=.5, stations=1)
    for low, high in ((-16.2, -5.4), (-5.2, 5.4), (5.6, 16.2)):
        model.box("redwood", (low, -28.2, -11.9), (high, 28.2, -8), 1, bevel=.3, stations=1, tint=.8)
    for side, y in product((-1, 1), (-18, 18)):
        strapped(model, "iron", [(side * 21.2, y, 11.6), (side * 21.2, y, 0), (side * 21.2, y, -11.6)], (side, 0, 0), 6.6, (.12, .5, .88))
    lock(model, "iron", (21, 0, 6.4), 0)
    return model


def chest_lid(model, node="", at=(0, 0, 0)):
    """The hinged chest's lid, its hinge line at `at`: vaulted planks, closed ends, straps running into hinge barrels."""
    lid = Joiner(seed=16)
    stave_vault(lid, "redwood", LID, 1, 28.3, 3.2)
    for side in (-1, 1):
        lid.lay("redwood", shaped, LID, side * 30.2 - 1.8, side * 30.2 + 1.8, 1, bevel=.4)
    for y in (-18, 18):
        over = np.column_stack([(LID[:, 0] - 21) * 1.015 + 21, np.full(len(LID), y), LID[:, 1] + .3])
        strapped(lid, "iron", over, (0, 0, 1), 6.6, (.04, .22, .5, .78, .96))
        lid.add("iron", lathe((-.5, y - 4, .1), (0, 1, 0), ((0, .02), (0, 1.1), (.4, 1.3), (7.6, 1.3), (8, 1.1), (8, .02)), 10))
    for skin, parts in lid.rows.items():
        for part in parts:
            model.add(node + skin, moved(part[:, :8], at), part[:, 8:])
    return model


def open_chest(shell):
    """The hinged chest's box alone."""
    return chest_box(Joiner(seed=15))


def loose_lid(shell):
    """The hinged chest's lid alone."""
    return chest_lid(Joiner(seed=15))


def hinged_chest(shell):
    """The chest whose lid opens: its lid is drawn below the source's own turning node."""
    return chest_lid(chest_box(Joiner(seed=15)), "RGLid/", (-21, 0, 12))


def wardrobe(shell):
    """The wardrobe: a planked case on cut feet under a cornice, with two paneled doors on straps, front and back."""
    model = Joiner(seed=17, vary=.05)
    for side, (low, high) in product((-1, 1), ((-14.6, -5), (-4.8, 4.8), (5, 14.6))):
        model.box("walnut", (side * 30.6 - 1, low, -56), (side * 30.6 + 1, high, 60), 2, bevel=.3, stations=2)
    foot = np.array(((-1, -64), (-.76, -64), (-.62, -60.4), (-.3, -57), (0, -56), (.3, -57), (.62, -60.4), (.76, -64), (1, -64), (1, -51), (-1, -51)))
    for side in (-1, 1):
        model.lay("walnut", shaped, foot * (32, 1), side * 15 - 1, side * 15 + 1, 1, bevel=.4)
        model.lay("walnut", shaped, foot * (14.2, 1), side * 31 - 1, side * 31 + 1, 0, bevel=.4)
        for z, out in ((58, .2), (61.4, 1.0)):
            model.box("walnut", (-31.6 - out, side * (15 + out) - 1.4, z), (31.6 + out, side * (15 + out) + 1.4, z + 2.8), 0, bevel=.6)
            model.box("walnut", (side * (31 + out) - 1.4, -15, z), (side * (31 + out) + 1.4, 15, z + 2.8), 1, bevel=.6)
        for x in (-31, 31):
            model.box("walnut", (x - 1.4, side * 14.6 - 1, -51), (x + 1.4, side * 14.6 + 1, 58), 2, bevel=.4, stations=1)
        for hand in (-1, 1):
            door(model, side, hand)
    for low, high in ((-32, -10.8), (-10.6, 10.6), (10.8, 32)):
        model.box("walnut", (low, -15.4, 61.8), (high, 15.4, 63.4), 1, bevel=.3)
    return model


def door(model, side, hand):
    """One door of the wardrobe, on the front (`side` -1) or back, left or right: framed, its field raised, on two hinges."""
    def slab(skin, x, z, depth, grain, **how):
        """A board over the x (from the meeting edge out) and z ranges, its face `depth` from the case's middle."""
        low, high = sorted((hand * x[0], hand * x[1]))
        near, far = sorted((side * (depth - 1.6), side * depth))
        model.box(skin, (low, near, z[0]), (high, far, z[1]), grain, seen=(0, side, 0), **how)

    for x in ((.2, 5), (24.6, 29.4)):
        slab("walnut", x, (-50.6, 57.6), 15.8, 2, bevel=.4, stations=1)
    for z in ((-50.6, -44), (50.6, 57.6)):
        slab("walnut", (5.1, 24.5), z, 15.7, 0, bevel=.4)
    slab("walnut", (4.6, 25), (-44.6, 51), 14.5, 2, bevel=.2, stations=1, tint=.92)
    slab("walnut", (7.6, 22), (-41, 47.6), 15.2, 2, bevel=.75, stations=1)
    out = np.array((0, side, 0))
    model.add("walnut", lathe((hand * 3.1, side * 15.7, 2), out, ((0, 1.3), (.5, 1.2), (.9, .75), (1.5, .9), (2.1, 1.55), (2.8, 1.6), (3.3, 1.1), (3.5, .01)), 12), .8)
    for z in (-38, 45):
        slab("iron", (23.2, 29.6), (z - 1.3, z + 1.3), 16.2, 0, bevel=.25)
        model.add("iron", lathe((hand * 30, side * 16, z - 2.6), (0, 0, 1), ((0, .02), (0, .75), (5.2, .75), (5.2, .02)), 8))
        model.rivets("iron", [(hand * x, side * 16.2, z) for x in (24.6, 27.4)], out, .45, 1.1)
