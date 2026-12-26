"""The sea serpent off N'Gasta's isle: the neck that rears out of the water, and the dead one drifting there after."""
import numpy as np

from forms import ball, body, both, foil, mix, mottle, outward, ramp, rod, smooth
from parts import sheet
from played import as_quaternions, fitted, frames, motions
from remodel import Model
from asset_convert.nif.rigged import Rig, between, product

GREEN, DEEP, LEAF, OCHRE, UMBER = (.38, .52, .42), (.17, .27, .23), (.55, .66, .50), (.74, .67, .49), (.46, .38, .25)
RUST, GUM, TONGUE, TOOTH = (.52, .27, .20), (.42, .07, .06), (.55, .16, .14), (.86, .80, .64)
SKY, INK, DULL, GLAZE, HORN = (.55, .74, .84), (.02, .03, .03), (.62, .64, .60), (.42, .45, .44), (.36, .43, .33)
#: The neck's middle, its heights at the source's rings (its bends), and where the head hangs on it.
MIDDLE, RINGS, NAPE = -1.3, (-473, -323, -173, -23, 127, 277, 427), (-1.3, 4.0, 532.0)
#: Half the reach over which two links share the skin round a ring.
BLEND = 62.0
#: The living neck: y, height, half width, half depth, up to the nape.
NECK = ((-1.5, -473, 43, 49), (-1.5, -323, 41, 46), (-1.5, -173, 40, 45), (-1.5, -23, 38, 42), (-1.4, 127, 35.5, 40),
        (-1.4, 277, 32.5, 36.5), (-1.4, 427, 29.5, 33.5), (-.5, 500, 27.5, 30), (2.0, 540, 26.5, 26), (5.0, 562, 21, 19))
#: The dead serpent's back, head to tail: (x, y, half width, height above the water line).
DRIFTING = ((-395, -623, 27, 72), (-330, -480, 40, 82), (-218, -300, 58, 84), (-118, -138, 66, 86), (18, 289, 84, 108),
            (135, 849, 94, 124), (121, 1375, 106, 139), (-108, 1960, 120, 149), (-434, 2494, 111, 147), (-1060, 2893, 89, 111),
            (-1682, 2981, 52, 80), (-2126, 2894, 34, 64), (-2380, 2745, 16, 38), (-2555, 2610, 1, 11))
#: The head's bodies over the neck's middle: y, height, half width, height above, depth below.
SKULL = ((-20, 566, 13, 13, 16), (-8, 566, 24, 21, 22), (10, 565, 29.5, 23, 22), (30, 564, 30, 22, 19), (47, 563, 26.5, 23, 17),
         (60, 561, 23, 20, 14), (74, 555, 19.5, 17, 14), (86, 550, 17.5, 16, 12.5), (98, 546, 14, 13.5, 11), (107, 543, 8.5, 9.5, 9),
         (111.5, 540, 1, 3, 3))
JAW = ((2, 536, 23, 8, 15), (20, 534, 25, 6, 13), (42, 532, 23, 5, 10), (62, 531, 19, 4.5, 8), (80, 529.5, 16, 4, 7),
       (93, 528, 10, 3, 5), (101, 527, 1, 1, 1))
PALATE = ((6, 548, 18, 5, 4), (40, 546, 20, 4.5, 4), (70, 542, 15, 4, 3.5), (98, 537, 9, 1.5, 2))
GUMS = ((6, 536, 18, 4, 5), (40, 535.5, 20, 3, 5), (70, 534, 15, 2.5, 4), (92, 531, 7, 1.0, 2))
LICKER = ((20, 541, 8, 3, 2), (60, 539, 7, 2.5, 2), (84, 537.5, 4, 1.5, 1.5), (93, 537, .5, .5, .5))
#: The crest's outer edge and its foot, along the head's middle.
CREST = (((0, 68, 575), (0, 48, 592), (0, 25, 604), (0, -4, 603), (0, -17, 590), (0, -26, 562), (0, -29, 535)),
         ((0, 64, 572), (0, 45, 580), (0, 22, 583), (0, 0, 582), (0, -10, 574), (0, -18, 556), (0, -22, 534)))
#: The long feelers over the eyes and behind the jaw, from root to tip.
FEELERS = (((17, 44, 580), (21, 40, 598), (26, 22, 622), (30, -8, 640), (31, -40, 644), (28, -66, 634)), ((25, 30, 546), (34, 18, 540), (47, -6, 530), (59, -34, 526), (66, -62, 532), (67, -84, 544)))
#: The webbed fin behind the jaw: how far out and back its rays reach, by the angle up from straight down.
FIN_ROOT, FIN_RAYS = (24, 6, 551), ((-62, 34), (-30, 43), (2, 47), (34, 42), (62, 30))
#: How far the mane down the back of the neck stands out, and the length of one of its ragged tufts.
MANE, TUFT = 15.0, 21.0
#: Turn and size of the dead serpent's head on its neck, and its height in the water.
DEAD_SIZE, AFLOAT = 1.1, 40.0


def hide(rows, belly=0.0):
    """Mottled green scales, darker in blotches, with the ochre belly where `belly` is 1."""
    points = rows[:, :3]
    coat = mix(mix(GREEN, DEEP, .5 + .45 * mottle(points, 60)), LEAF, .35 * ramp(.1, 1.1, mottle(points, 23, 4)))
    return mix(coat, mix(OCHRE, UMBER, .35 + .4 * mottle(points, 30, 7)), np.broadcast_to(belly, len(rows)))


def belly_plates(line, pitch=15.0, reach=1.0, sides=10):
    """Overlapping plates every `pitch` up the front (+y) of `line` (x, y, z, half width, half depth)."""
    height, turn, out = line[:, 2], np.linspace(-reach, reach, sides + 1), []
    lift = np.array((.2, 2.2, 1.5, .5, -.5))
    for start in np.arange(height[0], height[-1] - pitch, pitch):
        steps = start + pitch * np.array((0, .06, .5, 1.0, 1.12))
        x, y, _, wide, deep = (np.interp(steps, height, column)[:, None] for column in line.T)
        points = np.dstack(np.broadcast_arrays(x + (wide + lift[:, None]) * np.sin(turn), y + (deep + lift[:, None]) * np.cos(turn), steps[:, None]))
        uv = np.dstack(np.broadcast_arrays((turn * wide.mean() / 40)[None], (steps / 40)[:, None]))
        rows = sheet(points, uv)
        out.append(outward(rows, np.column_stack([np.interp(rows[:, 2], height, line[:, 0]), np.interp(rows[:, 2], height, line[:, 1]), rows[:, 2]])))
    return np.concatenate(out)


def mane(line):
    """The dark, ragged fin down the back of `line` (x, y, z, half width, half depth)."""
    high = np.linspace(line[0, 2] + 8, line[-1, 2] - 4, 150)
    x, y, _, _, deep = (np.interp(high, line[:, 2], column) for column in line.T)
    t = np.mod(high / TUFT, 1)
    out = MANE * (.50 + .62 * t ** 1.6 * (1 - ramp(.86, 1.0, t))) * (1 + .22 * np.sin(high / 37)) * np.minimum(1, (high[-1] - high) / 60 + .35)
    outer = np.column_stack([x, y - deep - out, high - 7])
    inner = np.column_stack([x, y - deep + 4, high])
    return foil(outer, inner, 5.0, 170, 3, 18)


def mane_coat(rows):
    """Near black green, in rays."""
    rays = np.sin(rows[:, 2] * 1.1 + rows[:, 1] * .5)
    return mix(DEEP, INK, .45 + .3 * rays + .2 * mottle(rows[:, :3], 12))


def fin(model):
    """The webbed fin on each side behind the jaw: five bony rays with skin drawn in between them."""
    root, tips = np.array(FIN_ROOT, float), []
    for angle, reach in FIN_RAYS:
        up = np.radians(angle)
        tips.append(root + reach * np.array((.52, -.80 * np.cos(up), .95 * np.sin(up))))
        both(model, "horn", rod((root + (-3, 6, 0), root + .5 * (tips[-1] - root), tips[-1] * 1.0), (2.6, 1.5, .2), 6, (2, 10), 7), horn_coat)
    edge = [tips[0]]
    for one, two in zip(tips, tips[1:]):
        edge += [root + .80 * ((one + two) / 2 - root), two]
    both(model, "hide", foil(edge, [root + .12 * (spot - root) for spot in edge], 1.6, 28, 5, 14), crest_coat)


def serpent(_shell):
    """The living serpent, straight as the source's rest pose."""
    model, line = Model(), np.array([(MIDDLE, *station) for station in NECK], float)
    rows = body(np.column_stack([line, line[:, 4]]), 90, 24, up=(0, 1, 0), tile=(3, 85))
    model.add("scales", rows, hide(rows, ramp(.52, .62, rows[:, 4])))
    rows = belly_plates(smooth(line[:-1], 160))
    model.add("horn", rows, hide(rows, 1.0))
    model.add("hide", rows := mane(line), mane_coat(rows))
    for part in (skull(SKY, INK), jaw()):
        placed(model, part, lambda points: points + (MIDDLE, 0, 0), np.eye(3))
    return model


def placed(model, part, move, turn):
    """Add the Model `part` to `model` with its points through `move` and its normals turned by `turn`."""
    for skin, pieces in part.rows.items():
        for rows in pieces:
            model.add(skin, np.column_stack([move(rows[:, :3]), rows[:, 3:6] @ turn, rows[:, 6:8]]), rows[:, 8:])


def skull_coat(rows):
    """Green scales, darker on the crown and the muzzle."""
    return mix(hide(rows), DEEP, .55 * ramp(572, 590, rows[:, 2]) + .4 * ramp(84, 108, rows[:, 1]))


def horn_coat(rows):
    """Dark green horn."""
    return mix(HORN, DEEP, .5 + .5 * mottle(rows[:, :3], 14))


def crest_coat(rows):
    """Rust red, in rays."""
    rays = np.sin(rows[:, 1] * .9 + rows[:, 2] * .35)
    return mix(RUST, DEEP, .3 + .35 * rays + .15 * mottle(rows[:, :3], 9))


def loft(stations, count, sides, **how):
    """A body along the head's middle."""
    return body(np.column_stack([np.zeros(len(stations)), stations]), count, sides, **how)


def jaw():
    """The dragon's lower jaw over x = 0, with its gums, tongue and teeth."""
    model = Model()
    model.add("scales", rows := loft(JAW, 34, 24, tile=(4, 60), square=2.4), hide(rows, ramp(.35, .75, -rows[:, 5])))
    model.add("hide", loft(GUMS, 20, 18), GUM)
    model.add("hide", loft(LICKER, 20, 12), TONGUE)
    for y in np.linspace(38, 86, 9):
        half, size = np.interp(y, (20, 62, 80, 93), (22, 16.5, 13.5, 7)), 1.0 + .25 * np.sin(y * 2.1)
        both(model, "horn", rod(((half, y + 3, 533), (half, y + 3.6, 536.5), (half * 1.02, y + 3, 533 + 7 * size)), (1.5 * size, size, .1), 6, count=5), TOOTH)
    return model


def skull(iris, pupil):
    """The dragon's head over x = 0 without its jaw, looking along +y: teeth, eyes, horns, jaw spikes and crest."""
    model = Model()
    model.add("scales", rows := loft(SKULL, 48, 28, tile=(4, 60), square=2.3), skull_coat(rows))
    model.add("hide", loft(PALATE, 20, 18), GUM)
    for y in np.linspace(38, 100, 11):
        half, size = np.interp(y, (30, 60, 86, 98, 107), (24, 19.5, 15.5, 12, 7)), 1.0 + .5 * (y > 90) + .25 * np.sin(y * 2.1)
        lip = 547 - .2 * (y - 38)
        both(model, "horn", rod(((half, y, lip), (half * .97, y + 1, lip - 3.5), (half * .93, y + .3, lip - 8 * size)), (1.7 * size, 1.2 * size, .1), 6, count=5), TOOTH)
    both(model, "scales", rod(((24, 70, 566), (25.5, 62, 573), (25.5, 50, 577), (27, 36, 577), (27, 22, 573)), (1.5, 4.2, 5.2, 4.6, 1.2), 12, (2, 20), 24), skull_coat)
    both(model, "scales", rod(((22, 66, 559), (25.5, 54, 558.5), (28.5, 38, 558), (29.5, 22, 556)), (1.0, 3.2, 4.0, 1.0), 10, (2, 20), 20), skull_coat)
    both(model, "eye", ball((23.4, 55.5, 567.2), (3.6, 6.2, 4.6), 18), iris)
    both(model, "eye", ball((26.1, 57.0, 567.2), (1.2, 1.5, 3.4), 12), pupil)
    both(model, "scales", rod(((7.5, 90, 561.5), (10.8, 97, 559), (9.8, 103, 554.5), (5.2, 103.5, 554)), (1.4, 2.6, 2.4, 1.0), 9, count=16), skull_coat)
    both(model, "eye", ball((8.4, 100.5, 555.8), (2.4, 3.0, 1.9), 10), INK)
    both(model, "horn", rod(((22, 34, 577), (28, 22, 584), (32.5, -4, 595), (36, -28, 606), (37.5, -48, 612.5), (34.5, -66, 613)), (8.5, 8.0, 6.0, 4.0, 2.0, .2), 14, (2, 16), 34), horn_coat)
    both(model, "horn", rod(((22, 40, 546), (30, 26, 548), (42, 2, 547), (50.5, -16, 541.5), (53.5, -27, 537), (53.8, -34, 534)), (6.5, 7.0, 5.4, 3.0, 1.2, .2), 14, (2, 16), 30), horn_coat)
    for line in FEELERS:
        both(model, "horn", rod(line, (4.2, 3.4, 2.6, 1.9, 1.2, .15), 8, (2, 14), 20), horn_coat)
    fin(model)
    model.add("hide", rows := foil(*CREST, 5.0, 40, 10, 18), crest_coat(rows))
    return model


def dead_serpent(_shell):
    """The dead serpent floating in its long curve, head to the shore, belly in the water."""
    model, line = Model(), np.array(DRIFTING, float)
    top = line[:, 3]
    rows = body(np.column_stack([line[:, :2], top * .42, line[:, 2], top * .58, top * .46]), 130, 24, tile=(3, 110))
    model.add("scales", rows, hide(rows, .9 * ramp(.5, .7, -rows[:, 5])))
    way = line[0, :2] - line[1, :2]
    turn = np.arctan2(-way[0], way[1])
    across = np.array(((np.cos(turn), np.sin(turn), 0), (-np.sin(turn), np.cos(turn), 0), (0, 0, 1)))
    for part in (skull(DULL, GLAZE), jaw()):
        placed(model, part, lambda points: (points - (0, -6, 552)) * DEAD_SIZE @ across + (*line[0, :2], AFLOAT), across)
    return model


def nearest(points, others):
    """How far each point is from the closest of `others`; endless where it is no point of the head."""
    out, held = np.full(len(points), np.inf), points[:, 2] > 500
    out[held] = [np.abs(others - point).sum(1).min() for point in points[held]]
    return out


def serpent_rig():
    """The neck's links turned as the source's rings lie, the head and the jaw as the source's own."""
    every = frames("ISLAND", "SERPA001")
    rest = every[0]
    rings = [np.flatnonzero(np.abs(rest[:, 2] - z) < 2) for z in RINGS]
    chin = np.flatnonzero((rest[:, 2] > 515) & (rest[:, 2] < 532.5) & (rest[:, 1] > 37) & (rest[:, 1] < 105) & (np.abs(rest[:, 0]) < 30))
    crown = np.flatnonzero(rest[:, 2] > 543)
    names = [f"Neck{i}" for i in range(len(RINGS))] + ["Head", "Jaw"]
    joints = np.array([rest[ring].mean(0) for ring in rings] + [NAPE])

    def pose(shown):
        """The turn of every bone relative to its parent in the frames `shown`."""
        then = every[shown]
        turn, shift = fitted(rest[crown], then[:, crown])
        line = np.stack([then[:, ring].mean(1) for ring in rings] + [turn @ np.array(NAPE) + shift], 1)
        ways, straight = np.diff(line, axis=1), np.diff(joints, axis=0)
        ways /= np.linalg.norm(ways, axis=2, keepdims=True)
        straight /= np.linalg.norm(straight, axis=1, keepdims=True)
        own = [np.array([between(straight[i], way) for way in ways[:, i]]) for i in range(len(RINGS))]
        own += [as_quaternions(turn), as_quaternions(fitted(rest[chin], then[:, chin])[0])]
        before = [np.tile((1.0, 0, 0, 0), (len(shown), 1)), *own]
        return {name: product(last * (1, -1, -1, -1), now) for name, last, now in zip(names, before, own)}, {}

    def share(points):
        """Shares by height up the neck; what lies past the nape is the head's, below the mouth the jaw's."""
        _, y, z = points.T
        near = [nearest(points, part) for part in lips]
        past = [np.ones(len(points))] + [ramp(at - BLEND, at + BLEND, z) for at in joints[1:-1, 2]]
        past += [ramp(NAPE[2] - 26, NAPE[2] + 8, z + .6 * np.clip(y - 12, 0, 40)), np.zeros(len(points))]
        jaws = ramp(8, 26, y) * (near[1] < near[0]) * (z > 500)
        return np.column_stack([np.column_stack([a - b for a, b in zip(past, past[1:])]) * (1 - jaws)[:, None], jaws])

    lips = [np.concatenate([rows[:, :3] for pieces in part.rows.values() for rows in pieces]) + (MIDDLE, 0, 0) for part in (skull(SKY, INK), jaw())]
    pivots = dict(zip(names, [*joints, (MIDDLE, 8, 540)]))
    return Rig(pivots, dict(zip(names, ["", *names])), share, clips=motions("ISLAND", "SERPENT", pose))


SERPENT_RIG = serpent_rig()
