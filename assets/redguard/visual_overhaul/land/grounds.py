"""The overhaul's land: one painted page for each of Redguard's grounds and each of their twins.

A page is scans laid over one another by height, so grass stands in the hollows of its soil and stones lie in their dirt.
See: docs/commentary/assets_redguard_visual_overhaul.md#land
"""
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.spatial import cKDTree

from scans import scan
from skins import Skin, noise, step

#: Texels along a page, which the land repeats every 341 units.
SIDE = 2048
#: Share of a page's side over which a scan's own light and dark are evened out, so no blotch marks the repeat.
EVEN = 1 / 11


@dataclass(frozen=True)
class Cut:
    """A scan as it is laid: name, mean color (0..255), times a page repeats it, quarter turns, relief in texels, how much
    of its own hue and contrast it keeps, gloss."""

    name: str
    color: tuple
    repeat: int = 1
    turn: int = 0
    relief: float = 3.0
    hue: float = .8
    contrast: float = 1.0
    gloss: float = .16


@lru_cache(4)
def leveled_scan(name):
    """(tone about 1, height about 0) of a 2K scan at the page's size, its broad light and dark taken out."""
    color, height = scan(name, "2K")
    broad = np.dstack([gaussian_filter(color[..., i], SIDE * EVEN, mode="wrap") for i in range(3)])
    low = gaussian_filter(height, SIDE * EVEN, mode="wrap")
    return color / np.maximum(broad, .02), height - .8 * low


def lay(cut):
    """The Skin of one scan covering a whole page."""
    tone, height = (np.rot90(a, cut.turn) for a in leveled_scan(cut.name))
    if cut.repeat > 1:
        small = [np.asarray(Image.fromarray(np.ascontiguousarray(layer).astype(np.float32)).resize(
            (SIDE // cut.repeat,) * 2, Image.LANCZOS)) for layer in (*np.moveaxis(tone, -1, 0), height)]
        tone, height = np.tile(np.dstack(small[:3]), (cut.repeat, cut.repeat, 1)), np.tile(small[3], (cut.repeat,) * 2)
    gray = tone.mean(-1, keepdims=True)
    tone = 1 + (gray + (tone - gray) * cut.hue - 1) * cut.contrast
    return Skin(np.clip(np.array(cut.color) / 255 * tone, 0, 1).astype(np.float32), (height * cut.relief).astype(np.float32),
                np.full((SIDE, SIDE), cut.gloss, np.float32))


def patches(share, cells, seed, ragged=.7):
    """A tiling 0-centered field, over 0 on about `share` of the page, in patches `cells` to a side."""
    field = noise((SIDE, SIDE), (cells, cells), 6, seed, ragged)
    return field - np.quantile(field, 1 - share)


def over(base, top, field, bite=.35, soft=.18, lift=0.0):
    """`top` laid on `base` where `field` is over 0, sooner in the hollows of `base` (`bite`), with a `soft` rim."""
    hollow = -base.height / max(base.height.std(), 1e-6)
    grown = top.height / max(top.height.std(), 1e-6)
    cover = step(-soft, soft, field + bite * .5 * (hollow + grown))
    shadow = np.clip(gaussian_filter(cover, 5, mode="wrap") - cover, 0, 1)
    color = base.color * (1 - cover[..., None]) + top.color * cover[..., None]
    return Skin(color * (1 - .55 * shadow[..., None]), base.height * (1 - cover) + (top.height + lift) * cover,
                base.gloss * (1 - cover) + top.gloss * cover)


def shaded(skin, amount=.35):
    """`skin` with its hollows darkened, which the land's shader does not do."""
    hollow = np.clip((gaussian_filter(skin.height, 7, mode="wrap") - skin.height) / 6, 0, 1)
    skin.color = skin.color * (1 - amount * hollow)[..., None]
    return skin


def tinted(skin, color, cells, seed, amount):
    """`skin` drawn toward a mean `color` (0..255) in broad soft patches."""
    share = np.clip(noise(skin.height.shape, (cells, cells), 4, seed) * .5 + .5, 0, 1)[..., None] * amount
    gray = skin.color.mean(-1, keepdims=True)
    skin.color = skin.color * (1 - share) + np.array(color) / 255 * gray / max(gray.mean(), .01) * share
    return skin


def enlarged(field, order):
    """A wrapped half-size field at the page's size."""
    return map_coordinates(field.astype(np.float32), np.indices((SIDE, SIDE)) / 2, order=order, mode="grid-wrap")


def plates(count, seed, gap):
    """(height above the joint 0..1, plate number) of irregular flat stones fitted together, `count` to a page."""
    rng, side = np.random.default_rng(seed), int(np.sqrt(count))
    lattice = np.stack(np.meshgrid(np.arange(side), np.arange(side)), -1).reshape(-1, 2)
    spots = (lattice + rng.random((side * side, 2)) * .9) / side
    wide = np.concatenate([spots + (i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)])
    at = np.stack(np.meshgrid(*(np.arange(SIDE // 2) * 2 / SIDE,) * 2), -1).astype(float)
    at += .012 * np.dstack([noise(at.shape[:2], (9, 9), 3, seed + k) for k in (1, 2)])
    far, near = cKDTree(wide).query(at.reshape(-1, 2), 2)
    edge = (far[:, 1] - far[:, 0]).reshape(at.shape[:2])
    number = (near[:, 0] % len(spots)).reshape(at.shape[:2])
    return step(gap * .35, gap, enlarged(edge, 1)), enlarged(number, 0).astype(int)


def paved(stone, joint, count, seed, gap=.02):
    """Fitted stones cut from `stone`, each in its own shade and tilt, with `joint` between them."""
    rise, number = plates(count, seed, gap)
    rng, stones = np.random.default_rng(seed + 9), number.max() + 1
    own = .9 + rng.random((stones, 1)) * .18 + rng.random((stones, 3)) * .03
    stone.color = np.clip(stone.color * own[number], 0, 1)
    stone.height = stone.height + 4 * rise + 1.0 * rng.standard_normal(stones)[number]
    return over(joint, stone, rise * 2 - 1, .12, .3)


SOIL = Cut("Ground103", (118, 94, 66), relief=3.2)
LOAM = Cut("Ground103", (86, 73, 49), relief=3.2)
LITTER = Cut("Ground023", (72, 64, 42), relief=4.0, hue=.6, contrast=.8)
RUBBLE = Cut("Ground108", (124, 100, 75), 2, relief=5.0, hue=.4, contrast=.85)
CLIFF = Cut("Rock029", (122, 90, 64), relief=7.0, hue=.6)
PEBBLED = Cut("Ground067", (124, 95, 66), relief=4.0, hue=.6)
SAND = Cut("Ground080", (126, 102, 75), relief=2.6, hue=.6)
LUSH = Cut("Grass001", (50, 74, 31), 2, relief=3.0, gloss=.12)
MIXED = Cut("Grass004", (62, 82, 35), 2, 1, 3.4, gloss=.12)
CLOVER = Cut("Grass007", (68, 86, 36), relief=3.4, hue=.6, gloss=.12)
DARK = Cut("Grass002", (48, 60, 30), 2, 3, 3.0, gloss=.12)
DRY = Cut("Grass004", (76, 86, 38), 2, 2, 3.4, hue=.7, gloss=.12)
COBBLE = Cut("PavingStones005", (78, 76, 73), relief=8.0, hue=.6, gloss=.22)
GRAVE = Cut("Ground110", (78, 77, 64), relief=4.5, hue=.6)
MIRE = Cut("Moss001", (66, 82, 62), relief=3.6, hue=.5, gloss=.2)


def meadow():
    """Short mixed grass, two kinds grown through each other."""
    return tinted(over(lay(LUSH), lay(MIXED), patches(.5, 13, 2), .6, .3), (78, 90, 40), 9, 5, .35)


def jungle():
    """A dark forest floor: moss-green growth over leaf litter."""
    return over(lay(LITTER), over(lay(DARK), lay(LUSH), patches(.45, 12, 21), .5, .4), patches(.7, 15, 22), .9, .4, 4)


def thinning():
    """Grass going brown."""
    grown = over(lay(MIXED), lay(DRY), patches(.45, 13, 31), .5, .4)
    return over(lay(LOAM), grown, patches(.88, 16, 33), .8, .35, 4)


def thinning_worn():
    """Grass gone brown, with more earth."""
    return over(lay(Cut("Ground103", (102, 84, 57))), lay(DRY), patches(.6, 13, 37), .8, .35, 4)


def rim():
    """Tufts of grass standing apart in bare earth, where a green ends."""
    grown = over(lay(MIXED), lay(DRY), patches(.25, 9, 41), .5, .5)
    return over(lay(Cut("Ground067", (98, 78, 50), relief=4.0, hue=.6)), grown, patches(.74, 9, 43, .85), .7, .12, 9)


def mossy_bank():
    """A steep bank of brown rock with growth on its ledges."""
    return over(lay(CLIFF), lay(MIXED), patches(.34, 6, 47, .8), .9, .25, 4)


def beach():
    """Fine sand with a little shell grit."""
    return tinted(lay(SAND), (134, 110, 83), 4, 51, .4)


def beach_wet():
    """Sand the sea has just left: dark, smooth and glossy."""
    return over(lay(Cut("Ground055L", (96, 78, 59), relief=2.0, hue=.4, gloss=.55)),
                lay(Cut("Ground079L", (104, 85, 64), relief=1.2, hue=.5, gloss=.4)), patches(.4, 5, 57), .2, .7)


def beach_steep():
    """A bank of hard, washed-out sand."""
    return lay(Cut("Ground090", (138, 110, 80), relief=5.0, hue=.5))


def dune():
    """Wind-rippled sand."""
    return lay(Cut("Ground096A", (126, 101, 74), relief=9.0, hue=.6))


def dune_worn():
    """Blown sand with softer ripples."""
    return lay(Cut("Ground093A", (127, 102, 75), relief=6.0, hue=.6))


def dirt():
    """Dry packed earth."""
    return over(lay(SOIL), lay(PEBBLED), patches(.3, 5, 61), .4, .5)


def dirt_worn():
    """Earth with stones working out of it."""
    return over(lay(SOIL), lay(RUBBLE), patches(.3, 9, 63), .9, .3)


def dirt_steep():
    """An earth bank rain has cut down to its rock."""
    return over(lay(CLIFF), lay(Cut("Ground109", (124, 97, 69), relief=6.0, hue=.5)), patches(.5, 5, 67), .8, .3)


def path():
    """A trail feet have packed hard: dark smooth earth, small stones pressed into it, dust lying along it."""
    packed = over(lay(Cut("Ground103", (84, 62, 41), relief=2.6)), lay(Cut("Ground067", (88, 69, 49), relief=3.6, hue=.5)),
                  patches(.4, 7, 93), .8, .35)
    return over(packed, lay(Cut("Ground103", (92, 68, 45), relief=1.8)), patches(.3, 5, 95), .4, .6)


def rock():
    """The island's red-brown rock."""
    return lay(CLIFF)


def rock_worn():
    """The rock broken up, with earth caught in it."""
    return over(lay(CLIFF), lay(RUBBLE), patches(.5, 9, 71), .7, .3)


def gravel():
    """Gray gravel."""
    return lay(Cut("Gravel033", (104, 96, 87), relief=4.0, hue=.8))


def cracked_earth():
    """Clay that has dried and cracked, dust lying over much of it."""
    clay = paved(lay(Cut("Ground090", (146, 113, 81), relief=2.0, hue=.3)), lay(Cut("Ground103", (112, 87, 62))), 256, 73, .005)
    return over(clay, lay(Cut("Ground103", (142, 111, 79), relief=2.0)), patches(.62, 11, 75), .5, .6)


def pebbles():
    """Dark sea pebbles."""
    return lay(Cut("Gravel024", (96, 89, 78), relief=6.0, gloss=.25))


def cobbles():
    """Worn gray cobbles, earth and a little moss between them."""
    return over(lay(COBBLE), lay(Cut("Ground103", (70, 62, 46))), patches(.12, 9, 79), .9, .3)


def boulder():
    """Weathered gray stone, for the boulders that lie on the land."""
    return lay(Cut("Rock030", (104, 100, 93), relief=8.0, hue=.5))


def shoal():
    """The shoals round N'Gasta's isle: brown sea rock, streaked and furred with weed."""
    wall = over(lay(Cut("Rock061", (92, 62, 32), relief=8.0, hue=.7, gloss=.28)), lay(Cut("Rock030", (58, 42, 26), relief=8.0, hue=.6, gloss=.28)), patches(.5, 5, 107, .8), .9, .5)
    return over(wall, lay(Cut("Ground037", (50, 45, 22), relief=2.0, gloss=.2)), patches(.24, 9, 101, .8), .6, .3, 3)


def shoal_top():
    """The level tops of the shoals: dark mud cracked by the sun, small stones in it."""
    mud = paved(lay(Cut("Ground067", (82, 72, 62), relief=3.0, hue=.4)), lay(Cut("Ground103", (52, 45, 39))), 256, 103, .005)
    return over(mud, lay(Cut("Ground103", (74, 64, 54), relief=2.4)), patches(.6, 9, 105), .6, .5)


def vile_meadow():
    """The deep green turf of Clavicus Vile's island."""
    return over(lay(Cut("Grass001", (34, 60, 24), 2, relief=3.0, gloss=.12)), lay(Cut("Grass004", (44, 72, 30), 2, 1, 3.4, hue=.6, gloss=.12)), patches(.5, 13, 111), .6, .3)


def vile_earth():
    """The red-brown earth the island hangs by, stones and roots' ends in it."""
    return over(lay(Cut("Ground103", (98, 62, 38), relief=5.0, hue=.6)), lay(Cut("Ground108", (112, 74, 48), 2, relief=6.0, hue=.4)), patches(.4, 9, 113), .8, .3)


def mire():
    """N'Gasta's isle: sickly moss over black earth."""
    grown = over(lay(MIRE), lay(Cut("Grass002", (52, 68, 52), 2, gloss=.14)), patches(.4, 5, 83), .5, .4)
    return over(lay(GRAVE), grown, patches(.76, 7, 85), .7, .25, 4)


def mire_worn():
    """The isle's black earth, moss in its hollows."""
    return over(lay(GRAVE), lay(MIRE), patches(.36, 8, 87), .8, .25, 3)


def mire_path():
    """The isle's roads: black earth trodden to mud, small stones in it."""
    return over(lay(Cut("Ground103", (84, 74, 57), relief=2.4, hue=.5, gloss=.24)),
                lay(Cut("Ground067", (96, 87, 70), relief=3.0, hue=.4)), patches(.4, 7, 97), .8, .35)


def mire_rim():
    """The isle's moss giving out on its sand and stones."""
    return over(lay(Cut("Ground103", (112, 98, 76), hue=.5)), lay(MIRE), patches(.36, 10, 89, .8), .8, .2, 4)


def mire_steep():
    """Dark wet rock with moss on its ledges."""
    wall = lay(Cut("Rock061", (70, 70, 62), relief=7.0, hue=.4, gloss=.3))
    return over(wall, lay(MIRE), patches(.36, 6, 91, .8), .9, .25, 3)


#: {(palette, tile and twin): its page}; a palette of None serves every other one, and a twin not named its ground's page.
PAGES = {
    (None, "1"): beach, (None, "1wet"): beach_wet, (None, "1steep"): beach_steep,
    (None, "2"): meadow, (None, "3"): dirt, (None, "3worn"): dirt_worn,
    (None, "3steep"): dirt_steep, (None, "4"): rock, (None, "4worn"): rock_worn, (None, "28"): jungle,
    (None, "37"): thinning, (None, "37worn"): thinning_worn, (None, "37edge"): rim,
    (None, "37steep"): mossy_bank, (None, "43"): gravel, (None, "46"): cracked_earth, (None, "55"): pebbles,
    (None, "59"): cobbles, (None, "63"): dune, (None, "63worn"): dune_worn,
    **{(None, f"{sand}path"): path for sand in (1, 3, 46, 63)}, (None, "63wet"): beach_wet, (None, "63steep"): beach_steep,
    ("necro", "2"): mire, ("necro", "2worn"): mire_worn, ("necro", "2edge"): mire_rim, ("necro", "2steep"): mire_steep,
    ("necro", "21"): mire_rim, **{("necro", f"{sand}path"): mire_path for sand in (1, 3, 46, 63)}}


#: {texture below the mod's own folder: its page} for the ground models.
OWN = {"ground_models/boulder": boulder, "ground_models/shoal": shoal, "ground_models/shoal_top": shoal_top,
       "ground_models/vile_meadow": vile_meadow, "ground_models/vile_earth": vile_earth}


def page_for(palette, tile, twin):
    """The page painter of a ground `tile` ('2') and its `twin` ('' or 'edge') through a palette; None for water."""
    for key in ((palette, tile + twin), (None, tile + twin), (palette, tile), (None, tile)):
        if key in PAGES:
            return PAGES[key]
    return None


def painted(painter):
    """(color image, normal image at half its size) of one page."""
    color, normal = shaded(painter()).images()
    return color, normal.resize((SIDE // 2,) * 2, Image.BOX)
