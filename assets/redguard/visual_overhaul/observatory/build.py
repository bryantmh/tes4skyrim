"""Build the observatory dome and the machinery around it: rounded bronze plate with real ribs, rims, rings and lenses."""
from functools import partial
from pathlib import Path
import sys

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import house
import plates
from remodel import Family, Look, run
from setpiece import BULGE, Band, plain

SKINS = plates.SKINS | {"0606c2": partial(plain, (18, 26, 60), "smooth", .9), "02b8ff": partial(plain, (30, 90, 130), "smooth", .9),
                        "trim": partial(plain, (118, 74, 34), "metal", .5, 8)}
BANDS = [Band("20_3", 1, (.10, .90), "trim", (5, 6)), Band("20_2", 1, (.34,), "trim", (4, 5)), Band("20_5", 1, (.05, .95), "trim", (4, 4))]


def machine(shell, flat=()):
    """A part of the observatory, its facets rounded so plates and rings follow the curve; `flat` pages get none."""
    fittings = {page: fitting for page, fitting in plates.FITTINGS.items() if page not in flat}
    return house(shell.rounded(35, .8, 90, BULGE), SKINS, fittings=fittings, bands=BANDS, deep=0.0, wear=.1)


FAMILY = Family("observatory", {f"ob_ext{i:02}": partial(machine, flat=("20_3",) if i in (8, 9) else ()) for i in range(13)}, SKINS,
                {page: Look(True, glossiness=45, specular=.8, mirror=.35) for page in SKINS}, reach=90.0, shade=.7, thin=(4.0, 2.0, 2.0, 3.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
