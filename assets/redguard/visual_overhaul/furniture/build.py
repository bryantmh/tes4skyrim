"""Build the furniture: chairs, tables, beds, bunks, chests and the wardrobe, as a joiner would make them."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import material
from mages import CHAIRS as VELVET, CHEST
from remodel import Family, Look, run
from scans import LIFT, Stuff, aged, cut
from seats import broken_chair, burnt_table, chair, long_table, plank_table, round_table
from skins import Skin, grime, noise, step
from storage import bed, bunk, hinged_chest, loose_lid, open_chest, palace_chest, wall_bunk, wardrobe

FINE, ROUGH = Stuff("Wood067", .9, relief=2.0, contrast=1.0, gloss=.24), Stuff("Wood062", .9, relief=2.6, contrast=.95, gloss=.13)
WARM = Stuff("Wood066", .9, relief=2.0, contrast=.9, gloss=.22)
IRON = Stuff("Metal023", .8, relief=1.6, contrast=.6, gloss=.5, hue=.4)
VELOUR = Stuff("Fabric030", .25, relief=.6, contrast=.5, gloss=.12)
LINEN = Stuff("Fabric036", .5, relief=1.4, contrast=.9, gloss=.06, hue=.2)


def ticking(size=1024):
    """Striped mattress linen, creased, yellowed and worn dirty at its edges."""
    tone, relief = cut(LINEN, (size, size), 1, tiling=True)
    across = (np.arange(size) + .5) / size
    stripe = step(-.12, .12, np.sin(across * 2 * np.pi * 11))[None, :, None]
    color = np.array((.80, .78, .72)) * (1 - stripe) + np.array((.57, .565, .55)) * stripe
    stain = np.clip(noise((size, size), (4, 4), 5, 2, .6), 0, 1.5)[..., None]
    color = color * tone * LIFT * (1 - stain * np.array((.07, .11, .18)))
    creases = noise((size, size), (5, 7), 4, 3, .55)
    edge = step(.06, .0, np.minimum(across, 1 - across))[None]
    return grime(Skin(aged(color * (1 - .4 * edge)[..., None], relief + 4 * creases, 1), relief + 4 * creases, np.full((size, size), .06)), .25, 4)


SKINS = {"walnut": partial(material, FINE, (88, 46, 30), 1), "umber": partial(material, FINE, (58, 31, 21), 2),
         "orange": partial(material, WARM, (156, 88, 54), 3), "moss": partial(material, ROUGH, (68, 57, 39), 4),
         "char": partial(material, ROUGH, (56, 34, 25), 5), "chestnut": partial(material, FINE, (92, 45, 26), 6),
         "redwood": partial(material, WARM, (94, 53, 32), 7), "iron": partial(material, IRON, (70, 70, 71), 8),
         "bronze": partial(material, Stuff("Metal017", .8, relief=1.2, contrast=.8, gloss=.45, hue=.35), (80, 104, 87), 9),
         "keyhole": partial(material, IRON, (14, 13, 12), 10, 256), "ticking": ticking,
         "mahogany": partial(material, FINE, (52, 20, 13), 11), "oxblood": partial(material, WARM, (84, 40, 22), 12),
         "velvet": partial(material, VELOUR, (150, 16, 12), 13, 512, .3), "gilt": partial(material, IRON, (176, 128, 34), 14, 256)}
METAL = Look(glossiness=45, specular=.9, mirror=.35, cube="textures" + chr(92) + "cubemaps" + chr(92) + "shinydull_e.dds")
LOOKS = {"iron": METAL, "bronze": METAL, "ticking": Look(glossiness=10, specular=.1), "velvet": Look(glossiness=14, specular=.25),
         "mahogany": Look(glossiness=45, specular=.7), "gilt": Look(glossiness=70, specular=1.0, mirror=.8, cube="textures" + chr(92) + "cubemaps" + chr(92) + "ore_gold_e.dds")}
LOOKS |= dict.fromkeys(("walnut", "umber", "orange", "chestnut", "redwood", "oxblood"), Look(glossiness=28, specular=.5))
#: The source stands each thing people sit or sleep on on a FURN with a mesh of its own, named for its scene.
CHAIRS = {name: partial(chair, skin="walnut", seed=seed) for seed, name in enumerate(("tv_seat", "camp3", "island_tv_seat", "island_camp3"), 1)}
CHAIRS |= {name: partial(chair, skin="orange", turn=90, seed=6) for name in ("furnchr1", "island_furnchr1", "palace00_furnchr1")}
BEDS = {"newbed": bed, "observat_newbed": bed, "ar_bunk": bunk, "palace00_ar_bunk": bunk, "jailbunk": wall_bunk,
        "necro_jailbunk": wall_bunk}
TABLES = {"furntab1": long_table, "furntbl2": plank_table, "tv_table": round_table, "alctab01": burnt_table, "alchair1": broken_chair}
CHESTS = {"ar_chest": palace_chest, "rr_lidded": hinged_chest, "rr_chest": open_chest,
          "rr_chlid": loose_lid, "ss_armr": wardrobe}
FAMILY = Family("furniture", CHAIRS | BEDS | TABLES | CHESTS | VELVET | CHEST, SKINS, LOOKS, reach=12.0, shade=.6, thin=(.6, 1.6, 2.0, 1.6))

if __name__ == "__main__":
    run(FAMILY, __doc__)
