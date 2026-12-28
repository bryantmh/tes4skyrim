"""Build the island's small life: gulls, bats, dolphins, sharks, tentacles, the parrot, the cobra, the giant fish,
the sea serpents and the skeleton boatman's oar."""
from pathlib import Path
import sys

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from boatman import BOATMAN_RIG, oar
from coats import COATS
from cobra import COBRA_RIG, cobra
from flyers import BAT_RIG, GULL_RIG, PARROT_RIG, bat, gull, parrot
from remodel import Family, Look, run
from serpents import SERPENT_RIG, dead_serpent, serpent
from swimmers import DOLPHIN_RIG, SHARK_RIG, TENTACLE_RIG, dolphin, giant_fish, shark, tentacle

FAMILY = Family(
    "creatures",
    {"sealow": gull, "bat": bat, "prrta001": parrot, "dolphin": dolphin, "sharkfin": shark, "tenta001": tentacle,
     "snaka01": cobra, "megafish": giant_fish,
     "serpa001": serpent, "x_serpnt": dead_serpent, "bmana001": oar},
    COATS,
    {"plumage": Look(glossiness=18, specular=.25), "feather": Look(True, 18, .25), "hide": Look(glossiness=70, specular=1.2),
     "rough_hide": Look(glossiness=45, specular=.8), "scales": Look(glossiness=50, specular=.8), "fur": Look(glossiness=12, specular=.2),
     "membrane": Look(True, 25, .35, 2.0), "horn": Look(glossiness=60, specular=.7), "grain": Look(glossiness=22, specular=.35), "eye": Look(glossiness=120, specular=2.0)},
    reach=12.0, shade=.5, thin=.35,
    rigs={"sealow": GULL_RIG, "bat": BAT_RIG, "prrta001": PARROT_RIG, "dolphin": DOLPHIN_RIG, "sharkfin": SHARK_RIG,
          "tenta001": TENTACLE_RIG, "snaka01": COBRA_RIG, "serpa001": SERPENT_RIG, "bmana001": BOATMAN_RIG})

if __name__ == "__main__":
    run(FAMILY, __doc__)
