"""The alchemists' glass: liquids that settle, cut crystal, bottle glass, powders, engraved silver and clouded orb."""
from functools import partial

import numpy as np

from joinery import material
from scans import Stuff
from skins import Skin, noise, step


def liquid(color, deep, glint, seed, size=512):
    """What a bottle holds: clear at its top and thick toward the foot, with bright motes hanging in it."""
    down = np.linspace(0, 1, size)[:, None]
    cloud, drift = noise((size, size), (5, 4), 5, seed, .6), noise((size, size), (3, 10), 4, seed + 1)
    settled = np.clip(step(.25, 1.1, down + .10 * cloud), 0, 1)[..., None]
    motes = step(1.15, 1.45, noise((size, size), (52, 52), 1, seed + 2)) * step(1.15, .45, down + .15 * cloud)
    grains = step(.6, 1.2, noise((size, size), (110, 110), 1, seed + 3)) * step(.45, .95, down + .1 * drift)
    page = np.array(color) * (1 - settled) + np.array(deep) * settled
    page = page * (1 + .16 * cloud + .10 * drift - .30 * grains)[..., None]
    page = page * (1 - .75 * motes[..., None]) + np.array(glint) * .75 * motes[..., None]
    return Skin(np.clip(page, 0, 1), .3 * drift, np.clip(.93 - .1 * np.abs(cloud), .3, 1))


def crystal(size=512):
    """Clear lead glass with the slate and violet its cut faces throw back."""
    cloud, streak = noise((size, size), (4, 4), 4, 21), noise((size, size), (3, 22), 3, 22)
    bubble = step(1.2, 1.6, noise((size, size), (60, 60), 1, 23))
    color = np.array((.60, .63, .68)) * (1 + .09 * cloud + .05 * streak)[..., None] + .10 * bubble[..., None]
    return Skin(np.clip(color, 0, 1), .4 * streak + .6 * bubble, np.clip(.96 - .08 * np.abs(cloud), .3, 1))


def bottle_glass(held=None, size=512):
    """Blue-black bottle glass; `held` is the color of what shows through it below its shoulder."""
    cloud, streak = noise((size, size), (4, 4), 4, 31), noise((size, size), (24, 3), 3, 32)
    color = np.array((.045, .062, .078)) * (1 + .25 * cloud + .2 * streak)[..., None]
    if held:
        down = np.linspace(0, 1, size)[:, None]
        inside = step(.03, .06, down + .004 * cloud) * step(.97, .90, down)
        murk = np.array(held) * (1 + .22 * cloud + .14 * noise((size, size), (9, 9), 4, 33))[..., None]
        color = color * (1 - .8 * inside[..., None]) + murk * .8 * inside[..., None]
    return Skin(np.clip(color, 0, 1), .5 * streak, np.clip(.93 - .1 * np.abs(cloud), .3, 1))


def half_full(size=512):
    """A jar's glass over orange powder, its top uneven and its dust clinging above."""
    glass, grain = crystal(size), noise((size, size), (90, 90), 2, 41)
    down = np.linspace(0, 1, size)[:, None] + .02 * noise((size, size), (2, 5), 3, 42)
    full, film = step(.50, .515, down), step(.15, .52, down + .1 * noise((size, size), (12, 12), 4, 43)) * .35
    powder = np.array((.74, .33, .075)) * (1 + .13 * grain + .15 * noise((size, size), (6, 6), 5, 44))[..., None]
    amount = np.maximum(full, film)[..., None]
    return Skin(np.clip(glass.color * (1 - amount) + powder * amount, 0, 1), .8 * grain * full, glass.gloss * (1 - .45 * full))


def dust_jar(size=512):
    """Cream stoneware, its glaze run and crackled, with green damp creeping down from the mouth."""
    clay = material(Stuff("Concrete034", .5, relief=.5, contrast=.3, gloss=.45), (196, 170, 142), 51, size)
    down = np.linspace(1, 0, size)[:, None]
    damp = step(.45, .1, down + .16 * noise((size, size), (3, 14), 5, 52, .6))[..., None]
    crackle = step(.05, .015, np.abs(noise((size, size), (13, 13), 3, 53)))
    stain = np.array((.24, .27, .10)) * (1 + .3 * noise((size, size), (20, 20), 3, 54))[..., None]
    clay.color = clay.color * (1 - .75 * damp) * (1 - .10 * crackle[..., None]) + stain * .75 * damp
    clay.height = clay.height - .3 * crackle
    return clay


def engraved(size=1024):
    """The beaker's silver: engraved peaks at its top and foot, one to a side, their insides hatched and darkened."""
    skin = material(Stuff("Metal009", .5, relief=.5, contrast=.7, gloss=.75, hue=.15), (150, 150, 146), 61, size)
    across, down = np.meshgrid((np.arange(size) + .5) / size * 3 % 1, (np.arange(size) + .5) / size)
    peak = np.abs(across - .5) * 2
    upper, lower = .30 * (1 - peak) - down, down - (1 - .26 * (1 - peak))
    inside = np.maximum(step(0, .012, upper), step(0, .012, lower))
    edge = np.maximum(np.exp(-(upper / .008) ** 2), np.exp(-(lower / .008) ** 2))
    hatch = .5 + .5 * np.sin((across * 40 + down * 130) * np.pi)
    skin.color = skin.color * (1 - .50 * inside * (.7 + .3 * hatch) - .45 * edge)[..., None]
    skin.height, skin.gloss = skin.height - 3 * edge - 1.5 * inside * hatch, skin.gloss * (1 - .35 * inside)
    return skin


def orb(size=1024):
    """Milky green crystal, bands of moss and white turning through each other."""
    band = np.sin(3.2 * noise((size, size), (4, 4), 5, 71, .55) + 2 * noise((size, size), (3, 3), 4, 72))
    white = step(-.75, .55, band)[..., None]
    color = np.array((.17, .21, .035)) * (1 + .4 * noise((size, size), (8, 8), 4, 73))[..., None]
    color = color * (1 - .85 * white) + np.array((.72, .74, .68)) * .85 * white
    return Skin(np.clip(color, 0, 1), .15 * band, np.full((size, size), .95))


SKINS = {"redliquid": partial(liquid, (.50, .022, .016), (.27, .008, .008), (.92, .45, .28), 1), "yellowliquid": partial(liquid, (.74, .62, .05), (.58, .36, .03), (.98, .92, .62), 5),
         "blueliquid": partial(liquid, (.055, .09, .52), (.022, .025, .24), (.55, .72, .95), 9), "greenliquid": partial(liquid, (.035, .20, .025), (.012, .075, .010), (.78, .80, .42), 13),
         "crystal": crystal, "pane": crystal, "dregs": partial(liquid, (.10, .19, .12), (.05, .10, .06), (.3, .42, .3), 23, 256), "dark": bottle_glass, "withwater": partial(bottle_glass, (.20, .21, .24)), "withaloe": partial(bottle_glass, (.24, .19, .12)), "powder": half_full,
         "cork": partial(material, Stuff("Rock030", .5, relief=1.2, contrast=.6, gloss=.08), (150, 100, 58), 3, 256), "dust": dust_jar, "beaker": engraved, "orb": orb,
         "cloth": partial(material, Stuff("Fabric036", .5, relief=1.6, contrast=1.0, gloss=.1), (74, 92, 56), 81, 512, .3), "cord": partial(material, Stuff("Fabric030", .5, relief=1.4, contrast=.9, gloss=.1), (140, 124, 92), 82, 256),
         "silver": partial(material, Stuff("Metal009", .4, relief=.6, contrast=.7, gloss=.75, hue=.15), (150, 150, 146), 83, 512), "enamel": partial(liquid, (.18, .36, .22), (.12, .26, .15), (.3, .5, .36), 17, 256),
         "moss": partial(material, Stuff("Rock035", .5, relief=1.2, contrast=.55, gloss=.2), (66, 74, 60), 84, 512, .4)}
