"""Build the five island plants: every source leaf regrown on its own outline, stems rounded."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent)]

from foliage import blade_skin, greens, leaf_rows, leaf_skin, leaves, stem_rows, stem_skin
from remodel import Family, Look, Model, run

#: Scanned leaves: a heart-shaped one, and two oval glossy ones.
HEART, OVAL, OTHER_OVAL = ("LeafSet023", 2, 1, .03), ("LeafSet022", 2, 0, .03), ("LeafSet022", 4, 0, .03)
STEMS = {"22b704": "stem_light", "146404": "stem_dark", "125603": "stem_dark"}
FILL = {"plant000": ((40, .80, .75), (165, .72, 1.15), (285, .66, 1.3)), "plant001": ((48, .78, 1.1), (200, .66, 1.35))}


def nearest(points):
    """A root finder: the one of `points` closest to the leaf."""
    def root(piece):
        """The chosen stem point for one leaf."""
        gap = np.linalg.norm(points[:, None] - piece.points[None], axis=2).min(1)
        return points[gap.argmin()]
    return root


def tuft(shell, fill):
    """Blades growing from the ground: the source's own, and smaller copies turned into the gaps."""
    model = Model()
    root = nearest(np.array([[0.0, 4.0, 4.0]]))
    for page in ("351_0", "351_1"):
        own = leaves(shell.on(page), root)
        tall = [leaf for leaf in own if np.ptp(leaf.middle[:, 2]) > 4 or np.ptp(leaf.left[:, 2]) > 4]
        for leaf in own:
            model.add(page, leaf_rows(leaf, fold=.20))
        for turn, scale, rise in FILL[fill]:
            for leaf in tall[::2]:
                model.add(page, leaf_rows(leaf.moved(turn, scale, (0, 4, 2), rise), 9, 5, .2), .82)
    return model


def leafy(shell, pages, rows=9, across=7):
    """A stemmed plant: rounded stems and one smooth leaf on every source leaf."""
    model, stems = Model(), [page for page in np.unique(shell.page) if page in STEMS]
    root = nearest(shell.on(*stems).split(6).points)
    for page in pages:
        for i, leaf in enumerate(leaves(shell.on(page), root)):
            model.add(page, leaf_rows(leaf, rows, across, .12, .035), .92 + .08 * np.sin(i * 1.7))
    model.add(STEMS[stems[0]], stem_rows(shell, stems))
    return model


def blade(stem, seed):
    """A tuft's broad blade."""
    return blade_skin(*greens(stem), seed, (1024, 256), ribs=9)


FAMILY = Family(
    "island_plants",
    {"plant000": partial(tuft, fill="plant000"), "plant001": partial(tuft, fill="plant001"),
     "plant002": partial(leafy, pages=("351_2", "351_3"), rows=13, across=9),
     "plant003": partial(leafy, pages=("351_4", "351_5")), "plant004": partial(leafy, pages=("351_4", "351_5"))},
    {"351_0": partial(blade, "351_0", 1), "351_1": partial(blade, "351_1", 1),
     "351_2": partial(leaf_skin, "351_2", HEART, 3, light=1.15),
     "351_3": partial(leaf_skin, "351_3", HEART, 3),
     "351_4": partial(leaf_skin, "351_4", OVAL, 5), "351_5": partial(leaf_skin, "351_5", OTHER_OVAL, 5),
     "stem_light": partial(stem_skin, (0x22, 0xb7, 0x04), 1, .5), "stem_dark": partial(stem_skin, (0x13, 0x5c, 0x04), 2)},
    {key: Look(glossiness=26, specular=.45, through=3.0) for key in ("351_0", "351_1", "351_2", "351_3", "351_4", "351_5")},
    reach=26.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
