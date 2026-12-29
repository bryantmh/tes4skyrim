"""The harbor wall's pages: the town's masonry, the star tiles, the crowned fist, and what of them the models build."""
from functools import partial

import numpy as np

from building import Fitting
from compose import Bar, Cut, Piece, Set, column, composed, row
from ornament import domed
from laid import layouts
import pages as town
from scans import Stuff, cut, surface
from skins import Skin, blend, grid, grime, step

#: The large stones 90_5 draws, each cut once across.
STONES = (*column(0, 62, -28, 36, 100), *column(62, 128, 4, 68, 132))
BOULDER = Stuff("Rock030", relief=2.6, contrast=1.1)
#: How far the crown's rings and rays reach from the middle of the fist, and the middle, in texels of 94_0.
CROWN_RING, CROWN_MIDDLE = (42, 55), (126.5, 104.0)
GILT, FIST, FIELD = (196, 134, 92), (92, 82, 52), (36, 22, 22)
HEADS = (((126.5, 16), (135, 39), (118, 39)), ((98, 21), (115, 39), (100, 45)), ((79, 37), (97, 48), (84, 59)))
SHAFTS = ((126.5, 39, 126.5, 49.4, 7), (107, 41.5, 111, 51.6, 7), (90, 53, 93, 58.5, 11))


def placed(spots, middle, scale=1.0, turn=0.0, mirror=1):
    """Points of the upright crown turned by `turn` degrees round the fist and laid round `middle`."""
    x, y = (np.array(spots, float) - CROWN_MIDDLE).T * scale
    cos, sin = np.cos(np.radians(turn)), np.sin(np.radians(turn))
    out = np.column_stack([mirror * x * cos - y * sin + middle[0], mirror * x * sin + y * cos + middle[1]]).round(3)
    return [tuple(map(float, spot)) for spot in out]


def crown(middle=CROWN_MIDDLE, scale=1.0, turn=0.0):
    """The pieces of one five-rayed crown: its ring in flat wedges, then arrowheads and shafts."""
    ends = np.radians(np.linspace(-39, 39, 7))
    inner, outer = (np.column_stack([r * np.sin(ends), -r * np.cos(ends)]) + CROWN_MIDDLE for r in CROWN_RING)
    wedges = [Cut(tuple(placed([outer[i], outer[i + 1], inner[i + 1], inner[i]], middle, scale, turn))) for i in range(6)]
    rays = []
    for mirror in (1, -1):
        for head, (x0, y0, x1, y1, wide) in list(zip(HEADS, SHAFTS))[0 if mirror == 1 else 1:]:
            spots = placed(head, middle, scale, turn, mirror)
            rays.append(Cut(tuple(spots[::mirror])))
            start, end = placed([(x0, y0), (x1, y1)], middle, scale, turn, mirror)
            rays.append(Bar(*start, *end, wide * scale))
    return (*wedges, *rays)


CROWNS = tuple(piece for turn in (0, 90, -90) for piece in crown(turn=turn))
FINGERS = tuple(Cut(((left, top + 7), (left + 3, top + 1), ((left + right) / 2, top - 2), (right - 3, top + 1), (right, top + 7),
                     (right, low), (left, low)))
                for left, right, top, low in ((101, 112.4, 82, 110), (113.6, 125, 80, 110), (126.2, 138.4, 80, 96), (139.6, 152, 82, 96)))
THUMB = Cut(((127, 97), (146, 95), (153, 99), (153, 109), (127, 111)))
PALM = Cut(((101, 111), (153, 109), (153, 116), (146, 129), (108, 129), (101, 118)))
CUFFS = (Cut(((108, 131), (146, 131), (152, 138), (146, 143.5), (108, 143.5), (102, 138))),
         Cut(((104, 146), (149, 146), (160, 163), (95, 163))), Cut(((117, 163), (136, 163), (126.5, 175))))
EMBLEM_BORDER = (*row(-1, 9, -5, 261), *row(181, 193, -5, 261), *column(-1, 11, 9, 181), *column(243.5, 257, 9, 181))
EMBLEM_FRAME = (*row(12, 24, 14, 240), *row(167, 178, 14, 240), *column(14, 28, 24, 167), *column(227, 240, 24, 167))



def smaller(pieces, middle, scale):
    """The fist's `pieces` drawn `scale` as large about `middle`."""
    return tuple(Cut(tuple(placed(piece.corners, middle, scale))) for piece in pieces)


#: The worn stone emblem of 134_2, on the harbor arch's keystone.
KEY_MIDDLE, KEY_SCALE = (48, 69), .56
KEY_CROWNS = tuple(piece for turn in (0, 90, -90) for piece in crown(KEY_MIDDLE, KEY_SCALE, turn))
KEY_FIST, KEY_FINGERS = smaller((PALM, *CUFFS), KEY_MIDDLE, KEY_SCALE), smaller((*FINGERS, THUMB), KEY_MIDDLE, KEY_SCALE)
#: The arch of 147_0: its rails, the smooth band inside them and the crown under it.
RAILS = tuple(Bar(*line, 4.0) for line in ((78, 27, 178, 27), (77, 27, 28, 74), (179, 27, 231, 77), (28, 73, 28, 126), (231, 76, 231, 126)))
STILE = (Piece(126, 4, 132, 64),)
SMALL_CROWN = crown((127.5, 143.0), .88)
#: The boards and square tiles of 147_1.
BOARDS, TILES = (Piece(36, -5, 66, 133), Piece(84, -5, 101, 133)), (*column(8, 29, *np.arange(-3.5, 130, 32.5)), *column(108, 128, *np.arange(-3.5, 130, 32.5)))
TOOTHED = (*row(-1, 12, -5, 133), *row(116, 129, -5, 133), *column(-1, 12, 12, 116), *column(116, 129, 12, 116))


def star_pieces(reach):
    """A square of half size `reach` about the middle of a 128 page, and the four points of the square set across it."""
    tip, half = reach * np.sqrt(2), reach * np.sqrt(2) - reach
    points = np.array([(-half, -reach), (0, -tip), (half, -reach)])
    turned = [points @ np.array([(np.cos(a), np.sin(a)), (-np.sin(a), np.cos(a))]) + 64 for a in np.radians((0, 90, 180, 270))]
    return Piece(64 - reach, 64 - reach, 64 + reach, 64 + reach), *(Cut(tuple(map(tuple, spots.round(3).tolist()))) for spots in turned)


def coping_skin():
    """Dressed stone for moldings and coping, cut in long blocks across the page."""
    shape = (256, 1024)
    tone, relief = cut(town.ROCK, shape, 21, tiling=True)
    u, _ = grid(shape)
    joint = step(.010, .003, np.abs(np.mod(u * 4 + .5, 1) - .5) / 4)
    color = np.array((.47, .37, .26)) * tone * (1 - .6 * joint)[..., None]
    return grime(Skin(color, relief - 9 * joint, np.full(shape, .16)), .2, 22)


def star(x, y, turn=0.0):
    """Size of the eight-pointed star (two crossed squares) through each point."""
    a, b = x * np.cos(turn) + y * np.sin(turn), y * np.cos(turn) - x * np.sin(turn)
    return np.minimum(np.maximum(np.abs(a), np.abs(b)), (np.abs(a) + np.abs(b)) / np.sqrt(2))


def tile_skin():
    """The turret's painted clay tile: a sawtooth frame around nested eight-pointed stars, brightest at the heart."""
    shape = (1024, 1024)
    u, v = grid(shape)
    x, y = 2 * u - 1, 2 * v - 1
    edge, along = np.maximum(np.abs(x), np.abs(y)), np.where(np.abs(x) > np.abs(y), v, u)
    tone, relief = cut(town.PEELING, shape, 25, tiling=True)
    tooth = np.abs(np.mod(along * 9, 1) - .5) * 2
    pale = step(.03, -.03, (edge - .83) / .15 - tooth) * step(.83, .845, edge)
    field, large, small = star(x, y), step(.60, .59, star(x, y)), step(.34, .33, star(x, y))
    color = np.broadcast_to(np.array((.36, .15, .10)), (*shape, 3))
    for paint, where in (((.62, .33, .24), pale), ((.47, .22, .13), large), ((.72, .43, .21), small),
                         ((.80, .60, .34), step(.17, .16, star(x, y, np.pi / 8)))):
        color = blend(color, paint, .92 * where)
    groove = sum(step(.014, .005, np.abs(field - r)) for r in (.60, .47, .34)) + step(.014, .005, np.abs(edge - .80))
    groove = np.clip(groove + step(.985, .995, edge), 0, 1)
    skin = Skin(blend(color, (.10, .05, .035), .8 * groove) * tone, relief + 7 * large + 9 * small + 8 * pale - 9 * groove,
                .20 + .08 * small)
    return grime(skin, .3, 26)


def vine_skin():
    """90_7: winding stems crossing over a hollowed ground, a bud in every cell, between two rails and rows of leaves."""
    shape = (1024, 1024)
    u, v = grid(shape)
    x, y, turn = 128 * u, 128 * v, 6 * np.pi * u
    tone, relief = cut(town.SANDSTONE, shape, 27, tiling=True)
    near = np.mod(x - 4 - 3.5 * np.sin(2 * np.pi * (y - 21) / 43) + 21.33, 42.67) - 21.33
    stems = [domed(near, 4.6)] + [domed(y - at - 6 * way * np.sin(turn), 4.0) for at, way in ((42.5, 1), (85.5, -1))]
    side, up = np.mod(x - 4, 42.67) - 21.33, np.mod(y - 42.5 + 21.5, 43) - 21.5
    cell = np.mod(y - 42.5, 43) - 21.5
    buds = [domed(np.hypot(side, cell * .8), 6.5), *(.7 * domed(np.hypot((side - 9 * way) * .8 - .3 * cell, cell + .5 * way * side), 5.5)
                                                     for way in (1, -1)), .6 * domed(np.hypot(side * .7, up), 3.5)]
    field = step(20, 24, y) * step(108, 104, y)
    carved_in = np.maximum.reduce([*stems, *buds]) * field
    rails = np.maximum(domed(y - 21, 2.4), domed(y - 107, 2.4))
    lean = np.abs(np.mod(x / 21.33 + .5, 1) - .5) * 21.33
    leaves = np.maximum(*(domed(lean - 1.2 - .55 * away, 2.6) * step(1.5, 3, away) * step(15, 13.5, away) for away in (y - 3, 125 - y)))
    raised = np.maximum.reduce([carved_in, rails, .9 * leaves])
    color = blend(np.broadcast_to(np.array((.25, .095, .065)), (*shape, 3)), (.60, .29, .21), np.clip(1.25 * raised, 0, 1) ** .7)
    return grime(Skin(color * tone, 20 * raised + relief, np.full(shape, .16)), .3, 28)


def gilt(*pieces):
    """The crown's hammered gilt bronze."""
    return Set(pieces, town.IRON, lift=16.0, corner=2.0, bevel=7.0, ragged=1.5, gap=0.0, vary=.05, paint=GILT, forged=.35, joined=True)


def carved(*pieces, lift=12.0, paint=FIST, gap=1.0):
    """Worn stone carving."""
    return Set(pieces, town.ROCK, lift=lift, corner=7.0, bevel=16.0, ragged=2.5, gap=gap, vary=.05, paint=paint)


HEWN = {"stuff": BOULDER, "corner": 20.0, "bevel": 20.0, "ragged": 9.0, "vary": .13, "keep": .75, "hewn": 11.0}
RED_WALL = partial(town.red_wall, **HEWN)


def masonry(stem, stones):
    """A wall of large, roughly dressed stones."""
    return composed(stem, [Set(stones, **HEWN)], town.MORTAR)


def emblem_skin():
    """94_0: the stone fist inside three gilt crowns, on a dark field in a stone frame."""
    return composed("94_0", [carved(*EMBLEM_BORDER, paint=(132, 104, 66), lift=14.0), carved(*EMBLEM_FRAME, paint=(82, 72, 40)),
                             carved(PALM, *CUFFS), carved(*FINGERS, lift=18.0), carved(THUMB, lift=22.0), gilt(*CROWNS)],
                    town.ROCK, fill=FIELD, wraps=False)


def keystone_skin():
    """134_2: the fist and its crowns cut in the arch's own pale stone."""
    crowns = Set(KEY_CROWNS, town.ROCK, lift=12.0, corner=2.0, bevel=7.0, ragged=1.5, gap=0.0, vary=.05, paint=(168, 162, 150), joined=True)
    return composed("134_2", [crowns, carved(*KEY_FIST, paint=(150, 144, 132)), carved(*KEY_FINGERS, lift=18.0, paint=(160, 154, 142))], town.ROCK, blur=14.0, wraps=False)


SKINS = {
    **{page: town.SKINS[page] for page in ("131_0", "131_2", "132_0")}, "134_2": keystone_skin,
    "83_2": partial(surface, "83_2", town.IRON, scale=16, blur=2.0),
    "88_2": partial(surface, "88_2", town.ROCK, scale=16, blur=3.0), "90_0": partial(masonry, "90_0", town.WALL_STONES), "90_1": partial(RED_WALL, "90_1"),
    "90_2": partial(town.flaked, RED_WALL), "90_5": partial(masonry, "90_5", STONES), "90_6": town.SKINS["90_6"],
    "88_0": partial(masonry, "88_0", STONES), **{page: town.SKINS[page] for page in ("16_7", "133_1")},
    "90_8": tile_skin, "coping": coping_skin,
    "94_0": emblem_skin, "90_7": vine_skin,
    "147_0": partial(composed, "147_0", [Set((*RAILS, *STILE), town.SANDSTONE, paint=(134, 74, 58), **town.FLUSH), gilt(*SMALL_CROWN)],
                     town.SANDSTONE, blur=.8, form=1.0, inset=0.0),
    "147_1": partial(composed, "147_1", [Set(BOARDS, town.DARK_WOOD, **town.BOARD), Set(TILES, town.SANDSTONE, **town.TILE)],
                     town.MORTAR, fill=(26, 15, 14))}
#: The pages whose stones go on round an edge.
LAYOUTS = layouts(("131_0", "131_2", "90_0", "90_1", "90_2", "90_5", "88_0"))
FITTINGS = {
    "134_2": Fitting(0.0, ((KEY_CROWNS, 4.0), (KEY_FIST, 4.5), (KEY_FINGERS, 6.5))),
    "94_0": Fitting(0.0, ((EMBLEM_BORDER, 9.0), (EMBLEM_FRAME, 4.0), ((PALM, *CUFFS), 9.0), (FINGERS, 12.0),
                          ((THUMB,), 14.0), (CROWNS, 8.0))),
    "90_8": Fitting(0.0, ((TOOTHED, 4.0), (star_pieces(38.4), 3.0), (star_pieces(21.8), 6.0))),
    "147_0": Fitting(0.0, ((RAILS, 5.0), (STILE, 6.0), (SMALL_CROWN, 6.0))),
    "147_1": Fitting(0.0, ((BOARDS, 5.0), (TILES, 2.5)))}
