"""The Mages Guild's furniture: its high-backed velvet chairs, and the chest smashed open on its floor with its lid beside it."""
import numpy as np

from joinery import Joiner, loft, rivet, shaped
from parts import sheet
from storage import settled, strapped

#: How far the smashed chest's walls and its lid's rim reach, across and to each side.
REACH, DEEP, WALL = 44.0, 24.0, 4.0
#: The rough upper edge of the chest's split board, left and right of the break, as (x, z).
BROKEN = (((-39.8, 21.6), (-1, 22), (-2.6, 24.8), (-4, 28), (-5, 26.2), (-6, 25), (-7.4, 28.8), (-9, 32), (-39.8, 32)),
          ((-1, 22), (39.8, 21.6), (39.8, 32), (5, 32), (4.2, 28), (3, 25), (1, 24.4)))
#: The lid's iron rim either side of the same break, as (x, z).
TORN = (((-44.5, 0), (-9, 0), (-7, 2), (-5, 1), (-3.2, 6), (-3.4, 8), (-44.5, 8)), ((-3, 6), (0, 1), (2, 4), (5, 0), (44.5, 0), (44.5, 8), (-3.2, 8)))


def on_back(across, up, depth):
    """A place on the leaning, hollowed back: `across` -1 to 1, `up` 0 to 1, `depth` 0 at its face to 1 behind."""
    hollow = 1 - np.asarray(across, float) ** 2
    face, rear = -14 - up * (5 + 3.2 * hollow), -19 - up * (7 + 2.2 * hollow)
    return np.stack(np.broadcast_arrays(across * (19 + 3 * up), face + (rear - face) * depth, 94.0 * up), -1)


def slat(model, across, up, depth, upright=True):
    """One board of the back between two limits each way, following its lean and its hollow."""
    (left, right), (low, high), (near, far) = across, up, depth
    ease, wide = .10, right - left if upright else high - low
    square = np.array(((ease, 0), (1 - ease, 0), (1, .2), (1, .8), (1 - ease, 1), (ease, 1), (0, .8), (0, .2)))
    loops = []
    for t, small in ((0, .9), (.012, 1), (.35, 1), (.65, 1), (.988, 1), (1, .9)):
        side = .5 + (square[:, 0] - .5) * small
        deep = near + (far - near) * (.5 + (square[:, 1] - .5) * small)
        if upright:
            loops.append(on_back(left + wide * side, low + (high - low) * t, deep))
        else:
            loops.append(on_back(left + (right - left) * t, low + wide * side, deep))
    model.lay("mahogany", loft, np.array(loops), crease=40.0)


def velvet(model, place, wide, tall, puff, seed):
    """A stuffed velvet panel between `wide` and `tall` limits: `place` maps (across, up, rise) to the chair."""
    across, up = np.meshgrid(np.linspace(-1, 1, 13), np.linspace(-1, 1, 17), indexing="ij")
    full = ((1 - across ** 6) * (1 - up ** 6)) ** .5
    crease = np.sin(3.1 * across + 2.3 * up + seed) + .6 * np.sin(5.3 * up - 4.1 * across + 2 * seed)
    rise = -.4 + puff * full * (1 + .10 * crease)
    points = place(wide[0] + (across + 1) / 2 * (wide[1] - wide[0]), tall[0] + (up + 1) / 2 * (tall[1] - tall[0]), rise)
    rows = sheet(points, np.dstack([(across + 1) / 2, (up + 1) / 2]))
    middle = place(np.mean(wide), np.mean(tall), 1.0) - place(np.mean(wide), np.mean(tall), 0.0)
    model.add("velvet", rows if rows[:, 3:6].mean(0) @ middle > 0 else sheet(points, np.dstack([(across + 1) / 2, (up + 1) / 2]), True))


def studs(model, place, wide, tall, counts):
    """Gilt nails round a velvet panel, `counts` along its foot and up its side."""
    way = place(np.mean(wide), np.mean(tall), 1.0) - place(np.mean(wide), np.mean(tall), 0.0)
    spots = [(x, y) for x in np.linspace(*wide, counts[0]) for y in tall] + [(x, y) for y in np.linspace(*tall, counts[1])[1:-1] for x in wide]
    for x, y in spots:
        model.add("gilt", rivet(place(x, y, .1), way, .95, 8))


def velvet_chair(shell):
    """The guild's armchair: a tall hollowed back of planks, square arms and legs, stud-nailed velvet and gilt feet."""
    model = Joiner(seed=31, vary=.05)
    for x in (-16.4, 16.4):
        for y in (-16.5, 16.5):
            model.board("mahogany", (x, y, 1), (x, y, -25.2), 4.9, 4.9, up=(1, 0, 0), bevel=.6, stations=1)
            model.board("gilt", (x, y, -24.4), (x, y, -29), 5.3, 5.3, up=(1, 0, 0), bevel=.7, taper=.94, worn=.1)
        inside = -np.sign(x)
        model.board("mahogany", (x, -15.4, 26.6), (x, 12.6, 26.6), 4.7, 5, bevel=1.1, stations=1)
        model.board("mahogany", (x, 11.4, 26.8), (x, 16.6, 8.6), 4.6, 4.2, up=(0, 1, .28), bevel=.8, stations=1)
        model.box("mahogany", (x - 2.4, -14.4, 0), (x + 2.4, 18.9, 9.9), 1, bevel=.7, stations=1)
        model.rivets("mahogany", [(x - inside * 2.4, 16, z) for z in (3, 7)], (-inside, 0, 0), .7, .75)
    model.box("mahogany", (-14, 14.4, 0), (14, 18.9, 9.8), 0, bevel=.7, stations=1)
    model.box("mahogany", (-14.2, -14.2, 2), (14.2, 14.6, 9.4), 0, bevel=.3)
    for low, high in ((-.78, -.40), (-.395, -.003), (.003, .395), (.40, .78)):
        slat(model, (low, high), (.002, .955), (.22, .96))
    for side in (-1, 1):
        slat(model, tuple(sorted((side * .775, side))), (0, .952), (0, 1))
    slat(model, (-1, 1), (.945, 1), (-.02, 1.02), upright=False)
    slat(model, (-.78, .78), (.33, .40), (.02, .4), upright=False)

    def back(across, up, rise):
        """A place on the back's face, `rise` in front of it."""
        return on_back(across, up, 0) + np.multiply.outer(rise, (0, 1, 0))

    def seat(across, along, rise):
        """A place on the seat, `rise` above it."""
        return np.stack(np.broadcast_arrays(across, along, 9.9 + np.asarray(rise)), -1)

    for place, wide, tall, puff, counts in ((back, (-.77, .77), (.41, .935), 1.9, (7, 10)), (seat, (-14.6, 14.6), (-12.6, 15.6), 2.2, (9, 7))):
        velvet(model, place, wide, tall, puff, counts[0])
        studs(model, place, wide, tall, counts)
    return settled(model, shell, -29)


def smashed_chest(shell):
    """The smashed chest's box: three planks to a wall round a raised floor, its front split where the lock was, ironbound corners."""
    model, edges = Joiner(seed=33), ((0, 10.6), (10.8, 21.4), (21.6, 32))
    for low, high in edges:
        for side in (-1, 1):
            model.box("oxblood", (side * (REACH - 2) - 2, -DEEP, low), (side * (REACH - 2) + 2, DEEP, high), 1, bevel=.5, stations=1)
            if side > 0 or low < 21:
                model.box("oxblood", (-REACH + WALL + .1, side * (DEEP - 2) - 2, low), (REACH - WALL - .1, side * (DEEP - 2) + 2, high), 0, bevel=.5, stations=2)
    for outline in BROKEN:
        model.lay("oxblood", shaped, outline, -DEEP, -DEEP + WALL, 1, bevel=.35)
    for low in (-19.9, -6.6, 6.7):
        model.box("oxblood", (-39.8, low, 4), (39.8, low + 13.2, 8), 0, bevel=.35, stations=1, tint=.85)
    for x, y in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
        for middle, out in (((x * (REACH - 2.7), y * (DEEP + .1)), (0, y, 0)), ((x * (REACH + .1), y * (DEEP - 2.7)), (x, 0, 0))):
            strapped(model, "iron", [(*middle, 31.8), (*middle, 16), (*middle, .2)], out, 5.9, (.15, .85))
    return model


def smashed_lid(shell):
    """The smashed chest's lid: a hipped roof of planks on a riveted iron rim, torn open where the lock was, and two iron straps."""
    model, low = Joiner(seed=34), -2 * DEEP
    model.box("oxblood", (-43.8, -4.2, .1), (43.8, -.2, 7.9), 0, bevel=.3, stations=1)
    for side in (-1, 1):
        model.box("oxblood", (side * 42 - 1.9, low + .2, .1), (side * 42 + 1.9, -.2, 7.9), 1, bevel=.3)
        model.box("iron", (side * 44.1 - .5, low - .5, 0), (side * 44.1 + .5, .5, 8), 1, bevel=.2, stations=1)
        model.rivets("iron", [(side * 44.6, y, 4) for y in (-42, -24, -6)], (side, 0, 0), 1.3, 1.1)
    model.box("iron", (-44.5, -.4, 0), (44.5, .6, 8), 0, bevel=.2, stations=2)
    model.rivets("iron", [(x, .6, 4) for x in (-36, 0, 36)], (0, 1, 0), 1.3, 1.1)
    for outline in TORN:
        points = np.array(outline, float)
        model.lay("iron", shaped, points, low - .6, low + .4, 1, bevel=.15)
        model.lay("oxblood", shaped, np.clip(points, (-39.8, .2), (39.8, 7.8)), low + .5, low + 4, 1, bevel=.2)
    model.rivets("iron", [(x, low - .6, 4) for x in (-36, 36)], (0, -1, 0), 1.3, 1.1)
    roof(model, low)
    for x in (-20, 20):
        over = [(x, low + .3, 8.4), (x, low / 2 - 8.4, 24.3), (x, low / 2 + 8.4, 24.3), (x, -.3, 8.4)]
        strapped(model, "iron", over, (0, 0, 1), 6.4, (.06, .32, .68, .94))
    return model


def roof(model, low):
    """The lid's planks: three up each long slope, three over each end, three along the flat top."""
    middle = low / 2
    for side in (-1, 1):
        for first, last in ((0, .33), (.335, .665), (.67, 1)):
            long = [(x, middle + side * (24 - 16 * t), 8 + 16 * t) for t in (first, last) for x in (-44 + 12 * t, 44 - 12 * t)]
            plank(model, (long[0], long[1], long[3], long[2]), (0, -side * .7, -.7))
            end = [(side * (44 - 12 * t), y, 8 + 16 * t) for t in (first, last) for y in (middle - 24 + 16 * t, middle + 24 - 16 * t)]
            plank(model, (end[0], end[1], end[3], end[2]), (-side * .8, 0, -.6))
    for number in range(3):
        y = middle - 8 + 5.35 * number
        plank(model, ((-32, y, 24), (32, y, 24), (32, y + 5.25, 24), (-32, y + 5.25, 24)), (0, 0, -1))


def plank(model, corners, inward, thick=2.2):
    """A board with four `corners` on its face, in order, reaching `thick` along `inward`; its grain runs along its first edge."""
    a, b, c, d = np.asarray(corners, float)
    into, loops = np.asarray(inward, float) * thick, []
    for t, small in ((0, .94), (.006, 1), (.5, 1), (.994, 1), (1, .94)):
        first, last = a + (b - a) * t, d + (c - d) * t
        shift, edge = (last - first) * (1 - small) / 2, .05 * (last - first)
        ring = [first + edge, last - edge, last + .2 * into, last + into, first + into, first + .2 * into]
        ring = [spot + shift * (1 if number in (0, 4, 5) else -1) for number, spot in enumerate(ring)]
        loops.append(ring if np.cross(b - a, d - a) @ into < 0 else ring[::-1])
    model.lay("oxblood", loft, np.array(loops), crease=40.0)


CHAIRS = dict.fromkeys(("mg_chr00", "mg_chr01", "redcave_mg_chr00", "redcave_mg_chr01"), velvet_chair)
CHEST = {"mg_chst1": smashed_chest, "mg_chst2": smashed_lid}
