"""The quest items' pages: carved granite runes, engraved silver, corroded dwarven metal, pails, cloth and leather."""
from functools import partial

import numpy as np

from joinery import material
from mold import Mold, scaled
from scans import Stuff
from skins import Skin, noise, step
from weapons.pages import cast_gold, enamel, pitted

SILVER = Stuff("Metal009", .4, relief=.6, contrast=.6, gloss=.78, hue=.12)
SIZE = 1024


def stroke(across, up, line, wide):
    """1 inside a groove `wide` across along a polyline of (across, up) places, 0 a little outside it."""
    near = np.full(across.shape, np.inf)
    for (ax, ay), (bx, by) in zip(line, line[1:]):
        long = max((bx - ax) ** 2 + (by - ay) ** 2, 1e-9)
        t = np.clip(((across - ax) * (bx - ax) + (up - ay) * (by - ay)) / long, 0, 1)
        near = np.minimum(near, np.hypot(across - ax - t * (bx - ax), up - ay - t * (by - ay)))
    return step(wide * .62, wide * .38, near)


def carved_granite(strokes, half, middle, seed):
    """Speckled granite with grooves cut in it; the page covers `half` units either side of the `middle` (across, up)."""
    skin = material(Stuff("Granite001A", .8, relief=.9, contrast=1.5, gloss=.35, hue=.7), (112, 100, 88), seed, SIZE, .2)
    place = ((np.arange(SIZE) + .5) / SIZE * 2 - 1) * half
    across, up = np.meshgrid(place + middle[0], middle[1] - place)
    rough = .10 * noise((SIZE, SIZE), (30, 30), 4, seed + 1)
    groove = np.zeros((SIZE, SIZE))
    for line, wide in strokes:
        groove = np.maximum(groove, stroke(across + rough, up + rough[::-1], line, wide))
    skin.color = skin.color * (1 - .72 * groove[..., None])
    skin.height, skin.gloss = skin.height * (1 - .5 * groove) - 11 * groove, skin.gloss * (1 - .8 * groove)
    return skin


#: The gauntlet's marks: three clefts between its fingers, the line of its thumb, its knuckles, and the seams of its cuff.
FIST = [(((x, 13.8), (x * .92, 5.2)), .8) for x in (-4.3, 0, 4.3)] + [
    (((-8.2, 4.6), (-3.6, 3.4), (1.2, 4.8), (3.8, 3.0), (3.2, .6), (-1.0, -.6)), .7), (((-6.6, -4.4), (6.6, -4.4)), .8), (((-7.0, -7.0), (7.0, -7.0)), .5),
    (((-7.6, -10.6), (0, -8.8), (7.6, -10.6)), .6)]
#: The kite rune's marks under its hole: a dot and a line with a stroke down.
KITE = [(((0, 7.6), (0, 7.9)), 2.6), (((-2.7, 11.6), (2.7, 11.6)), 1.1), (((-1.1, 10.4), (-1.1, 13.4)), 1.0)]


def embossed(size=SIZE):
    """The locket's face: silver chased with flowers and tendrils in an oval of beads, darkened in its ground."""
    mold = Mold(128, 128)
    half = mold.fold(64)
    for y, tall in ((20, 1), (108, -1)):
        for turn in (0, 60, 120, 180, 240, 300):
            half.leaf(64, y, turn, 6, 3.4, 1.8)
        half.ball(64, y, 2.4, 2.4, 2.2)
        half.strand([(64, y + 10 * tall), (74, y + 9 * tall), (84, y + 15 * tall), (92, y + 26 * tall)], (1.0, 1.2, 1.1, .8), 1.4)
        half.scroll(80, y + 23 * tall, 8, tall, 90, 1.3, leaves=4)
        half.scroll(98, y + 34 * tall, 6, -tall, 200, 1.2, leaves=3)
    for turn in np.radians(np.arange(0, 360, 6)):
        mold.ball(64 + 57 * np.sin(turn), 64 - 57 * np.cos(turn), 1.7, 1.7, 1.6)
    skin, form = material(SILVER, (158, 158, 154), 5, size), scaled(mold, (size, size))
    low = step(.55, .05, form)
    skin.color = skin.color * (1 - .62 * low[..., None])
    skin.height, skin.gloss = skin.height + 7 * form, skin.gloss * (1 - .4 * low)
    return skin


def hearts(size=512):
    """The flask's belly band: a row of heart-shaped scrolls back to back between two lines."""
    mold = Mold(128, 128)
    for middle in (32, 96):
        half = mold.fold(middle)
        half.scroll(middle + 13, 46, 13, 1, 160, 1.35, leaves=2)
        half.scroll(middle + 13, 84, 13, -1, 200, 1.35, leaves=2)
        half.ball(middle, 65, 3, 5, 2)
    skin, form = material(SILVER, (156, 156, 152), 6, size), scaled(mold, (size, size))
    down = np.linspace(0, 1, size)[:, None]
    form = np.maximum(form, 1.6 * np.maximum(np.exp(-((down - .07) / .022) ** 2), np.exp(-((down - .93) / .022) ** 2)))
    low = step(.5, .05, form)
    skin.color, skin.height = skin.color * (1 - .66 * low[..., None]), skin.height + 5 * form
    return skin


def corroded(size=SIZE):
    """Dwarven metal long under water: bronze gone rosy brown, chalky in its pits, with a breath of green."""
    skin = pitted((.40, .27, .20), 21, .1, (size, size))
    chalk = step(.3, 1.2, noise((size, size), (18, 18), 5, 24, .7))[..., None]
    verdigris = step(.7, 1.5, noise((size, size), (5, 5), 6, 25, .65))[..., None]
    skin.color = skin.color * (1 - .4 * chalk) + np.array((.50, .40, .34)) * .4 * chalk
    skin.color = np.clip(skin.color * (1 - .6 * verdigris) + np.array((.20, .30, .25)) * .6 * verdigris, 0, 1)
    skin.gloss = np.clip(skin.gloss - .25 * chalk[..., 0] - .2 * verdigris[..., 0], .05, 1)
    return skin


def galvanized(size=512):
    """Zinc-dipped iron: dull gray crystals, scuffs, and white bloom where water stood."""
    spangle = noise((size, size), (16, 16), 2, 31) + .6 * noise((size, size), (34, 34), 1, 32)
    scuff, bloom = step(1.0, 1.7, noise((size, size), (70, 5), 2, 33)), step(.5, 1.4, noise((size, size), (5, 5), 5, 34, .6))
    color = np.array((.37, .385, .39)) * (1 + .10 * np.round(spangle * 2) / 2 + .12 * scuff + .14 * bloom)[..., None]
    return Skin(np.clip(color, 0, 1), .4 * np.round(spangle * 2) - .6 * scuff, np.clip(.55 + .06 * spangle - .25 * bloom, .1, 1))


def still_water(size=256):
    """Water standing in a pail, gray with the sky."""
    ripple = noise((size, size), (5, 5), 3, 41)
    return Skin(np.clip(np.array((.20, .24, .30)) * (1 + .10 * ripple)[..., None], 0, 1), 1.2 * ripple, np.full((size, size), .97))


def lens(size=256):
    """A lens, pale and clear, brighter toward its edge."""
    y, x = np.mgrid[-1:1:size * 1j, -1:1:size * 1j]
    rim = step(.5, 1.0, np.hypot(x, y))
    return Skin(np.clip(np.array((.52, .55, .58)) * (.85 + .35 * rim)[..., None], 0, 1), np.zeros((size, size)), np.full((size, size), .98))


def sky_jewel(size=128):
    """The compass's blue stone."""
    return Skin(np.clip(np.array((.02, .34, .56)) * (1 + .25 * noise((size, size), (4, 4), 3, 51))[..., None], 0, 1), np.zeros((size, size)), np.full((size, size), .97))


LEATHER, CLOTH = Stuff("Leather026", .6, relief=1.4, contrast=1.0, gloss=.32), Stuff("Fabric030", .5, relief=1.3, contrast=.8, gloss=.15)
SKINS = {"rune": partial(carved_granite, KITE, 15.6, (0, 5.7), 1), "fist": partial(carved_granite, FIST, 14.8, (0, 0), 2), "granite": partial(carved_granite, (), 14.0, (0, 0), 3),
         "locket": embossed, "hearts": hearts, "silver": partial(material, SILVER, (158, 158, 154), 7, 512), "gold": cast_gold, "ruby": enamel, "dwarven": corroded, "zinc": galvanized,
         "rust": partial(pitted, (.35, .27, .24), 61, .75, (512, 512)), "water": still_water, "lens": lens, "jewel": sky_jewel, "dark": partial(pitted, (.035, .035, .04), 62, 0, (256, 256)),
         "leather": partial(material, LEATHER, (84, 40, 28), 8, SIZE, .3), "thread": partial(material, CLOTH, (150, 104, 62), 9, 256), "redcloth": partial(material, CLOTH, (134, 20, 14), 10, 512, .25),
         "pole": partial(material, Stuff("Wood062", .5, relief=1.6, contrast=.9, gloss=.25), (150, 96, 52), 11, 512), "shell": partial(material, Stuff("Marble012", .6, relief=.3, contrast=1.4, gloss=.7, hue=.4), (78, 32, 14), 12, 512)}
