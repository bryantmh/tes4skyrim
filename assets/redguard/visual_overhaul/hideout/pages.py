"""The smugglers' hideout's texture pages: framed plank and plaster walls, plank walks, banded posts and louvered shutters."""
from functools import partial
from pathlib import Path
import runpy

from building import Fitting
from compose import Bar, Cut, Piece, Set, column, composed, row, stud
from scans import Stuff, surface
from setpiece import plain

TOWN = runpy.run_path(str(Path(__file__).resolve().parent.parent / "town/pages.py"))
WOOD, DARK_WOOD, MORTAR, BOARD, iron, nails = (TOWN[name] for name in ("WOOD", "DARK_WOOD", "MORTAR", "BOARD", "iron", "nails"))
PLASTER = Stuff("PaintedPlaster006", relief=2.6, contrast=1.0, hue=.12)
PAINT, COAT = Stuff("Metal023", relief=1.4, contrast=.45, gloss=.25, hue=.1), {"lift": 0.0, "corner": 1.0, "bevel": 2.0, "gap": 0.0, "keep": 0.0}
#: Weathered planks, their split ends and the frame round them.
OLD = {**BOARD, "ragged": 3.0, "vary": .14, "keep": .9}
FRAME = {**BOARD, "lift": 18.0, "corner": 4.0, "bevel": 8.0, "keep": .9}
SHOWN = {**OLD, "lift": -10.0, "ragged": 6.0}


def framed(wide):
    """The top beam, the posts and the sill round a wall page `wide` texels across."""
    return (Piece(-20, -2, wide + 20, 25.5), Piece(-3, 25.5, 19.5, 259), Piece(wide - 20.5, 25.5, wide + 3, 259),
            Piece(19.5, 248.5, wide - 20.5, 259))


WIDE, NARROW = framed(256), framed(128)
BOARDS = {"215_1": (*row(25.5, 92.5, 19.5, 235.5), *row(94, 168, 19.5, 235.5), *row(170, 225, 19.5, 235.5), *row(226.5, 248.5, 19.5, 235.5)),
          "215_4": (*row(25.5, 90.5, 19.5, 107.5), *row(92, 166, 19.5, 107.5), *row(168.5, 224.5, 19.5, 107.5), *row(226, 248.5, 19.5, 107.5)),
          "216_0": tuple(Piece(-20, top, 150, bottom) for top, bottom in ((-14, 23.5), (26, 56), (58.5, 83.5), (86, 112))),
          "216_1": tuple(Piece(-20, top, 40, bottom) for top, bottom in ((-14, 23.5), (26, 56), (58.5, 83.5), (86, 112)))}
BOARDS["216_2"] = tuple(Piece(-20, top, 150, bottom) for top, bottom in ((.5, 45.5), (47, 83.5), (85.5, 127.5)))
#: The quay's wall: two rails between its posts, planks behind.
QUAY = (Piece(-20, -2, 148, 25.5), Piece(-3, 25.5, 19.5, 259), Piece(107.5, 25.5, 131, 259), Piece(19.5, 126, 107.5, 147), Piece(19.5, 210, 107.5, 231.5))
BOARDS["215_5"] = (*row(25.5, 90.5, 19.5, 107.5), *row(92.5, 126, 19.5, 107.5), *row(147, 180, 19.5, 107.5), *row(181.5, 210, 19.5, 107.5),
                   *row(231.5, 259, 19.5, 107.5))
#: The buoy's painted bands and the iron hoops between them.
HOOPS = (Piece(-5, 22.6, 70, 26.6), Piece(-5, 45, 70, 48.6))
#: Where the plaster has fallen off the planks.
BARE = {"215_2": (Cut(((19.5, 226), (36, 220), (58, 217), (86, 219), (107.5, 225), (107.5, 248.5), (19.5, 248.5))),
                  Cut(((86, 84), (91, 74), (107.5, 77), (107.5, 86), (93, 88)))),
        "215_3": (Cut(((68, 25.5), (138, 25.5), (134, 34), (122, 39), (82, 36))), Cut(((19.5, 72), (52, 71), (62, 77), (55, 82), (19.5, 84))),
                  Cut(((197, 86), (206, 75), (218, 72), (225, 76), (214, 85))), Cut(((19.5, 216), (38, 209), (62, 210), (78, 226), (72, 244), (19.5, 244))),
                  Cut(((174, 247), (178, 238), (192, 237), (187, 248))))}
BANDS = (*row(17.5, 30, -20, 52), *row(128, 141, -20, 52), *row(217.5, 230, -20, 52))
BAND_NAILS = tuple((x, y) for y in (23.7, 134.5, 223.7) for x in (5.5, 16, 26.5))
#: The louvered shutters: frame, meeting stiles and slats under their pointed head.
SHUTTER = (*column(-1, 5, 22, 161), *column(67, 73, 22, 161), Bar(-1, 23, 36, 1.5, 6), Bar(73, 23, 36, 1.5, 6), Piece(-1, 154, 73, 161))
STILES = (Piece(29.5, 10, 35.4, 154), Piece(36.6, 10, 42.5, 154))
SLATS = tuple(Piece(left, top, left + 24.5, top + 9.6) for left in (5, 42.5) for top in range(27, 150, 11))


def plastered(stem, frame):
    """Cracked white plaster in a timber frame, fallen off the planks in places."""
    return composed(stem, [Set(BARE[stem], WOOD, paint=(74, 72, 44), **SHOWN), Set(frame, WOOD, **FRAME)], PLASTER, blur=16, inset=3.0, form=.7)


def planked(stem, frame=()):
    """Mossy planks, in a timber frame or alone."""
    sets = [Set(BOARDS[stem], WOOD, **OLD), *([Set(frame, WOOD, **FRAME)] if frame else [])]
    return composed(stem, sets, MORTAR, fill=(18, 17, 10))


SKINS = {page: TOWN["SKINS"][page] for page in ("131_0", "131_3", "132_0", "132_1", "132_2", "133_1", "133_2", "133_6", "16_7")} | {
    "133_0": partial(TOWN["SKINS"]["133_0"], fill=None, blur=1.6, shadow=.3, bright=1.7),
    "215_1": partial(planked, "215_1", WIDE), "215_4": partial(planked, "215_4", NARROW),
    "215_2": partial(plastered, "215_2", NARROW), "215_3": partial(plastered, "215_3", WIDE),
    "216_0": partial(planked, "216_0"), "216_1": partial(planked, "216_1"),
    "216_2": partial(planked, "216_2"), "216_3": partial(surface, "216_3", WOOD, blur=2.0, joints=6.0, form=.8),
    "216_4": partial(surface, "216_4", Stuff("Wood062", relief=1.6, contrast=1.15, gloss=.2, turn=90.0), blur=2.0, joints=4.0, form=.6),
    "215_5": partial(planked, "215_5", QUAY), "0c0f13": partial(plain, (12, 15, 19), "smooth", .1),
    "215_0": partial(surface, "215_0", Stuff("Rock030", .5, relief=3.4, contrast=1.6, gloss=.1, hue=.2), blur=1.2, form=1.6),
    "171_0": partial(surface, "171_0", Stuff("Ground048", .5, relief=3.0, contrast=1.7, gloss=.08, hue=.2), blur=1.2, form=.9),
    "218_1": partial(composed, "218_1", [Set((Piece(-5, 0, 70, 23),), PAINT, paint=(126, 60, 42), **COAT), Set((Piece(-5, 26, 70, 45.5),), PAINT, paint=(172, 168, 158), **COAT),
                                         Set((Piece(-5, 48, 70, 61),), PAINT, paint=(62, 70, 100), **COAT), iron(*HOOPS)], MORTAR, scale=16),
    "217_0": partial(surface, "217_0", PLASTER, blur=.8, form=1.0), "217_1": partial(surface, "217_1", PLASTER, blur=2.0, form=.8),
    "217_2": partial(surface, "217_2", PLASTER, scale=16, blur=.8, form=1.2),
    "16_8": partial(composed, "16_8", [iron(*BANDS), nails(2.7, *BAND_NAILS)], Stuff("Wood067", relief=1.5, contrast=.75, gloss=.22, hue=.15, turn=90.0),
                    inset=0.0, shadow=.4),
    "218_2": partial(composed, "218_2", [Set(SLATS, WOOD, **{**OLD, "vary": .2}), Set(STILES, WOOD, paint=(50, 48, 26), **{**BOARD, "lift": 14.0}),
                                         Set(SHUTTER, WOOD, paint=(86, 68, 40), **{**BOARD, "lift": 18.0})], MORTAR, fill=(12, 11, 7), wraps=False)}
#: {page: Fitting}: what the model builds from these pages, in world units.
FITTINGS = {page: TOWN["FITTINGS"][page] for page in ("131_3", "133_0", "133_6", "16_7")} | {
    "215_1": Fitting(2.0, ((BOARDS["215_1"], 3.0), (WIDE, 7.0)), 1.0), "215_4": Fitting(2.0, ((BOARDS["215_4"], 3.0), (NARROW, 7.0)), 1.0),
    "215_2": Fitting(parts=((NARROW, 5.0),), holes=((BARE["215_2"][1:], 2.5),)), "215_3": Fitting(parts=((WIDE, 5.0),), holes=((BARE["215_3"], 2.5),)),
    "216_0": Fitting(2.5, ((BOARDS["216_0"], 2.5),), 1.8), "216_1": Fitting(2.5, ((BOARDS["216_1"], 2.5),), 1.8),
    "216_2": Fitting(2.5, ((BOARDS["216_2"], 2.5),), 1.8), "215_5": Fitting(2.0, ((BOARDS["215_5"], 3.0), (QUAY, 7.0)), 1.0),
    "218_1": Fitting(parts=((HOOPS, 2.0),)), "16_8": Fitting(parts=((BANDS, 2.2), (tuple(stud(x, y, 2.7) for x, y in BAND_NAILS), 3.6))),
    "218_2": Fitting(2.0, ((SLATS, 1.4), (STILES, 2.4), (SHUTTER, 3.4)), .8)}
