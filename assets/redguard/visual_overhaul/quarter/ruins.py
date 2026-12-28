"""What the fire left of the old quarter: broken walls of large blocks, black inside, and the fallen beams."""
import numpy as np

from building import Fitting, fit, settled
from compose import Piece
from joinery import Joiner
from pages import BLOCKS
from parts import resampled
from relief import broken
from remodel import Model
from setpiece import add_faces, boxed

#: The joints between the wall's blocks.
JOINTS = Fitting(holes=((tuple(Piece(-1, y - 2.8, 257, y + 2.8) for y in (0, 64, 128, 192, 256)) + tuple(Piece(one.right - 2.6, one.top + 2.8, one.right + 2.6, one.bottom - 2.8) for one in BLOCKS), 3.6),))


def wall(shell):
    """A burnt wall: its blocks parted by real joints, its top and its broken ends torn."""
    model, shell = Model(), settled(boxed(shell, ("277_37",), "277_37", 160.0))
    fit(model, shell, "277_12", JOINTS)
    add_faces(model, shell.on("277_37").split(30), 40)
    lines = [resampled(line, max(2, int(np.linalg.norm(np.diff(line, axis=0), axis=1).sum() / 8))) for line in shell.border(("277_12",), ("277_37",))]
    spots = np.concatenate(lines)
    return broken(model, spots[spots[:, 2] > shell.points[:, 2].min() + 6], 3.4, 13.0, 9.0, 24.0)


def beam(shell):
    """A charred roof beam, checked and rounded by the fire."""
    model = Joiner(seed=3)
    model.board("charred", (0, -256, 0), (0, 256, 0), 31, 31, bevel=4.0, worn=.5, stations=17, tile=128.0)
    return model


MODELS = {"oq_ruin": wall, "oq_ruin2": wall, "oq_beam": beam}
