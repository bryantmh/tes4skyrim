"""Build the dwarven airship: a quilted balloon in leather straps, a riveted bronze shell and an enameled, gilded hull.

Run: python assets/redguard/visual_overhaul/airship/build.py. See: README.md
"""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE.parent / "town")]

from building import fit
from inlay import Inlay, inlaid, inlaid_page, magnified, spread
import pages
from parts import beam, boss, lathe, lay_rail, lay_strokes, sweep
from refine import Shell, crosses, spar_ends, unit
from remodel import Family, Look, Model, run
from scans import Stuff, aged, cut, surface
from setpiece import add_faces, painted_lines, plain, straight
from skins import Skin, noise, source_pixels, step
from thin import thinned
from overhaul_build import source_image

#: Where the balloon's page paints its two straps, and the bronze shell's page its seam.
CROSSING, SEAM = (.4925, .4675), .485
ROPES = ("331203", "3e1603", "4a1a03")
BRASS = Stuff("Metal007", .6, relief=2.0, contrast=1.2, gloss=.55)
INLAYS = {f"29_{i}": Inlay() for i in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 17, 18, 19, 20, 21, 24, 25, 26, 27, 28, 29)}
HEXAGONS = {"29_24": ((88, 36), (127, 57), (127, 103), (88, 144), (46, 103), (46, 57)),
            "29_19": ((97, 24), (140, 50), (140, 94), (97, 133), (54, 94), (54, 50))}
INLAYS |= {page: Inlay(plates=(ring,)) for page, ring in HEXAGONS.items()}
INLAYS["29_15"] = Inlay(holes=((108, 77, 20), (49, 21, 9.5), (167, 21, 9.5), (92, 25, 4), (108, 25, 4), (124, 25, 4)))
INLAYS["29_16"] = Inlay(holes=((95, 77, 20.5),))
DIAL = ((0, 62), (13, 62), (15, 58), (12, 54), (12, 46), (18, 43), (18, 38), (10, 34))
GEM = ((8, 34), (20, 31), (31, 22), (37, 11), (39, 0))
#: Turned studs by page: (texture spot, outline, skin).
STUDS = {"29_24": (((.475, .45), DIAL, "brass"), ((.475, .45), GEM, "gem")),
         "29_19": (((.5, .366), DIAL, "brass"), ((.5, .366), GEM, "brass")),
         "29_20": (((.505, .58), tuple((h * .6, r * .55) for h, r in DIAL), "brass"),
                   ((.505, .58), tuple((h * .5, r * .55) for h, r in GEM), "brass")),
         "29_18": (((.498, .825), ((0, 24), (9, 22), (17, 14), (20, 0)), "gem"),
                   ((.498, .525), ((0, 13), (12, 12), (17, 7), (19, 0)), "gem"))}


def canvas():
    """The balloon's sailcloth, smudged where the source paints dirt along the straps."""
    pixels = source_pixels(source_image("29_0"))
    cloth = (np.ptp(pixels, axis=2) < .12) & (pixels.mean(-1) > .3)
    shape = tuple(n * 4 for n in pixels.shape[:2])
    base = np.dstack([magnified(layer, shape) for layer in np.moveaxis(spread(pixels, cloth, 2.5), -1, 0)])
    tone, relief = cut(Stuff("Fabric036", 1.0, relief=1.1, contrast=1.3), shape, tiling=True)
    stain = noise(shape, (6, 6), 5, 3, .65)
    color = base * tone * np.array((.86, .80, .69)) * (1 + .07 * np.clip(stain, -1.5, 1))[..., None]
    return Skin(np.clip(aged(color, relief, 4), 0, 1), relief, np.full(shape, .12, np.float32))


def strap():
    """Dark red leather crossed by brass collars, one run of 220 units."""
    shape = (256, 1024)
    tone, relief = cut(Stuff("Leather026", .5, relief=2.4, contrast=1.3), shape, tiling=True)
    brass, bumps = cut(BRASS, shape, 2)
    color = np.array((.34, .14, .06)) * tone
    height, gloss = relief, np.full(shape, .28)
    along = np.arange(shape[1]) / shape[1]
    for at, wide in ((.12, .018), (.17, .008), (.5, .03), (.83, .008), (.88, .018)):
        band = step(1.05, .95, np.abs(along - at) / wide)[None] * np.ones(shape)
        rim = np.exp(-((np.abs(along - at) - 1.25 * wide) / (.35 * wide)) ** 2)[None]
        color = (color + band[..., None] * (np.array((.62, .40, .14)) * brass - color)) * (1 - .5 * rim)[..., None]
        height, gloss = height * (1 - band) + band * (bumps + 7), gloss + band * (.6 - gloss)
    return Skin(np.clip(aged(color, height, 6), 0, 1), height, gloss.astype(np.float32))


def cast(color, contrast=1.3, seed=0, size=512):
    """Plain cast metal of one color."""
    tone, relief = cut(Stuff("Metal007", 1.0, relief=2.0, contrast=contrast), (size, size), seed, tiling=True)
    return Skin(np.clip(aged(np.array(color) * tone, relief, seed), 0, 1), relief, np.full((size, size), .6, np.float32))


def channel():
    """The rails: brass edges on either side of a dull, dirty channel, as the source's page has them across."""
    rows = source_pixels(source_image("29_22")).mean(1)
    shape = (512, 1024)
    tone, relief = cut(BRASS, shape, 8, tiling=True)
    down = np.arange(shape[0]) / shape[0]
    deep = step(.20, .225, down) * step(.79, .765, down)
    lip = np.exp(-((np.abs(down - .4925) - .28) / .012) ** 2)
    edge, middle = .8 * rows[:12].mean(0) * (1, .92, .8), 1.05 * rows[24:44].mean(0)
    color = (edge + deep[:, None] * (middle - edge))[:, None] * tone * (1 - .5 * lip)[:, None, None]
    height = relief + (9 * (1 - deep) - 4 * lip)[:, None]
    return Skin(np.clip(aged(color, height, 9), 0, 1), height, (.6 - .35 * deep)[:, None] * np.ones(shape))


def gem():
    """Deep red polished enamel."""
    tone, relief = cut(Stuff("Metal007", 1.0, relief=.4, contrast=.8), (256, 256), 3, tiling=True)
    return Skin(np.clip(np.array((.42, .035, .02)) * tone, 0, 1), relief, np.full((256, 256), .85, np.float32))


SKINS = {page: partial(inlaid_page, page, inlay, 8 if page != "29_18" else 6) for page, inlay in INLAYS.items()}
SKINS |= {"29_0": canvas, "strap": strap, "brass": partial(cast, (.60, .38, .13)), "gem": gem,
          "rib": partial(cast, (.36, .25, .09), 1.5, 5),
          "29_30": partial(surface, "29_30", Stuff("Metal007", .9, relief=3.2, contrast=1.9, gloss=.4), blur=7.0),
          "29_22": channel, "29_23": partial(surface, "29_23", BRASS, blur=2.5),
          "132_1": pages.SKINS["132_1"], "16_7": pages.SKINS["16_7"], "db1510": gem,
          "rope": partial(plain, (74, 40, 20), "cloth", .15, 4)}


def quilted(balloon, puff=20.0):
    """The balloon's cloth swelling out between its straps."""
    u, v = (np.mod(balloon.uv[..., i].ravel() - CROSSING[i], 1) for i in (0, 1))
    return balloon.displaced(puff * (16 * u * (1 - u) * v * (1 - v)) ** .7 - 2)


def strap_balloon(model, balloon):
    """Leather straps along every painted line, and a three-sided brass plate where two cross."""
    middle = balloon.points.mean(0)
    for axis in (0, 1):
        lines = straight(painted_lines(balloon, "29_0", axis, CROSSING[axis]), 60)
        lay_rail(model, "strap", [line + 6 * unit((line - middle) * (1, .4, 1)) for line in lines], beam(10, 6), 40, 50)
    boss(model, "brass", balloon, "29_0", CROSSING, ((0, 31), (9, 30), (12, 25), (12, 15), (17, 13), (18, 0)), 3)
    boss(model, "brass", balloon, "29_0", CROSSING, ((10, 11), (19, 10), (22, 6), (23, 0)), 10)


def ring_spikes(model, shell):
    """Forged collars round the two ramming spikes."""
    for spike in shell.on("29_23").pieces():
        tip = spike.points[spike.points[:, 1].argmax()]
        base = spike.points[np.linalg.norm(spike.points - tip, axis=1) > .8 * np.linalg.norm(np.ptp(spike.points, axis=0))]
        middle = base.mean(0)
        base = base[np.argsort(np.arctan2(base[:, 2] - middle[2], base[:, 0] - middle[0]))]
        for share, size in ((.02, 1.0), (.10, .7), (.36, .6), (.40, .6)):
            loop = base + (tip - base) * share
            loop = np.concatenate([loop, loop[:1]])
            for start, end in zip(loop, loop[1:]):
                reach = 5 * size * unit(end - start)
                model.add("brass", sweep(np.array([start - reach, end + reach]), size, beam(11, 9), (.6, 120.0)))


def tie_ropes(model, shell):
    """Round stay ropes with brass eyes in place of the source's painted sticks."""
    ropes = shell.on(*ROPES)
    for rope in Shell(ropes.points, ropes.faces, ropes.uv, np.full(len(ropes.faces), "rope")).pieces():
        (start, end), _ = spar_ends(rope)
        way = unit(end - start)
        model.add("rope", sweep(np.linspace(start - 8 * way, end + 8 * way, 3), 6.0, 8, (1.0, 60.0)))
        for at, along in ((start, way), (end, -way)):
            model.add("brass", lathe(at, along, ((-4, 0), (-4, 12), (6, 13), (12, 10), (12, 6)), 10))


def set_dials(model, shell):
    """The hexagon frames, dials and gems, on each side of the ship by itself: both sides use the same texture places."""
    way = unit(crosses(shell.points, shell.faces))[:, 0]
    for side in (shell.pick(way > .3), shell.pick(way < -.3), shell.pick(np.abs(way) <= .3)):
        for page, ring in HEXAGONS.items():
            if page not in side.page:
                continue
            size = np.array(source_image(page).size)
            for start, end in zip(ring, ring[1:] + ring[:1]):
                lay_strokes(model, "brass", side, page, [np.linspace(start, end, 5) / size], 6.5, 7)
        for page, spot, outline, skin in [(page, *stud) for page, studs in STUDS.items() if page in side.page for stud in studs]:
            boss(model, skin, side, page, spot, outline, 20)


def airship(shell):
    """The whole ship; its deck page has two names, for the converter keeps either of two equal textures."""
    shell.page[shell.page == "16_3"] = "132_1"
    model, plainly = Model(), shell.pick(~np.isin(shell.page, [*INLAYS, *ROPES, "16_7"]))
    form = plainly.rounded(45, .8, 60, .13)
    balloon = form.on("29_0")
    balloon = quilted(balloon)
    add_faces(model, balloon, 60, .05)
    strap_balloon(model, balloon)
    add_faces(model, form.pick(form.page != "29_0"), 40, .05)
    lay_rail(model, "rib", straight(painted_lines(form, "29_30", 1, SEAM), 60), beam(13, 6), 60, 70)
    for page, inlay in INLAYS.items():
        inlaid(model, shell, page, inlay)
    set_dials(model, shell)
    fit(model, shell, "16_7", pages.FITTINGS["16_7"])
    ring_spikes(model, shell)
    tie_ropes(model, shell)
    model.rows = {skin: [rows] for skin, rows in thinned(model.joined(), (2.0, 1.6, 1.6, 2.0)).items()}
    return model


METAL = Look(True, 55, .9, mirror=.55)
LOOKS = {page: METAL for page in (*INLAYS, "brass", "gem", "29_22", "29_23")}
LOOKS |= {"29_30": Look(True, 40, .7, mirror=.3), "rib": Look(True, 45, .8, mirror=.4), "29_0": Look(True, 10, .15),
          "strap": Look(True, 35, .5), "132_1": Look(True, 12, .25), "rope": Look(True, 10, .15),
          "16_7": Look(True, 35, .6), "db1510": METAL}
FAMILY = Family("airship", {"dr_dirig": airship}, SKINS, LOOKS, reach=120.0, shade=.7, thin=(2.0, 2.0, 2.0, 4.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
