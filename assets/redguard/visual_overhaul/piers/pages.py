"""The harbor piers' texture pages: worn deck boards butted end to end, their edge beam, broad planks and iron-bound posts."""
from dataclasses import replace
from functools import partial
from pathlib import Path
import runpy

from building import Fitting
from compose import Piece, Set, composed

HIDEOUT = runpy.run_path(str(Path(__file__).resolve().parent.parent / "hideout/pages.py"))
WOOD, MORTAR, OLD = (HIDEOUT[name] for name in ("WOOD", "MORTAR", "OLD"))

DECK = replace(WOOD, relief=3.0, contrast=2.2)


def butted(top, bottom, joint, wide=256):
    """A row of boards as long as the page, meeting at `joint`."""
    return tuple(Piece(joint + turn * wide + .5, top, joint + (turn + 1) * wide - .5, bottom) for turn in (-1, 0))


BOARDS = {"136_0": (*butted(0, 43.5, 70), *butted(43.5, 85.5, 150), *butted(85.5, 128, 113)),
          "136_1": (Piece(-20, 0, 276, 32),),
          "139_1": tuple(Piece(-20, top, 150, bottom) for top, bottom in ((0, 46), (46, 85), (85, 128)))}


def decking(stem):
    """Gray, split boards with a finger's gap between them."""
    return composed(stem, [Set(BOARDS[stem], DECK, **{**OLD, "ragged": 5.0, "gap": 3.0})], MORTAR, fill=(17, 14, 9), bright=1.1)


SKINS = {page: HIDEOUT["SKINS"][page] for page in ("132_2", "16_8")} | {page: partial(decking, page) for page in BOARDS}
FITTINGS = {"136_0": Fitting(3.5, ((BOARDS["136_0"], 4.5),), 2.2), "136_1": Fitting(3.0, ((BOARDS["136_1"], 4.0),), 1.0),
            "139_1": Fitting(3.5, ((BOARDS["139_1"], 4.5),), 2.6), "16_8": HIDEOUT["FITTINGS"]["16_8"]}
