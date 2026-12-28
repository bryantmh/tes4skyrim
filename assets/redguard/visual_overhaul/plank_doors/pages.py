"""The plank doors' texture pages: the town's dark bolted door, and an old one whose red paint has mostly worn off."""
from functools import partial
from pathlib import Path
import runpy

from building import Fitting
from compose import Piece, Set, column, composed, row, strap, stud

HIDEOUT = runpy.run_path(str(Path(__file__).resolve().parent.parent / "hideout/pages.py"))
TOWN = HIDEOUT["TOWN"]
BOARD, MORTAR, WOOD, iron, nails = (TOWN[name] for name in ("BOARD", "MORTAR", "WOOD", "iron", "nails"))
PLANKS = row(-5, 261, 0, 14.5, 37, 51, 75, 99, 116, 128)
BATTENS = (*row(12.5, 32, -5, 133), *row(126, 145, -5, 133), *row(216, 236, -5, 133))
STRAPS = (strap(-2, 14.5, 53, 28.5, -6), strap(-2, 128.5, 33, 142, -6), strap(-2, 218.5, 53, 232, -6))
BOLT, STAPLES, HANDLE = (Piece(62, 134, 131, 138.5),), (*column(92, 99.5, 124, 146), *column(116.5, 124, 124, 146)), (Piece(84, 134, 88.5, 156),)
NAILS = tuple((x, y) for y in (21.5, 225) for x in (5, 17, 30, 43)) + ((5, 135), (15, 135), (25, 135))


def worn_door():
    """Gray-brown planks under three battens, strapped and bolted."""
    old = {**HIDEOUT["OLD"], "gap": 2.4}
    return composed("16_10", [Set(PLANKS, WOOD, **old), Set(BATTENS, WOOD, **{**old, "lift": 16.0}), iron(*STRAPS),
                              iron(*BOLT, *HANDLE, lift=20.0, bevel=16.0, paint=(76, 74, 71)), iron(*STAPLES, lift=24.0), nails(2.6, *NAILS)],
                    MORTAR, fill=(20, 13, 8), wraps=False)


SKINS = {page: TOWN["SKINS"][page] for page in ("16_7", "132_1", "132_2")} | {
    "16_3": partial(TOWN["SKINS"]["132_1"].func, "16_3", *TOWN["SKINS"]["132_1"].args[1:], blur=3.0), "16_8": HIDEOUT["SKINS"]["16_8"],
    "16_10": worn_door, "iron": partial(TOWN["surface"], "211_4", TOWN["IRON"], scale=16, blur=2.0)}
FITTINGS = {"16_7": TOWN["FITTINGS"]["16_7"],
            "16_10": Fitting(4.0, ((PLANKS, 1.2), (BATTENS, 3.4), (STRAPS, 4.4), ((*BOLT, *HANDLE), 5.6), (STAPLES, 6.6),
                                   (tuple(stud(x, y, 2.6) for x, y in NAILS), 5.6)), 1.0)}
