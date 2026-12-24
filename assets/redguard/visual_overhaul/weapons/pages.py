"""The weapons' pages: blades drawn whole from guard to point, and the stuff of their grips and guards."""
from functools import partial

import numpy as np
from scipy.ndimage import gaussian_filter

from joinery import material
from scans import Stuff
from skins import Skin, grid, noise, step

STEEL, IRON = Stuff("Metal009", .5, relief=.4, contrast=.35, gloss=.8, hue=.15), Stuff("Metal023", .6, relief=1.4, contrast=.9, gloss=.55, hue=.3)
GOLD, LEATHER = Stuff("Metal009", .4, relief=.5, contrast=.6, gloss=.75, hue=.2), Stuff("Leather026", .6, relief=1.2, contrast=.9, gloss=.3)
#: A blade's page: texels across its width and along its length.
BLADE = (256, 2048)


def ground(color, seed, bevel, keen):
    """Polished steel with the scratches of the stone along it, a clearer bevel past `bevel` of its width, and a bright edge toward `keen`."""
    along, across = grid(BLADE)
    fine, broad = noise(BLADE, (90, 4), 2, seed), noise(BLADE, (3, 14), 4, seed + 1)
    slant = noise((512, 512), (4, 60), 2, seed + 2)[:256].repeat(4, 1)
    worn = step(.6, 1.5, noise(BLADE, (8, 60), 4, seed + 3))
    share = across if keen else 1 - across
    beveled = step(bevel - .01, bevel + .01, share)
    tone = 1 + .05 * fine + .09 * broad + .03 * slant * beveled + .10 * beveled + .25 * step(.955, .985, share) - .16 * worn * (1 - beveled)
    page = np.array(color)[None, None] * tone[..., None]
    page = page * (1 - .10 * worn[..., None] * (1, 1.15, 1.35))
    nicks = step(1.5, 2.1, noise(BLADE, (4, 150), 1, seed + 4)) * step(.95, .99, share)
    height = .5 * fine - .8 * worn * (1 - beveled) - 2.0 * nicks - 2.2 * np.exp(-((share - bevel) / .006) ** 2)
    return Skin(np.clip(page, 0, 1), height, np.clip(.82 + .08 * beveled - .35 * worn - .1 * np.abs(broad), .1, 1)), along, share


def etched(skin, along, share, reach, seed):
    """Vines and a border bitten into the first `reach` of the blade, darkened in their hollows."""
    u, v = along / reach, share
    inside = step(1.0, .96, u) * step(.42, .40, v) * step(.035, .05, v)
    wave = .22 + .11 * np.sin(u * 2 * np.pi * 5)
    line = np.exp(-((v - wave) / .014) ** 2)
    for turn in range(10):
        middle, side = (turn + .5) / 10, 1 if turn % 2 else -1
        a, b = (u - middle) * reach * 60, (v - .22 + side * .02) * 2.4
        radius, angle = np.hypot(a, b * 1.0), np.arctan2(b, a)
        curl = np.exp(-((radius - .055 * (angle * side + 3.6)) / .035) ** 2) * (radius < .42)
        leaf = np.exp(-((a - .5) / .28) ** 2 - ((b + side * .17) / .07) ** 2)
        line = np.maximum(line, np.maximum(curl, step(.35, .6, leaf)))
    rims = np.maximum(np.exp(-((v - .055) / .006) ** 2), np.exp(-((v - .395) / .006) ** 2))
    end = np.exp(-((u - .965 + .05 * np.cos((v - .22) * 16)) / .012) ** 2)
    cut = np.clip(np.maximum(line, np.maximum(rims, end)), 0, 1) * inside * (.85 + .15 * noise(BLADE, (20, 160), 2, seed))
    skin.color = skin.color * (1 - .72 * cut[..., None]) + np.array((.10, .075, .05)) * .6 * cut[..., None]
    skin.height, skin.gloss = skin.height - 2.6 * gaussian_filter(cut, 1.0), skin.gloss * (1 - .6 * cut)
    return skin


def cyrus_blade():
    """Cyrus's blade: bright steel, etched with vines for a third of its length."""
    return etched(*ground((.60, .61, .62), 1, .62, True), .34, 5)


def guard_blade():
    """The guards' plain blade, a little darker and more worn."""
    return ground((.53, .54, .55), 11, .62, True)[0]


def dram_blade():
    """Dram's blade: dark steel folded in fine waves, and a cloudy white temper line along the edge."""
    skin, along, share = ground((.47, .48, .50), 21, .62, True)
    line = .70 + .035 * noise((1, 2048), (1, 70), 3, 22) + .02 * np.sin(along * 2 * np.pi * 26)
    temper = step(line - .02, line + .05, share)
    cloud = np.exp(-((share - line) / .03) ** 2)
    folds = np.sin(share * 70 + 3 * noise(BLADE, (4, 26), 4, 23)) * (1 - temper)
    skin.color = np.clip(skin.color * (1 + .22 * temper + .20 * cloud + .05 * folds)[..., None], 0, 1)
    skin.height = skin.height + .25 * folds
    return skin


def fire_blade():
    """The fire saber's blade: gold and orange tongues licking up steel that is tempered rose and blue between them."""
    skin, along, share = ground((.62, .60, .58), 31, .62, True)
    lick = noise(BLADE, (3, 34), 4, 32) + .9 * np.sin(along * 2 * np.pi * 21 + 9 * share + 2 * noise(BLADE, (2, 12), 3, 33))
    flame, heart = step(-.35, .25, lick), step(.45, 1.2, lick)
    heat = step(-.6, .6, noise(BLADE, (2, 9), 3, 34))[..., None]
    cool = np.array((.70, .42, .52)) * heat + np.array((.42, .46, .72)) * (1 - heat)
    color = cool * (1 - flame[..., None]) + np.array((.86, .52, .12)) * flame[..., None]
    color = color * (1 - .7 * heart[..., None]) + np.array((.95, .82, .36)) * .7 * heart[..., None]
    skin.color = np.clip(color * skin.color / .60, 0, 1)
    skin.height = skin.height + 1.2 * gaussian_filter(flame, 1.5)
    return skin


def soul_blade():
    """The Soul Sword's blade: mirror-bright, with pale blue, sea green and violet drifting through it like oil on water."""
    along, across = grid(BLADE)
    fine, drift = noise(BLADE, (90, 4), 2, 41), noise(BLADE, (3, 16), 5, 42, .6)
    other = noise(BLADE, (4, 22), 4, 43)
    middle = np.abs(across - .5) * 2
    color = np.ones((*BLADE, 3)) * (.74, .76, .79)
    for tone, amount in (((.38, .70, .78), step(.25, 1.1, drift)), ((.66, .55, .80), step(.3, 1.2, -drift)), ((.84, .74, .58), step(.9, 1.5, other))):
        color = color * (1 - .62 * amount[..., None]) + np.array(tone) * .62 * amount[..., None]
    color = color * (1 + .04 * fine + .16 * step(.93, .97, middle) - .12 * step(.14, .09, middle))[..., None]
    height = .4 * fine - 2.0 * np.exp(-((middle - .34) / .012) ** 2)
    return Skin(np.clip(color, 0, 1), height, np.clip(.94 - .1 * np.abs(other), .1, 1))


def pitted(color, seed, rust, shape):
    """Badly forged iron: hammer dents, scale and pits, with `rust` gathered in broad patches."""
    long = shape[1] // shape[0]
    dents, scale = noise(shape, (7, 7 * long), 3, seed), noise(shape, (26, 26 * long), 4, seed + 1)
    pits, patch = step(.8, 1.6, noise(shape, (44, 44 * long), 2, seed + 2)), step(1.2 - rust, 2.0 - rust, noise(shape, (4, 4 * long), 5, seed + 3, .6))
    page = np.array(color)[None, None] * (1 + .10 * dents + .12 * scale - .35 * pits)[..., None]
    red = np.array((.33, .16, .075)) * (1 + .3 * scale)[..., None]
    page = page * (1 - .8 * patch[..., None]) + red * .8 * patch[..., None]
    return Skin(np.clip(page, 0, 1), 3.5 * dents + 1.1 * scale - 2.2 * pits - .8 * patch, np.clip(.55 + .1 * dents - .4 * patch - .3 * pits, .05, 1))


def goblin_blade():
    """The goblins' cleaver: hammered iron, rust at its back, and a coarse grind along its edge."""
    skin = pitted((.42, .42, .41), 51, .35, (512, 2048))
    _, across = grid((512, 2048))
    scored = noise((512, 2048), (5, 170), 3, 55)
    keen = step(.80, .88, across + .02 * noise((512, 2048), (2, 20), 3, 56))
    skin.color = np.clip(skin.color * (1 - keen[..., None]) + np.array((.56, .56, .55)) * (1 + .07 * scored)[..., None] * keen[..., None], 0, 1)
    skin.height = skin.height * (1 - .7 * keen) + .8 * scored * keen
    skin.gloss = np.clip(skin.gloss + .2 * keen, 0, 1)
    return skin


def ogre_iron():
    """The ogre's axe head: thick hammered iron, a rust stain at its middle, and a rough bright grind before the edge."""
    skin = pitted((.40, .40, .40), 61, .15, (1024, 1024))
    out, up = grid((1024, 1024))
    stain = step(.15, .8, 1.2 - np.hypot((out - .42) / .2, (up - .55) / .24) + .5 * noise((1024, 1024), (6, 6), 5, 62, .65))
    rust = np.array((.40, .20, .10)) * (1 + .25 * noise((1024, 1024), (30, 30), 3, 63))[..., None]
    skin.color = skin.color * (1 - .75 * stain[..., None]) + rust * .75 * stain[..., None]
    keen = step(.71, .75, out + .008 * noise((1024, 1024), (24, 2), 3, 64))
    scored = noise((1024, 1024), (200, 5), 2, 65)
    skin.color = np.clip(skin.color * (1 - keen[..., None]) + np.array((.55, .55, .54)) * (1 + .07 * scored)[..., None] * keen[..., None], 0, 1)
    skin.height, skin.gloss = skin.height * (1 - .6 * keen) + .8 * scored * keen, np.clip(skin.gloss * (1 - .5 * stain) + .2 * keen, 0, 1)
    return skin


def cast_gold(size=512):
    """Old gold: smooth and warm, finely scratched, browner where the years have dulled it."""
    cloud, dull = noise((size, size), (4, 4), 5, 101), step(-.2, 1.4, noise((size, size), (7, 7), 5, 102, .6))
    scratch = step(1.3, 2.2, noise((size, size), (6, 120), 1, 103)) + step(1.3, 2.2, noise((size, size), (120, 6), 1, 104))
    pit = step(1.5, 2.3, noise((size, size), (60, 60), 1, 105))
    color = np.array((.63, .42, .13)) * (1 + .06 * cloud + .12 * scratch - .30 * pit)[..., None]
    color = color * (1 - .55 * dull[..., None]) + np.array((.40, .23, .07)) * .55 * dull[..., None]
    return Skin(np.clip(color, 0, 1), .7 * cloud - .5 * scratch - 1.2 * pit, np.clip(.85 - .35 * dull - .3 * pit, .05, 1))


def wire(size=512):
    """Fine gilt wire wound close, each strand twisted, dark between the strands."""
    along, down = grid((size, size))
    strand = down * 26
    bow = np.abs(np.sin(np.pi * strand))
    twist = np.sin(2 * np.pi * (along * 46 + strand * .5))
    dark = step(.42, .1, bow)
    color = np.array((.52, .35, .13)) * (.72 + .38 * bow + .10 * twist + .08 * noise((size, size), (5, 5), 4, 71))[..., None]
    return Skin(np.clip(color * (1 - .7 * dark[..., None]), 0, 1), 5 * bow + .8 * twist, np.clip(.72 - .5 * dark, .05, 1))


def rayskin(size=512):
    """Rayskin: close gray nodes of uneven size over black."""
    rng, rows = np.random.default_rng(81), 22
    y, x = np.mgrid[:rows, :rows] + rng.uniform(-.22, .22, (2, rows, rows)) + .5
    down, across = (np.indices((size, size)) + .5) * rows / size
    height = np.zeros((size, size))
    for a, b, r in zip(y.ravel(), x.ravel(), rng.uniform(.34, .56, rows * rows)):
        far = np.hypot((down - a + rows / 2) % rows - rows / 2, (across - b + rows / 2) % rows - rows / 2) / r
        height = np.maximum(height, np.sqrt(np.clip(1 - far ** 2, 0, 1)) * r / .5)
    color = np.array((.40, .385, .36)) * (.12 + .95 * height)[..., None]
    return Skin(np.clip(color, 0, 1), 7 * height, .15 + .45 * height)


def enamel(size=256):
    """Deep red glass over hatched metal, clouded and a little crazed."""
    cloud, craze = noise((size, size), (4, 4), 4, 91), step(.05, .0, np.abs(noise((size, size), (9, 9), 2, 92)))
    color = np.array((.44, .045, .025)) * (1 + .30 * cloud - .25 * craze)[..., None]
    return Skin(np.clip(color, 0, 1), .6 * cloud - .8 * craze, np.clip(.92 - .2 * craze, 0, 1))


SKINS = {"cyrus_blade": cyrus_blade, "guard_blade": guard_blade, "dram_blade": dram_blade, "fire_blade": fire_blade, "soul_blade": soul_blade,
         "goblin_blade": goblin_blade, "ogre_iron": ogre_iron, "ogre_plain": partial(pitted, (.37, .37, .37), 66, .25, (512, 512)), "wire": wire, "rayskin": rayskin, "enamel": enamel,
         "gold": cast_gold, "iron": partial(pitted, (.40, .40, .41), 58, .1, (512, 512)), "rough": partial(pitted, (.30, .30, .30), 57, .4, (256, 256)),
         "tsuba": partial(material, IRON, (62, 60, 60), 3, 512, .2), "blued": partial(material, STEEL, (34, 42, 58), 4, 256, .1), "copper": partial(material, GOLD, (130, 74, 44), 5, 256),
         "silver": partial(material, STEEL, (168, 166, 160), 6, 256),
         "leather": partial(material, LEATHER, (58, 38, 27), 8, 512), "redleather": partial(material, LEATHER, (72, 32, 24), 9, 512), "hide": partial(material, LEATHER, (122, 84, 52), 10, 512, .3),
         "cord": partial(material, Stuff("Fabric030", .5, relief=1.6, contrast=.9, gloss=.25), (34, 32, 33), 11, 256), "redcord": partial(material, Stuff("Fabric030", .5, relief=1.6, contrast=.9, gloss=.25), (104, 26, 24), 12, 256),
         "wood": partial(material, Stuff("Wood062", .6, relief=2.0, contrast=1.1, gloss=.2), (108, 74, 44), 13, 512, .3), "haft": partial(material, Stuff("Wood062", .8, relief=2.6, contrast=1.1, gloss=.2), (96, 40, 20), 14, 512, .3),
         "dark": partial(material, IRON, (12, 12, 14), 15, 256)}
