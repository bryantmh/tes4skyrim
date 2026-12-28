"""The palace kitchen's pages: its floor of split stones, block walls, plank floors, tiled hood and plastered frame."""
from functools import partial

from compose import Piece, Set, composed
from jail.pages import stained
from palace_halls.pages import from_doors
from relief import Layer, box, carved, every
from scans import Stuff, surface
from tavern_rooms.stones import outlines
from throne_hall import walls

#: Every stone of the kitchen's floor and hearth, as outlines in quarters of a source pixel.
STONES = """-2,428 42,428 46,452 44,532 -2,531|52,438 113,437 129,449 129,571 78,563 52,538|144,508 256,508 256,570 144,576|144,466 288,466 304,479 304,501 144,499|269,18 380,18 380,67 269,65
327,398 455,398 466,414 452,452 447,528 319,528 320,479|398,24 510,32 510,123 409,123 390,96 390,29|8,63 75,63 79,86 75,195 11,197 7,156|97,80 186,80 186,263 98,261 93,166|198,80 381,80 381,123 198,130
202,139 252,139 252,223 234,220 199,200|199,209 234,226 254,231 253,270 210,271 199,252|272,131 363,131 355,158 272,158|371,139 510,139 510,197 417,197 385,172 371,164|269,177 374,172 401,207 415,223 415,274 269,273
428,209 512,208 512,328 439,325 425,298|-2,208 47,208 51,223 50,328 -2,329|63,209 83,209 86,242 81,258 65,258|63,277 127,279 127,325 63,331|-2,341 124,341 127,376 120,414 -2,414
143,286 280,287 296,309 299,376 148,376 137,352|292,286 388,286 409,304 415,317 390,344 388,379 336,374 320,352 301,333|405,340 466,340 466,379 409,379|482,341 512,339 512,419 482,414 479,371
137,392 256,390 260,452 148,456 136,446|271,387 320,387 316,449 271,452|466,438 512,431 512,462 463,460|459,469 512,469 512,534 455,528"""
SPLIT = Stuff("Rock051", .7, relief=3.4, contrast=1.1, gloss=.16, hue=.3)
BLOCK = Stuff("Rock030", .8, relief=3.6, contrast=1.1, gloss=.14, hue=.35)
MORTAR = Stuff("Ground048", .6, relief=3.0, contrast=1.0, gloss=.06, hue=.2)
RED = Stuff("Wood067", .8, relief=2.4, contrast=1.05, gloss=.26, hue=.25)
OLD = Stuff("Wood067", .8, relief=3.2, contrast=1.2, gloss=.14, hue=.35)
PLASTER = Stuff("Plaster003", relief=3.0, contrast=1.2, gloss=.08, hue=.25)
ASHLAR = Stuff("Rock030", .7, relief=1.6, contrast=.8, gloss=.3, hue=.4)
HEWN = {"corner": 7.0, "ragged": 5.0, "bevel": 9.0, "gap": 0.0, "lift": 13.0, "keep": .6, "hewn": 6.0}
BOARD = {"corner": 1.0, "ragged": 1.4, "bevel": 4.0, "gap": 5.0, "lift": 7.0, "keep": .7}
BLOCKS = tuple(Piece(left, 32 * number, right, 32 * number + 32) for number, ends in enumerate(((0, 65, 128), (-31, 33, 97, 161), (0, 66, 128), (-31, 30, 97, 158))) for left, right in zip(ends[:-1], ends[1:]))
PLANKS = tuple(Piece(joint + shift, top, joint + shift + 128, low) for top, low, joint in ((0, 19.5, 25), (19.5, 39.5, 62), (39.5, 59.5, 119), (59.5, 80, 90), (80, 105.5, 9), (105.5, 128, 46)) for shift in (-128, 0))
STUDS = every(*(box(left, -9, right, 137) for left, right in ((-9, 8), (54, 66.5), (120, 137))))
LAYERS = {"115_2": (Layer(STUDS, 5.0, Stuff("Wood067", .8, relief=2.4, contrast=1.05, gloss=.22, hue=.25, turn=90.0), (84, 36, 24), lift=9.0),)}


def framed():
    """Trowelled plaster between dark red studs."""
    return carved("115_2", PLASTER, LAYERS["115_2"], None, 8, 6.0, form=.5)


def laid(page, sets, **how):
    """Whole stones in mortar, with the light and shade the source gives each of them."""
    return stained(composed(page, sets, MORTAR, blur=6.0, **how), page, page)


SKINS = {**{page: walls.SKINS[page] for page in ("125_1", "119_9", "125_3", "125_4")}, "115_2": framed, "112_0": partial(from_doors, "112_0"), "115_1": partial(laid, "115_1", [Set(BLOCKS, BLOCK, **{**HEWN, "gap": 9.0, "bevel": 14.0, "lift": 18.0, "hewn": 9.0})], fill=(24, 18, 12)),
         "117_7": partial(laid, "117_7", [Set(outlines(STONES), SPLIT, **{**HEWN, "gap": -14.0})], fill=(74, 64, 44)), "127_2": partial(composed, "127_2", [Set(PLANKS, RED, **BOARD)], MORTAR, blur=4.0, fill=(16, 7, 5)),
         "127_13": partial(composed, "127_13", [Set(tuple(Piece(x, 0, x + 32, 32) for x in range(0, 128, 32)), ASHLAR, **{**BOARD, "gap": 7.0, "lift": 9.0, "bevel": 6.0})], PLASTER, scale=16, blur=3.0, fill=(150, 140, 134)),
         "127_14": partial(surface, "127_14", ASHLAR, blur=3.0, form=.7), "127_1": partial(surface, "127_1", Stuff("Wood067", .8, relief=1.4, contrast=.75, gloss=.26, hue=.2), blur=2.4, joints=2.0), "125_6": partial(surface, "125_6", OLD, blur=2.4, joints=2.0), "117_8": partial(surface, "117_8", Stuff("Wood067", .8, relief=2.4, contrast=1.05, gloss=.22, hue=.25, turn=90.0), scale=16, blur=2.0)}
