"""The chairs and tables: joined boards on the source's own measures, and the burnt set of the alchemist's house."""
import numpy as np

from joinery import Joiner, board, shaped, turned_about
from remodel import Model

#: The leg snapped off the broken chair, on the floor beside it.
SNAPPED = ((-33.5, 8.2, -14.6), (-14.2, -17.8, -8.8))
#: The planks of the burnt table, along x: the two flat outlines beside the split, and the plain ones' edges.
SPLIT = [((-47.6, -15.8), (47.8, -15.8), (48, -1.4), (45, .2), (38, -.6), (31, .6), (24, 1.8), (17, 2.4), (9, 3.4), (4, 3.6), (-47.8, 3.6)),
         ((-47.8, 3.9), (4, 3.9), (10, 5.8), (17, 6.8), (23, 5.4), (31, 4.4), (36, 3.2), (43, 5.2), (46, 6.2), (47.8, 7.6), (47.6, 18.4), (-47.9, 18.4))]
CORNER = ((-41.6, -47.8), (47.8, -47.8), (48, -32), (-47.8, -32), (-48, -39.2), (-45.8, -38), (-44.6, -41.8), (-42, -42.4), (-40.4, -45.6))


def chair(shell, skin, turn=0, seed=1, broken=False):
    """A chair, its back at -x before it is turned: planked seat, raked posts, a plank back and pegged stretchers.

    The seat's height is the shell's own, so a chair whose seat is brought down for a sitter gets the same treatment.
    """
    model = Joiner(seed=seed, vary=.07)
    foot, under, seat, back, top = np.unique(shell.points[:, 2].round(1))[[0, 1, 2, -2, -1]]
    for side in (-1, 1):
        model.board(skin, (-15.4, side * 14.4, foot), (-13.7, side * 13.4, seat - .4), 3.1, 3.1, up=(1, 0, 0), bevel=.45)
        model.board(skin, (-13.7, side * 13.4, seat - .8), (-15.6, side * 12.7, top), 3.0, 2.9, up=(1, 0, 0), bevel=.45, taper=.92)
        stub = foot + 21 if broken and side < 0 else foot
        model.board(skin, (15.5, side * 14.4, stub), (14.3, side * 13.5, seat - 1.6), 3.1, 3.1, up=(1, 0, 0), bevel=.45)
        if side > 0 or not broken:
            model.board(skin, (-14.8, side * 14.1, foot + 11), (15, side * 14.1, foot + 11), 1.3, 2.1, bevel=.3)
        model.board(skin, (-12.4, side * 13.4, (under + seat) / 2 - .8), (13.2, side * 13.4, (under + seat) / 2 - .8), 1.6, seat - under - .6, bevel=.3)
    for x in (-13.2, 14.1):
        model.board(skin, (x, -12.4, (under + seat) / 2 - .8), (x, 12.4, (under + seat) / 2 - .8), 1.6, seat - under - .6, bevel=.3)
    if not broken:
        model.board(skin, (0, -13.8, foot + 11), (0, 13.8, foot + 11), 2.0, 1.2, bevel=.3)
    edges = np.array((-15.2, -8.1, -.4, 7.7, 15.2))
    for low, high in zip(edges, edges[1:]):
        model.box(skin, (-13.2 if abs(low + high) > 20 else -15.2, low + .1, seat - 1.7), (16.2, high - .1, seat + .15), 0, bevel=.4, stations=1)
    lean = np.array((-1.9, 0, 1)) * (1, 0, (top - seat)) / (top - seat)
    middle = (back + top) / 2 - .4
    x = -13.7 - 1.9 * (middle - seat) / (top - seat)
    model.board(skin, (x, -11.6, middle), (x, 11.6, middle), 1.5, top - back - .6, up=lean, bevel=.5, stations=1)
    for side in (-1, 1):
        model.rivets(skin, [(x + 1.6, side * 12.8, middle + h) for h in (-3.4, 3.4)], (1, 0, .1), .55, .7)
    return turned(model, lambda rows: turned_about(rows, turn))


def turned(model, how, soot=None):
    """The model with every part passed through `how`; `soot` gives each of its corners a tint."""
    out = Model()
    for skin, parts in model.rows.items():
        for part in parts:
            rows = how(part[:, :8])
            out.add(skin, rows, part[:, 8:] * (1 if soot is None else soot(rows)[:, None]))
    return out


def scorched(rows, middle, reach):
    """Blackest at `middle`, clean beyond `reach`, in tongues."""
    away = np.linalg.norm(rows[:, :3] - middle, axis=1) / reach
    away += .18 * np.sin(rows[:, 0] / 3.1 + rows[:, 1] / 4.3)
    return np.clip(.2 + .8 * away, .2, 1.1)


def broken_chair(shell):
    """The burnt chair on its back, one leg snapped off and lying by it."""
    whole = chair(chair_like(shell), "char", seed=7, broken=True)
    model = turned(whole, fallen, lambda rows: scorched(rows, (4, 4, 0), 30))
    model.add("char", board(*SNAPPED, 3, 3, seed=77, worn=.6, taper=.9), .8)
    return model


def fallen(rows):
    """Rows of a standing chair, thrown on its side with its back away from the viewer."""
    out = rows.copy()
    for at in (0, 3):
        x, y, z = rows[:, at:at + 3].T
        out[:, at:at + 3] = np.column_stack([z, (2.0 if at == 0 else 0) - x, -y])
    return out


def chair_like(shell):
    """A stand-in shell with the heights a standing chair of the same make has."""
    points = np.zeros((5, 3))
    points[:, 2] = (-36, -3, 1, 23, 36)
    return type(shell)(points, shell.faces[:0], shell.uv[:0], shell.page[:0])


def long_table(shell):
    """The long table: six planks between end boards over a coved frame, on chamfered legs."""
    model = Joiner(seed=2)
    edges = np.linspace(-47.8, 47.8, 7)
    for low, high in zip(edges, edges[1:]):
        model.box("walnut", (-89.4, low + .15, 28.6), (89.4, high - .15, 32), 0, bevel=.5, stations=2)
    for side in (-1, 1):
        low, high = sorted((side * 89.8, side * 96))
        model.box("walnut", (low, -48, 28.3), (high, 48, 32.1), 1, bevel=.6, stations=1)
        model.rivets("iron", [(side * 92.9, y, 32) for y in (edges[1:] + edges[:-1]) / 2], (0, 0, 1), .8)
        for height, reach in ((26.6, 2.6), (28.6, 1.0)):
            model.box("walnut", (-96 + reach, side * (45.4 - reach / 2) - 1.8, height - 1.8), (96 - reach, side * (45.4 - reach / 2) + 1.8, height), 0, bevel=.7)
            model.box("walnut", (side * (93.4 - reach / 2) - 1.8, -45, height - 1.8), (side * (93.4 - reach / 2) + 1.8, 45, height), 1, bevel=.7)
        model.box("walnut", (-83, side * 40.5 - 1.2, 19), (83, side * 40.5 + 1.2, 27), 0, bevel=.4, stations=1)
        model.box("walnut", (side * 88 - 1.2, -35, 19), (side * 88 + 1.2, 35, 27), 1, bevel=.4)
        for end in (-1, 1):
            model.board("walnut", (end * 86, side * 38, 27), (end * 86, side * 38, -32), 8, 8, up=(1, 0, 0), bevel=1.3, taper=.86)
            model.rivets("walnut", [(end * 82, side * 41.9, z) for z in (21, 24.6)], (0, side, 0), .7, .7)
    return model


def plank_table(shell):
    """The orange table: five planks, one checked along its grain, on battens and four plain legs."""
    model = Joiner(seed=3)
    edges = np.array((-38.3, -23.6, -8.9, 5.4, 6.1, 21.2, 36.7))
    for low, high in zip(edges, edges[1:]):
        if high - low > 2:
            model.box("orange", (-47.5 + model.rng.uniform(0, .6), low + .18, 19.4), (49 - model.rng.uniform(0, .6), high - .18, 25), 0, bevel=.6, stations=2)
    for x in (-40.1, 41.5):
        model.box("orange", (x - 2.6, -34, 16.2), (x + 2.6, 33, 19.6), 1, bevel=.5)
        model.rivets("iron", [(x, y, 24.95) for y in (-34, -27, -20, -12, -5, 2, 10, 17, 25, 32)], (0, 0, 1), .6)
        for y in (-21.3, 21.4):
            model.board("orange", (x, y, 17), (x, y, -35), 4.2, 6.3, up=(0, 1, 0), bevel=.6, stations=1)
            way = np.sign(-x)
            model.board("orange", (x + way * 1.4, y, 4), (x + way * 13, y, 18.6), 2.2, 2.6, up=(0, 1, 0), bevel=.4)
    return model


def round_table(shell):
    """The tavern's round table: nine heavy planks pegged to battens, on four splayed legs."""
    model, radius = Joiner(seed=4, vary=.17), 125.0
    edges = np.linspace(-radius, radius, 10) + np.r_[0, model.rng.uniform(-3, 3, 8), 0]
    for low, high in zip(edges, edges[1:]):
        across = np.clip(np.linspace(low + .8, high - .8, 7), -radius * .996, radius * .996)
        reach = np.sqrt(radius ** 2 - across ** 2)
        outline = np.concatenate([np.column_stack([reach, across]), np.column_stack([-reach, across])[::-1]])
        rise = model.rng.uniform(-.25, .25)
        model.lay("moss", lambda seed: turned_about(shaped(outline, 18.4, 24 + rise, 2, seed, 1.7, 50.0), 90))
        middle = -(low + high) / 2
        model.rivets("iron", [(middle + step, y, 23.9 + rise) for y in (-70, 70) for step in (-5, 5) if abs(middle + step) < 98], (0, 0, 1), 1.1, .8)
    for y in (-70, 70):
        model.box("moss", (-98, y - 6, 14), (98, y + 6, 18.8), 0, bevel=1.2, stations=2)
        for x in (-1, 1):
            model.board("moss", (x * 55, np.sign(y) * 71, 15), (x * 62, np.sign(y) * 80, -36), 16, 16, up=(1, 0, 0), bevel=2.0, worn=.5)
        model.box("moss", (-56, np.sign(y) * 75 - 2.4, -12), (56, np.sign(y) * 75 + 2.4, -5), 0, bevel=.8)
    return model


def burnt_table(shell):
    """The burnt table: planks split from one end, a corner broken away, charred round its middle."""
    model = Joiner(seed=5)
    for outline in (CORNER, *SPLIT):
        model.lay("char", shaped, np.array(outline), 22, 26, 2, bevel=.4, crease=45)
    for low, high in ((-31.8, -16), (18.7, 33), (33.3, 48)):
        model.box("char", (-47.8 + model.rng.uniform(0, 1), low, 22), (47.9 - model.rng.uniform(0, 1), high - .2, 26), 0, bevel=.45, stations=6)
    for side in (-1, 1):
        model.box("char", (-36, side * 38 - 1.1, 17), (36, side * 38 + 1.1, 22.2), 0, bevel=.35, stations=1)
        model.box("char", (side * 38 - 1.1, -36, 17), (side * 38 + 1.1, 36, 22.2), 1, bevel=.35, stations=1)
        for end in (-1, 1):
            model.board("char", (end * 38, side * 38, 22.1), (end * 38, side * 38, -26), 4.2, 4.2, up=(1, 0, 0), bevel=.5, taper=.92)
    return turned(model, lambda rows: rows, lambda rows: scorched(rows, (8, 4, 24), 58))
